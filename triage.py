"""A conservative, deterministic service-inbox triage prototype."""
from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import date
from pathlib import Path

TICKET_RE = re.compile(r"\bSR\s*-?\s*(\d{5})\b", re.IGNORECASE)


def _draft_for(ticket: dict) -> str:
    number = ticket["ticket"]
    status = ticket["status"]
    if status == "scheduled" and ticket.get("visit_date") and ticket.get("slot"):
        visit_date = date.fromisoformat(ticket["visit_date"])
        visit = f"{visit_date.day} {visit_date.strftime('%B %Y')}"
        start, end = ticket["slot"].split("-")
        return (f"Your {ticket['product']} service ({number}) is scheduled for {visit}, "
                f"between {start} and {end}. Please reply here if you need help.")
    if status == "awaiting_part":
        return (f"Your service request {number} is waiting for a part. The ticket export "
                "does not include an ETA yet, so I can't confirm a visit date. We'll update you when one is available.")
    if status == "awaiting_documents":
        return f"Your service request {number} is waiting on documents. Our team will confirm what is still needed."
    return ""


def triage_message(message: dict, tickets: dict[str, dict]) -> dict:
    body = message.get("body", "")
    text = f"{message.get('subject', '')} {body}"
    found = TICKET_RE.findall(text)
    ticket_id = f"SR-{found[0]}" if len(found) == 1 else None

    result = {
        "id": message.get("id", ""),
        "subject": message.get("subject", ""),
        "decision": "human_review",
        "priority": "normal",
        "category": "needs_review",
        "ticket": ticket_id,
        "reason": "No safe, grounded reply path matched.",
        "draft_reply": "",
    }

    # High-risk cases are checked before routine status handling.
    if re.search(r"aadhaar|\b\d{4}[ -]\d{4}[ -]\d{4}\b|\+?91[ -]?\d{5}[ -]?\d{5}", text, re.I):
        result.update(category="personal_data", priority="urgent",
                      reason="Contains a government-ID or phone-number pattern; restrict access and follow the privacy process.")
    elif re.search(r"burning|smell of burning|smoke|sparks|electric shock|fire", text, re.I):
        result.update(category="product_safety", priority="urgent",
                      reason="Possible product safety incident; trained staff should respond promptly.",
                      draft_reply="Please keep the appliance unplugged and do not use it while our team reviews this. If smoke, fire, or heat continues, contact local emergency services. Our support team will follow up urgently.")
    elif re.search(r"consumer forum|third visit|leaking again|rude|extra in cash|very disappointed|third mail|still nobody|nobody has called|took the day off", text, re.I):
        result.update(category="complaint_or_missed_visit", priority="urgent",
                      reason="Complaint, repeated contact, or missed appointment needs a person to investigate and own the response.")
    elif re.search(r"\b(cancel|cancellation)\b", text, re.I):
        result.update(category="cancellation", reason="Cancellation changes a service booking and needs confirmation in the ticketing system.")
    elif re.search(r"\b(refund|returned|money back)\b", text, re.I):
        result.update(category="refund", reason="The supplied ticket export has no return or refund status; verify the order before replying.")
    elif re.search(r"invoice|payment reminder|overdue", text, re.I):
        result.update(category="vendor_payment", reason="This is a supplier payment request, not a customer support reply.")
    elif re.search(r"partnership|show you how|platform used by", text, re.I):
        result.update(category="sales_or_partnership", reason="Looks like an unsolicited vendor pitch; route outside customer support.")
    elif re.search(r"installation|book installation", text, re.I):
        result.update(category="installation_request", reason="No installation policy or booking link is present in the supplied data.")
    elif not ticket_id:
        result.update(category="missing_or_ambiguous_ticket",
                      reason="No exact five-digit service-ticket ID found; do not guess a match.")
    elif ticket_id not in tickets:
        result.update(category="ticket_not_in_export",
                      reason=f"{ticket_id} is not present in this ticket export; ask an agent to check the live system.")
    else:
        ticket = tickets[ticket_id]
        draft = _draft_for(ticket)
        if draft:
            result.update(decision="draft_for_review", category="verified_service_status",
                          reason="Exact ticket match; reply uses only the exported status and schedule.",
                          draft_reply=draft)
        else:
            result.update(category="ticket_status_incomplete",
                          reason=f"Exact ticket match has status '{ticket['status']}' but no safe, complete reply can be grounded from the export.")
    return result


def run(input_path: Path, output_dir: Path) -> list[dict]:
    data = json.loads(input_path.read_text(encoding="utf-8"))
    tickets = {item["ticket"].upper(): item for item in data["open_tickets_export"]["tickets"]}
    results = [triage_message(message, tickets) for message in data["inbox"]]
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "triage-results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    columns = ["id", "subject", "decision", "priority", "category", "ticket", "reason", "draft_reply"]
    with (output_dir / "triage-results.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(results)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("data/client-inbox.json"))
    parser.add_argument("--output", type=Path, default=Path("out"))
    args = parser.parse_args()
    results = run(args.input, args.output)
    drafts = sum(row["decision"] == "draft_for_review" for row in results)
    urgent = sum(row["priority"] == "urgent" for row in results)
    print(f"Processed {len(results)} messages: {drafts} grounded drafts for review, {urgent} urgent human reviews.")
    print(f"Wrote {args.output / 'triage-results.csv'} and {args.output / 'triage-results.json'}")


if __name__ == "__main__":
    main()
