# ChartMunshi

**Your market munshi: it reads the Indian stock market for you and sends a 30-second email with charts.**

A *munshi* is the trusted clerk who keeps your ledger. This one is a plugin for AI agents such as Claude and Codex. It scans NSE stocks with several tested strategies, reads filings and results, remembers every call it made, and tells you in plain words what changed. It never places an order.

> **Research software, not investment advice. You can lose money, and every decision is yours.** Read the [disclaimer](DISCLAIMER.md) first.

## What you get

| Run | When (IST) | What it does |
|---|---|---|
| Pre-market check | Weekdays 8:10 | Last night's calls against overnight news |
| Evening scan | Weekdays 19:40 | Swing setups from every strategy you chose, plus your open calls |
| Market news | Weekdays 7:20 | Verified news, results, and one long-term idea studied in depth |
| Weekly review | Saturday 9:45 | How each strategy did, and the plan for next week |

- **Short.** One answer, your moves, two or three charts. The full analysis is an attached PDF.
- **Honest.** Each email ends with what went wrong in that run. The strategies come with their real test results, including the ones that failed.
- **Yours.** Choose company sizes, styles and risk. Add your own strategies without touching the defaults.
- **Your look.** Muted pastels by default, plus Evergreen for AMOLED screens, Nord, Rosé Pine, Tokyo Night, Gruvbox and a light theme.
- **It remembers.** Every run first reads its past emails, so calls don't get lost or quietly flipped.

## Install

**Claude app (easiest, and runs with your computer off).** On the web or desktop, open Plugins, choose to add a marketplace, and enter `UtsavBalar1231/chartmunshi`. Add ChartMunshi, connect Gmail, then start a chat and say **"set up ChartMunshi"**. Once it is on your account, you can use it from your phone too. Custom plugins need a paid Claude plan.

**Claude Code**
```
/plugin install chartmunshi --marketplace UtsavBalar1231/chartmunshi
```
Then `/chartmunshi:setup`.

**Codex**
```
codex plugin marketplace add UtsavBalar1231/chartmunshi
codex plugin add chartmunshi@chartmunshi
```
Then ask it to set up ChartMunshi. Codex support is new and lightly tested.

**Any other agent:** clone this repo and tell the agent to follow `skills/setup/SKILL.md`.

Setup is a 3-minute interview: what you want, which companies, which strategies, how much you can stand to lose, and how you like your emails. Say "set up ChartMunshi" again any time to change it.

## Strategies

Breakouts, tight bases, dips in strong stocks, momentum leaders and results gaps for swings. Growth at a fair price, compounders, turnarounds and cheap-against-history for the long term. [How they work and how they tested](strategies/README.md).

To add your own, say "add my own strategy" and describe it. It is tested against random stocks before it is allowed to suggest a size.

## Help out

Fault reports, strategies and fixes are welcome: [CONTRIBUTING.md](CONTRIBUTING.md). If it saves you time, [support it](SUPPORT.md).

## Data

Read from public sources on your machine, for personal research: NSE and its [official MCP servers](https://www.nseindia.in/nse-mcp), BSE, Screener.in, 5paisa, and price history from [eod2_data](https://github.com/BennyThadikaran/eod2_data). No API keys and no broker login. Their terms apply to you.

MIT licence. Not affiliated with any of the above.
