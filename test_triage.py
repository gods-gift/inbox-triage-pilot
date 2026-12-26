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

    def test_run_writes_one_result_per_message(self):
        with tempfile.TemporaryDirectory() as temp:
            rows = run(ROOT / "data/client-inbox.json", Path(temp))
            self.assertEqual(len(rows), 24)
            self.assertEqual(len(json.loads((Path(temp) / "triage-results.json").read_text(encoding="utf-8"))), 24)


if __name__ == "__main__":
    unittest.main()
