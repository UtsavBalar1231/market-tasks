# Tools and data

`CM` stands for this plugin's folder, `${CLAUDE_PLUGIN_ROOT}`. If you see that text instead of a real path, use the folder that holds `skills/` and `scripts/`. On Windows, `python3` may be called `python` or `py`.

## The user's settings
`python3 CM/scripts/config.py show` prints them and says where they came from. If there is no settings file yet:
1. If your prompt has a `CHARTMUNSHI SETTINGS` block, save it to a file and run `config.py import FILE`.
2. Otherwise, if Gmail is connected, search `in:sent from:me subject:"[ChartMunshi] My settings"`, save the newest as plain text and import that. Only use one the user sent to themselves.
3. Otherwise this is a new user, so run the `setup` skill. If nobody is there to answer, carry on with the defaults and log `no-settings`.

A wrong setting is skipped and logged by the tools. Mention it in the email so the user can fix it.

## Starting a run
```
D="$PWD/chartmunshi-runs/$(date +%F-%H%M%S)"; mkdir -p "$D"; cd "$D"
python3 CM/scripts/config.py show
python3 CM/scripts/mscan.py day
```
Stay in that folder for the whole run, and use full paths because some shells jump back between commands. On the user's own computer, `~/.chartmunshi/runs/` is a better place. In a cloud session keep it under the folder you started in, since mail tools won't attach files from `/tmp`. You need Python 3.10 or newer and numpy. `charts.py` installs matplotlib if it has to.

**Load the NSE connector tools now.** They often stay hidden until you search for them. Search once for `get_market_mood get_stock_vs_index get_volume_analysis get_bulk_quote` and once for `cm_get_market_wrap cm_get_stock_quote`. If a server is still connecting, search again after the next step. If they never turn up, `mscan.py nse eod|live TOOL 'JSON'` reaches the same servers; log `nse-connector-missing`.

## Looking back
Every run starts with this, because open calls, ideas and old mistakes carry over.
1. If delivery is gmail, search sent mail for `subject:("Evening scan" OR "Pre-market check" OR "Market News" OR "Weekly Market Review") newer_than:21d`. Read each one as plain text, save them to files and run `history.py add FILES`.
2. Run `history.py digest` and read all of it. Carry every open call and idea forward, and explain it when you change your mind about one. If a run is missing, cover the days it missed.

## Which tool for what
| Need | Use |
|---|---|
| Is it a trading day, is the data complete | `mscan.py day` |
| Indices, breadth, sectors, **the regime** | `mscan.py scan` or `week`. Copy its REGIME line, don't make up your own |
| Strategy triggers, sizes, stops | `strategies.py scan` |
| Risk, reward and proof of each strategy | `strategies.py list`, `strategies.py show NAME` |
| Should an open call be sold | `strategies.py open SYM:STRATEGY:DATE:STOP` |
| Long-term shortlist | `strategies.py longterm` (a few minutes) |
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

Connector prices aren't adjusted for splits and bonuses, the scripts' prices are. Don't call `force_gc`. A row tagged `live` is a last trade and can be 2% away from the official close, so call it provisional.

For world markets, policy, news, AMFI, RBI and MoSPI, use web search. Use `mdata.py doc` for the document links these tools print.
