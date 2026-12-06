import sqlite3
import re
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote
from unittest.mock import patch

from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from app import main
from app.auth import hash_password, verify_password
from app.models import get_conn, init_db


def make_request(session=None, state=None):
    return Request({
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/register",
        "raw_path": b"/register",
        "query_string": b"",
        "headers": [],
        "client": ("testclient", 1234),
        "server": ("testserver", 80),
        "session": session if session is not None else {"csrf_token": "test-token"},
        "state": state or {},
    })


class AuthTests(unittest.TestCase):
    def test_password_hash_round_trip_and_malformed_hash(self):
        encoded = hash_password("correct horse battery staple")
        self.assertTrue(verify_password("correct horse battery staple", encoded))
        self.assertFalse(verify_password("wrong password", encoded))
        self.assertFalse(verify_password("anything", "not-a-valid-hash"))

    def test_registration_creates_account_and_duplicate_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "accounts.db"
            init_db(path)

            def open_conn():
                return get_conn(path)

            with patch.object(main, "get_conn", side_effect=open_conn):
                request = make_request()
                response = main.register_submit(
                    request, name="Asha Rao", email="ASHA@example.com",
                    password="correct horse battery staple", csrf_token="test-token",
                )
                self.assertEqual(response.status_code, 303)
                self.assertEqual(request.session["account_email"], "asha@example.com")
                self.assertIsInstance(request.session["user_id"], int)

                duplicate = main.register_submit(
                    make_request(), name="Another", email="asha@example.com",
                    password="correct horse battery staple", csrf_token="test-token",
                )
                self.assertEqual(duplicate.status_code, 409)

            with get_conn(path) as conn:
                row = conn.execute("SELECT login_email, password_hash FROM users").fetchone()
                self.assertEqual(row["login_email"], "asha@example.com")
                self.assertTrue(verify_password("correct horse battery staple", row["password_hash"]))

    def test_login_requires_csrf_and_authenticates_registered_user(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "accounts.db"
            init_db(path)

            def open_conn():
                return get_conn(path)

            with patch.object(main, "get_conn", side_effect=open_conn):
                main.register_submit(
                    make_request(), name="Asha Rao", email="asha@example.com",
                    password="correct horse battery staple", csrf_token="test-token",
                )
                request = make_request()
                response = main.login_submit(
                    request, email="ASHA@example.com", password="correct horse battery staple",
                    csrf_token="test-token",
                )
                self.assertEqual(response.status_code, 303)
                self.assertEqual(request.session["account_email"], "asha@example.com")

                bad_request = make_request()
                bad = main.login_submit(
                    bad_request, email="asha@example.com", password="incorrect password",
                    csrf_token="test-token",
                )
                self.assertEqual(bad.status_code, 401)

                with self.assertRaises(HTTPException) as raised:
                    main.login_submit(make_request(), email="asha@example.com", password="x",
                                      csrf_token="wrong-token")
                self.assertEqual(raised.exception.status_code, 403)

    def test_schema_migrates_existing_users_table(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "old.db"
            conn = sqlite3.connect(path)
            conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)")
            conn.commit()
            conn.close()
            init_db(path)
            with get_conn(path) as conn:
                columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
            self.assertIn("login_email", columns)
            self.assertIn("password_hash", columns)

    def test_http_session_protects_routes_and_profiles_are_isolated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "accounts.db"
            init_db(path)

            def open_conn():
                return get_conn(path)

            with patch.object(main, "get_conn", side_effect=open_conn), \
                 patch.object(main, "init_db"), patch.object(main, "seed"):
                with TestClient(main.app) as guest:
                    protected = guest.get("/profile", follow_redirects=False)
                    self.assertEqual(protected.status_code, 303)
                    self.assertEqual(guest.get("/login").status_code, 200)

                with TestClient(main.app) as first:
                    register_page = first.get("/register")
                    token = re.search(r'name="csrf_token" value="([^"]+)"', register_page.text).group(1)
                    response = first.post("/register", data={
                        "csrf_token": token,
                        "name": "Asha Rao",
                        "email": "asha@example.com",
                        "password": "correct horse battery staple",
                    })
                    self.assertEqual(response.status_code, 200)
                    self.assertIn("Asha Rao", response.text)

                    profile_token = re.search(r'name="csrf_token" value="([^"]+)"', response.text).group(1)
                    first.post("/profile/save", data={
                        "csrf_token": profile_token,
                        "name": "Asha Updated",
                        "email": "asha@example.com",
                        "city": "Bengaluru",
                    })

                with TestClient(main.app) as second:
                    register_page = second.get("/register")
                    token = re.search(r'name="csrf_token" value="([^"]+)"', register_page.text).group(1)
                    response = second.post("/register", data={
                        "csrf_token": token,
                        "name": "Bea Rao",
                        "email": "bea@example.com",
                        "password": "another correct horse battery",
                    })
                    self.assertEqual(response.status_code, 200)
                    self.assertIn("Bea Rao", response.text)
                    self.assertNotIn("Asha Updated", response.text)

    def test_test_send_refuses_a_recipient_other_than_the_signed_in_account(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "accounts.db"
            init_db(path)
            with get_conn(path) as conn:
                conn.execute(
                    "INSERT INTO users(id, name, login_email, password_hash) VALUES(1, 'Asha', 'asha@example.com', 'hash')"
                )

            def open_conn():
                return get_conn(path)

            request = make_request(state={"user_id": 1})
            with patch.object(main, "get_conn", side_effect=open_conn), \
                 patch.dict("os.environ", {"TEST_RECIPIENT": "founder@startup.in", "SMTP_USER": "sender@example.com"}), \
                 patch.object(main, "send_test_email") as send:
                response = main.message_send(
                    request, fid=1, subject="Hello", body="Test",
                    csrf_token="test-token",
                )
            self.assertEqual(response.status_code, 303)
            self.assertIn("your account login email", unquote(response.headers["location"]))
            send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
