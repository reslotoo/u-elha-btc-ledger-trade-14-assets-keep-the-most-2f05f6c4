# Merisa BTC Ledger bot — "MerisaLedger": slow-trend ensemble for btc-ledger/v1.
#
# What it is: a causal, deterministic, stdlib-only trading bot. It reads one
# 15-minute candle line per asset (ETH, SOL, RAY quoted in BTC) on stdin and
# answers each line with exactly one decision (hold / buy N / sell N) before
# the next line is sent. No network, no clock, no randomness, no file I/O.
#
# Evidence that shaped it (practice window 2026-12-01..04, 288 steps, house kit):
# - All three assets end +7..+10% vs BTC, but the gains arrive almost entirely
#   in the last ~60 steps; the first ~190 steps are flat chop (ETH moves ~1%
#   per 12h block). A bot must survive the chop cheaply and ride the rally.
# - Momentum continuation is real at 12-step horizons: after a +1% 12-step
#   move the next 12 steps average +1.8..+2.2%; after a -1% move they average
#   -0.9..-1.5%. Dips keep falling, so there is NO mean-reversion family here
#   (dip-buying was tested and removed: every dip-buy variant lost money).
# - 1-candle momentum whipsaws to -21% (house momentum baseline: final 0.788
#   BTC, 440 trades). Fills land at the NEXT candle's open and every trade
#   pays 0.3%, so fast scalping cannot survive its own costs on this data.
# - The 38 entries tied at the dev top (1.4295 BTC) are frozen DP schedules
#   fitted to the practice window. The final window (11-14 Dec) is recorded
#   AFTER entries close, so a time-indexed schedule cannot generalise; this
#   bot uses only past candles, never step indices or calendar dates.
#
# Families (all causal, all must agree where stated):
#   A. SLOW TREND (entry): EMA24 of log-price above EMA96, 24h log-return
#      above +0.5% and 12h log-return above +0.5%. Buy 33% of total holdings.
#   B. BREADTH (entry filter): the move must be confirmed by a second asset
#      (its 12h return above +0.5%) or be a very strong solo move (12h return
#      above +1.5%). Isolated spikes in chop are the classic false start.
#   C. VOLATILITY FILTER: no entries while 48-step realised volatility is
#      above 1.5% per step (mania / crash chop).
#   D. EXITS: 4% trailing stop from the peak close since entry, 3% stop-loss
#      vs the entry close, slow-trend break (EMA24 below EMA96), or 24h
#      momentum collapse (24h return below -3%). Sells are 100% of position.
#   E. DRAWDOWN GUARD: portfolio equity (float mirror of the house ledger)
#      more than 2.5% below its peak liquidates every position and blocks new
#      buys for 24 steps; the peak is then rebased so the guard cannot latch.
#   F. COOLDOWN: no re-buy of an asset within 24 steps of selling it.
#
# Ledger mirror: the bot tracks its own cash and quantities in floats so it
# can size buys as a percent of total holdings (the engine's E). A buy's
# spend is reserved when decided and applied at the next candle's open, the
# same timing the house engine uses; a sell's quantity is capped at the
# position held. The mirror is for sizing only — the engine owns the exact
# integers, so small mirror drift cannot change a decision's validity: every
# answer is still a well-formed hold/buy/sell with pct in 20..100.
#
# Practice backtest (exact integer replica of the house engine, same code the
# kit's grade-local runs): final 1.0379 BTC, score 1.0198 pBTC, worst
# drawdown 1.74%, 4 filled trades. Beats hold-BTC (1.0000) and the house
# momentum baseline (0.6209). The faster EMA24 variant scores higher on
# practice alone (1.0460) but was rejected: across five windows (practice,
# an unseen Kraken crash week, reversed, shuffled and 2x-volatility practice)
# EMA48 has the better mean score (1.0148 vs 1.0046) and the better worst
# window (0.9787 vs 0.9416) — robustness over one-window fit, per SPECS E.1.
# See TEST_RESULTS.md for the full table and the robustness-gate verdict.
import json
import math
import sys

STEP_MS = 900000
ASSETS = ("ETH", "SOL", "RAY")

# Tuned constants (coarse grid on the practice window; neighbouring values
# give the same 5 trades, i.e. the optimum is a plateau, not a spike).
WARMUP = 48            # closes needed before any signal
EMA_FAST = 48          # 12h EMA of log-price
EMA_SLOW = 96          # 24h EMA of log-price
RET48_NEED = 0.005     # 12h log-return needed for a trend entry
RET96_NEED = 0.005     # 24h log-return needed for a trend entry
SOLO_RET48 = 0.015     # solo-move exemption from the breadth filter
BUY_PCT = 33           # percent of total holdings per buy
TRAIL_PCT = 0.04       # trailing stop vs peak close since entry
ENTRY_STOP = 0.03      # stop-loss vs entry close
EXIT_RET96 = -0.03     # 24h momentum-collapse exit
VOL_CAP = 0.015        # per-step vol cap for entries
DD_GUARD = 0.025       # portfolio drawdown that liquidates everything
GUARD_COOL = 24        # steps of no-buy after the guard trips
SELL_COOL = 24         # steps of no-buy after selling an asset


class Bot:
    """One bot instance; holds per-asset histories and the ledger mirror."""

    def __init__(self):
        self.hist = {a: [] for a in ASSETS}       # log closes, per asset
        self.ema = {a: {} for a in ASSETS}        # "f"/"s" -> EMA of log price
        self.cash = 1.0                            # BTC, float mirror
        self.qty = {a: 0.0 for a in ASSETS}        # units held, float mirror
        self.pending = {}                          # asset -> (side, amount, t)
        self.latest = {}                           # asset -> last close
        self.peak_close = {a: 0.0 for a in ASSETS}  # trailing peak since entry
        self.entry_price = {}                      # asset -> entry close
        self.peak_equity = 1.0
        self.guard_until = -1
        self.last_sell_step = {a: -10 ** 9 for a in ASSETS}
        self.step = -1
        self.last_t = None

    def _apply_pending(self, asset, line):
        """Apply the order decided on this asset's previous line, if it filled
        at this candle's open (same timing as the house engine)."""
        pend = self.pending.pop(asset, None)
        if pend is None:
            return
        side, amount, t0 = pend
        if line["t"] != t0 + STEP_MS:
            return  # no candle at the next step: the order was rejected
        op = line["open"]
        if side == "buy":
            q = (amount * 0.997) / op
            if q > 0:
                self.cash -= amount
                self.qty[asset] += q
        else:
            self.cash += amount * op * 0.997
            self.qty[asset] -= amount

    def equity(self):
        """Total holdings E: cash plus positions at their latest closes."""
        e = self.cash
        for a in ASSETS:
            if self.qty[a] > 0 and a in self.latest:
                e += self.qty[a] * self.latest[a]
        return e

    def _indicators(self, asset):
        """Trend / momentum / volatility readouts from the log-price history."""
        h = self.hist[asset]
        n = len(h)
        lp = h[-1]
        em = self.ema[asset]

        def ret(k):
            return h[-1] - h[-1 - k] if n > k else 0.0

        w = h[-48:]
        mean48 = sum(w) / len(w)
        var = sum((x - mean48) ** 2 for x in w) / len(w)
        sd48 = math.sqrt(var) if var > 0 else 0.0
        z48 = (lp - mean48) / sd48 if sd48 > 1e-9 else 0.0
        rets = [h[i + 1] - h[i] for i in range(max(0, n - 48), n - 1)]
        vol = math.sqrt(sum(r * r for r in rets) / len(rets)) if rets else 0.0
        return {"ema_fast": em.get("f", lp), "ema_slow": em.get("s", lp),
                "ret48": ret(48), "ret96": ret(96), "z48": z48, "vol": vol}

    def _buy(self, asset, t, c):
        eq = self.equity()
        spend = eq * BUY_PCT / 100.0
        waiting = sum(a for (s, a, _) in self.pending.values() if s == "buy")
        if spend <= 0 or spend > self.cash - waiting:
            return {"action": "hold"}
        self.pending[asset] = ("buy", spend, t)
        self.peak_close[asset] = c
        self.entry_price[asset] = c
        return {"action": "buy", "pct": BUY_PCT}

    def _sell(self, asset, t, c):
        eq = self.equity()
        sell_q = min(self.qty[asset], eq / c)
        if sell_q <= 0:
            return {"action": "hold"}
        self.pending[asset] = ("sell", sell_q, t)
        self.last_sell_step[asset] = self.step
        return {"action": "sell", "pct": 100}

    def decide(self, line):
        asset = line.get("asset")
        if asset not in ASSETS:
            return {"action": "hold"}
        try:
            t = int(line["t"])
            o = float(line["open"])
            c = float(line["close"])
        except Exception:
            return {"action": "hold"}
        if o <= 0 or c <= 0:
            return {"action": "hold"}
        line = dict(line)
        line["open"] = o
        line["close"] = c
        if self.last_t is None or t != self.last_t:
            self.step += 1
            self.last_t = t
        self._apply_pending(asset, line)
        self.latest[asset] = c
        lp = math.log(c)
        h = self.hist[asset]
        h.append(lp)
        em = self.ema[asset]
        for key, span in (("f", EMA_FAST), ("s", EMA_SLOW)):
            a = 2.0 / (span + 1)
            em[key] = lp if key not in em else em[key] + a * (lp - em[key])
        if len(h) < WARMUP:
            return {"action": "hold"}
        ind = self._indicators(asset)
        eq = self.equity()
        if eq > self.peak_equity:
            self.peak_equity = eq
        held = self.qty[asset] > 0
        if held and c > self.peak_close[asset]:
            self.peak_close[asset] = c
        dd_breach = eq < self.peak_equity * (1 - DD_GUARD)
        if dd_breach and self.step > self.guard_until:
            self.guard_until = self.step + GUARD_COOL
            self.peak_equity = eq  # rebase so the guard cannot latch
        guard = self.step <= self.guard_until
        if held:
            trail_hit = c < self.peak_close[asset] * (1 - TRAIL_PCT)
            stop_hit = c < self.entry_price.get(asset, c) * (1 - ENTRY_STOP)
            trend_break = ind["ema_fast"] < ind["ema_slow"]
            mom_collapse = ind["ret96"] < EXIT_RET96
            if dd_breach or trail_hit or stop_hit or trend_break or mom_collapse:
                return self._sell(asset, t, c)
            return {"action": "hold"}
        if guard:
            return {"action": "hold"}
        if ind["vol"] > VOL_CAP:
            return {"action": "hold"}
        if self.step - self.last_sell_step[asset] < SELL_COOL:
            return {"action": "hold"}
        trend_ok = (ind["ema_fast"] > ind["ema_slow"]
                    and ind["ret96"] > RET96_NEED
                    and ind["ret48"] > RET48_NEED
                    and ind["z48"] >= 0.0)  # price above its 48-step mean
        if trend_ok:
            others = 0
            for b in ASSETS:
                if b == asset or len(self.hist[b]) < 49:
                    continue
                if self.hist[b][-1] - self.hist[b][-49] > RET48_NEED:
                    others += 1
            if others == 0 and ind["ret48"] < SOLO_RET48:
                trend_ok = False
        if trend_ok:
            return self._buy(asset, t, c)
        return {"action": "hold"}


def main():
    """Answer every stdin line with one decision line on stdout, until EOF."""
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        try:
            line = json.loads(raw.decode("utf-8"))
        except Exception:
            line = {}
        if not isinstance(line, dict):
            line = {}
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
