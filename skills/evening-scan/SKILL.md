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
`strategies.py scan` runs everything the user's settings switch on and prints the risk, reward and proof of each. Only a fresh trigger qualifies for a new call. A prior signal belongs in the existing ledger or in the report with its expired condition. Explain one signal, its historical base rate, a failed example and a test for next session. Keep the historical label separate from the subperiod sample counts, effect and uncertainty. The former simulation is superseded. New calls stay watch-only until a reviewed result has the matching lifecycle version and strategy rules. Candidate runs do not authorize sizing. "Watch only" means no buy, whatever you think of the chart. If it says no strategy fits the settings, put that in the email along with the setting to loosen. Run `mscan.py deals` and `mdata.py filings --since "<today 09:00>"` to see which triggers have news behind them.

## Step 4: Shortlist
Take at most 8, best proof first, then those with a filing behind them, then momentum rank. Run `mdata.py flags` on them and drop what the analysis guide says to drop. Write down each drop and the reason.

## Step 5: Charts
Run `mscan.py show` and `tech` on each. Did volume and delivery go up with the price? Is there a big gap or a split hiding in it? Does the stop sit below a level that matters? `get_stock_vs_index` and `get_volume_analysis` give a second opinion. For F&O stocks, `mdata.py fno SYM`.

## Step 6: Business
Run `mdata.py fund` on the best 4 to 6 and read their documents. If the business comes out as "against", don't buy it. A results-gap trade needs the filing that caused the gap.

## Step 7: Open calls
Run `strategies.py open SYM:STRATEGY:DATE:INITIAL_STOP ...` once with every pending or open call. Use the original signal date and original stop. Read the separate call, fill, stop revisions and exit events in `open_calls.json`. If a legacy call lacks the original stop, reconcile it against the original report before scoring.

- A pending call can fill at one of the next five session opens, above the quoted stop and no more than 3% above the reference. Cancel after five sessions or a stop breach before fill.
- Use the simulated fill and recomputed size. A gap up reduces the share count to respect the reserved risk. The stop remains the original quote until a +2R move, where R is fill minus initial stop. A same-session stop takes precedence. A raised stop becomes effective at the next open.
- Count holding sessions from fill. Time and rule exits decided at close execute at the next available open. Report queued exits separately. Gaps and slippage can cause larger losses. Escalate a broken business thesis separately from the mechanical simulation.
- Keep closed calls until the Saturday review.

## Step 8: New calls and watchlist
At most 3 buys per size group. Each one needs a strategy that allows a size today, clean flags, a business that isn't "against", no results or ex-date in the next 5 sessions, and room under `max_open_calls`, `max_open_risk_pct` and `max_sector_pct` (35% by default). Reserve exposure and risk for pending calls. Keep total exposure within 100%, use the scanner industry as sector, and do not duplicate a symbol. Give the buy-near price, the price not to chase, the stop, the +2R level, the size (and shares if `capital` is set), how long it usually takes, and the strategy with its risk and reward label. In a weak market the tool has already cut the size, so that alone is no reason to refuse. Then add up to 4 stocks close to a trigger.

## Step 9: Cross-check and send
Compare every close you mention with the connector's `get_bulk_quote` and log a difference over 0.5%. Drop any call that breaks one of the rules above.

Task B. Subject: `[Stock Picks] Evening scan, DD Mon YYYY: <answer>`. Charts: `trend`, then `stock` for the best one or two. The report holds the market, every shortlisted stock as a stock block with its chart, the drops, open calls, a table of the strategies with their labels, and filings.

Supply typed `positions` as in the email guide. The builder generates `LEDGER` including the initial stop and sector. Use `CANDLES` ("none" unless prices came from the web).
