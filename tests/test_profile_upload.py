import asyncio
import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi import Request, UploadFile

from app import main
from app.models import SCHEMA, get_conn


class ProfileUploadTests(unittest.TestCase):
    def test_llm_facts_prefill_review_form_without_saving_until_confirmation(self):
        resume_text = """Asha Rao
asha@example.com
Bengaluru
IIT Bombay
Example Labs
Product management, Python, fintech
"""
        extracted = {
            "name": "Asha Rao",
            "email": "asha@example.com",
            "city": "Bengaluru",
            "goal_role": "Product Manager",
            "education": ["IIT Bombay"],
            "companies": ["Example Labs"],
            "skills": ["Python"],
            "interests": ["fintech"],
        }
        scope = {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/profile/upload",
            "raw_path": b"/profile/upload",
            "query_string": b"",
            "headers": [],
            "client": ("testclient", 1234),
            "server": ("testserver", 80),
            "state": {"user_id": 1},
            "session": {"csrf_token": "test-token"},
        }

        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "test.db"
            conn = sqlite3.connect(db_path)
            conn.executescript(SCHEMA)
            conn.execute("INSERT INTO users(id, name) VALUES(1, '')")
            conn.commit()
            conn.close()
            connections = []

            def open_conn():
                conn = get_conn(db_path)
                connections.append(conn)
                return conn

            try:
                with patch.object(main, "get_conn", side_effect=open_conn):
                    with patch.object(main, "extract_text", return_value=resume_text):
                        with patch.object(main, "extract_resume_profile", new=AsyncMock(return_value=extracted)):
                            response = asyncio.run(main.profile_upload(
                                Request(scope),
                                UploadFile(filename="resume.pdf", file=io.BytesIO(b"pdf")),
                                provider="ollama",
                                csrf_token="test-token",
                            ))

                user = response.context["user"]
                self.assertEqual(user["name"], "Asha Rao")
                self.assertEqual(user["education"], ["IIT Bombay"])
                self.assertEqual(user["companies"], ["Example Labs"])
                self.assertEqual(user["goal_role"], "Product Manager")
                self.assertIn("Review the extracted fields", response.context["notice"])

                conn = get_conn(db_path)
                try:
                    stored = conn.execute("SELECT name, education FROM users WHERE id=1").fetchone()
                finally:
                    conn.close()
                self.assertEqual(stored["name"], "")
                self.assertIsNone(stored["education"])
            finally:
                for conn in connections:
                    conn.close()


if __name__ == "__main__":
    unittest.main()
