"""Rule-based matching: every point of score comes with a human-readable reason,
so emails can only cite facts that were actually matched (no hallucination)."""
import json
from app.normalize import canonical

WEIGHTS = {"college": 30, "company": 25, "sector": 20, "skills": 15, "city": 10}

def _norm(items):
    return {canonical(i) for i in (items or []) if str(i).strip()}

def _load(v):
    if isinstance(v, list):
        return v
    try:
        return json.loads(v) if v else []
    except (TypeError, ValueError):
        return [x.strip() for x in str(v).split(";") if x.strip()]

def _pretty(shared, source):
    """Return original-cased values from `source` that appear in `shared`."""
    return [s for s in source if canonical(s) in shared]

def score_founder(user: dict, founder: dict, startup: dict):
    """Returns (score 0-100, list of reasons, dict of structured shared facts)."""
    u_edu, f_edu = _norm(_load(user.get("education"))), _norm(_load(founder.get("education")))
    u_co, f_co = _norm(_load(user.get("companies"))), _norm(_load(founder.get("past_companies")))
    user_skill_items = _load(user.get("skills")) + _load(user.get("interests"))
    u_sk = _norm(user_skill_items)
    f_sk = _norm(_load(founder.get("skills")))
    technical_skills = _norm(_load(startup.get("tech_skills")))
    u_int = _norm(_load(user.get("interests")))

    score, reasons, facts = 0.0, [], {}

    if u_edu & f_edu:
        shared = _pretty(u_edu & f_edu, _load(founder.get("education")))
        score += WEIGHTS["college"]; facts["college"] = shared
        reasons.append(f"Both studied at {', '.join(shared)}")

    if u_co & f_co:
        shared = _pretty(u_co & f_co, _load(founder.get("past_companies")))
        score += WEIGHTS["company"]; facts["company"] = shared
        reasons.append(f"Both worked at {', '.join(shared)}")

    sector = (startup.get("sector") or "").lower()
    if sector and (sector in u_int or sector in u_sk):
        score += WEIGHTS["sector"]; facts["sector"] = sector
        reasons.append(f"You're interested in {sector}, which is what {startup['name']} does")

    shared = u_sk & f_sk
    technical_shared = u_sk & technical_skills
    if shared or technical_shared:
        shared_skills = sorted(shared | technical_shared)
        score += WEIGHTS["skills"] * min(len(shared_skills), 3) / 3
        facts["skills"] = shared_skills
        if shared:
            reasons.append(f"Shared profile skills/interests: {', '.join(sorted(shared))}")
        if technical_shared:
            display_skills = _pretty(technical_shared, user_skill_items)
            facts["technical_skills"] = display_skills
            reasons.append(f"Technical areas relevant to this startup: {', '.join(display_skills)}")

    u_city, s_city = (user.get("city") or "").strip().lower(), (startup.get("city") or "").strip().lower()
    if u_city and u_city == s_city:
        score += WEIGHTS["city"]; facts["city"] = startup["city"]
        reasons.append(f"Both based in {startup['city']}")

    if not reasons:
        reasons.append("No direct overlap found; included for sector exploration")
    return round(score, 1), reasons, facts

def rank_founders(user: dict, rows: list[dict], top_n: int = 50):
    """rows: dicts with founder fields + startup fields under key 'startup'."""
    ranked = []
    for r in rows:
        score, reasons, facts = score_founder(user, r, r["startup"])
        ranked.append({**r, "score": score, "reasons": reasons, "facts": facts})
    ranked.sort(key=lambda x: x["score"], reverse=True)
    return ranked[:top_n]
