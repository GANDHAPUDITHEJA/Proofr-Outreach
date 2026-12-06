import os
import unittest
from unittest.mock import patch

from app.emailer import build_email, send_test_email
from app.matcher import score_founder


class MatcherEmailerTests(unittest.TestCase):
    def setUp(self):
        self.user = {
            "name": "Asha Rao",
            "goal_role": "a product role",
            "education": ["IIT Bombay"],
            "companies": ["Flipkart"],
            "skills": ["product"],
            "interests": ["fintech"],
            "city": "Bengaluru",
        }
        self.startup = {
            "name": "SamplePay",
            "sector": "fintech",
            "city": "Bengaluru",
            "description": "payments tools",
        }
        self.founder = {
            "name": "Ravi Kumar",
            "education": ["IIT Bombay"],
            "past_companies": ["Flipkart"],
            "skills": ["product"],
        }

    def test_match_reasons_and_email_use_shared_facts(self):
        score, reasons, facts = score_founder(self.user, self.founder, self.startup)

        subject, body = build_email(self.user, self.founder, self.startup, facts)

        self.assertGreater(score, 0)
        self.assertTrue(any("IIT Bombay" in reason for reason in reasons))
        self.assertIn("both studied at IIT Bombay", body)
        self.assertIn("a product role", body)
        self.assertEqual(subject, "Quick note from a fellow IIT Bombay alum")

    def test_company_technical_tags_match_candidate_skills_without_claiming_founder_expertise(self):
        user = {**self.user, "education": [], "companies": [], "skills": ["Python", "Machine Learning"], "interests": []}
        startup = {**self.startup, "tech_skills": ["python", "ML"]}
        founder = {**self.founder, "education": [], "past_companies": [], "skills": []}

        score, reasons, facts = score_founder(user, founder, startup)
        _, body = build_email(user, founder, startup, facts)

        self.assertGreater(score, 0)
        self.assertEqual(facts["technical_skills"], ["Python", "Machine Learning"])
        self.assertTrue(any("Technical areas relevant" in reason for reason in reasons))
        self.assertIn("experience with Python, Machine Learning", body)

    def test_send_refuses_recipient_other_than_configured_test_address(self):
        with patch.dict(os.environ, {"TEST_RECIPIENT": "me@example.com"}):
            with self.assertRaises(PermissionError):
                send_test_email("Subject", "Body", "founder@example.com")

    def test_send_refuses_when_test_recipient_is_not_configured(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(PermissionError):
                send_test_email("Subject", "Body", "me@example.com")


if __name__ == "__main__":
    unittest.main()
