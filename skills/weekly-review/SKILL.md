---
name: weekly-review
description: Saturday review of the Indian market week, with flows, sectors, how each strategy's calls did, holdings, next week's plan and a check on the runs themselves. Use for a weekly market review.
license: MIT
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/*)
---

# Weekly review

Before anything else, read `guides/rules.md`, `guides/data.md`, `guides/analysis.md` and `guides/email.md` in the plugin folder, `${CLAUDE_PLUGIN_ROOT}`. If that isn't a real path, it is two folders up from this file. Then do the steps in order. The email reports each numbered step as ok, partial, failed or skipped.

## Step 1: Look back
Follow "Looking back" in `guides/data.md`. Don't skip it, the email won't build without it.

## Step 2: Scoreboard
`mscan.py week` and `pulse`. Nifty, Sensex (from the web), Bank Nifty, the user's size groups, VIX, and breadth against last week.

## Step 3: Regime
Copy the REGIME lines. What would change each one?

## Step 4: Flows
`mdata.py flows 5`, FPI month to date from NSDL, and AMFI data if it came out this week.

## Step 5: Macro
Rupee, Brent, US yields, the dollar, central banks, Indian data. Only what changed, and why it matters here.

## Step 6: Nifty levels
The weekly candle, the 20 and 50-week averages, and `mdata.py fno` for strikes.

## Step 7: Sectors
Who led and who lagged over 1 week, 1 month and 3 months, and what is turning.

## Step 8: Results and filings
`mdata.py filings` for the week on ledger stocks, ideas and holdings. Read what matters.

## Step 9: Scorecard by strategy
Replay every pending, open or newly closed call in a single `strategies.py open SYM:STRATEGY:DATE:INITIAL_STOP ...` command using the original signal dates and stops. Inspect `open_calls.json` for missing calls and use `strategies.py scorecard` for the running totals. The local journal in `calls.sqlite3` retains versions of delivered-ledger calls. Repeated checks count once. If the journal is incomplete, disclose its coverage and reconcile earlier reports before claiming lifetime performance.

Compute realized R from (simulated exit − simulated fill) / (simulated fill − **initial** stop). Report gross realized R and unrealized R separately. Pending or cancelled ideas are not closed trades. Use closed calls only for win rate and average realized R. Compare against the tested base rate, matched peers and the market. Revisit one earlier forecast and what changed. Under 20 closed calls, say it is too early to tell. Update the running RECORD.

## Step 10: Ideas and themes
Which ideas are in their buy zone with the conditions met? Which themes got stronger or weaker?

## Step 11: Holdings
If `holdings_file` is set, run `mscan.py check` on all of them and name only those that need a decision. Otherwise mark the step skipped.

## Step 12: Next week
What to do in each size group, open calls, one or two ideas, the calendar and the levels to watch. On the first Saturday of a month, also check that the strategies in use still fit the user's risk setting (`strategies.py list`) and include the `map` chart.

## Step 13: Check the runs, then send
From the look back, count this week's logged problems by key. Start with the ones that keep coming back and give each the one change that would fix it. List the runs that sent nothing. The user can hand this list to the `improve` skill.

Task D. Subject: `[Weekly Market Review] Week ending DD Mon YYYY: <answer>`. Charts: `trend`, `flows`, `sectors`. The report holds everything above, with the problems under "Runs".

Machine block: `RECORD` on one line: `strategy | calls | triggered | win rate | avg R | total R`, entries joined by ` || `.
