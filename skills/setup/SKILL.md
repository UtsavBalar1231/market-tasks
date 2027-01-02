---
name: setup
description: First-time setup interview for ChartMunshi: asks how the user invests and trades, writes their settings, and schedules the runs. Use to set up, configure or change preferences.
---

# Set up ChartMunshi
If settings already exist (see "Find the user's settings" in `${CLAUDE_PLUGIN_ROOT}/guides/data.md`), ask what they want to change and ask only about that.

Interview the user, then save their settings. Ask with the question tool if you have one, at most 4 questions at a time, with a recommended answer first. Skip anything they already told you. Plain words: many people won't know the jargon.

**Say this first:** "ChartMunshi is a research tool, not an adviser. It never places orders. Its calls can be wrong and you can lose money. You decide and you carry the risk." Continue only if they are fine with that.

## Round 1: what they want
1. What are you here for? Swing trades (days to weeks), long-term investing (years), or both.
2. Which companies? Large (steadier), mid, small (bigger moves both ways). `buckets`
3. How long do you like to hold a trade, and how often can you look at the market?
4. How experienced are you: new, some years, very? New users get `risk_pct` 0.5 and short explanations of terms.

## Round 2: strategies
Show `strategies.py list` in plain words, with each one's honest test result. Most of them lose about two trades in three and make their money on the few big winners; make sure the user can live with that.
5. Which swing styles? Breakouts, tight bases, dips in strong stocks, momentum leaders, results gaps, oversold bounces (this one lost money in our test). `swing`
6. Which long-term styles? Growth at a fair price, steady compounders, turnarounds, cheap against own history. `long_term`
7. Do you have a strategy of your own? If yes, use the `my-strategy` skill after this.

## Round 3: risk
8. If a trade goes wrong, how much of your trading money is it fine to lose? Suggest 1% or less. `risk_pct`
9. In a weak market: small trades, cash, or normal? `weak_market`
10. How many trades open at once? `max_open_calls` Anything you never want: sectors, companies with pledged shares, other reasons such as faith or ethics? `avoid_sectors`, `max_pledge_pct`

## Round 4: the emails
11. Email through Gmail, or files on this machine? Which address? `delivery`, `email`
12. 30-second summary, or longer? `detail` Which language? `language` Which look? `theme`: catppuccin (muted pastels, the default), evergreen (forest greens on true black, for AMOLED screens), rose-pine, nord, tokyo-night, gruvbox, midnight, or latte (light; only for people whose phone is in light mode)
13. Which runs: pre-market (8:10), evening scan (19:40), market news (7:20), weekly review (Saturday 9:45)? Times in IST.
14. Stocks you already own or follow? `watchlist`. Holdings are optional and stay on this machine: a CSV with symbol, quantity, average_price. `holdings_file`

## Save
Write the answers to a file, run `python3 scripts/config.py check FILE`, then save it as `~/.chartmunshi/config.json`. Put anything that has no setting in `~/.chartmunshi/my-rules.md`, in their words. Read the settings back in two or three sentences.

Cloud chats and scheduled runs start on a blank machine. So if Gmail is connected, run `config.py export` and, with the user's yes, send the output as plain text from them to themselves with the subject `[ChartMunshi] My settings`. Later runs find it there. Send a new one whenever a setting, rule or strategy changes. Leave holdings out of it.

## Schedule
Create one task per chosen run, with the prompt "Use the chartmunshi NAME skill and follow it fully. Nobody is watching this run." Times are IST.
- **Claude app, or Claude Code's cloud tasks:** best for most people, because they run with the computer off. The plugin must be added to the Claude account (not only installed in a terminal). Add the settings block to the prompt if they did not want the settings email.
- **Claude desktop tasks:** run on this computer, which must be on.
- **Any other agent:** a cron line, for example `10 8 * * 1-5 TZ=Asia/Kolkata claude -p "/chartmunshi:premarket"`.

Gmail delivery needs the Gmail connector, and the run must be allowed to send. Check both now, while the user is here. The NSE connectors come with the plugin and need no sign-in. Then offer one evening scan as a test.
