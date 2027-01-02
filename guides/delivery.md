# Confirming delivery

A build creates an immutable local record and writes its ID to `out/run-id.txt`.
It does not send anything. Use a fresh working directory per run. Keep it intact
until delivery is resolved. Never rebuild to retry. Use the original ID in all
commands below. Only successful deliveries enter the next digest.

## Review and approve

1. Check `mail.py status RUN_ID` against the intended task, date, delivery method
   and recipient. Inspect `out/preview.html`, `out/email.txt`, all charts, the report
   attachment and `out/send.json`. Compare levels against the ledger.
2. Proceed only when delivery is authorized and these files are correct.
   Run `mail.py approve RUN_ID`. Stop on any error. The tool rechecks file
   checksums and delivery settings. Synthetic examples are preview-only.

## Files

Run `mail.py export RUN_ID NEW_DIRECTORY` with a new private directory under
an existing parent. Give the reader the exported preview and full report.
A verified copy records the export receipt. A failed copy leaves the run
approved. Check for partial output before retrying with a new directory.

## Gmail

1. Use the exact fields in `out/send.json` to draft the email. The mail tool
   resolves `sha256:` file references. Verify the actual recipient, text,
   rendered charts and attachment. If a reference fails, stop and log it.
2. Reconcile Sent and the draft first. If there is no prior send, run
   `mail.py send-ready RUN_ID`. Only the worker that receives a successful
   transition to `sending` may send that draft once. This command checks the
   files again and reserves the attempt. It does not contact Gmail.
3. After confirmation run `mail.py delivered RUN_ID MESSAGE_ID`, using the
   provider's sent message ID. Repeating the same confirmation is safe.
4. For a confirmed failure run `mail.py failed RUN_ID "reason"`. Retain the
   draft and explain the failure. If the outcome is uncertain, leave the
   status as `sending` and check Sent before doing anything else.
5. On recovery inspect `mail.py status RUN_ID`. Match Sent using recipient,
   subject, time and body. Record the existing message ID if sent. Only after
   confirming no send and no in-flight attempt, mark the attempt failed and
   run `mail.py retry RUN_ID --verified-unsent` before repeating step 2.
   Never resend while the provider outcome remains unknown.

The journal cannot verify an operator's claim about Gmail. Keep a single
durable profile across workers. A blank cloud session needs a restored journal
and Sent reconciliation before any retry.
