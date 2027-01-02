# ChartMunshi

A munshi keeps the books for a shopkeeper. This one keeps an eye on the Indian stock market, and mails you what changed since the last time it looked.

It is a plugin for Claude, Codex and other AI agents. Four times a day or week it goes through NSE prices, filings, results and news, runs the strategies you picked, checks the calls it made earlier, and writes one short email with charts. It can't place orders, so the buying and selling stays with you.

**This is research software and I am not a financial adviser. You can lose money using it. Please read the [disclaimer](DISCLAIMER.md) before anything else.**

<p>
<img src="docs/email-evergreen.png" width="32%" alt="Evening scan email in the evergreen theme, made-up companies">
<img src="docs/email-catppuccin.png" width="32%" alt="The same email in the catppuccin theme">
<img src="docs/report-stock.png" width="32%" alt="A stock page from the attached PDF">
</p>

The companies and prices in these pictures are invented.

## What it sends

| Run | Time (IST) | What is in it |
|---|---|---|
| Pre-market check | Weekdays 8:10 | Does last night's news change any of yesterday's calls? |
| Evening scan | Weekdays 19:40 | New swing setups, and what to do with the open ones |
| Market news | Weekdays 7:20 | News checked against filings, plus one long-term idea looked at properly |
| Weekly review | Saturday 9:45 | How each strategy is doing and what next week looks like |

The email takes about half a minute to read, and the long version is attached as a PDF. At the bottom you will find everything that went wrong in that run, like a site that didn't answer or a number that couldn't be confirmed. Every run reads the earlier emails first, so it knows what it told you last week.

## Local research preview

This branch keeps the published labels for reference. New swing calls stay
watch-only pending review of the revised trading rules and evidence.
Building an email creates a preview. Only a confirmed delivery or verified
file export enters the [history](guides/delivery.md).

From the repository root on Linux, try the invented example offline.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install numpy matplotlib
python -m unittest discover tests
root="$PWD"
preview=$(mktemp -d)
(cd "$preview" && python "$root/scripts/example.py")
echo "$preview/out/preview.html"
```

Chrome or Chromium enables PDF output. Otherwise the report is HTML.
Install PyTorch for the [long-history research tests](research/README.md).
See the [email schema](guides/email.md) before building your own report.

## Install

**Claude app.** On the web or desktop, open Plugins, choose to add a marketplace and enter `UtsavBalar1231/chartmunshi`. Add ChartMunshi and turn on "Sync automatically" if you want updates. Then open the plugin's Connectors tab and connect the two NSE servers (they are free and need no login), and connect Gmail if you want emails. Start a chat and say "set up ChartMunshi". You need a paid Claude plan for custom plugins. Scheduled runs work with your computer switched off.

**Claude Code**
```
/plugin install chartmunshi --marketplace UtsavBalar1231/chartmunshi
/chartmunshi:setup
```

**Codex**
```
codex plugin marketplace add UtsavBalar1231/chartmunshi
codex plugin add chartmunshi@chartmunshi
```
and then ask it to set up ChartMunshi. I have checked that it installs in Codex, but I haven't run it there for days on end.

**Anything else:** clone the repo and point your agent at `skills/setup/SKILL.md`. It needs Python 3.10 or newer.

## Pick how much risk you want

Setup asks a few questions and writes a settings file. The quickest way through is a profile:

| | careful | balanced | bold |
|---|---|---|---|
| Companies | large and mid | mid and small | mid, small and micro |
| Money lost if one trade hits its stop | 0.5% | 0.75 to 1% | 0.75 to 1.25% |
| Strategies | up to medium risk, and only if they beat or matched the index | up to medium risk | all that made money, experimental ones included |
| When the market is weak | stays in cash | half size | half size |

A profile only fills in the blanks. Anything you set yourself wins, down to a single strategy's stop or holding time. You can also write your own strategy in plain words ("buy when it takes back its 20-day average on good volume") and it gets tested before it is allowed to suggest a size.

## Do the strategies work?

Some do, a little. I tested all of them on every NSE stock in the price archive since 2016, and compared each trade with similar-sized companies over the same days.

<img src="docs/risk-reward.png" width="420" alt="Yearly return against worst fall for every strategy">

Two ideas came out ahead: buying the strongest stocks and holding them for about six months, and buying calm stocks that were slowly rising. Most of the short swing setups, including the breakouts everybody loves, were hard to tell apart from luck. Buying sharp dips lost money after costs. The Nifty 500 price index gained about 12% a year in that simulation. The comparison excludes dividends, fund expenses and tracking differences.

[All the numbers, the research behind each strategy, and what is wrong with my test](strategies/README.md).

## Where the data comes from

NSE and its [official MCP servers](https://www.nseindia.in/nse-mcp), BSE, Screener.in, 5paisa, and price history from [eod2_data](https://github.com/BennyThadikaran/eod2_data). Your machine reads them directly, with no API keys and no broker login. Their terms apply to you. What gets stored where is in [PRIVACY.md](PRIVACY.md).

The stock list is the Nifty Total Market, 750 companies, fetched fresh from NSE. Below that, most stocks trade too thinly to get out of when you need to. You can add any NSE symbol you like with `extra_stocks`.

## Helping out

Bug reports, strategies and fixes are all welcome, see [CONTRIBUTING.md](CONTRIBUTING.md). If it saves you time you can also [chip in](SUPPORT.md).

MIT licence. Not connected with NSE, BSE, Screener.in, Anthropic or OpenAI.
