import json
import tempfile
import unittest
from pathlib import Path

from triage import run, triage_message

ROOT = Path(__file__).parent


class TriageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads((ROOT / "data/client-inbox.json").read_text(encoding="utf-8"))
        cls.tickets = {row["ticket"]: row for row in data["open_tickets_export"]["tickets"]}
        cls.messages = {row["id"]: row for row in data["inbox"]}

    def test_exact_scheduled_ticket_produces_grounded_draft(self):
        result = triage_message(self.messages["m05"], self.tickets)
        self.assertEqual(result["decision"], "draft_for_review")
        self.assertIn("12 December 2026", result["draft_reply"])
        self.assertIn("14:00 and 17:00", result["draft_reply"])

    def test_ambiguous_short_id_is_not_guessed(self):
        result = triage_message(self.messages["m14"], self.tickets)
        self.assertEqual(result["decision"], "human_review")
        self.assertEqual(result["category"], "missing_or_ambiguous_ticket")

    def test_ticket_without_separator_is_matched_exactly(self):
        result = triage_message(self.messages["m24"], self.tickets)
        self.assertEqual(result["ticket"], "SR-40133")
        self.assertEqual(result["decision"], "draft_for_review")
        self.assertIn("आपकी", result["draft_reply"])

    def test_missed_visit_is_held_even_when_ticket_has_schedule(self):
        result = triage_message(self.messages["m01"], self.tickets)
        self.assertEqual(result["decision"], "human_review")
        self.assertEqual(result["category"], "complaint_or_missed_visit")

    def test_sensitive_and_safety_messages_are_held(self):
        for message_id, category in (("m08", "personal_data"), ("m11", "product_safety")):
            with self.subTest(message=message_id):
                result = triage_message(self.messages[message_id], self.tickets)
                self.assertEqual(result["decision"], "human_review")
                self.assertEqual(result["category"], category)
                self.assertEqual(result["priority"], "urgent")

    def test_safety_complaint_and_booking_change_override_schedule(self):
        cases = [
            ({"id": "shock", "subject": "", "body": "The fridge gave me a shock. SR-40099"}, "product_safety"),
            ({"id": "no-show", "subject": "", "body": "No one turned up. SR-40099"}, "complaint_or_missed_visit"),
            ({"id": "reschedule", "subject": "", "body": "Please change my visit to Monday. SR-40087"}, "booking_change"),
            ({"id": "callback", "subject": "", "body": "The technician never returned my call. SR-40087"}, "complaint_or_missed_visit"),
        ]
        for message, category in cases:
            with self.subTest(message=message["id"]):
                result = triage_message(message, self.tickets)
                self.assertEqual(result["decision"], "human_review")
                self.assertEqual(result["category"], category)
                self.assertFalse(result["draft_reply"].startswith("Your "))

    def test_new_safety_and_missed_visit_phrasings_are_held(self):
        cases = [
            ("Flames near the plug. SR-40099", "product_safety"),
            ("There is tingling current from the fridge. SR-40099", "product_safety"),
            ("The technician did not show up. SR-40099", "complaint_or_missed_visit"),
            ("AC se dhuan aa raha hai. SR-40099", "product_safety"),
        ]
        for body, category in cases:
            with self.subTest(body=body):
                result = triage_message({"id": "new-case", "subject": "", "body": body}, self.tickets)
                self.assertEqual(result["decision"], "human_review")
                self.assertEqual(result["category"], category)
                self.assertEqual(result["priority"], "urgent")

    def test_non_ascii_safety_text_and_emoji_are_held(self):
        cases = [
            "Status SR-40087? \u092b\u094d\u0930\u093f\u091c \u0938\u0947 \u092c\u093f\u091c\u0932\u0940 \u0915\u093e \u091d\u091f\u0915\u093e \u0932\u0917 \u0930\u0939\u093e \u0939\u0948",
            "SR-40087 status? \u092e\u0936\u0940\u0928 \u0938\u0947 \u0927\u0941\u0906\u0901 \u0928\u093f\u0915\u0932 \u0930\u0939\u093e \u0939\u0948",
            "Status of SR-40087? \U0001f525\U0001f525",
        ]
        for body in cases:
            with self.subTest(body=body):
                result = triage_message({"id": "non-ascii", "subject": "", "body": body}, self.tickets)
                self.assertEqual(result["decision"], "human_review")

    def test_allowed_greetings_still_get_simple_status_drafts(self):
        for body in ("What is the status of SR-40087?", "Good morning, any update on SR-40087?"):
            with self.subTest(body=body):
                result = triage_message({"id": "greeting", "subject": "", "body": body}, self.tickets)
                self.assertEqual(result["decision"], "draft_for_review")

    def test_named_signature_is_held(self):
        result = triage_message({"id": "signed", "subject": "Status", "body": "SR-40087. Thanks, Ada"}, self.tickets)
        self.assertEqual(result["decision"], "human_review")

    def test_only_status_question_with_no_extra_context_gets_draft(self):
        for message_id in ("m12", "m22"):
            with self.subTest(message=message_id):
                result = triage_message(self.messages[message_id], self.tickets)
                self.assertEqual(result["decision"], "human_review")
                self.assertEqual(result["category"], "ticket_status_incomplete")

    def test_unassigned_ticket_has_plain_reason(self):
        result = triage_message(self.messages["m04"], self.tickets)
        self.assertEqual(result["reason"], "no technician assigned yet")

    def test_phone_signature_does_not_override_status_or_complaint(self):
        status = triage_message({"id": "sig", "subject": "Status", "body": "SR-40087, call me +91 90000 11223"}, self.tickets)
        self.assertEqual(status["decision"], "draft_for_review")
        complaint = triage_message({"id": "complaint", "subject": "", "body": "Third visit, leaking again. Consumer forum next. SR-39877. Call +91 90000 11223"}, self.tickets)
        self.assertEqual(complaint["category"], "ticket_data_conflict")

    def test_closed_ticket_conflict_is_explicit_and_m10_is_customer_facing(self):
        conflict = triage_message(self.messages["m03"], self.tickets)
        self.assertEqual(conflict["category"], "ticket_data_conflict")
        self.assertIn("SR-39877 closed", conflict["reason"])
        status = triage_message(self.messages["m10"], self.tickets)
        self.assertEqual(status["decision"], "draft_for_review")
        self.assertNotIn("export", status["draft_reply"].lower())

    def test_run_writes_one_result_per_message(self):
        with tempfile.TemporaryDirectory() as temp:
            rows = run(ROOT / "data/client-inbox.json", Path(temp))
            self.assertEqual(len(rows), 24)
            self.assertEqual(sum(row["decision"] == "draft_for_review" for row in rows), 6)
            self.assertEqual(len(json.loads((Path(temp) / "triage-results.json").read_text(encoding="utf-8"))), 24)


if __name__ == "__main__":
    unittest.main()
