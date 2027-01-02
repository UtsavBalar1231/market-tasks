# Strategies and screens

Swing strategies live here, one JSON file each. Long-term screens are in [`screens/`](../screens). `strategies.py list` shows which ones your settings have switched on, and `strategies.py show NAME` prints the rules, the research and the full result of one.

## How they did

<!-- table -->
Historical simulation from 2016-01-01 through 2026-12-24, 0.4% costs. The Nifty 500 (price index) returned 12% a year and fell 38% at its worst.

**Swing and position strategies**

| | Risk | Reward | Proof | A year | Worst fall | Per trade, against its group | Won | Sessions held |
|---|---|---|---|---|---|---|---|---|
| Six-month momentum (`position`) | high | medium | good | +14% | -54% | +3.7% | 49% | 97 |
| Momentum leader (`leader`) | high | low | good | +10% | -58% | +1.0% | 32% | 21 |
| Calm climber (`quiet`) | low | medium | mixed | +16% | -32% | +1.4% | 40% | 123 |
| Runaway leader (`rocket`) | medium | low | mixed | +9% | -48% | +1.7% | 37% | 38 |
| Tight base breakout (`base`) | medium | low | mixed | +3% | -42% | +0.3% | 33% | 22 |
| Breakout to a new high (`breakout`) | medium | low | weak | +4% | -44% | +0.0% | 33% | 23 |
| Dip in a strong stock (`pullback`) | high | low | weak | +3% | -52% | +0.2% | 34% | 18 |
| Back from the dead (`recovery`) | high | low | failed | +2% | -59% | -0.7% | 24% | 52 |
| Strong results or news gap (`gap`) | high | low | failed | -6% | -56% | -0.4% | 30% | 20 |
| Oversold bounce (`bounce`) | high | low | failed | -34% | -99% | +0.1% | 54% | 3 |

**Long-term screens (price rules only, bought and held for a year)**

| | Risk | Reward | Proof | A year | Worst fall | Per trade, against its group | Won | Sessions held |
|---|---|---|---|---|---|---|---|---|
| Growth at a fair price (`growth`) | high | medium | good | +14% | -57% | +4.9% | 58% | 250 |
| Rising star (`rising-star`) | high | medium | good | +14% | -52% | +7.1% | 58% | 250 |
| Steady compounder (`compounder`) | high | low | mixed | +9% | -64% | +1.3% | 57% | 250 |
| Turnaround (`turnaround`) | high | low | mixed | +9% | -53% | +2.0% | 60% | 250 |
| Sleep-well stock (`steady`) | medium | medium | failed | +13% | -49% | -2.2% | 63% | 250 |
| Cheap against its own history (`cheap`) | high | low | failed | +2% | -74% | -4.2% | 51% | 250 |
<!-- /table -->

**Risk** is the worst fall of a pretend portfolio of ten such stocks, compared with the Nifty 500's own worst fall (38%, in 2020). Low means clearly less than the index, medium about the same, high clearly more.

**Reward** is that portfolio's yearly return. Low is below the Nifty 500, medium is up to 5 points above it, high is more than that. Nothing got there.

**Proof** is a historical label. “Good” required a pooled t statistic of at least 2 and positive average edge on each side of 2022. Neither half had to reach 2 on its own. The six-month momentum strategy, for example, had t statistics of 4.2 and 0.6. The table uses the [archived prices](https://github.com/BennyThadikaran/eod2_data/tree/dfe18a43816c013189d6e472f8966eb73a69a5da) and the earlier trading rules. Its end date is the last quote in that replay.

## Reading a new daily test

Run `python scripts/strategies.py backtest --full` in a separate research home. New results go to `candidate_strategy_stats.json` or `long_test.json` under the settings directory. They require review before use.

- A call has five sessions to fill at an eligible open. The initial stop stays fixed until a move of twice initial risk triggers a revision for the next session. A stop takes priority over a same-day rally. A rule or time exit executes at the next available open. Gaps can exceed the planned loss.
- Trade statistics require five sessions plus the maximum holding period after the signal, even for early stops. Open trades still contribute to portfolio value at their latest close. A stale mark on a suspended stock can overstate realizable proceeds. Costs are charged on exit. The peer comparison uses same-day opens for opening exits and closes for intraday stops, where matching intraday prices are unavailable.
- `edge` is the mean net advantage in percentage points per matched trade. The test groups centered trade outcomes by signal month, including calendar gaps. Newey–West standard errors use at least three monthly lags, extended to cover the longest observed holding period. Below 30 matched trades the output gives a count only. With fewer than 24 observed months or negligible variation it withholds the t statistic and assigns p = 1. The two-sided normal approximation uses a Bonferroni correction across strategies in this invocation. Repeated searches and subgroup comparisons add uncertainty beyond this correction. Both historical subperiods have been inspected. There is no untouched forward sample yet.
- The 200 random portfolios measure sensitivity to limited slots in one history. Their range is not a confidence interval. A second `ranked_policy` diagnostic sorts fills within each strategy by signal-day momentum, caps risk using the actual fill and applies the configured weak-market policy when the index is below its 200-day average or fewer than 40% of eligible stocks clear theirs. It omits historical sector restrictions, manual checks, cross-strategy competition and reservations for unfilled calls.
- Monthly `net` and `matched_index` are decimal returns. The comparator uses the prior close’s equity exposure and a zero return on cash. A missing exposed index day leaves the month’s comparison unknown. The long archive supplies the IIMA MF + RF proxy with unverified dividend treatment. Check the reported dates and benchmark identity before comparing returns. Neither series includes the costs of holding an index fund.
- The long test scales liquidity limits by market turnover relative to its running peak. Raw histories with unresolved jumps leave the entry universe from the event onward. Research exports use the builder’s adjustments and require separate action review.

## What the research says

<!-- evidence -->
- **Six-month momentum.** The same momentum research as for the momentum leader. This one is closer to how the studies traded: George and Hwang (2004) also held for six months.
- **Momentum leader.** Agarwalla, Jacob and Varma (IIM Ahmedabad, 2017): Indian winners minus losers made 17.3% a year from 1994 to 2017 before costs, but fell more than 20% ten times. That is a long-short portfolio, which a small investor can't copy exactly.
- **Calm climber.** NSE's own Nifty Low Volatility 50 index returned about the same as the Nifty 500 from 2016 to 2026 (11.5% against 12.1% a year, without dividends) with a smaller worst fall (29% against 38%).
- **Runaway leader.** NSE's Nifty Alpha 50 index, which also buys extreme recent winners, made 17.2% a year from 2016 to 2026 against 12.1% for the Nifty 500, and fell 41% at its worst. The entry trigger here is my own idea, and it did much less well than the index in the test.
- **Tight base breakout.** Popular with traders (Mark Minervini's volatility contraction). No peer-reviewed study of the pattern was found. It overlaps with the 52-week high effect.
- **Breakout to a new high.** George and Hwang (2004, Journal of Finance): US stocks near their 52-week high beat those far below it by about 0.45% a month. Liu, Liu and Ma (2011) found the same direction in 18 of 20 markets. Gervais and others (2001): stocks with unusually high volume tend to do better over the next month.
- **Dip in a strong stock.** The strong-stock half rests on momentum research. No good study was found for buying the dip itself.
- **Back from the dead.** My own idea, and it failed. Long-run reversal has been studied (De Bondt and Thaler, 1985), but over 3 to 5 years, and without this trigger.
- **Strong results or news gap.** Mixed for India. Harshita, Singh and others (2018) found a 6% gap over 64 days between the best and worst surprises; an NSE-IGIDR paper found 0.7% over about three months; Gupta and Dhusia found the opposite sign.
- **Oversold bounce.** Avramov, Chordia and Goyal (2006, Journal of Finance): short-term reversals are real, but trading costs are larger than the profit.
- **Growth at a fair price.** Thin. Damodaran (NYU) calls the evidence on low-PEG investing mixed and finds no excess return from buying past growth alone. The price half leans on momentum research.
- **Rising star.** The price half is momentum, which has worked in India. The growth half is my own idea; Damodaran finds that past growth alone does not pay.
- **Steady compounder.** Novy-Marx (2013): very profitable companies beat unprofitable ones. Asness, Frazzini and Pedersen (2019) found the same for quality as a whole. In India, NSE's Nifty200 Quality 30 index lagged the Nifty 500 from 2018 to 2026, so don't count on it here.
- **Turnaround.** Ganguli (2010): 49 Indian companies that returned to profit beat the market by about 9% in the week after the result. Small sample, and the move was quick.
- **Sleep-well stock.** NSE's own Nifty Low Volatility 50 index returned about the same as the Nifty 500 from 2016 to 2026 (11.5% against 12.1% a year, without dividends) with a smaller worst fall (29% against 38%).
- **Cheap against its own history.** Value has paid in India (Agarwalla, Jacob and Varma measured about 15% a year for cheap minus dear stocks up to 2014, before costs), but that compares stocks with each other. I found no good study of a stock against its own past P/E, and buying stocks this far below their high did badly in the test.
<!-- /evidence -->

Studies usually buy hundreds of stocks at once, short others, and often ignore costs. A person holding eight stocks will see something rougher. A couple of general results matter more than any single setup:

- Stop-losses help when prices trend and hurt when they don't (Kaminski and Lo, 2014). In US momentum stocks a 10% stop cut the worst month from about -50% to -11% (Han, Zhou and Zhu, 2016).
- Most people who trade often lose. SEBI found that 71% of individual intraday traders in shares lost money in 2022-23.

## What is wrong with my test

- **Dead companies are missing.** The price archive leaves out companies that were delisted, such as DHFL and Jet Airways. Ones that fell and still trade (RCom, Unitech, Coffee Day) are in there. Real results would have been worse, most of all for anything that buys beaten-down stocks.
- Size groups use how much a stock traded, because old market-cap lists aren't available. They are close to the index groups but not the same.
- A portfolio of ten is small, so luck matters. The same strategy gave very different yearly returns depending on which signals it happened to take; `show` prints the range from 200 tries.
- No dividends and no taxes, on either side of the comparison. Costs are 0.4% a trade. Microcaps can cost more than that.
- Only the price rules of the long-term screens could be tested. I don't have old fundamentals for every company, so the profit and debt checks are untested.
- I changed the risk scale once after seeing the first results. It was a fixed 20% and 35%, which called almost everything high risk, the index included. The rules, the reward scale and the proof scale were fixed beforehand.

Run it yourself with `strategies.py backtest --full`. It downloads about 450 MB the first time. Without `--full` it uses today's index members, which is faster and makes everything look better than it was.

## Choosing your own mix

```json
{
  "profile": "balanced",
  "max_risk": "high",
  "swing": ["auto", "-base", "rocket"],
  "long_term": ["growth", "my-dividend-payers"],
  "strategy_settings": {"position": {"max_stop_pct": 15}},
  "risk_pct": {"Smallcap": 0.5}
}
```

`"auto"` takes whatever fits your `max_risk`, `min_reward` and `experimental` settings. Names add to it, and a minus takes one out. If you change a built-in's rules through `strategy_settings`, its old result no longer counts and you have to test it again.

## Writing a strategy

The easy way is to tell your agent "add my own strategy". By hand, it looks like this:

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

| Field | What it does |
|---|---|
| `when` | All of these must be true at the close. The trade starts at the next open |
| `exit` | Sell at the close when this is true, from day `exit_from_day` on (6 if you don't say) |
| `stop_atr`, `max_stop_pct` | How far the stop sits, in ATRs (2.5), and the furthest it may be in % (10) |
| `max_days` | Sell after this many sessions (40) |
| `first_day_only` | Only signal on the first day the rules become true |
| `confirm` | Something you want checked by eye before trading it |
| `evidence`, `experimental` | Optional notes |

Rules compare two things with `>`, `>=`, `<` or `<=`. You can use `+ - * /`, `abs()`, `min(a, b)`, `max(a, b)` and these names:

- `open high low close volume turnover_cr`
- `sma50 ema20 rsi14 atr14 avg_volume20 max_high252 min_low15 max_close252 min_close20 return63`, with any number of days up to 252
- `momentum_rank` (6 and 12-month strength), `strength_rank` (3-month) and `volatility_rank`, from 0 to 100 within the stock's size group
- `x[3]` is x three sessions ago, so `max_high252[1]` leaves today out

The rules are parsed, never run as code.

A screen has `price` rules in the same language, a `sort` (highest first), and `numbers` taken from the company's accounts:

```json
{
  "name": "Dividend payers with no debt",
  "why": "Boring on purpose",
  "price": ["close > sma200"],
  "sort": "0 - volatility_rank",
  "numbers": [
    {"label": "return on capital 15%+", "rule": "roce >= 15"},
    {"label": "almost no debt", "rule": "debt_equity <= 0.1", "skip_lenders": true}
  ]
}
```

The six built-in long-term backtests cover only the price rules. For each enabled screen, `strategies.py longterm N` checks company accounts for at most the first 2N stocks in price rank order and displays up to N results. It can miss strong businesses farther down the list. A score measures how many rules matched the latest snapshot. See [filing checks](../guides/analysis.md#filing-checks) before relying on it.

<!-- numbers -->
These are the numbers a screen can use:

| Name | Meaning |
|---|---|
| `sales3` | 3-year sales growth, % a year |
| `sales5` | same over 5 years |
| `eps3` | 3-year growth in earnings per share, % a year |
| `eps5` | same over 5 years |
| `sales_yoy` | latest quarter sales growth on the same quarter last year, % |
| `profit_yoy` | same for net profit |
| `profit_yoy_low` | the weaker of the last two quarterly profit growth rates |
| `margin_change` | operating margin of the last 2 quarters minus the same quarters a year ago, points |
| `roce` | latest return on capital, % (return on equity for lenders) |
| `roce5` | 5-year mean |
| `roce5_low` | lowest of the 5 years |
| `roce_recovery` | latest minus the lowest of five consecutive years |
| `cash` | 3-year operating cash flow divided by net profit |
| `debt_equity` | debt divided by equity |
| `debt_change` | growth in debt over the last year, % |
| `pe` | P/E |
| `pe_vs_own` | P/E divided by its own 5-year median |
| `peg` | P/E divided by the lower of 3 and 5-year EPS growth, both at least 10%, six positive years, non-lenders only |
| `market_cap` | ₹ crore |
| `gnpa` | gross non-performing assets, % |
| `nnpa` | net non-performing assets, % |
| `credit_cost` | annualised credit cost, % |
| `capital_ratio` | capital adequacy ratio, % |
<!-- /numbers -->

Save either one with `strategies.py add FILE.json`. Yours go into your own folder as `my-...`, so an update never overwrites them.
