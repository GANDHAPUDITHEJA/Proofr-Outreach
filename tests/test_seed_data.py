import csv
import unittest
from pathlib import Path


class SeedDataTests(unittest.TestCase):
    def test_seed_contains_40_startups_with_unverified_blank_emails(self):
        path = Path(__file__).resolve().parents[1] / "data" / "startups.csv"
        with path.open(newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 40)
        self.assertEqual(len({row["startup_name"] for row in rows}), 40)
        self.assertTrue(all(row["website"] and row["source_url"] for row in rows))
        self.assertTrue(all(not row["email"] for row in rows))
        self.assertTrue(all(row["email_status"] == "unverified" for row in rows))


if __name__ == "__main__":
    unittest.main()
