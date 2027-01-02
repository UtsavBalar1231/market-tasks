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

## Send it
Check `delivery` in the settings.

**gmail:** create a draft using exactly what is in `out/send.json` (subject, to, htmlBody, body, attachments). Values that start with `sha256:` are file references and the app fills them in. Open the draft and make sure you see the real text and charts, then send that draft. If file references don't work here, paste the contents of `out/email.html` and `out/email.txt` and attach what you can. If sending fails, leave the draft and say so in your last message. Send one email per run.

**file:** give the user `out/preview.html` and the PDF.
