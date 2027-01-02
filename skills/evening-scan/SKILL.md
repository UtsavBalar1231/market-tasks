---
name: evening-scan
description: Evening swing-trading scan of NSE stocks with several tested strategies plus the user's own, business checks, and open-call tracking. Use for an evening scan, swing picks or stock screening.
---

# Evening scan
Run after NSE publishes the day's data (about 19:30 IST). If `mscan.py day` says TRADING_DAY no, send nothing and stop.

Read these first, in the plugin folder `${CLAUDE_PLUGIN_ROOT}` (if that is not a real path, two folders up from this file): `guides/rules.md`, `guides/data.md`, `guides/analysis.md`, `guides/email.md`. Then follow the steps in order. Each numbered step is reported in the email as ok, partial, failed or skipped.

## Step 1: Look back
Never skip this. Calls, ideas and mistakes from earlier runs are the starting point.
- Delivery by gmail: search sent mail for `subject:("Evening scan" OR "Pre-market check" OR "Market News" OR "Weekly Market Review") newer_than:21d`, read each message as plain text, save them to files (use the tool's save-to-file option if it has one), and run `history.py add FILES`.
- Then `history.py digest`. Read all of it. Carry every open call and idea forward. If you change an earlier verdict, say why. If a run is missing, cover the days it missed.

## Step 2: Market and regime
`mscan.py scan`, `mdata.py flows`, the connector's `get_market_mood` and `cm_get_market_wrap`. Take the REGIME lines as printed. If today's rows are tagged live, rerun `day` and `scan` in a new folder before step 9.

## Step 3: Run every strategy
`strategies.py scan`. It runs the built-in strategies the user chose and all of their own, prints how each tested, and sets entry, stop and size from the user's risk settings and the regime. "Watch only" means exactly that. Also `mscan.py deals` and `mdata.py filings --since "<today 09:00>"` for triggers with news behind them.

## Step 4: Shortlist
At most 8 names: those that fired on several strategies, have a filing behind them, or the best momentum rank. Run `mdata.py flags` on all of them and drop what the analysis guide says to drop. Note every drop and why.

## Step 5: Charts
`mscan.py show` and `tech` for each. Is the move on real volume and delivery? Is there a big opening gap or split behind it? Is the stop below a real level? Use `get_stock_vs_index` and `get_volume_analysis` as a second opinion. For F&O names, `mdata.py fno SYM`.

## Step 6: Business
`mdata.py fund` and the documents for the best 4 to 6. "Against" means no buy, however good the chart. A results-gap trade needs the filing that caused the gap.

## Step 7: Open calls
`mscan.py check SYM:::STOP` and `show` since the call date for every ledger name.
- Pending: open if a later session traded at or below "buy near" +3% and above the stop; cancel after 5 sessions.
- Open: follow the strategy's own exit, because that is what was tested: EXIT at the stop, when its exit rule is met, or when its time is up. At +2R move the stop to entry. EXIT early only if the business reason breaks.
- Keep closed calls in the ledger until the Saturday review.

## Step 8: New calls and watchlist
Up to 3 buys per size group, and only with: a strategy that allows size today, flags clean, business not against, no results or ex-date inside 5 sessions, and room under `max_open_calls` and `max_open_risk_pct`. Give buy-near, don't-chase-above, stop, +2R level, size, exit rule and strategy. In a weak market with `weak_market: small`, the tool has already cut the size; don't refuse a call just because the market is weak. Then up to 4 names closest to a trigger.

## Step 9: Cross-check and send
Compare the close of every name you mention with the connector's `get_bulk_quote`; log any difference over 0.5%. Every call passes every rule above, or drop it.
Task B. Subject: `[Stock Picks] Evening scan, DD Mon YYYY: <answer>`. Charts: `trend`, then a `stock` chart for the top one or two names. Report: market, every shortlisted name as a stock block with its chart, drops, open calls, strategy results table, filings.
Machine blocks: `LEDGER` as `SYMBOL | bucket | strategy | date called | entry | stop | 2R | size % | status`, and `CANDLES` ("none" unless prices came from the web).
