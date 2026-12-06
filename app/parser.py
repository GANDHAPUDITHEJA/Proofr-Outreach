"""CV -> structured facts. Deterministic (regex + keyword lists); no model needed.
Only extracts things it can literally find in the text, so downstream emails stay truthful."""
import io, re
from app.normalize import ALIASES, canonical

CITIES = ["Bengaluru", "Bangalore", "Mumbai", "Delhi", "New Delhi", "Gurugram", "Gurgaon", "Noida",
          "Hyderabad", "Chennai", "Pune", "Kolkata", "Ahmedabad", "Jaipur", "Kochi"]
SKILLS = ["python", "java", "javascript", "typescript", "react", "node", "sql", "machine learning",
          "data analysis", "product", "marketing", "sales", "growth", "operations", "design",
          "finance", "engineering", "fastapi", "django", "aws", "docker", "figma", "seo"]
SECTORS = ["fintech", "edtech", "healthtech", "e-commerce", "quick commerce", "saas", "ai",
           "logistics", "consumer", "gaming", "climate", "agritech", "hr tech", "payments"]
COMPANIES = ["Flipkart", "Amazon", "Google", "Microsoft", "Swiggy", "Zomato", "Razorpay", "Paytm",
             "PhonePe", "Ola", "Myntra", "FreeCharge", "Goldman Sachs", "McKinsey", "BCG",
             "Infosys", "TCS", "Wipro", "Deloitte", "Walmart", "Uber", "Meta"]

def extract_text(file_bytes: bytes) -> str:
    from pypdf import PdfReader
    return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(file_bytes)).pages)

def _has(text_l, term):  # whole-word match
    return re.search(rf"(?<![a-z0-9]){re.escape(term.lower())}(?![a-z0-9])", text_l) is not None

def parse_cv(text: str, extra_companies=()) -> dict:
    t = re.sub(r"\s+", " ", re.sub(r"[,()|/:;]", " ", text.lower()))
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    # Name heuristic: first non-empty line that looks like a name (2-4 alphabetic words)
    name = next((l.strip() for l in text.splitlines()
                 if re.fullmatch(r"[A-Za-z][A-Za-z.'-]+( [A-Za-z][A-Za-z.'-]+){1,3}", l.strip())), "")

    education = []
    for canon, aliases in ALIASES.items():
        if any(_has(t, a) for a in [canon] + aliases if len(a) > 4):
            education.append(canon.upper() if canon.startswith(("iit", "iim", "nit", "bits")) else canon.title())
    # tidy 'IIT BOMBAY' -> 'IIT Bombay'
    education = [re.sub(r"^(IIT|IIM|NIT|BITS) (\w+)", lambda m: f"{m[1]} {m[2].title()}", e) for e in education]

    companies = [c for c in list(COMPANIES) + list(extra_companies) if _has(t, c)]
    skills = [s for s in SKILLS if _has(t, s)]
    interests = [s for s in SECTORS if _has(t, s)]
    city = next((c for c in CITIES if _has(t, c)), "")
    if city == "Bangalore":
        city = "Bengaluru"
    return {"name": name, "email": email.group(0) if email else "", "city": city,
            "education": sorted(set(education)), "companies": sorted(set(companies)),
            "skills": skills, "interests": interests}
