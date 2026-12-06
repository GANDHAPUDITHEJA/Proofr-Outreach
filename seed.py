"""Load data/startups.csv into SQLite. Safe to re-run (used on every deploy start)."""
import csv, json
from pathlib import Path
from app.models import get_conn, init_db

CSV_PATH = Path(__file__).parent / "data" / "startups.csv"
split = lambda s: json.dumps([x.strip() for x in (s or "").split(";") if x.strip()])

def seed():
    init_db()
    with get_conn() as conn, open(CSV_PATH, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            conn.execute("""INSERT INTO startups(name,sector,city,stage,website,description,source_url,tech_skills)
                VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET sector=excluded.sector,
                city=excluded.city, stage=excluded.stage, website=excluded.website,
                description=excluded.description, source_url=excluded.source_url,
                tech_skills=excluded.tech_skills""",
                (r["startup_name"], r["sector"], r["city"], r["stage"], r["website"], r["description"],
                 r["source_url"], split(r.get("tech_skills"))))
            sid = conn.execute("SELECT id FROM startups WHERE name=?", (r["startup_name"],)).fetchone()["id"]
            conn.execute("""INSERT INTO founders(startup_id,name,role,education,past_companies,skills,email,email_status,founder_source_url)
                VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(startup_id,name) DO UPDATE SET role=excluded.role,
                education=excluded.education, past_companies=excluded.past_companies,
                skills=excluded.skills, email=excluded.email, email_status=excluded.email_status,
                founder_source_url=excluded.founder_source_url""",
                (sid, r["founder_name"], r["role"], json.dumps([x.strip() for x in r["education"].split(";") if x.strip()]),
                 split(r["past_companies"]), split(r["skills"]), r["email"], r["email_status"] or "unverified",
                 r.get("founder_source_url") or ""))
    print("Seeded.")

if __name__ == "__main__":
    seed()
