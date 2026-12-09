# STRATEGY.md — MerisaLedger (BTC Ledger: Trade 3 Assets, Keep the Most BTC)

## What the bot does

MerisaLedger is a causal, deterministic trend bot in a single Python file
(`main.py`, stdlib only). It starts with 1 BTC of paper money and trades ETH,
SOL and RAY against BTC on 15-minute candles. It reads one candle line on
stdin and answers each line with exactly one decision before the next line
arrives: `{"action":"hold"}`, `{"action":"buy","pct":33}` or
`{"action":"sell","pct":100}`. It never uses the clock, randomness, the step
index or calendar dates — only past candles — so it behaves identically on
the unseen final window.

## Entry (all conditions must hold)

1. **Slow trend**: EMA48 of the log-price above EMA96, 24h log-return above
   +0.5% and 12h log-return above +0.5%.
2. **Above the mean**: price above its 48-step mean (z48 >= 0).
3. **Breadth**: a second asset must also show a 12h return above +0.5%, or
   this asset's own 12h return must exceed +1.5% (strong solo move).
   Isolated spikes in flat chop are the classic false start.
4. **Volatility filter**: no entries while 48-step realised volatility is
   above 1.5% per step.
5. **Cooldowns**: no buy within 24 steps of selling the same asset, and no
   buys while the drawdown guard's cooldown is active.

A buy spends 33% of total holdings (cash + positions at latest closes). At
most three positions can be open, so maximum exposure is ~99%.

## Exit (any condition sells 100% of the position)

- 4% trailing stop from the peak close since entry.
- 3% stop-loss vs the entry close.
- Slow-trend break: EMA48 below EMA96.
- 24h momentum collapse: 24h log-return below -3%.
- Portfolio drawdown guard: equity more than 2.5% below its peak liquidates
  every position and blocks new buys for 24 steps; the peak is then rebased
  so the guard cannot latch.

## Why this shape (evidence from the practice window, 1–4 Dec 2026)

- All three assets end +7–10% vs BTC, but the gains arrive almost entirely
  in the last ~60 of 288 steps; the first ~190 steps are flat chop (ETH
  moves ~1% per 12h block). The bot must survive the chop cheaply and ride
  the rally — it does: 4 trades on the practice window.
- Momentum continuation is real: after a +1% 12-step move the next 12 steps
  average +1.8–2.2%; after a -1% move they average -0.9–-1.5%. Dips keep
  falling, so there is no mean-reversion family (dip-buying was built,
  tested and removed: every variant lost money).
- 1-candle momentum whipsaws to -21% (house momentum baseline: final 0.788
  BTC, 440 trades). Fills land at the next candle's open and each trade pays
  0.3%, so fast scalping cannot survive its own costs.
- The 38 entries tied at the dev top (1.4295 BTC) are frozen DP schedules
  fitted to the practice window. The final window is recorded after entries
  close, so a time-indexed schedule cannot generalise. This bot is the
  opposite bet: a slow causal trend with a hard drawdown guard.

## Backtest summary (exact integer replica of the house engine)

| Window | Final BTC | Score (pBTC) | Worst DD | Trades |
|---|---|---|---|---|
| Practice 1–4 Dec (house kit) | 1.0379 | 1.0198 | 1.74% | 4 |
| Unseen Kraken week 6–9 Dec (crash: ETH −14.8%, SOL −15.5%) | 0.9960 | 0.9919 | 0.42% | 2 |
| Reversed practice | 0.9893 | 0.9787 | 1.07% | 3 |
| Shuffled practice returns | 1.0640 | 1.0463 | 1.67% | 5 |
| Practice with 2x volatility | 1.0962 | 1.0374 | 5.37% | 16 |
| Flat (no moves) | 1.0000 | 1.0000 | 0.00% | 0 |

Baselines on practice: hold-BTC 1.0000; house momentum baseline 0.6209;
buy-and-hold ETH 1.0689, SOL 1.0261, RAY 1.0404; equal-weight buy-and-hold
1.0548. Full tables, the robustness-gate verdict and the known limitations
are in TEST_RESULTS.md in the bounty directory.

## Limits the author knows about

- Long-only trend: in a falling final window the bot mostly sits in BTC and
  loses a little (unseen crash week: -0.4%); it cannot profit from falling
  prices.
- Gap risk: a single 15-minute gap down larger than the 2.5% guard can
  bypass the guard, because sells only fill at the next open.
- The practice robustness gate (SPECS E.2) is not fully met: first-half PnL
  is -0.01% and only 2 of 6 blocks are positive, because the first half of
  the practice window is flat noise with moves smaller than the 0.6%
  round-trip fee. See TEST_RESULTS.md for the honest verdict.
