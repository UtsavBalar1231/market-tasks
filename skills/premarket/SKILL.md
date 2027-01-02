---
name: premarket
description: Morning check before the Indian market opens: last night's calls against overnight news, global cues and options positioning. Use for a pre-market or pre-open check.
---

# Pre-market check
A fast check, not new research. Aim to finish in 15 minutes; it must arrive before 9:00 IST. If `mscan.py day` says TRADING_DAY no, send nothing and stop.

Read these first, in the plugin folder `${CLAUDE_PLUGIN_ROOT}` (if that is not a real path, two folders up from this file): `guides/rules.md`, `guides/data.md`, `guides/analysis.md`, `guides/email.md`. Then follow the steps in order. Each numbered step is reported in the email as ok, partial, failed or skipped.

## Step 1: Look back
Never skip this. Calls, ideas and mistakes from earlier runs are the starting point.
- Delivery by gmail: search sent mail for `subject:("Evening scan" OR "Pre-market check" OR "Market News" OR "Weekly Market Review") newer_than:21d`, read each message as plain text, save them to files (use the tool's save-to-file option if it has one), and run `history.py add FILES`.
- Then `history.py digest`. Read all of it. Carry every open call and idea forward. If you change an earlier verdict, say why. If a run is missing, cover the days it missed.

## Step 2: Global cues
GIFT Nifty against Nifty's last close (implied gap %), US closes, Asia, Brent, dollar index, rupee, US 10-year yield, by web search, each with its time. `mdata.py fno` for Nifty PCR, strikes and the ban list. `mdata.py flows`. Today's events: data, RBI, results, expiry (Nifty weekly expiry is Tuesday, or the day before if that is a holiday).

## Step 3: Overnight news on our names
For every open call, new call and watchlist name: `mdata.py filings --since "<last close, 15:30>" SYM ...` and `mdata.py flags SYM ...`. Read any result, transcript or order that came out.

## Step 4: Verdicts
- New buy calls: GO as planned, WAIT (state the condition) or CANCEL (state why). If the gap or news could open it more than 3% above entry, WAIT.
- Open calls: HOLD, or EXIT AT OPEN only if the news breaks the reason for owning it.
- Implied Nifty gap worse than -1%: say whether to wait for the first 30 minutes.

## Step 5: Send
Task A. Subject: `[Stock Picks] Pre-market check, DD Mon YYYY: <answer>`. Charts: `oi` and one more if it helps. Report: verdicts, the global table, today's events.
