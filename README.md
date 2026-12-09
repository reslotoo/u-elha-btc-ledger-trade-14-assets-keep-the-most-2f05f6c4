[![BTC Ledger](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![Rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/reslotoo/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![Reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/reslotoo/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

# MerisaLedger — BTC Ledger: Trade 3 Assets, Keep the Most BTC

A causal, deterministic trend bot for the make.fun BTC Ledger bounty
(`btc-ledger/v1`). It trades ETH, SOL and RAY against BTC on 15-minute
candles, starting from 1 BTC of paper money. One Python file, standard
library only, no network, no clock, no randomness.

**Strategy in one line:** slow trend only — buy 33% when EMA48 > EMA96 with
12h/24h returns above +0.5% and a second asset confirming (breadth filter);
exit on a 4% trailing stop, 3% stop-loss, trend break, or a 2.5% portfolio
drawdown guard that liquidates everything. No dip-buying: on this data dips
keep falling. See [STRATEGY.md](STRATEGY.md) for the full rules and evidence.

**Practice backtest** (house kit, 1–4 Dec 2026, exact engine replica):
final **1.0379 BTC**, score **1.0198**, worst drawdown **1.74%**, 4 trades.
Beats hold-BTC (1.0000) and the house momentum baseline (0.6209). On an
unseen crash week (Kraken 6–9 Dec, ETH −14.8% vs BTC) it finishes 0.9960
with 0.42% drawdown while buy-and-hold scores 0.71–0.85.

## Run it

```sh
python3 main.py < candles.ndjson
```

One JSON candle line in, one decision line out (`hold`, `buy`/`sell` with
`pct` 20–100), in lockstep until stdin closes. Full results, stress tests
and the robustness-gate verdict: `TEST_RESULTS.md` in the bounty directory.

## License

MIT — see [LICENSE](LICENSE).
