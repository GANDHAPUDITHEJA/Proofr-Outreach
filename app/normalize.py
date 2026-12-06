"""Canonicalise college/company names so 'Indian Institute of Technology, Bombay' == 'IIT Bombay'."""
import re

ALIASES = {
    "iit bombay": ["indian institute of technology bombay", "iit b", "iitb", "iit-bombay", "iit mumbai"],
    "iit delhi": ["indian institute of technology delhi", "iitd", "iit-delhi"],
    "iit madras": ["indian institute of technology madras", "iitm", "iit chennai"],
    "iit kanpur": ["indian institute of technology kanpur", "iitk"],
    "iit kharagpur": ["indian institute of technology kharagpur", "iitkgp"],
    "iit roorkee": ["indian institute of technology roorkee", "iitr"],
    "bits pilani": ["birla institute of technology and science", "bits", "bits-pilani"],
    "iim ahmedabad": ["indian institute of management ahmedabad", "iima"],
    "iim bangalore": ["indian institute of management bangalore", "iimb"],
    "nit trichy": ["national institute of technology tiruchirappalli", "nit tiruchirappalli"],
    "stanford university": ["stanford"],
    "ai": ["artificial intelligence"],
    "ml": ["machine learning"],
    "javascript": ["js"],
    "typescript": ["ts"],
}
_LOOKUP = {a: canon for canon, al in ALIASES.items() for a in al + [canon]}

def canonical(name: str) -> str:
    n = re.sub(r"[^a-z0-9 ]+", " ", str(name).lower())
    n = re.sub(r"\s+", " ", n).strip()
    return _LOOKUP.get(n, n)
