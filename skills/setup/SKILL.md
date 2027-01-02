---
name: setup
description: Sets up ChartMunshi by asking how the user invests, how much risk they can take and what emails they want, then saves the settings and schedules the runs. Use to set up, configure or change preferences.
license: MIT
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/*)
---

# Set up ChartMunshi

If settings already exist (`guides/data.md` in `${CLAUDE_PLUGIN_ROOT}` says where to look), ask what they want to change and only ask about that.

Use the question tool if you have one, with at most 4 questions at a time and your suggestion first. Skip what they already told you. Explain any term a beginner wouldn't know.

**Start with this:** "ChartMunshi does research, it isn't an adviser, and it never places orders. It can be wrong and you can lose money. The decisions are yours." Go on only if they are fine with that.

## 1. Quick or detailed?
Offer the three profiles first: careful, balanced or bold. Explain each in a sentence, using the table in the README. Someone in a hurry can pick one, give an email address and be done; go to question 9. `profile`

## 2. Money and risk
1. If a trade goes wrong, how much of the trading money may it cost? Suggest 1% or less, and 0.5% for a beginner. `risk_pct`
2. Say they put in ₹1 lakh and it fell to ₹65,000 before it recovered. Would they stay in? Yes means medium risk is fine. If even ₹75,000 is too much, set low. Only someone who could watch it go to ₹50,000 should choose high. `max_risk`
3. Would they also like to try risky or unproven strategies at a smaller size? `experimental`
4. Roughly how much money is this? It's optional and only used to work out share counts. `capital`

## 3. What they want
5. Swing trades (weeks), positions (months), long-term investing (years), or a mix?
6. Which companies? Large ones are steadier, and mid, small and micro swing more. Microcaps can be hard to sell. `buckets`
7. Run `strategies.py list` with their answers so far and show what is on, with the risk, reward and proof of each in plain words. Show `charts.py map` if you can show images. Most swing strategies lose about two trades in three and live off a few big winners, so check that they can live with that. Let them add or remove any. `swing`, `long_term`
8. In a weak market: smaller trades, cash, or carry on as normal? `weak_market` Is there anything they never want to own, such as a sector, companies with pledged shares, or something their faith or ethics rule out? `avoid_sectors`, `max_pledge_pct`, and `my-rules.md` for the rest. If they have a strategy of their own, use the `my-strategy` skill afterwards.

## 4. The emails
9. Gmail, or files on this machine? Which address? `delivery`, `email`
10. The 30-second version or a longer one? Which language? `detail`, `language`
11. Which look? catppuccin (muted pastels, the default), evergreen (forest greens on true black, good on AMOLED screens), rose-pine, nord, tokyo-night, gruvbox, midnight, or latte (light, for phones in light mode). `theme`
12. Which runs: pre-market 8:10, evening scan 19:40, market news 7:20, weekly review Saturday 9:45? All IST.
13. Any stocks they own or follow? `watchlist`. Holdings are optional and stay on this machine, as a CSV with symbol, quantity and average_price. `holdings_file`

## Save
Write only what they chose, so the profile fills in the rest. Check it with `config.py check FILE`, then save it as `~/.chartmunshi/config.json`. Anything without a setting goes into `~/.chartmunshi/my-rules.md` in their own words. Read it back to them in two or three sentences.

Cloud chats and scheduled runs start on an empty machine. If Gmail is connected, offer to mail the settings from them to themselves: run `config.py export` and send the output as plain text with the subject `[ChartMunshi] My settings`. Later runs look for it. If they gave their capital, mention that it's in there. Send a new one whenever something changes. Holdings are never included.

## Connections
Check these while the user is still here.
- **NSE servers.** In the Claude app, they have to be added once from the plugin's Connectors tab. They are free and need no login. Claude Code loads them by itself. Without them the scripts still work but have less to check against.
- **Gmail**, if they want emails. Scheduled runs must be allowed to send without asking.

## Schedule
Create one task per run they picked, with the prompt "Use the chartmunshi NAME skill and follow it to the end. Nobody is watching this run." Times are IST.
- **Claude app, or cloud tasks in Claude Code:** the best choice for most people, since they run with the computer off. The plugin has to be on their Claude account, so installing it only in a terminal isn't enough. If they didn't want the settings email, put the settings block into the prompt.
- **Desktop tasks:** these run on this computer, so it has to be on.
- **Other agents:** a cron line, such as `10 8 * * 1-5 TZ=Asia/Kolkata claude -p "/chartmunshi:premarket"`.

Offer to run one evening scan now as a test.
