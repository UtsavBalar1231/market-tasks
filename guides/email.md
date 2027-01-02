# The email

The reader has 30 seconds and skips walls of text. Everything they must know fits on two phone screens. Everything else goes in the PDF.

1. Make the charts: `charts.py trend`, `sectors`, `flows`, `oi`, `stock SYM --entry .. --stop .. --t1 ..`. Look at each one before using it.
2. Log every problem (next section).
3. Write `content.json`. `mail.py` with no arguments prints the format; `mail.py example` shows one.
4. `mail.py build content.json`. It refuses an email that is too long or hides a problem. Fix what it lists: cut words, don't argue.
5. Look at `out/preview.html` if you can take a screenshot.

**Writing.** Plain words, short sentences, the answer first. Say what to do, then why. Explain a number with a comparison. Indian units: ₹, lakh, crore, IST. No filler, no hype, no emoji. A chart title says what the chart shows ("Midcaps slipped under their 200-day average"), not what it is ("Midcap chart"). If nothing needs doing, say so in the first line and keep it shorter.

## Log everything that went wrong
This log is how the project improves, so be picky. Log it with `runlog.py add` the moment it happens:
- a source that failed, was late, was stale, or needed a second try;
- a number you could not get, could not confirm, or worked out yourself;
- two sources that disagree, or something an earlier email got wrong;
- a document you only skimmed, or a step you cut short, and why;
- an instruction that was unclear, contradictory, slow or pointless, including in these guides;
- a tool that printed something odd, even if it worked.

Each needs what happened, its effect on this email, what you used instead and a fix someone could act on. If the look back shows the same problem before, reuse its key. Two or three entries on a smooth day is normal. An empty log needs a second look.

## Deliver
Read the config's `delivery`.
- **gmail**: create a draft with the Gmail tool using exactly the values in `out/send.json` (subject, to, htmlBody, body, attachments). Values starting `sha256:` are file references that the app fills in. Open the draft: it must show the real text and the charts, not a `sha256:` string. Then send that draft. If file references don't work here, pass the contents of `out/email.html` and `out/email.txt` instead, and attach only what you can. If sending fails, leave the draft and say so in your final message. One email per run.
- **file**: give the user `out/preview.html` and the PDF.
