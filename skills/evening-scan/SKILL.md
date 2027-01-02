---
name: evening-scan
description: Evening scan of NSE stocks for swing trades, using tested strategies labelled by risk and reward plus the user's own. Also checks the business and follows open calls. Use for an evening scan, swing picks or stock screening.
license: MIT
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/*)
---

# Evening scan

Run this after NSE has published the day's data, around 19:30 IST. If `mscan.py day` says TRADING_DAY no, stop and send nothing.

Before anything else, read `guides/rules.md`, `guides/data.md`, `guides/analysis.md` and `guides/email.md` in the plugin folder, `${CLAUDE_PLUGIN_ROOT}`. If that isn't a real path, it is two folders up from this file. Then do the steps in order. The email reports each numbered step as ok, partial, failed or skipped.

## Step 1: Look back
Follow "Looking back" in `guides/data.md`. Don't skip it, the email won't build without it.

## Step 2: Market and regime
Run `mscan.py scan` and `mdata.py flows`, and call the connector's `get_market_mood` and `cm_get_market_wrap`. Copy the REGIME lines as printed. If today's rows are tagged live, run `day` and `scan` again in a new folder before step 9.

## Step 3: Run the strategies
`strategies.py scan` runs everything the user's settings switch on and prints the risk, reward and proof of each. Entry, stop and size already include their risk settings and the state of the market. "Watch only" means no buy, whatever you think of the chart. If it says no strategy fits the settings, put that in the email along with the setting to loosen. Run `mscan.py deals` and `mdata.py filings --since "<today 09:00>"` to see which triggers have news behind them.

## Step 4: Shortlist
Take at most 8, best proof first, then those with a filing behind them, then momentum rank. Run `mdata.py flags` on them and drop what the analysis guide says to drop. Write down each drop and the reason.

## Step 5: Charts
Run `mscan.py show` and `tech` on each. Did volume and delivery go up with the price? Is there a big gap or a split hiding in it? Does the stop sit below a level that matters? `get_stock_vs_index` and `get_volume_analysis` give a second opinion. For F&O stocks, `mdata.py fno SYM`.

## Step 6: Business
Run `mdata.py fund` on the best 4 to 6 and read their documents. If the business comes out as "against", don't buy it. A results-gap trade needs the filing that caused the gap.

## Step 7: Open calls
Run `strategies.py open SYM:STRATEGY:DATE:STOP ...` for every call in the ledger. It says whether the stop, the exit rule or the time limit has been hit. Use `mscan.py show` for the sessions since the call.
- **Pending** becomes open once a later session trades at or below "buy near" +3% and above the stop. Cancel it after 5 sessions.
- **Open** calls follow the exit of the strategy that made them, since that is what was tested: out at the stop, when its exit rule is met, or when its time is up. At +2R, move the stop up to the entry price. Leave earlier only if the business reason breaks.
- Closed calls stay in the ledger until the Saturday review.

## Step 8: New calls and watchlist
At most 3 buys per size group. Each one needs a strategy that allows a size today, clean flags, a business that isn't "against", no results or ex-date in the next 5 sessions, and room under `max_open_calls` and `max_open_risk_pct`. Give the buy-near price, the price not to chase, the stop, the +2R level, the size (and shares if `capital` is set), how long it usually takes, and the strategy with its risk and reward label. In a weak market the tool has already cut the size, so that alone is no reason to refuse. Then add up to 4 stocks close to a trigger.

## Step 9: Cross-check and send
Compare every close you mention with the connector's `get_bulk_quote` and log a difference over 0.5%. Drop any call that breaks one of the rules above.

Task B. Subject: `[Stock Picks] Evening scan, DD Mon YYYY: <answer>`. Charts: `trend`, then `stock` for the best one or two. The report holds the market, every shortlisted stock as a stock block with its chart, the drops, open calls, a table of the strategies with their labels, and filings.

Machine blocks: `LEDGER` as `SYMBOL | bucket | strategy | date called | entry | stop | 2R | size % | status`, and `CANDLES` ("none" unless prices came from the web).
