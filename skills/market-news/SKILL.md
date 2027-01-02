---
name: market-news
description: Daily Indian market news, filings, results, policy and long-term stock ideas, each verified against filings. Use for market news, results, concalls or long-term ideas.
---

# Market news and long-term ideas
Runs every weekday, holidays included. It covers everything since the last Market News email, or since 07:00 on the previous weekday if there is none.

Read these first, in the plugin folder `${CLAUDE_PLUGIN_ROOT}` (if that is not a real path, two folders up from this file): `guides/rules.md`, `guides/data.md`, `guides/analysis.md`, `guides/email.md`. Then follow the steps in order. Each numbered step is reported in the email as ok, partial, failed or skipped.

## Step 1: Look back
Never skip this. Calls, ideas and mistakes from earlier runs are the starting point.
- Delivery by gmail: search sent mail for `subject:("Evening scan" OR "Pre-market check" OR "Market News" OR "Weekly Market Review") newer_than:21d`, read each message as plain text, save them to files (use the tool's save-to-file option if it has one), and run `history.py add FILES`.
- Then `history.py digest`. Read all of it. Carry every open call and idea forward. If you change an earlier verdict, say why. If a run is missing, cover the days it missed.

## Step 2: Filings and news
`mdata.py filings --since "..."` for the user's stocks and `--all` for the rest. Then news by web search: Reuters, Business Standard, Mint, ET, NDTV Profit, and primary releases from SEBI, RBI, PIB and ministries. Verify each item as the analysis guide says. Keep at most 6.

## Step 3: Results and calls
Companies that reported, or posted a transcript or presentation: ledger names first, then notable ones. Read the documents for up to 6. `mdata.py calendar 10` for what is coming.

## Step 4: Policy to stocks
Place each government item on the chain: approval, allocation, tender, award, execution, revenue. Who earns from it at this stage? Skip this section when nothing moved.

## Step 5: Long-term idea
`strategies.py longterm` covers the styles the user chose: growth at a fair price, steady compounders, turnarounds, cheap against own history. Pick one name from it, from today's verified news, or from a theme, that the look back has not covered in 30 days. Do the full check: business and moat, management, 10-year record, balance sheet, ownership, latest documents, valuation with a reverse DCF at 12%, timing, what would break the thesis. Call: BUY NOW in stages, ACCUMULATE BELOW, WAIT FOR, or AVOID. Say which style it fits and which tests it misses.

## Step 6: Ideas ledger
`mscan.py check` and `mdata.py flags` for every idea. Has a price, a condition or a thesis breaker been hit? Keep at most 15 active ideas: drop the ones furthest from acting, and AVOIDs older than 30 days, and list what you dropped.

## Step 7: What did not check out
Up to 3 widely shared claims that failed verification.

## Step 8: Send
Task C. Subject: `[Market News] DD Mon YYYY: <answer>`. Charts: a `stock` chart of the idea, and `flows` or `sectors`. Report: news items, results, policy table, the idea in full, ideas ledger changes, themes (all on Mondays), next 7 days.
Machine block: `IDEAS LEDGER` as `SYMBOL | bucket | date | call | buy zone | thesis breaker | status`.
