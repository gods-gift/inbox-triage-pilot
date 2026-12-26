# Inbox triage pilot

A small, no-AI prototype for the Kelvin Home Appliances sample. It drafts routine service-status replies only when the email is clearly asking for status, contains one exact ticket ID, and the supplied export has enough information. Safety issues, complaints, booking changes, data conflicts, and unclear requests are held for a human with a reason and priority. Nothing is sent.

## Run

Requires Python 3.10+ and no third-party packages.

```bash
python triage.py
python -m unittest -v
```

The first command reads `data/client-inbox.json` and writes all 24 decisions to `out/triage-results.csv` and `out/triage-results.json`. Pass `--input path/to/file.json --output path/to/output` to use different paths. Open the CSV in a spreadsheet to review. `draft_for_review` means an agent must approve the text; it does not mean the customer was contacted.

On this sample, 6 of 24 messages receive a draft for review. The other 18 go to human review.

## What it does

- Matches full `SR-12345` identifiers against the ticket export; it never fuzzy-matches a partial ID.
- Drafts only clear status questions using exported schedules or a customer-facing waiting status with no invented ETA.
- Keeps the Hindi/Hinglish sample reply in Hindi.
- Prioritizes safety, sensitive identifiers, complaints, possible missed visits, and other unsupported or consequential cases for staff.
- Includes a short reason for every decision.

## Known limits

Emails signed with a name, or written in Hindi script, go to a person. The simple-status gate currently accepts ASCII text only, so non-ASCII text and emoji are held for review.

The input is marked invented in the source data. The code sends nothing to a model or email service. See [the client note](CLIENT_NOTE.md) for the proposed rollout and limits.

## Output preview

| ID | Decision | Category | Priority | Ticket |
|---|---|---|---|---|
| m01 | human_review | complaint_or_missed_visit | urgent | SR-40112 |
| m05 | draft_for_review | verified_service_status | normal | SR-40087 |
| m03 | human_review | ticket_data_conflict | urgent | SR-39877 |
| m08 | human_review | personal_data | urgent | SR-40141 |
| m11 | human_review | product_safety | urgent | — |

The generated output contains the complete result for every sample message.
