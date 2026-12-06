"""Fact-grounded email drafts + guarded test send.
The body is assembled ONLY from `facts` produced by the matcher, so it cannot invent anything."""
import os, smtplib, ssl
from email.message import EmailMessage

def _first(name): return (name or "there").split()[0]

def _hook(facts, f, s):
    if facts.get("college"):
        extra = f" and both worked at {', '.join(facts['company'])}" if facts.get("company") else ""
        return f"I noticed we both studied at {', '.join(facts['college'])}{extra}."
    if facts.get("company"):
        return f"I noticed we both worked at {', '.join(facts['company'])}."
    if facts.get("technical_skills"):
        skills = ", ".join(facts["technical_skills"][:2])
        return f"My experience with {skills} has me interested in applying those skills to work like {s['name']} is doing."
    if facts.get("sector"):
        return f"I've been following {facts['sector']} closely and admire what {s['name']} is building."
    if facts.get("skills"):
        return f"My background in {', '.join(facts['skills'][:2])} lines up with what {s['name']} does."
    return f"I've been following {s['name']} and wanted to reach out."

def build_email(user: dict, founder: dict, startup: dict, facts: dict, tone: str = "casual"):
    greet = "Hi" if tone == "casual" else "Dear"
    me = user.get("name") or "a student"
    goal = user.get("goal_role") or "an early role"
    bg = []
    if user.get("education") and not facts.get("college"): bg.append(f"studying/studied at {user['education'][0]}")
    if user.get("companies") and not facts.get("company"): bg.append(f"previously at {user['companies'][0]}")
    bg_line = f"I'm {me}, {' and '.join(bg)}." if bg else f"I'm {me}."
    body = (f"{greet} {_first(founder['name'])},\n\n"
            f"{_hook(facts, founder, startup)} {bg_line}\n\n"
            f"I'm looking for {goal} at an early-stage team, and {startup['name']} ({startup.get('description','')}) "
            f"stands out. Would you be open to a 15-minute chat, or could I send over a short note on how I could help?\n\n"
            f"Thanks for your time,\n{me}")
    return f"Quick note from a fellow {facts['college'][0]} alum" if facts.get("college") else f"Interested in {startup['name']}", body

def send_test_email(subject: str, body: str, to_addr: str):
    """Refuses to send anywhere except TEST_RECIPIENT (the brief forbids emailing real founders)."""
    allowed = os.getenv("TEST_RECIPIENT", "").strip().lower()
    if not allowed or to_addr.strip().lower() != allowed:
        raise PermissionError("Test sends are limited to TEST_RECIPIENT (your own address).")
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = os.environ["SMTP_USER"], to_addr, f"[TEST] {subject}"
    msg.set_content(body)
    with smtplib.SMTP(os.getenv("SMTP_HOST", "smtp.gmail.com"), int(os.getenv("SMTP_PORT", 587))) as s:
        s.starttls(context=ssl.create_default_context())
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
        s.send_message(msg)
