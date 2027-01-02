# Writing and sending the email

The reader gives this 30 seconds and skips long paragraphs. What they need has to fit on two phone screens. The rest goes into the PDF.

1. Make the charts with `charts.py`: `trend`, `sectors`, `flows`, `oi`, `map`, `stock SYM --entry .. --stop .. --t1 ..`. Look at each one before you use it.
2. Log every problem (see below).
3. Write `content.json`. `mail.py` without arguments prints the format, `mail.py example` prints a filled-in one.
4. Run `mail.py build content.json`. It refuses an email that is too long or hides a problem. Cut words until it passes.
5. Look at `out/preview.html` if you can take a screenshot.

## How to write it
Write the way you would text a friend who asked what the market did. Put the answer first, then the reason. Compare numbers with something ("bought ₹6,000 crore, the most since October"). Use ₹, lakh, crore and IST. A chart's title should say what the chart shows, for example "Midcaps slipped under their 200-day average".

Skip anything that sounds like a press release: no hype, no emoji, no "robust", "poised", "landscape" or "underscores", no "it's not X, it's Y", no neat closing line. If there is nothing to do, say so in the first line and keep the whole thing shorter.

## Log what went wrong
This list is how the tool gets better, so be fussy. Use `runlog.py add` as soon as something happens:
- a source failed, was late or stale, or needed a second try
- you couldn't get or confirm a number, or worked it out yourself
- two sources disagree, or an earlier email was wrong
- you only skimmed a document or cut a step short
- an instruction was unclear or a waste of time, these guides included
- a tool printed something odd

Say what happened, what it did to this email, what you used instead, and a fix somebody could act on. If the look back shows the same problem, use the same key. A smooth day still has two or three of these. If you have none, look again.

## Build an auditable email

Use a fresh working folder for each run. The evening [example](examples/B.json)
uses invented observations and a simulated portfolio. A build with
`"fixture": true` can be previewed locally only. For an offline preview, run
`python3 /path/to/scripts/example.py` in an empty directory with Matplotlib
installed. Real reports require a new content file and current evidence.

1. Number the steps with integer `id` values starting at 1. Use distinct names.
   Give partial, failed and skipped steps an explanation. Leave no machine
   section blank. Use the literal `none` where the skill permits it.
2. List each source as a label and URL in `sources`. Give every observation
   a stable key in `observations`. Record `instrument`, `metric`, `value`,
   `unit`, `url`, `page` (or row locator), `period`, `revision`, `published`
   and `retrieved` with timezone. Use `basis` of `consolidated`, `standalone`
   or `market`, and `kind` of `filing`, `news`, `quote`, `scan`, `estimate`
   or `derived`. Report time is the evidence cutoff in IST.
3. Cite observations with a list of keys in `refs` at the top level for the
   verdict and reason, then on each tile, chart, watchlist item, lesson, news
   item, event, position, manually written move and substantive report block.
   Include source values for every number, including moving average windows.
   Express percentages in percentage points. Put the cited source value in the
   displayed unit. For derived observations include two observation keys in
   `inputs` and an `op` of `difference`, `ratio` or `percent` (100 times ratio).
   Inputs must have matching instrument, period, basis and units. Split claims
   into small blocks so a reader can check each one.
4. Teach one concept. Ask a question in the first `know` title and explain
   the observation in its line. Use the same references in `lesson`, with
   a stable concept `id`, `instrument`, `prior`, `alternative`, `invalidation`,
   `test` and a future ISO `follow_up` date. Review earlier records in
   `history.json`. Revisit a concept only with new evidence. Explain what
   changed and close outstanding questions before starting more.
5. Review the exact text, charts, report and addressee. Validation checks
   references, numeric agreement within each block and supported arithmetic.
   It cannot authenticate filings, interpret a chart or verify that prose
   faithfully explains a number. Withhold unsupported claims.

Pre-market should test yesterday's thesis against overnight news. Evening
should explain a signal's base rate and a failure. In market news, separate
price, volume, margin, tax and dilution effects and test several discount
rates. On Saturday, compare old forecasts to peers, separate market moves
from selection and revisit one mistake. Include sector and common-factor
overlap if holdings are available.

## Actions and positions

For task B, supply `positions` even on a quiet day. Copy existing calls from
the delivered ledger, update them from `open_calls.json` and include any
new pending buys from the current `triggers.json`. Match the selected
strategy, sector (the scan's industry), date, bucket, entry and stop. A new
allocation cannot exceed the scanner's size. Preserve the original stop after
a revision. For an open call use the simulated fill and recalculated size.
Use the example's field names. Omit `machine.LEDGER`, position `t1`, matching
stock `levels` and BUY/HOLD move `line` to generate them automatically.
Supplied copies must agree. The ledger appends initial stop and sector to
the original nine columns.

For each new buy, GO or accumulation, cite the actual filing for that symbol
and include the example's `checks` on the position (task B) or on the move
and stock report (other tasks). Only mark a check true after confirming it.
Run `mscan.py scan` before action checks for B and C. Task C needs the
same filing URL, timestamp, revision and accounting basis, matching session
and no review gaps in today's `longterm.json`. Leave C moves unsized.
Only B may supply stock levels. A GO needs a delivered pending call and
its line must match `Near ₹ENTRY. Stop ₹STOP. Allocate SIZE%.` exactly.
Keep all new swing calls on watch until the revised simulation is reviewed.
Use PENDING for a previously delivered pending call, HOLD or RAISE STOP for
an open one, EXIT for closed and CANCEL for cancelled.
If evidence is missing, use a watch-only verdict without levels and log why.

## Send it

Follow [the delivery procedure](delivery.md) for every export or send.
Building a preview does not confirm delivery.
