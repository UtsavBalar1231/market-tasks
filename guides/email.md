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

## What backs up each number?

Use the [evening scan](examples/B.json) as a guide. Its companies are invented and `fixture` prevents delivery. Start a fresh folder for each real run.

- Give each step a distinct name and number the `id` fields from 1. Write `none` where an empty machine section is allowed.
- List each source as a label and URL. Give each figure a key in `observations`. Record the instrument, metric, value, unit, period, accounting basis, revision, URL and page or row. Include time zones for publication and retrieval. The report time in IST is the cutoff.
- Use `refs` to link each block to its observations. Top-level references cover the verdict and reason. Include figures such as the number of days in a moving average. Use the units shown to the reader.
- For a calculation, set `kind` to `derived`, give two observation keys in `inputs` and use `difference`, `ratio` or `percent` for `op`. Compare the same instrument, period, basis and units.
- Ask the lesson question in the first Worth knowing title. Use the same references in `lesson`. Give it an ID, say what you expected, what else could explain it, what would change your mind and when to check. Revisit it only with fresh evidence.

## Calls

For the evening scan, carry pending and open calls from the last delivered ledger into `positions`. Update them from `open_calls.json`. Use the actual simulated fill and keep the original stop. A new buy must match today's `triggers.json` and cannot exceed its size. Use an empty list if there are no positions.

Let the builder fill in the ledger, 2R, stock levels and the lines for BUY, HOLD and RAISE STOP. If you supply them, they must agree. Use PENDING for a call still waiting, EXIT for a closed call and CANCEL for a cancelled one.

Before a buy, GO or accumulation, cite the filing and confirm every check shown in the example. Put checks on evening positions, otherwise on the move and stock report. Run `mscan.py scan` for evening and market news. A long-term idea needs a matching filing and no gaps in today's `longterm.json`. Leave it unsized. A morning GO must match a delivered pending call exactly, including the line `Near ₹ENTRY. Stop ₹STOP. Allocate SIZE%.`

## Send it

Check the recipient, text, charts, sources and report yourself. The builder can check arithmetic but can't tell whether a filing supports your interpretation. Keep the run folder until delivery is settled. Use the ID in `out/run-id.txt` for every step, including retries.

1. Check `mail.py status ID`. When ready, run `mail.py approve ID`.
2. **File.** Run `mail.py export ID NEW_DIRECTORY`. Give the reader the exported preview and report. Only a verified copy enters history.
3. **Gmail.** Draft from `out/send.json`. Check the actual recipient, attachments and inline images. Check Sent for an earlier attempt. Run `mail.py send-ready ID` and send once only if it succeeds. Record the provider's sent message ID with `mail.py delivered ID MESSAGE_ID`.

If the outcome is unclear, check Sent before doing anything else. On confirmed failure use `mail.py failed ID "reason"`. Only after ruling out a sent or in-flight message, run `mail.py retry ID --verified-unsent` and repeat the Gmail step with the same draft. Keep the [same history](data.md#preserving-local-history) across runs.
