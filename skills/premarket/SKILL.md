---
name: premarket
description: Morning check before the Indian market opens. Compares last night's calls with overnight news, global markets and options positions. Use for a pre-market or pre-open check.
license: MIT
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/*)
---

# Pre-market check

This is a quick check of what we already have, so don't start new research. It has to arrive before 9:00 IST; aim for 15 minutes. If `mscan.py day` says TRADING_DAY no, stop and send nothing.

Before anything else, read `guides/rules.md`, `guides/data.md`, `guides/analysis.md` and `guides/email.md` in the plugin folder, `${CLAUDE_PLUGIN_ROOT}`. If that isn't a real path, it is two folders up from this file. Then do the steps in order. The email reports each numbered step as ok, partial, failed or skipped.

## Step 1: Look back
Follow "Looking back" in `guides/data.md`. Don't skip it, the email won't build without it.

## Step 2: Global cues
From web search, each with its time: GIFT Nifty against Nifty's last close (as an implied gap in %), US closes, Asia, Brent, the dollar index, the rupee and the US 10-year yield. From the tools: `mdata.py fno` for Nifty PCR, strikes and the ban list, and `mdata.py flows`. Also list today's events such as data, RBI, results and expiry. Nifty weekly expiry is on Tuesday, or the day before if Tuesday is a holiday.

## Step 3: Overnight news on our names
For every open call, new call and watchlist stock, run `mdata.py filings --since "<last close, 15:30>" SYM ...` and `mdata.py flags SYM ...`. Read any result, transcript or order that came out.

## Step 4: Verdicts
- New buy calls get GO, WAIT (say for what) or CANCEL (say why). Use WAIT if the gap or the news could open it more than 3% above the entry.
- Open calls get HOLD, or EXIT AT OPEN if the news breaks the reason for owning it.
- If Nifty looks set to open more than 1% down, say whether to sit out the first 30 minutes.

## Step 5: Send
Task A. Subject: `[Stock Picks] Pre-market check, DD Mon YYYY: <answer>`. Charts: `oi`, and one more if it helps. The report holds the verdicts, the global table and today's events.
