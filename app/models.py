"""SQLite schema + connection helper (plain sqlite3, zero dependencies)."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "outreach.db"

class ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT, email TEXT, login_email TEXT, password_hash TEXT, city TEXT, goal_role TEXT,
    education TEXT,      -- JSON list: ["IIT Bombay"]
    companies TEXT,      -- JSON list
    skills TEXT,         -- JSON list
    interests TEXT,      -- JSON list of sectors/topics
    raw_cv_text TEXT
);
CREATE TABLE IF NOT EXISTS startups (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE, sector TEXT, city TEXT, stage TEXT,
    website TEXT, description TEXT, source_url TEXT, tech_skills TEXT
);
CREATE TABLE IF NOT EXISTS founders (
    id INTEGER PRIMARY KEY,
    startup_id INTEGER REFERENCES startups(id),
    name TEXT, role TEXT,
    education TEXT,      -- JSON list
    past_companies TEXT, -- JSON list
    skills TEXT,         -- JSON list
    email TEXT,
    email_status TEXT DEFAULT 'unverified', -- unverified | mx_ok | smtp_ok | invalid | catch_all
    founder_source_url TEXT,
    UNIQUE(startup_id, name)
);
CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    founder_id INTEGER REFERENCES founders(id),
    score REAL, reasons TEXT,  -- JSON list of human-readable reasons
    UNIQUE(user_id, founder_id)
);
CREATE TABLE IF NOT EXISTS emails (
    id INTEGER PRIMARY KEY,
    user_id INTEGER, founder_id INTEGER,
    subject TEXT, body TEXT,
    status TEXT DEFAULT 'drafted', -- drafted | test_sent | sent | replied | follow_up | no_response
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, founder_id)
);
"""

def get_conn(path=DB_PATH):
    conn = sqlite3.connect(path, factory=ClosingConnection)
    conn.row_factory = sqlite3.Row
    return conn

def init_db(path=DB_PATH):
    with get_conn(path) as conn:
        conn.executescript(SCHEMA)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
        for column, definition in (
            ("login_email", "TEXT"),
            ("password_hash", "TEXT"),
        ):
            if column not in columns:
                conn.execute(f"ALTER TABLE users ADD COLUMN {column} {definition}")
        founder_columns = {row["name"] for row in conn.execute("PRAGMA table_info(founders)")}
        if "founder_source_url" not in founder_columns:
            conn.execute("ALTER TABLE founders ADD COLUMN founder_source_url TEXT")
        startup_columns = {row["name"] for row in conn.execute("PRAGMA table_info(startups)")}
        if "tech_skills" not in startup_columns:
            conn.execute("ALTER TABLE startups ADD COLUMN tech_skills TEXT")
        conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS users_login_email_unique
                        ON users(login_email COLLATE NOCASE)
                        WHERE login_email IS NOT NULL AND login_email != ''""")
