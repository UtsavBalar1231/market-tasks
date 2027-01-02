# The long test

The results in [strategies/README.md](../strategies/README.md) cover 2016 to 2026 and miss companies that were delisted. This folder holds what is needed to do it properly: every NSE session since 3 November 1994, failed companies included, and 26 ideas tested in 2,808 settings.

Nothing here has been run on the full history yet. Every rule was written down first, so that the results can't talk me into changing them.

## Running it

You need Linux, Python 3.10 or newer, about 15 GB of disk, 32 GB of RAM and a night for the download. Use CPU first on machines with limited graphics memory.

```
git clone https://github.com/UtsavBalar1231/chartmunshi && cd chartmunshi
python3 -m venv ~/munshi && . ~/munshi/bin/activate
pip install numpy matplotlib torch
python3 -m unittest discover tests

D=~/nse-history
python3 research/download.py "$D" --to 2026-12-31
python3 research/check_inputs.py "$D" > "$D/inputs.json"
python3 research/build.py "$D" --export
python3 research/check_inputs.py "$D" --actions > "$D/review.json"
```

Check the input hashes against the review inventory and reconcile missing
weekdays with holidays. Review the sample in `review.json` against source
documents. The top 250 use mean traded value over the preceding 126
sessions with absent trades counted as zero. Investigate gaps and rejected
sessions before proceeding. Keep both inventories private.

After review, run `python3 research/scenarios.py "$D" --daily`. This Linux
runner keeps three separate result directories and a `sensitivity.csv`
inside a new private study directory. It uses an isolated home for the
daily test. The optional `--device cuda` requires enough free device memory.
Keep the original input directory unchanged while running.

Do these checks before believing any result:
1. Open `adjustments.csv`. Look up at least 30 of the "inferred" rows in old annual reports or news, and go through every "unexplained" row among the 250 most traded stocks.
2. Our own 12-month momentum should move with IIM Ahmedabad's WML factor month by month. If it doesn't, the data is wrong.
3. Compare the 0%, 30% and 100% delisting scenarios. If a winner depends on that number, it isn't a winner.

## Where the data comes from

| What | Since | Source |
|---|---|---|
| Prices of everything that traded | 3 Nov 1994 | `nsearchives.nseindia.com/content/historical/EQUITIES/YYYY/MON/cmDDMONYYYYbhav.csv.zip`, and `content/cm/BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv.zip` from 8 Jul 2024 |
| Shares kept overnight (delivery) | 2003 or a little later | `nsearchives.nseindia.com/archives/equities/mto/MTO_DDMMYYYY.DAT` |
| Index closes | Feb 2012 | `nsearchives.nseindia.com/content/indices/ind_close_all_DDMMYYYY.csv` |
| Splits, bonuses, dividends | patchy to 2004, good from 2006 | `www.nseindia.com/api/corporates-corporateActions` |
| Renamed, delisted and suspended companies | | `symbolchange.csv`, `delisted.xlsx`, `suspension.csv` under `content/equities/` |
| Market return, size, value and momentum factors, deposit rate | Oct 1993 | [IIM Ahmedabad](https://faculty.iima.ac.in/iffm/Indian-Fama-French-Momentum/) |
| 153 published factors measured on Indian stocks | late 1980s | [Jensen, Kelly and Pedersen](https://jkpfactors.com/) |

Futures and options files also exist, from June 2000, under `content/historical/DERIVATIVES/`. Nothing here uses them yet.

Other people's work worth comparing with: [NSEDATA4ME](https://github.com/valifsc-codeplay/NSEDATA4ME) (clean prices from 2005), [NSE-noodles](https://github.com/abhij1306/NSE-noodles) (how to clean NSE data from 2011), [momentum in India, 2005 to 2026](https://github.com/pramodathani/jegadeesh-titman-momentum-india), [tejhq/indian-markets](https://huggingface.co/datasets/tejhq/indian-markets) (from 2010), and [a corporate-actions catalogue](https://github.com/aswinv90/indian-market-historical-data) (personal use only, and just as empty before 2006 as NSE's own). NSE's data may not be redistributed, so keep the download private.

## What already published numbers say about India

I worked these out from the two factor files above. They are long-short portfolios before costs, so a person buying ten stocks will not get them, but they show where to look.

| Factor | A month | t | Since 2016 |
|---|---|---|---|
| Momentum, IIM Ahmedabad, Oct 1993 to Sep 2026 | +1.0% | 2.9 | +1.0% |
| Value, same source | +0.7% | 2.5 | +0.8% |
| Small minus big, same source | -0.2% | -0.7 | -0.1% |
| 6-month momentum, 1989 to 2025 | +1.0% | 3.6 | +0.6% (t 2.1) |
| 12-month momentum | +0.9% | 3.0 | +0.8% (t 2.3) |
| Older half of the year's momentum | +0.7% | 2.6 | +0.5% (t 1.8) |
| Same calendar month last year (close to 12-month momentum) | +0.9% | 3.1 | +0.6% (t 2.1) |
| Hard-to-trade stocks (Amihud) | +0.6% | 2.5 | +0.3% (t 0.9) |
| Near the 52-week high | +0.7% | 2.3 | +0.3% (t 0.9) |
| Cash flow against price | +0.9% | 3.1 | +0.4% (t 2.0) |
| Companies not bloating their balance sheets | +0.8% | 4.3 | +0.3% (t 1.5) |
| Profits backed by cash (low accruals) | +0.7% | 2.9 | +0.2% (t 1.0) |

Momentum is the one that held up best. Nearness to the 52-week high has faded, which fits how badly breakouts did in our own test. The last three rows need old company accounts, which I don't have a free source for. They are good candidates for the long-term screens once one turns up.

## The ideas

They are in [signals.py](signals.py), each with its source. In short: seven kinds of momentum, nearness to the high, trend, four kinds of low risk, two kinds of reversal and a long-run one, trading volume, delivery, seasonality, overnight gains, and four combinations. Each is tried with 10, 20 and 30 stocks, held for 1, 3, 6 and 12 months, in three size groups, and with three ways of handling bad markets: ignore them, sit in cash when the market is under its 200-day average, or hold less when the portfolio has been jumpy.

## When does one pass?

With 2,808 tries, some will look brilliant by luck. An idea has to clear all four:

1. **2003 to 2014:** it beats its own size group after costs by more than the luckiest of 2,808 worthless portfolios would, in 95 of 100 random histories.
2. **2015 to 2026:** still ahead, with a t of at least 1.5. This period isn't fresh, because we have already tested on most of it.
3. **1996 to 2002:** still ahead. Nobody here has looked at these years. Trading was costly and messy then, so this is a stress test.
4. **Its neighbours work too:** at least 70% of the same idea's other settings are ahead in 2015 to 2026.

**Promotion is disabled pending calibration and data review.** Keep all diagnostic outcomes, including failures. Check daily execution separately before considering a future strategy change.

## Weak points to keep in mind

- Delivery files come and go: NSE served some dates and then redirected every one of them the same afternoon. If `delivery` comes up short, run `python research/download.py DATA --only delivery` again another day. The delivery idea is skipped where there is no data.
- Splits before 2005 are guesses from the size of the jump. A jump only counts as a split if the stock traded on at least 15 of the last 20 days, the ratio is a common one (2 for 3 down to 1 for 100) and the new level lasts. A bonus smaller than 1 for 2 is invisible and looks like a loss.
- NSE was a young exchange in 1995. Much of the trading was in Bombay, settlement took a week and shares were paper. Results before 2003 say little about what you can do today.
- Costs in old years are my estimates: 2% a round trip until mid 2001, falling to 0.5% from 2010.
- Delisting isn't always a disaster, as most are mergers. A company that vanished after losing half its value is charged a further 30%. Others keep their last price.
- Today's 750 stocks could hardly have been scanned by hand in 1998.

## Reading list

**Momentum**
- Jegadeesh and Titman (1993), [Returns to Buying Winners and Selling Losers](https://doi.org/10.1111/j.1540-6261.1993.tb04702.x)
- Agarwalla, Jacob and Varma (2013), [Four factor model in Indian equities market](https://faculty.iima.ac.in/iffm/Indian-Fama-French-Momentum/four-factors-India-90s-onwards-IIM-WP-Version.pdf), and [Size, Value, and Momentum in Indian Equities](https://journals.sagepub.com/doi/full/10.1177/0256090917733848) (2017)
- George and Hwang (2004), [The 52-Week High and Momentum Investing](https://www.bauer.uh.edu/tgeorge/papers/gh4-paper.pdf)
- Novy-Marx (2012), Is momentum really momentum?
- Blitz, Huij and Martens (2011), Residual momentum
- Da, Gurun and Warachka (2014), [Frog in the Pan](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1777988)
- Moskowitz and Grinblatt (1999), [Do Industries Explain Momentum?](https://repec.udesa.edu.ar/pub/Finanzas/Journals/Journal%20of%20Finance/54/4/798005.pdf) Not tested here, because old industry labels are missing

**Keeping momentum from blowing up**
- Barroso and Santa-Clara (2015), [Momentum has its moments](https://doi.org/10.1016/j.jfineco.2014.11.010)
- Daniel and Moskowitz (2016), Momentum crashes
- Han, Zhou and Zhu (2016), [Taming Momentum Crashes: A Simple Stop-Loss Strategy](http://ssrn.com/abstract=2407199)
- Kaminski and Lo (2014), [When do stop-loss rules stop losses?](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=968338)

**Low risk and lottery stocks**
- Joshipura and Joshipura (2016), [The Volatility Effect: Evidence from India](https://ojs.aut.ac.nz/applied-finance-letters/article/download/32/31/)
- Bali, Cakici and Whitelaw (2011), [Maxing out](https://pages.stern.nyu.edu/~rwhitela/papers/max%20jfe11.pdf)
- [Lottery factor and stock returns: Evidence from India](https://www.sciencedirect.com/science/article/pii/S2214845024000267)
- Frazzini and Pedersen (2014), Betting against beta

**Reversal, volume, season**
- Avramov, Chordia and Goyal (2006), [Liquidity and Autocorrelations in Individual Stock Returns](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=555968)
- De Bondt and Thaler (1985), Does the stock market overreact?
- Gervais, Kaniel and Mingelgrin (2001), [The High-Volume Return Premium](https://doi.org/10.1111/0022-1082.00349)
- Amihud (2002), Illiquidity and stock returns
- Heston and Sadka (2008), [Seasonality in the cross-section of stock returns](https://w4.stern.nyu.edu/finance/docs/pdfs/Seminars/063f-sadka.pdf)
- Harshita and Singh (2018), [Post-Earnings-Announcement Drift Anomaly in India](https://www.scirp.org/journal/paperinformation?paperid=88060)

**Not fooling yourself**
- Harvey, Liu and Zhu (2016), ... and the Cross-Section of Expected Returns. Asks for a t of 3, not 2
- White (2000), [A Reality Check for Data Snooping](https://doi.org/10.1111/1468-0262.00152)
- Bailey and López de Prado (2014), [The Deflated Sharpe Ratio](https://doi.org/10.3905/jpm.2014.40.5.094)
- Jensen, Kelly and Pedersen (2023), [Is There a Replication Crisis in Finance?](https://onlinelibrary.wiley.com/doi/full/10.1111/jofi.13249)
- [Survivorship bias in India's small-cap index](https://arxiv.org/pdf/2603.19380) (2026), which puts it at about 5 points a year

## Checked so far

On made-up prices for 2,200 stocks, `gpu_test.py` passed 24 of 2,808 settings when I hid a momentum effect in the data, and the two ideas that passed were both momentum. With no effect in the data it passed none. Each run took under a minute on a CPU. The downloader and builder have only run on sample months from 1999, 2004 and 2024. These earlier checks did not use the full history or a GPU.

### Missing observations in the long test

Before the full run, the 24-month minimum was applied to each portfolio in each era. A missing or constant excess-return series cannot pass. Its discovery p-value is recorded as 1 when it is ineligible. The bootstrap keeps calendar gaps in place, normalizes by each series' observed count and excludes invalid columns from the family maximum. Delivery averages use only valid observations within each window. A window with no observations produces no signal. Periods before delivery data existed cannot establish a positive stress result for that idea.

### Protocol amendment, 2 January 2027, before the full history run

* Require valid delivered shares on at least 80% of **each** trailing
  window (17 of 21 sessions and 202 of 252). A measured zero counts.
  Missing files, invalid quantities and non-trading days do not. This is a
  conservative coverage choice, not an empirically optimized cutoff.
* Keep unresolved jumps at their observed prices. Quarantine the study
  for manual review until the corporate action checks above are complete.
  A statistical pass alone never authorizes changing a strategy label.
* Compare the preselected top-500, 20-stock, one-month, no-overlay
  `mom_12_1` return minus its group with IIMA WML on matching months.
  A next-open to next-open long-only excess return after costs differs from
  the published long-short factor. Check the overlap, timing and sign before
  interpreting any disagreement. Do not select the variant by correlation.

The builder spools daily observations to a temporary file and writes
`coverage.csv` with source counts, valid delivery quantities and rejected
sessions. Compare these dates with the exchange calendar. Keep raw files
and the inventory from `check_inputs.py` private. Export into a fresh
archive. Its `benchmark.json` identifies `daily/iima market.csv` as the
compounded IIMA MF + RF proxy and records dates and dividend uncertainty.
No daily return is assumed for a missing factor observation.

The monthly report shows actual proxy coverage and dates using the default
cash return. The results CSV includes observed excess-return months per
era. Equal signal and turnover scores use stable ordering by panel column
(sorted symbol) on CPU and GPU. This removes device-dependent tie breaks.
Bootstrap draws can differ between devices, so compare deterministic
signals and portfolio returns separately from Monte Carlo p-values.


### Calibration warning

Run `python research/calibrate.py --trials 200 --width 50 --draws 1000 --seed 7`.
With 144 months of independent simulated noise and staggered gaps,
22 of 200 families had at least one adjusted p-value below 0.05 (11%,
Monte Carlo standard error 2.21 percentage points). This measures the
discovery test only, with 50 columns. It does not estimate the error rate
of the complete 2,808-portfolio study or all four criteria combined.

The CSV retains `statistical_pass` for the original four checks.
Both `passed` and `promotion_eligible` stay false for every row.
Review the bootstrap calibration under realistic serial dependence and
missingness, then check actions and delisting sensitivity before any
proposal to lift this block.

Rank using only month-end information. If a selected stock has no finite,
positive next open, the cohort is incomplete and receives no return. Do
not substitute a lower-ranked stock with hindsight. Existing holdings
still use their terminal marks, including a full loss at `--delist 1`.
