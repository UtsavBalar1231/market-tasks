# market-tasks

Data and tooling for four scheduled Indian-market research tasks that email Utsav: a pre-market check, an evening swing scan of Nifty Midcap 150 and Smallcap 250, a daily news and ideas brief, and a Saturday weekly review.

| Path | What it is |
|---|---|
| `mscan.py` | Scanner. History from [eod2_data](https://github.com/BennyThadikaran/eod2_data) (NSE EOD, split-adjusted). Newer sessions come from NSE, first source that has them: `data/nse`, NSE's daily files, then NSE's official [MCP servers](https://www.nseindia.in/nse-mcp) (end of day, then live); `--extra` candles fill anything left. No login or connector needed. Commands: `day`, `scan`, `week`, `show`, `tech`, `check`, `ca`, `deals`, `pulse`, `live`, `nse`. Writes `charts.html` blocks for the emails. |
| `scripts/fetch_nse.py` | Run by the Action after the close: NSE bhavcopy with delivery, index closes with P/E, bulk and block deals into `data/nse` (last 45 sessions), status in `data/status.json`. |
| `.github/workflows/nse-daily.yml` | Weekdays 18:45 and 19:15 IST. |
| `data/universe.csv` | Nifty Midcap 150 and Smallcap 250 constituents (Sep 2026 rebalance) with Groww page slugs. Refresh after each March and September rebalance. |
| `scripts/build_prompts.py` | Builds `prompts/A.txt` … `D.txt` from `prompts/src`. |
| `guide/email.html` | Email design system the tasks build from. |
| `prompts/A.txt` … `D.txt` | The live prompts: A pre-market check (weekdays 8:10), B evening swing scan (weekdays 19:40), C daily news, results and ideas (weekdays 7:20), D weekly review (Saturday 9:45). Built from the shared blocks in `prompts/src` (rules, source ladder, documents, growth quality and PEG, email). The scheduled tasks download these files from `main` at the start of each run, so a merge here updates the tasks. |

Research only. Nothing here places orders.
