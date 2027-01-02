# Strategies

Each strategy is one small JSON file. The ones here are the defaults. **Your own go in `~/.chartmunshi/strategies/`**, get the name `my-<file name>`, and are never touched by an update. The easiest way to make one is to tell your agent "add my own strategy".

```json
{
  "name": "20 EMA reclaim",
  "why": "An uptrend dips under its 20-day EMA and takes it back on volume",
  "when": ["sma50 > sma200", "close[1] < ema20[1]", "close > ema20", "volume >= 1.2 * avg_volume20[1]"],
  "exit": "close < ema20",
  "stop_atr": 2,
  "max_days": 25
}
```

| Field | Meaning |
|---|---|
| `when` | Rules that must all be true at the close. The trade starts at the next open |
| `exit` | Sell at the close when this is true, from day `exit_from_day` (default 6) |
| `stop_atr`, `max_stop_pct` | Stop distance in ATRs (2.5), never further than this % (10) |
| `max_days` | Sell after this many sessions (40) |
| `first_day_only` | Signal only on the first day the rules become true |
| `confirm` | A check a person or agent must make before trading it |

A rule compares two things with `>`, `>=`, `<` or `<=`. You can use `+ - * /`, `abs()`, `min(a, b)`, `max(a, b)` and:
- `open high low close volume turnover_cr`
- `sma50 ema20 rsi14 atr14 avg_volume20 max_high252 min_low15 max_close252 min_close20 return63`, with any number of days up to 252
- `momentum_rank` (6 and 12-month strength) and `strength_rank` (3-month), 0 to 100 within the stock's size group
- `x[3]` means x three sessions ago. Use `max_high252[1]` to leave today out

Rules are read, never run as code.

## How the defaults tested

Next-day entry, 0.4% costs, 2016 to 2026, Nifty 100, Midcap 150 and Smallcap 250. "Random" means random stocks from the same list on the same day with the same exits.

| Strategy | Trades | Won | Average | Random | Verdict |
|---|---|---|---|---|---|
| Tight base breakout | 5,598 | 34% | +1.6% | +0.9% | Beat random, by a little |
| Oversold bounce | 46,010 | 56% | -0.5% | -0.6% | Off by default: loses money after costs |
| Breakout to a new high | 4,127 | 36% | +1.9% | +1.1% | Beat random, by a little |
| Strong results or news gap | 684 | 36% | +1.3% | +1.1% | Not proven: no clear edge over random |
| Momentum leader | 2,999 | 34% | +1.9% | +0.8% | Beat random, by a little |
| Dip in a strong stock | 6,051 | 35% | +1.1% | +0.6% | Beat random, by a little |

**Read this before trusting the table.** The lists hold today's index members, so companies that failed or dropped out are missing and every number, random included, looks better than it would have been. Trades overlap, so the evidence is weaker than the counts suggest. Most trades lose; the profit comes from a few big winners. None of this predicts the future.

Retest with `python3 scripts/strategies.py backtest [NAME]`.
