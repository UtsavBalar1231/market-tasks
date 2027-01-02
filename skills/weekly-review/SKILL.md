---
name: weekly-review
description: Saturday review of the Indian market week: scoreboard, flows, how each strategy's calls did, holdings, next week's plan and a health check of all runs. Use for a weekly market review.
---

# Weekly review

Read these first, in the plugin folder `${CLAUDE_PLUGIN_ROOT}` (if that is not a real path, two folders up from this file): `guides/rules.md`, `guides/data.md`, `guides/analysis.md`, `guides/email.md`. Then follow the steps in order. Each numbered step is reported in the email as ok, partial, failed or skipped.

## Step 1: Look back
Never skip this. Calls, ideas and mistakes from earlier runs are the starting point.
- Delivery by gmail: search sent mail for `subject:("Evening scan" OR "Pre-market check" OR "Market News" OR "Weekly Market Review") newer_than:21d`, read each message as plain text, save them to files (use the tool's save-to-file option if it has one), and run `history.py add FILES`.
- Then `history.py digest`. Read all of it. Carry every open call and idea forward. If you change an earlier verdict, say why. If a run is missing, cover the days it missed.

## Step 2: Scoreboard
`mscan.py week` and `pulse`. Nifty, Sensex (web), Bank Nifty, the user's size groups, VIX, breadth against last week.

## Step 3: Regime
The REGIME lines as printed. What would change each one?

## Step 4: Flows
`mdata.py flows 5`. FPI month to date from NSDL. AMFI data if released this week.

## Step 5: Macro and global
Rupee, Brent, US yields, dollar, central banks, Indian data: only what changed and why it matters.

## Step 6: Nifty levels
Weekly candle, 20- and 50-week averages, `mdata.py fno` for strikes.

## Step 7: Sectors
Leaders and laggards over 1 week, 1 month and 3 months; what is turning.

## Step 8: Results and filings
For ledger names, ideas and holdings: `mdata.py filings` for the week, and read what matters.

## Step 9: Scorecard by strategy
Score every call open, closed or triggered this week from `mscan.py show`: R = (exit or Friday close - entry) / (entry - stop). Group by strategy, the user's own included. Compare with the tested win rate and say plainly which are working. Under 20 calls proves nothing: say so. Update the running RECORD.

## Step 10: Ideas and themes
Which ideas are in their buy zone with conditions met? Which themes got stronger or weaker?

## Step 11: Holdings
If `holdings_file` is set, `mscan.py check` all of them and name only those that need action. If it is not set, mark this step skipped and move on.

## Step 12: Next week
Stance per size group, open calls, one or two ideas, calendar, levels.

## Step 13: Health of the whole system, then send
From the look back, count this week's logged problems by key. List repeats first, each with the one change that would fix it, and the runs that sent nothing. This list is what the user hands to the `improve` skill.
Task D. Subject: `[Weekly Market Review] Week ending DD Mon YYYY: <answer>`. Charts: `trend`, `flows`, `sectors`. Report: everything above, with the problem table under "System health".
Machine block: `RECORD` as one line: `strategy | calls | triggered | win rate | avg R | total R`, entries joined by ` || `.
