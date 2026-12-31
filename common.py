"""Small helpers shared by the pipeline scripts."""
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo


def run_date():
    """One production date for the whole run (IST unless RUN_DATE is set)."""
    value = os.getenv("RUN_DATE", "").strip()
    if value:
        datetime.strptime(value, "%Y-%m-%d")
        return value
    return datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d")


def has_term(text, terms):
    """Whole-word match (plural allowed), so 'ai' never matches 'mumbai'."""
    text = str(text or "").lower()
    return any(
        re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?:s|es)?(?![a-z0-9])", text)
        for t in terms
    )


def word_set(text):
    """Words in any script (keeps Hindi vowel signs attached), without hashtags."""
    text = re.sub(r"#\S+", " ", str(text or "").lower())
    return {w for w in re.findall(r"[a-z0-9\u0900-\u0963\u0966-\u097f]+", text) if len(w) > 1}


def similarity(a, b):
    a, b = word_set(a), word_set(b)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
