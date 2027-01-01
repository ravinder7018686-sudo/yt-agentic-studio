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


# ---------------------------------------------------------------
# Production plan: one stickman Short every day, a Long 3 days a week
# ---------------------------------------------------------------

def long_days():
    """Weekdays that also get a Long video (0=Mon). Default Mon, Wed, Fri."""
    value = os.getenv("LONG_DAYS", "0,2,4")
    return {int(part) for part in value.split(",") if part.strip()}


def video_plan(date):
    """The video types to produce on a given YYYY-MM-DD date."""
    weekday = datetime.strptime(date, "%Y-%m-%d").weekday()
    return ["short", "long"] if weekday in long_days() else ["short"]


def video_names(videos):
    """File names in content order: shorts first, then longs."""
    pairs = []
    for kind in ("short", "long"):
        matching = [v for v in videos if isinstance(v, dict) and v.get("type") == kind]
        pairs += [(f"{kind}_{n}", v) for n, v in enumerate(matching, start=1)]
    return pairs


# Animation actions drawn by src/Stickman.jsx (a test keeps the two in step)
STICK_ACTIONS = {
    "phone": "sitting and scrolling a phone, notifications flying",
    "sleep": "sleeping in bed",
    "wake": "alarm rings at sunrise, gets up and stretches",
    "walk": "walking forward",
    "run": "running hard",
    "sad": "sitting alone under a rain cloud",
    "think": "thinking, a question turns into a light bulb",
    "idea": "a big light bulb switches on above",
    "read": "sitting and reading a book",
    "work": "working at a desk on a laptop, progress blocks grow",
    "exercise": "lifting dumbbells",
    "climb": "climbing stairs up to a flag",
    "push": "pushing a huge boulder uphill",
    "fall": "walks, trips, falls, gets up and continues",
    "plant": "plants a seed, waters it, a plant grows",
    "compare": "looks at someone else on a podium, then refocuses",
    "crowd": "walks the opposite way to a crowd",
    "talk": "two people talking",
    "celebrate": "jumping with joy, confetti",
    "relax": "resting under a big tree",
}
STICK_PLACES = ["room", "study", "park", "city", "mountain"]
STICK_MOODS = ["sad", "neutral", "happy", "determined"]
