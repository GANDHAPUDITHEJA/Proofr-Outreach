"""FastAPI app: account -> profile -> people -> messages -> dashboard."""
import hmac, json, logging, os, re, secrets, smtplib, sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, Form, UploadFile, File
from fastapi.responses import RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pypdf.errors import PdfReadError
from starlette.middleware.sessions import SessionMiddleware

BASE = Path(__file__).resolve().parent
# tiny .env loader (avoids an extra dependency)
env_file = BASE.parent / ".env"
if env_file.exists():
    for line in env_file.read_text().splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip())

from app.models import get_conn, init_db
from app.matcher import rank_founders, score_founder, _load as jl
from app.parser import extract_text, parse_cv
from app.resume_llm import ResumeExtractionError, extract_resume_profile, merge_profile_lists
from app.emailer import build_email, send_test_email
from app.auth import hash_password, verify_password
from seed import seed

STATUSES = ["drafted", "test_sent", "sent", "replied", "follow_up", "no_response"]
LABELS = {"drafted": "Drafted", "test_sent": "Test sent to me", "sent": "Sent externally",
          "replied": "Replied", "follow_up": "Follow up", "no_response": "No response"}
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(_):
    init_db(); seed()
    yield

app = FastAPI(title="Proofr Outreach", lifespan=lifespan)
templates = Jinja2Templates(directory=str(BASE / "templates"))
templates.env.filters["csv"] = lambda v: ", ".join(jl(v))
templates.env.globals.update(STATUSES=STATUSES, LABELS=LABELS)

SESSION_SECRET = os.getenv("SESSION_SECRET", "").strip()
if not SESSION_SECRET:
    SESSION_SECRET = secrets.token_urlsafe(32)
    logger.warning("SESSION_SECRET is unset; login sessions will expire when the app restarts")

PUBLIC_PATHS = {"/", "/login", "/register", "/favicon.ico", "/favicon.svg"}

@app.middleware("http")
async def require_login(request: Request, call_next):
    if request.url.path not in PUBLIC_PATHS:
        user_id = request.session.get("user_id")
        if not isinstance(user_id, int):
            return RedirectResponse("/login", status_code=303)
        request.state.user_id = user_id

    if request.method == "POST":
        origin = request.headers.get("origin")
        host = request.headers.get("host")
        expected_origin = f"{request.url.scheme}://{host}" if host else ""
        if origin and origin.rstrip("/") != expected_origin:
            return Response("Cross-origin request rejected", status_code=403)
    return await call_next(request)

app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    max_age=60 * 60 * 24 * 14,
    same_site="lax",
    https_only=os.getenv("COOKIE_SECURE", "").lower() == "true",
)

FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect width="64" height="64" rx="14" fill="#17233B"/>
<circle cx="32" cy="32" r="15" fill="none" stroke="#E0A100" stroke-width="8"/>
</svg>"""

@app.get("/favicon.svg", include_in_schema=False)
def favicon_svg():
    return Response(content=FAVICON_SVG, media_type="image/svg+xml")

@app.get("/favicon.ico", include_in_schema=False)
def favicon_ico():
    return RedirectResponse("/favicon.svg")

# ---------- helpers ----------
def get_user(conn, user_id):
    row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if row is None:
        return None
    u = dict(row)
    for k in ("education", "companies", "skills", "interests"):
        u[k] = jl(u.get(k))
    return u

def csrf_for(request):
    token = request.session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token

def verify_csrf(request, supplied):
    expected = request.session.get("csrf_token", "")
    supplied = supplied or request.headers.get("x-csrf-token", "")
    if not expected or not supplied or not hmac.compare_digest(expected, supplied):
        raise HTTPException(status_code=403, detail="Invalid form token")

def user_ready(u):
    return bool(u["education"] or u["companies"] or u["skills"] or u["interests"])

def founder_rows(conn, fid=None):
    q = """SELECT f.*, s.name sname, s.sector, s.city, s.stage, s.website, s.description, s.tech_skills,
                  s.source_url AS startup_source_url
           FROM founders f JOIN startups s ON s.id=f.startup_id"""
    cur = conn.execute(q + (" WHERE f.id=?" if fid else ""), (fid,) if fid else ())
    rows = []
    for r in cur:
        d = dict(r)
        for k in ("education", "past_companies", "skills"):
            d[k] = jl(d[k])
        d["startup"] = {"id": d["startup_id"], "name": d["sname"], "sector": d["sector"], "city": d["city"],
                        "stage": d["stage"], "website": d["website"], "description": d["description"],
                        "source_url": d["startup_source_url"], "tech_skills": jl(d["tech_skills"])}
        rows.append(d)
    return rows

def get_email(conn, user_id, fid):
    r = conn.execute("SELECT * FROM emails WHERE user_id=? AND founder_id=?", (user_id, fid)).fetchone()
    return dict(r) if r else None

def ensure_draft(conn, user_id, user, row, tone="casual", force=False):
    existing = get_email(conn, user_id, row["id"])
    if existing and not force:
        return existing
    score, reasons, facts = score_founder(user, row, row["startup"])
    subj, body = build_email(user, row, row["startup"], facts, tone)
    conn.execute("""INSERT INTO emails(user_id,founder_id,subject,body,status) VALUES(?,?,?,?, 'drafted')
        ON CONFLICT(user_id,founder_id) DO UPDATE SET subject=excluded.subject, body=excluded.body,
        updated_at=CURRENT_TIMESTAMP""", (user_id, row["id"], subj, body))
    return get_email(conn, user_id, row["id"])

def counts(conn, user_id):
    c = {s: 0 for s in STATUSES}
    for r in conn.execute("SELECT status, COUNT(*) n FROM emails WHERE user_id=? GROUP BY status", (user_id,)):
        c[r["status"]] = r["n"]
    return c

def render(request, name, status_code=200, **ctx):
    ctx.setdefault("csrf_token", csrf_for(request))
    ctx.setdefault("authenticated", bool(request.session.get("user_id")))
    ctx.setdefault("account_email", request.session.get("account_email", ""))
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)

def sign_in(request, user):
    request.session.clear()
    request.session["user_id"] = user["id"]
    request.session["account_email"] = user["login_email"]
    request.session["csrf_token"] = secrets.token_urlsafe(32)

# ---------- authentication ----------
@app.get("/")
def home(request: Request):
    return RedirectResponse("/profile" if request.session.get("user_id") else "/login", status_code=303)

@app.get("/login")
def login_page(request: Request, error: str = ""):
    if request.session.get("user_id"):
        return RedirectResponse("/profile", status_code=303)
    return render(request, "login.html", error=error)

@app.post("/login")
def login_submit(request: Request, email: str = Form(""), password: str = Form(""),
                 csrf_token: str = Form("")):
    verify_csrf(request, csrf_token)
    email = email.strip().casefold()
    with get_conn() as c:
        user = c.execute(
            "SELECT id, login_email, password_hash FROM users WHERE login_email=? COLLATE NOCASE",
            (email,),
        ).fetchone()
    if not user or not verify_password(password, user["password_hash"] or ""):
        return render(request, "login.html", error="Email or password is incorrect.", status_code=401)
    sign_in(request, user)
    return RedirectResponse("/profile", status_code=303)

@app.get("/register")
def register_page(request: Request, error: str = ""):
    if request.session.get("user_id"):
        return RedirectResponse("/profile", status_code=303)
    return render(request, "register.html", error=error)

@app.post("/register")
def register_submit(request: Request, name: str = Form(""), email: str = Form(""),
                    password: str = Form(""), csrf_token: str = Form("")):
    verify_csrf(request, csrf_token)
    name, email = name.strip(), email.strip().casefold()
    if not name or len(name) > 120:
        return render(request, "register.html", error="Enter your name.", status_code=400)
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return render(request, "register.html", error="Enter a valid email address.", status_code=400)
    if len(password) < 12:
        return render(request, "register.html", error="Use a password with at least 12 characters.", status_code=400)

    try:
        with get_conn() as c:
            cursor = c.execute(
                """INSERT INTO users(name, email, login_email, password_hash)
                   VALUES(?,?,?,?)""",
                (name, email, email, hash_password(password)),
            )
            user = {"id": cursor.lastrowid, "login_email": email}
    except sqlite3.IntegrityError:
        return render(request, "register.html", error="An account with that email already exists.", status_code=409)
    sign_in(request, user)
    return RedirectResponse("/profile", status_code=303)

@app.post("/logout")
def logout(request: Request, csrf_token: str = Form("")):
    verify_csrf(request, csrf_token)
    request.session.clear()
    return RedirectResponse("/login", status_code=303)

# ---------- profile ----------
@app.get("/profile")
def profile(request: Request, notice: str = "", selected_provider: str = "ollama"):
    with get_conn() as c:
        return render(request, "profile.html", active="profile", user=get_user(c, request.state.user_id), notice=notice,
                      selected_provider=selected_provider)

@app.post("/profile/upload")
async def profile_upload(request: Request, cv: UploadFile = File(...), provider: str = Form("ollama"),
                         allow_external: bool = Form(False), csrf_token: str = Form("")):
    verify_csrf(request, csrf_token)
    if provider not in ("ollama", "groq", "rules"):
        provider = "ollama"
    data = await cv.read()
    try:
        text = extract_text(data)
    except (PdfReadError, ValueError, KeyError, OSError) as exc:
        logger.warning("Could not extract text from uploaded CV: %s", type(exc).__name__)
        text = ""
    with get_conn() as c:
        if not text.strip():
            return render(request, "profile.html", active="profile", user=get_user(c, request.state.user_id),
                          notice="Could not read text from that file. Upload a text-based PDF (not a scan) or fill the form below.",
                          selected_provider=provider)
        extra = {x for r in c.execute("SELECT past_companies FROM founders") for x in jl(r[0])}
        fallback = parse_cv(text, extra_companies=extra)
        notice = "Review the extracted fields, correct anything needed, then save your profile."
        if provider == "rules":
            p = fallback
            notice = "Used basic rule-based extraction. Review the fields, correct anything needed, then save."
        else:
            try:
                p = merge_profile_lists(
                    await extract_resume_profile(text, provider, allow_external=allow_external),
                    fallback,
                )
            except ResumeExtractionError as exc:
                logger.warning("Resume extraction failed using %s: %s", provider, exc)
                p = fallback
                notice = f"{exc} Used basic extraction instead. Review the fields, correct anything needed, then save."

        user = get_user(c, request.state.user_id)
        for key, value in p.items():
            if value:
                user[key] = value
        return render(request, "profile.html", active="profile", user=user, notice=notice,
                      selected_provider=provider)

@app.post("/profile/save")
def profile_save(request: Request, name: str = Form(""), email: str = Form(""), city: str = Form(""), goal_role: str = Form(""),
                 education: str = Form(""), companies: str = Form(""), skills: str = Form(""), interests: str = Form(""),
                 csrf_token: str = Form("")):
    verify_csrf(request, csrf_token)
    sp = lambda s: json.dumps([x.strip() for x in s.split(",") if x.strip()])
    with get_conn() as c:
        c.execute("""UPDATE users SET name=?, email=?, city=?, goal_role=?, education=?, companies=?, skills=?, interests=?
                     WHERE id=?""", (name, email, city, goal_role, sp(education), sp(companies), sp(skills), sp(interests), request.state.user_id))
    return RedirectResponse("/people", status_code=303)

# ---------- people ----------
@app.get("/people")
def people(request: Request, sector: str = "", city: str = "", q: str = ""):
    with get_conn() as c:
        user_id = request.state.user_id
        user = get_user(c, user_id)
        rows = founder_rows(c)
        sectors = sorted({r["sector"] for r in rows if r["sector"]})
        cities = sorted({r["city"] for r in rows if r["city"]})
        ranked = rank_founders(user, rows)
        for r in ranked:
            c.execute("INSERT OR REPLACE INTO matches(user_id,founder_id,score,reasons) VALUES(?,?,?,?)",
                      (user_id, r["id"], r["score"], json.dumps(r["reasons"])))
        if sector: ranked = [r for r in ranked if r["sector"] == sector]
        if city: ranked = [r for r in ranked if r["city"] == city]
        if q: ranked = [r for r in ranked if q.lower() in (r["name"] + r["sname"]).lower()]
        drafted = {r["founder_id"]: r["status"] for r in c.execute("SELECT founder_id,status FROM emails WHERE user_id=?", (user_id,))}
        return render(request, "people.html", active="people", user=user, ranked=ranked, sectors=sectors,
                      cities=cities, sector=sector, city=city, q=q, drafted=drafted, ready=user_ready(user))

@app.get("/people/{fid}")
def person(request: Request, fid: int):
    with get_conn() as c:
        rows = founder_rows(c, fid)
        if not rows: return RedirectResponse("/people")
        row, user = rows[0], get_user(c, request.state.user_id)
        score, reasons, facts = score_founder(user, row, row["startup"])
        return render(request, "person.html", active="people", p=row, score=score, reasons=reasons,
                      email=get_email(c, request.state.user_id, fid))

# ---------- messages ----------
@app.get("/messages")
def messages(request: Request):
    with get_conn() as c:
        rows = c.execute("""SELECT e.*, f.name fname, s.name sname FROM emails e
            JOIN founders f ON f.id=e.founder_id JOIN startups s ON s.id=f.startup_id
            WHERE e.user_id=? ORDER BY e.updated_at DESC""", (request.state.user_id,)).fetchall()
        return render(request, "messages.html", active="messages", rows=[dict(r) for r in rows])

@app.get("/messages/{fid}")
def message(request: Request, fid: int, notice: str = "", error: str = ""):
    with get_conn() as c:
        rows = founder_rows(c, fid)
        if not rows: return RedirectResponse("/messages")
        email = ensure_draft(c, request.state.user_id, get_user(c, request.state.user_id), rows[0])
        account = c.execute("SELECT login_email FROM users WHERE id=?", (request.state.user_id,)).fetchone()
        configured_recipient = os.getenv("TEST_RECIPIENT", "").strip()
        test_to = configured_recipient if account and account["login_email"] and configured_recipient.casefold() == account["login_email"].casefold() else ""
        return render(request, "message.html", active="messages", p=rows[0], email=email, notice=notice, error=error,
                      test_to=test_to, test_recipient_configured=bool(configured_recipient))

@app.post("/messages/{fid}/save")
def message_save(request: Request, fid: int, subject: str = Form(""), body: str = Form(""),
                 csrf_token: str = Form("")):
    verify_csrf(request, csrf_token)
    with get_conn() as c:
        c.execute("UPDATE emails SET subject=?, body=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=? AND founder_id=?",
                  (subject, body, request.state.user_id, fid))
    return RedirectResponse(f"/messages/{fid}?notice=Draft saved", status_code=303)

@app.post("/messages/{fid}/regenerate")
def message_regen(request: Request, fid: int, tone: str = Form("casual"), csrf_token: str = Form("")):
    verify_csrf(request, csrf_token)
    with get_conn() as c:
        rows = founder_rows(c, fid)
        if not rows: return RedirectResponse("/messages")
        ensure_draft(c, request.state.user_id, get_user(c, request.state.user_id), rows[0], tone=tone, force=True)
    return RedirectResponse(f"/messages/{fid}?notice=Draft rewritten from your shared facts", status_code=303)

@app.post("/messages/{fid}/send")
def message_send(request: Request, fid: int, subject: str = Form(""), body: str = Form(""),
                 csrf_token: str = Form("")):
    verify_csrf(request, csrf_token)
    to = os.getenv("TEST_RECIPIENT", "").strip()
    with get_conn() as c:
        c.execute("UPDATE emails SET subject=?, body=? WHERE user_id=? AND founder_id=?", (subject, body, request.state.user_id, fid))
        account = c.execute("SELECT login_email FROM users WHERE id=?", (request.state.user_id,)).fetchone()
    if not to or not os.getenv("SMTP_USER"):
        return RedirectResponse(f"/messages/{fid}?error=Add SMTP_USER, SMTP_PASS and TEST_RECIPIENT to your .env file to send a test", status_code=303)
    if not account or not account["login_email"] or to.casefold() != account["login_email"].casefold():
        return RedirectResponse(
            f"/messages/{fid}?error=For safety, set TEST_RECIPIENT to your account login email only",
            status_code=303,
        )
    try:
        send_test_email(subject, body, to)
    except (OSError, ValueError, KeyError, smtplib.SMTPException) as e:
        return RedirectResponse(f"/messages/{fid}?error=Test send failed: {type(e).__name__}", status_code=303)
    with get_conn() as c:
        c.execute("UPDATE emails SET status='test_sent', updated_at=CURRENT_TIMESTAMP WHERE user_id=? AND founder_id=?", (request.state.user_id, fid))
    return RedirectResponse(f"/messages/{fid}?notice=Test email sent to your account email. Nothing went to the founder.", status_code=303)

# ---------- dashboard ----------
@app.get("/dashboard")
def dashboard(request: Request):
    with get_conn() as c:
        rows = c.execute("""SELECT e.*, f.name fname, f.role, s.name sname FROM emails e
            JOIN founders f ON f.id=e.founder_id JOIN startups s ON s.id=f.startup_id
            WHERE e.user_id=? ORDER BY e.updated_at DESC""", (request.state.user_id,)).fetchall()
        return render(request, "dashboard.html", active="dashboard", rows=[dict(r) for r in rows], counts=counts(c, request.state.user_id))

@app.post("/dashboard/{fid}/status")
def set_status(request: Request, fid: int, status: str = Form(...), csrf_token: str = Form("")):
    verify_csrf(request, csrf_token)
    if status not in STATUSES:
        raise HTTPException(status_code=400, detail="Invalid outreach status")
    with get_conn() as c:
        c.execute("UPDATE emails SET status=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=? AND founder_id=?",
                  (status, request.state.user_id, fid))
        return render(request, "_counts.html", counts=counts(c, request.state.user_id))
