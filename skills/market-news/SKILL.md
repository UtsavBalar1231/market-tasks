---
name: market-news
description: Daily Indian market news, filings, results and policy, checked against the original filings, plus one long-term stock idea in depth. Use for market news, results, concalls or long-term ideas.
license: MIT
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/*)
---

# Market news and long-term ideas

Runs every weekday, holidays too. Cover everything since the last Market News email, or since 07:00 on the previous weekday if there isn't one.

Before anything else, read `guides/rules.md`, `guides/data.md`, `guides/analysis.md` and `guides/email.md` in the plugin folder, `${CLAUDE_PLUGIN_ROOT}`. If that isn't a real path, it is two folders up from this file. Then do the steps in order. The email reports each numbered step as ok, partial, failed or skipped.

## Step 1: Look back
Follow "Looking back" in `guides/data.md`. Don't skip it, the email won't build without it.

## Step 2: Filings and news
`mdata.py filings --since "..."` covers the user's stocks and `--all` the rest. Then search the web: Reuters, Business Standard, Mint, ET, NDTV Profit, and releases from SEBI, RBI, PIB and the ministries themselves. Check each item the way the analysis guide says and keep at most 6.

## Step 3: Results and calls
Look at companies that reported or posted a transcript or presentation, ledger stocks first. Read the documents of up to 6. `mdata.py calendar 10` shows what is coming.

## Step 4: Policy
For each government item, work out where it is: approval, allocation, tender, award, work, revenue. Who earns something at this stage? Leave the section out if nothing moved.

## Step 5: Long-term idea
`strategies.py longterm` runs the screens the user switched on. Pick one stock from there, from today's news or from a theme, that hasn't come up in the last 30 days. Look at it properly: what it does and why customers stay, management, the 10-year record, balance sheet, ownership, latest documents, valuation including a reverse DCF at 12%, timing, and what would prove the idea wrong. End with BUY NOW in stages, ACCUMULATE BELOW, WAIT FOR or AVOID. Name the screen, its risk label and the tests the stock misses. Only the price half of each screen has been tested, so say that too.

## Step 6: Ideas ledger
Run `mscan.py check` and `mdata.py flags` on every idea. Has a price, a condition or a deal-breaker been hit? Keep at most 15: drop those furthest from acting and AVOIDs older than 30 days, and list what you dropped.

## Step 7: What didn't check out
Up to 3 stories going around that turned out wrong or unconfirmed.

## Step 8: Send
Task C. Subject: `[Market News] DD Mon YYYY: <answer>`. Charts: `stock` for the idea, and `flows` or `sectors`. The report holds the news, results, policy table, the idea in full, changes to the ideas ledger, themes (all of them on Mondays) and the next 7 days.

Machine block: `IDEAS LEDGER` as `SYMBOL | bucket | date | call | buy zone | thesis breaker | status`.
