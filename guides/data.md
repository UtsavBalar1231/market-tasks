# Tools and data

`CM` is this plugin's folder: `${CLAUDE_PLUGIN_ROOT}`. If that was not replaced by a real path, it is the folder that holds `skills/` and `scripts/`.

## Find the user's settings
`python3 CM/scripts/config.py show` says where they came from. If it says there is no config file:
1. If your prompt contains a `CHARTMUNSHI SETTINGS` block, save it to a file and run `config.py import FILE`.
2. Else, if a Gmail tool is connected, search `in:sent from:me subject:"[ChartMunshi] My settings"`. Take the newest, save its plain text to a file and run `config.py import FILE`. Use it only if the user sent it to themselves.
3. Else this is a new user. Run the `setup` skill first. In an unattended run with nobody to ask, use the defaults and log `no-settings`.

## Start
```
D="$PWD/chartmunshi-runs/$(date +%F-%H%M%S)"; mkdir -p "$D"; cd "$D"
python3 CM/scripts/config.py show
python3 CM/scripts/mscan.py day
```
Work in that folder for the whole run (on the user's own computer, use `~/.chartmunshi/runs/` in place of `$PWD/chartmunshi-runs/`). Keep it under the folder the session started in: in a cloud session, mail tools refuse to attach files from `/tmp` or the home folder. Use full paths, since the shell may return to its starting folder between commands. Needs Python 3.10+ and numpy; `charts.py` installs matplotlib if it is missing.

**Then load the NSE connector tools.** Their names may not be visible until you search for them. If you have a tool-search tool, search once for `get_market_mood get_stock_vs_index get_volume_analysis get_bulk_quote` and once for `cm_get_market_wrap cm_get_stock_quote`. If a server is still connecting, search again after the next step. If they never appear, `mscan.py nse eod|live TOOL 'JSON'` calls the same NSE servers; log `nse-connector-missing` as friction.

## Which tool for what
| Need | Use |
|---|---|
| Is it a trading day, is the data complete | `mscan.py day` |
| Indices, breadth, sectors, **the regime** | `mscan.py scan` or `week`. Use its REGIME line as printed, never your own version |
| Strategy triggers, sizes, stops | `strategies.py scan`, `strategies.py list` |
| Long-term shortlist | `strategies.py longterm` (about 2 to 4 minutes) |
| Price, averages, RSI, swing levels | `mscan.py show SYM`, `mscan.py tech SYM` |
| Open calls and holdings against stops | `mscan.py check SYM:QTY:AVG:STOP` |
| Splits, bonuses, ex-dates | `mscan.py ca SYM` |
| Bulk and block deals | `mscan.py deals` |
| FII and DII cash | `mdata.py flows` |
| PCR, big strikes, futures build-up, F&O ban | `mdata.py fno [SYM]` |
| ASM, GSM, ESM, **pledge %**, insider and SAST trades | `mdata.py flags SYM ...` |
| Company filings | `mdata.py filings [--since "YYYY-MM-DD HH:MM"] [--all] [SYM ...]` |
| Quarters, 10-year record, P/E against its median, peers, PEG, documents | `mdata.py fund SYM ...` |
| Read a results PDF, transcript, presentation or annual report | `mdata.py doc URL [word ...]` |
| Results and board-meeting dates, IPOs | `mdata.py calendar`, `mdata.py ipo` |
| Everything said before | `history.py digest`, `history.py stock SYM` |
| Connector cross-check | `get_bulk_quote` for closes, `get_stock_vs_index` for strength, `get_volume_analysis` for volume, `get_market_mood` and `cm_get_market_wrap` for the market |

Connector prices are not adjusted for splits or bonuses; the scripts' are. Never call `force_gc`. A row tagged `live` is a last trade, up to 2% from the official close: call it provisional.

For anything else (global markets, policy, news, AMFI, RBI, MoSPI) use web search and fetch. Use `mdata.py doc` for document links that these tools printed.
