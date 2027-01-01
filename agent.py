
import os
import re
import json
import time
import random
import urllib.request
import urllib.error

from pathlib import Path

from common import (
    run_date, similarity, video_plan,
    STICK_ACTIONS, STICK_PLACES, STICK_MOODS,
)


# ==================================================
# CONFIGURATION
# ==================================================

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

MODEL_LIST = os.getenv(
    "GEMINI_MODELS",
    os.getenv(
        "GEMINI_MODEL",
        "gemini-3.5-flash-lite,gemini-3.8-flash"
    )
)

MODELS = list(dict.fromkeys(
    model.strip()
    for model in MODEL_LIST.split(",")
    if model.strip()
))

CHANNEL_NICHE = os.getenv("CHANNEL_NICHE", "").strip() or (
    "psychology, self-improvement and motivation"
)

MAX_MODEL_RETRIES = 3
MAX_REPAIR_ATTEMPTS = 4
MAX_OUTPUT_TOKENS = 32000
REQUEST_TIMEOUT = 240

if not MODELS:
    raise RuntimeError("No Gemini models configured")


# ==================================================
# HELPERS
# ==================================================

def get_today():
    return run_date()


def clean_text(value, limit=30000):
    if not isinstance(value, str):
        return ""

    return re.sub(
        r"\s+",
        " ",
        value
    ).strip()[:limit]


def safe_list(value):
    if isinstance(value, list):
        return value

    if isinstance(value, dict):
        return list(value.values())

    return []


def retry_delay(attempt):
    delays = [10, 25, 45]
    return delays[min(attempt, 2)] + random.uniform(0, 3)


def normalized_text(value):
    return re.sub(
        r"\s+",
        " ",
        str(value or "")
    ).strip()


def word_count(value):
    return len(
        re.findall(r"\S+", str(value or ""))
    )


# ==================================================
# GEMINI API
# ==================================================

def call_gemini(prompt, temperature=0.5, models=None):

    if not API_KEY:
        raise RuntimeError("GEMINI_API_KEY is missing")

    payload = {
        "contents": [{
            "parts": [{
                "text": prompt
            }]
        }],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
            "maxOutputTokens": MAX_OUTPUT_TOKENS
        }
    }

    request_data = json.dumps(
        payload,
        ensure_ascii=False
    ).encode("utf-8")

    last_error = None

    for model in models or MODELS:

        url = (
            "https://generativelanguage.googleapis.com/"
            "v1beta/models/"
            + model
            + ":generateContent"
        )

        print("\n================================")
        print("Trying Gemini:", model)
        print("================================")

        for attempt in range(MAX_MODEL_RETRIES):

            request = urllib.request.Request(
                url,
                data=request_data,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": API_KEY
                },
                method="POST"
            )

            try:

                with urllib.request.urlopen(
                    request,
                    timeout=REQUEST_TIMEOUT
                ) as response:

                    result = json.loads(
                        response.read().decode("utf-8")
                    )

                candidates = result.get("candidates", [])

                if not candidates:
                    raise RuntimeError(
                        "Gemini returned no candidates."
                    )

                candidate = candidates[0]

                finish_reason = candidate.get(
                    "finishReason", ""
                )

                if finish_reason == "MAX_TOKENS":
                    raise RuntimeError(
                        "Gemini output was truncated."
                    )

                if finish_reason not in ("", "STOP"):
                    raise RuntimeError(
                        "Gemini finish reason: "
                        + str(finish_reason)
                    )

                parts = candidate.get(
                    "content", {}
                ).get("parts", [])

                answer = "".join(
                    part.get("text", "")
                    for part in parts
                    if isinstance(part, dict)
                ).strip()

                if not answer:
                    raise RuntimeError(
                        "Gemini returned empty text."
                    )

                print("Gemini success:", model)
                return answer

            except urllib.error.HTTPError as error:

                details = error.read().decode(
                    "utf-8",
                    errors="replace"
                )

                last_error = RuntimeError(
                    f"HTTP {error.code}: {details[:700]}"
                )

                print(str(last_error))

                if error.code in (400, 401, 403):
                    break

                if error.code not in (
                    404, 408, 429,
                    500, 502, 503, 504
                ):
                    break

            except (
                urllib.error.URLError,
                TimeoutError,
                RuntimeError,
                json.JSONDecodeError
            ) as error:

                last_error = error

                print(
                    "Gemini error:",
                    str(error)[:500]
                )

            if attempt < MAX_MODEL_RETRIES - 1:
                time.sleep(retry_delay(attempt))

    raise RuntimeError(
        "All Gemini models failed: "
        + str(last_error)
    )


# ==================================================
# JSON PARSER
# ==================================================

def parse_json(raw):

    if not isinstance(raw, str):
        raise ValueError(
            "Gemini response is not text."
        )

    raw = raw.strip()

    raw = re.sub(
        r"^```(?:json)?\s*",
        "",
        raw,
        flags=re.IGNORECASE
    )

    raw = re.sub(
        r"\s*```$",
        "",
        raw
    )

    try:
        data = json.loads(raw)

        if isinstance(data, dict):
            return data

    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()

    for index, character in enumerate(raw):

        if character != "{":
            continue

        try:
            data, _ = decoder.raw_decode(
                raw[index:]
            )

            if isinstance(data, dict):
                return data

        except json.JSONDecodeError:
            continue

    raise ValueError(
        "No valid JSON object found."
    )


# ==================================================
# TREND RESEARCH
# ==================================================

def load_trend_context():

    today = get_today()

    filename = os.path.join(
        "output",
        f"trend_research_{today}.json"
    )

    if not os.path.isfile(filename):

        return """
TREND STATUS:
No verified trend report is available.

Use evergreen topics where appropriate.
Do not claim that a topic is currently trending.
Never invent search volume, views or popularity.
"""

    try:

        with open(
            filename,
            "r",
            encoding="utf-8"
        ) as file:

            report = json.load(file)

        if not isinstance(report, dict):
            raise ValueError("Invalid trend report.")

        lines = [
            "TODAY'S RESEARCH DATA",
            "Date: " + str(report.get("date", today)),
            "",
            "RESEARCH RULES:",
            "- Treat trends as research signals.",
            "- Google traffic is not YouTube search volume.",
            "- Views are observations, not guarantees.",
            "- Never invent CTR or retention.",
            "- Never copy titles or scripts.",
            "",
            "CATEGORY PERFORMANCE:"
        ]

        summary = report.get(
            "category_summary",
            {}
        )

        if isinstance(summary, dict):

            for category, details in summary.items():

                lines.append(
                    "\nCategory: " + str(category)
                )

                if isinstance(details, dict):

                    for key in (
                        "videos_analyzed",
                        "average_views_per_day",
                        "avg_views_per_day",
                        "total_views",
                        "score",
                        "momentum",
                        "best_video_title"
                    ):

                        value = details.get(key)

                        if value not in (None, ""):
                            lines.append(
                                f"{key}: {value}"
                            )

        lines.append("\nLIVE GOOGLE TRENDS:")

        trends = safe_list(
            report.get("live_google_trends", [])
        )

        for trend in trends[:15]:

            if isinstance(trend, str):
                lines.append("- " + trend)
                continue

            if not isinstance(trend, dict):
                continue

            topic = trend.get(
                "topic",
                trend.get(
                    "title",
                    trend.get("query", "")
                )
            )

            if topic:
                lines.append("Topic: " + str(topic))

            lines.append(
                "Google traffic: "
                + str(
                    trend.get(
                        "google_trend_traffic",
                        trend.get("traffic", "Not available")
                    )
                )
            )

            for video in safe_list(
                trend.get(
                    "youtube_videos",
                    trend.get("videos", [])
                )
            )[:3]:

                if not isinstance(video, dict):
                    continue

                for key in (
                    "title",
                    "views",
                    "views_per_day"
                ):

                    if video.get(key) not in (None, ""):
                        lines.append(
                            f"{key}: {video[key]}"
                        )

        lines.append("\nCATEGORY CANDIDATES:")

        candidates = report.get(
            "category_candidates",
            {}
        )

        if isinstance(candidates, dict):

            for category, items in candidates.items():

                lines.append(
                    "\nCategory: " + str(category)
                )

                for item in safe_list(items)[:5]:

                    if isinstance(item, dict):
                        lines.append(
                            "Title: "
                            + str(item.get("title", ""))
                        )

                        lines.append(
                            "Views: "
                            + str(item.get("views", ""))
                        )

        lines.extend([
            "",
            "TOPIC SELECTION:",
            "- Compare available categories.",
            "- Prefer evidence over assumptions.",
            "- Avoid selecting all videos from one category.",
            "- Avoid unrelated trends.",
            "- Find unanswered audience questions.",
            "- Create an original angle."
        ])

        print("Trend research loaded:", filename)

        return "\n".join(lines)

    except Exception as error:

        print(
            "Trend report could not be read:",
            str(error)[:300]
        )

        return """
Trend report unavailable.
Use evergreen topics.
Do not claim unverified trends.
"""


# ==================================================
# STRICT SCRIPT / SCENE MATCHING
# ==================================================

def validate_exact_scene_narration(script, scenes):

    narration_parts = []

    for scene in scenes:

        narration_parts.append(
            str(scene.get("narration", "")).strip()
        )

    combined = " ".join(narration_parts)

    if normalized_text(combined) != normalized_text(script):

        raise ValueError(
            "Scene narration does not exactly match "
            "the complete original script. "
            "Do not paraphrase, omit or add words."
        )

    return True


# ==================================================
# CONTENT VALIDATION
# ==================================================

def prepare_short(video):
    """Fill the fields a stickman Short does not ask the model for."""
    video["animation"] = "stickman"
    video["visual_style"] = "2d stickman animation"
    video.setdefault("character_design", "Original stickman with an orange scarf")
    video.setdefault("environment_design", "Flat 2D backgrounds")
    video.setdefault("thumbnail_concept", "Stickman from the video with a short title")
    video.setdefault("claims_to_verify", [])

    for scene in video.get("scene_plan") or []:
        if not isinstance(scene, dict):
            continue
        scene["action"] = clean_text(scene.get("action")).lower()
        scene["place"] = clean_text(scene.get("place")).lower()
        scene["mood"] = clean_text(scene.get("mood")).lower()
        scene.setdefault("sound_effect", "silence")
        scene["on_screen_text"] = ""


def validate_short_scenes(video_number, scenes):
    previous = None

    for scene_number, scene in enumerate(scenes, start=1):
        where = f"Video {video_number}, scene {scene_number}"

        if not isinstance(scene, dict):
            raise ValueError(f"{where} is invalid.")

        if word_count(scene.get("narration")) < 3:
            raise ValueError(f"{where}: narration is too short.")

        for field, allowed in (
            ("action", STICK_ACTIONS),
            ("place", STICK_PLACES),
            ("mood", STICK_MOODS),
        ):
            if scene.get(field) not in allowed:
                raise ValueError(
                    f"{where}: {field} must be one of {', '.join(allowed)}."
                )

        if scene["action"] == previous:
            raise ValueError(
                f"{where}: do not use the same action twice in a row."
            )
        previous = scene["action"]


# ==================================================
# FIX SMALL FORMAT SLIPS IN CODE
# ==================================================

def find_videos(data):
    """The model sometimes returns one video in a slightly different wrapper."""
    videos = data.get("videos", data.get("video"))
    if isinstance(videos, dict):
        videos = [videos] if "scene_plan" in videos else list(videos.values())
    return videos


def fix_short_scene(scene, previous):
    action = clean_text(scene.get("action")).lower()
    if action not in STICK_ACTIONS or action == previous:
        action = "think" if previous != "think" else "walk"
    scene["action"] = action
    if clean_text(scene.get("place")).lower() not in STICK_PLACES:
        scene["place"] = "room"
    if clean_text(scene.get("mood")).lower() not in STICK_MOODS:
        scene["mood"] = "neutral"
    return action


def normalize(data, kind):
    """Shape one response into {"videos": [video]} before it is validated."""
    if "videos" not in data and ("scene_plan" in data or "type" in data):
        data = {"videos": [data]}  # a bare video object: wrap it
    videos = find_videos(data)
    if not isinstance(videos, list):
        return data
    videos = [v for v in videos if isinstance(v, dict)]
    videos = [v for v in videos if v.get("type") == kind] or videos
    data["videos"] = videos = videos[:1]

    for video in videos:
        video["type"] = kind
        scenes = video.get("scene_plan")
        if not isinstance(scenes, list):
            continue
        scenes = video["scene_plan"] = [s for s in scenes if isinstance(s, dict)]
        # The script is built from the scenes, so the two can never disagree.
        video["script"] = " ".join(
            str(s.get("narration", "")).strip() for s in scenes
        ).strip()

        previous = None
        for scene in scenes:
            if kind == "short":
                previous = fix_short_scene(scene, previous)
                continue
            for field, default in (
                ("camera", "medium shot, slow push in"),
                ("sound_effect", "silence"),
                ("mood", "calm"),
            ):
                if word_count(scene.get(field)) < (2 if field == "camera" else 1):
                    scene[field] = default
            if word_count(scene.get("action")) < 3:
                scene["action"] = "natural everyday movement in the scene"
            if word_count(scene.get("visual")) < 7:
                scene["visual"] = (
                    clean_text(scene.get("visual")) + " "
                    + clean_text(scene.get("stock_query"))
                    + ", real everyday setting, clear daylight"
                ).strip()

        title = clean_text(video.get("title"))[:100]
        video["title"] = title
        video.setdefault("hook", clean_text(scenes[0].get("narration")) if scenes else "")
        video.setdefault("category", "psychology")
        video.setdefault("topic", title)
        video.setdefault("description", title)
        for field in ("hashtags", "claims_to_verify"):
            if not isinstance(video.get(field), list):
                video[field] = []
        if kind == "long":  # Shorts get their stickman defaults later
            for field in ("character_design", "environment_design", "thumbnail_concept"):
                video.setdefault(field, "Simple and clear")
            video.setdefault("visual_style", "cinematic documentary")

        text = clean_text(video.get("thumbnail_text")).replace("#", "") or title
        video["thumbnail_text"] = " ".join(text.split()[:6])
        options = video.get("title_options")
        if not isinstance(options, list) or len(options) < 2:
            video["title_options"] = [title, video["thumbnail_text"]]
        if kind == "long":
            chapters = video.get("chapter_titles")
            chapters = list(chapters) if isinstance(chapters, list) else []
            for scene in scenes[len(chapters):]:
                chapters.append(" ".join(str(scene.get("narration", "")).split()[:4]))
            video["chapter_titles"] = chapters[:len(scenes)]

    return data


def validate_content(data, plan=("short", "long")):

    if not isinstance(data, dict):
        raise ValueError(
            "Output must be a JSON object."
        )

    videos = data.get("videos")

    if not isinstance(videos, list):
        raise ValueError(
            "videos must be a list."
        )

    if len(videos) != len(plan):
        raise ValueError(
            f"Exactly {len(plan)} video(s) are required: {', '.join(plan)}."
        )

    shorts = [
        item for item in videos
        if isinstance(item, dict)
        and item.get("type") == "short"
    ]

    longs = [
        item for item in videos
        if isinstance(item, dict)
        and item.get("type") == "long"
    ]

    if len(shorts) != plan.count("short") or len(longs) != plan.count("long"):
        raise ValueError(
            f"Expected video types: {', '.join(plan)}."
        )

    for video in shorts:
        prepare_short(video)

    required_video_fields = [
        "type",
        "topic",
        "category",
        "title",
        "hook",
        "script",
        "visual_style",
        "character_design",
        "environment_design",
        "description",
        "thumbnail_concept"
    ]

    required_scene_fields = [
        "narration",
        "visual",
        "action",
        "camera",
        "sound_effect",
        "mood",
        "stock_query"
    ]

    for video_number, video in enumerate(
        videos,
        start=1
    ):

        if not isinstance(video, dict):
            raise ValueError(
                f"Video {video_number} is not an object."
            )

        for field in required_video_fields:

            if not clean_text(video.get(field)):
                raise ValueError(
                    f"Video {video_number}: missing {field}."
                )

        if video.get("type") not in ("short", "long"):
            raise ValueError(
                "Invalid video type."
            )

        if not isinstance(video.get("hashtags"), list):
            raise ValueError(
                "hashtags must be a list."
            )

        if not isinstance(
            video.get("claims_to_verify"),
            list
        ):
            raise ValueError(
                "claims_to_verify must be a list."
            )

        script = video["script"].strip()
        words = word_count(script)

        scenes = video.get("scene_plan")

        if not isinstance(scenes, list):
            raise ValueError(
                "scene_plan must be a list."
            )

        if video["type"] == "short":

            if not 5 <= len(scenes) <= 8:
                raise ValueError(
                    f"Short requires 5-8 scenes; got {len(scenes)}. Write exactly 6."
                )

            if not 55 <= words <= 115:
                raise ValueError(
                    f"Short script must contain 65-105 words; got {words}. "
                    "Write 6 scenes of 12-15 words each."
                )

            validate_short_scenes(video_number, scenes)
            validate_exact_scene_narration(script, scenes)
            continue

        else:

            if not 8 <= len(scenes) <= 12:
                raise ValueError(
                    f"Long requires 8-12 scenes; got {len(scenes)}. Write exactly 10."
                )

            if not 350 <= words <= 900:
                raise ValueError(
                    f"Long script must contain 350-900 words; got {words}. "
                    "Write 10 scenes of 45-55 words each."
                )

        for scene_number, scene in enumerate(
            scenes,
            start=1
        ):

            if not isinstance(scene, dict):
                raise ValueError(
                    f"Video {video_number}, scene "
                    f"{scene_number} is invalid."
                )

            for field in required_scene_fields:

                if not clean_text(scene.get(field)):
                    raise ValueError(
                        f"Video {video_number}, scene "
                        f"{scene_number}: missing {field}."
                    )

            # Stops filler being dumped into the last scenes.
            if video["type"] == "long" and word_count(scene["narration"]) > 85:
                raise ValueError(
                    f"Long scene {scene_number} has {word_count(scene['narration'])} words. "
                    "Keep every scene at 45-55 words."
                )

            if word_count(scene["narration"]) < 3:
                raise ValueError(
                    f"Scene {scene_number} narration is too short."
                )

            if word_count(scene["visual"]) < 7:
                raise ValueError(
                    f"Scene {scene_number} visual is too vague."
                )

            if word_count(scene["action"]) < 3:
                raise ValueError(
                    f"Scene {scene_number} action is too vague."
                )

            if word_count(scene["camera"]) < 2:
                raise ValueError(
                    f"Scene {scene_number} camera direction is missing."
                )

            # No visible text in the video.
            scene["on_screen_text"] = ""

        # Strict: no automatic narration redistribution.
        validate_exact_scene_narration(
            script,
            scenes
        )

    return True


# ==================================================
# ORIGINALITY: no repeats, no copied competitor titles
# ==================================================

def previous_videos(today, folder="output", limit=30):
    found = []
    for path in sorted(Path(folder).glob("content_*.json"), reverse=True):
        if path.stem.split("_", 1)[1] >= today:
            continue
        try:
            videos = json.loads(path.read_text(encoding="utf-8"))["videos"]
            found.extend(v for v in videos if isinstance(v, dict))
        except Exception:
            continue
        if len(found) >= limit:
            break
    return found[:limit]


def observed_titles(today, folder="output"):
    path = Path(folder) / f"trend_research_{today}.json"
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []

    titles = []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("title", "best_video_title") and isinstance(value, str):
                    titles.append(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(report)
    return titles


def validate_originality(data, history, competitor_titles):
    videos = data["videos"]

    for index, video in enumerate(videos):
        for title in competitor_titles:
            if similarity(video["title"], title) >= 0.6:
                raise ValueError(
                    f"Title copies an existing YouTube video: {video['title']!r}. "
                    "Write an original title and angle."
                )

        for old in list(history) + videos[:index]:
            if (similarity(video["topic"], old.get("topic")) >= 0.6
                    or similarity(video["script"], old.get("script")) >= 0.5):
                raise ValueError(
                    f"Topic was already used: {video['topic']!r}. Pick a new topic."
                )

    return True


def validate_seo(data):
    for number, video in enumerate(data["videos"], start=1):
        text = clean_text(video.get("thumbnail_text"))
        if not text or word_count(text) > 6 or "#" in text:
            raise ValueError(
                f"Video {number}: thumbnail_text must be 1-6 words, no hashtags."
            )
        if len(video["title"]) > 100:
            raise ValueError(f"Video {number}: title exceeds 100 characters.")
        if video["type"] == "long" and (
            len(video.get("chapter_titles") or []) != len(video["scene_plan"])
        ):
            raise ValueError(
                f"Video {number}: give exactly one chapter_title per scene."
            )
        options = video.get("title_options")
        if not isinstance(options, list) or len(options) < 2:
            raise ValueError(f"Video {number}: give at least 2 title_options.")
    return True


# ==================================================
# AI DIRECTOR PROMPT
# ==================================================

SHORT_RULES = """
SHORT (one video): an animated motivation story told with a stickman.
- Exactly 6 scenes, each 12-15 words of narration (about 30-45 seconds).
- The first sentence must stop the viewer: a sharp question or surprising truth.
- One hero, one small story: problem, turning point, action, payoff.
- Speak to the viewer as "tum". Simple spoken Hindi or Hinglish.
- End with one clear line the viewer will remember.

Each SHORT scene picks an animation. Fields: narration, action, place, mood.

action is exactly one of:
{actions}

place is exactly one of: {places}
mood is exactly one of: {moods}

The action must show what that narration says.
Never use the same action in two scenes in a row.
"""

LONG_RULES = """
LONG (one video):
- A practical "How to ..." or "Why we ..." video on the channel niche.
- Exactly 10 scenes, each 45-55 words of narration (450-550 words in total).
  Count the words. Short scenes of one line are rejected.
- Say each idea once. No recap of earlier sentences, no "today we will discuss".
- Complete beginning, middle and ending.
- Meaningful final payoff.
- No filler.

For the LONG video, each scene visual must directly match its narration.
Visual, action and camera must be English and name the exact subject,
place, visible movement and framing. visual_style is "cinematic documentary".

LONG scene fields: narration, visual, action, camera, on_screen_text,
sound_effect, mood, and stock_query: 2-3 plain English words to search free
stock video, most important noun FIRST (for example "student studying desk").
Only things a camera has commonly filmed: no diagrams or imagined scenes.
"""

LONG_EXAMPLE = {
    "type": "long",
    "visual_style": "cinematic documentary",
    "character_design": "text",
    "environment_design": "text",
    "thumbnail_concept": "text",
    "chapter_titles": ["one short label per scene"],
    "scene_plan": [{
        "narration": "45-55 spoken words",
        "visual": "Specific English subject and environment",
        "action": "Specific visible movement",
        "camera": "Framing and camera movement",
        "on_screen_text": "",
        "sound_effect": "Suitable sound or silence",
        "mood": "text",
        "stock_query": "main noun first"
    }]
}


def build_prompt(today, plan=None):

    plan = plan or video_plan(today)
    has_long = "long" in plan
    actions = "\n".join(f"- {name}: {what}" for name, what in STICK_ACTIONS.items())
    long_rules = LONG_RULES if has_long else ""
    short_rules = SHORT_RULES.format(
        actions=actions,
        places=", ".join(STICK_PLACES),
        moods=", ".join(STICK_MOODS),
    ) if "short" in plan else ""
    long_example = (
        "\nFor the long video use the common fields above plus:\n"
        + json.dumps(LONG_EXAMPLE, indent=2)
    ) if has_long else ""
    total = " and ".join(
        "one Short" if kind == "short" else "one Long video" for kind in plan
    )
    example_scene = (
        '{"narration": "12-15 spoken words", "action": "phone", "place": "room", "mood": "sad"}'
        if "short" in plan else
        '{"narration": "45-55 spoken words", "visual": "...", "action": "...", "camera": "...", '
        '"on_screen_text": "", "sound_effect": "...", "mood": "...", "stock_query": "..."}'
    )

    return f"""
You are a professional YouTube creative director,
Hindi storyteller and animation director.

DATE: {today}

TARGET AUDIENCE:
Hindi and Hinglish viewers in India.

CHANNEL NICHE:
{CHANNEL_NICHE}

MISSION:
Create exactly {len(plan)} original video(s): {total}.
Avoid generic AI filler and copied content.

========================================
TOPIC SELECTION
========================================

Stay inside the channel niche. One clear, useful idea per video.
Use the research data at the end.
Never invent views, search volume, CTR or retention.
Do not claim a topic is trending without evidence.
Choose original angles. No medical, looks, height or hair advice.

========================================
VIDEO REQUIREMENTS
========================================

{short_rules}
{long_rules}
========================================
SCENE NARRATION
========================================

The scene narrations, read in order, are the whole spoken script. Write them
as one flowing story. Do not write a separate script field.

on_screen_text must always be an empty string.

========================================
STORYTELLING
========================================

- Begin with a strong hook.
- Avoid long introductions.
- Build curiosity honestly.
- Use meaningful scene changes.
- Resolve promises made in the opening.
- Avoid fake cliffhangers.
- End with a satisfying conclusion.

========================================
THUMBNAILS AND SEO
========================================

For each video create:

- Searchable title (under 100 characters), plus 3 title_options.
- thumbnail_text: 1-6 words, no emoji, no hashtags.
- keywords, tags, search_intent, target_audience, youtube_category,
  language, pinned_comment.
- chapter_titles: one short label per scene (Long video only).
- disclosure: say whether realistic synthetic media may need disclosure.
- Useful description.
- Relevant hashtags.
- One strong thumbnail concept.
- Clear focal subject.
- No misleading claims.

========================================
FACTUAL SAFETY
========================================

- Never present an invented story as a real event or real animal behaviour.
- List every factual statement in claims_to_verify; it is checked by a human.
- Do not exaggerate for drama (for example calling a plant poisonous).
- For machines and processes, name exactly which part does what.
- A popular metaphor is not a psychology theory; call it a metaphor.
- No fake statistics.
- No invented studies.
- No unsupported claims.
- No copied scripts.
- No unauthorized music.
- No impersonation.
- Add uncertain factual claims to claims_to_verify.
- Respect YouTube policies.
- Identify synthetic or altered content that may require disclosure.

========================================
OUTPUT FORMAT
========================================

Return valid JSON only.
No Markdown fences.
No explanation outside JSON.

Required structure (every video has all these common fields):

{{
  "date": "{today}",
  "recommended_niche": "text",
  "reason": "text",
  "videos": [
    {{
      "type": "{plan[0]}",
      "topic": "text",
      "category": "psychology",
      "title": "text",
      "hook": "text",
      "scene_plan": [
        {example_scene}
      ],
      "description": "text",
      "hashtags": ["tag1", "tag2"],
      "thumbnail_text": "short text",
      "title_options": ["title", "title", "title"],
      "keywords": ["keyword"],
      "tags": ["tag"],
      "search_intent": "text",
      "target_audience": "text",
      "youtube_category": "Education",
      "language": "hi",
      "pinned_comment": "text",
      "disclosure": "text",
      "claims_to_verify": []
    }}
  ]
}}
{long_example}

Return {total}. Follow all word and scene limits.
"""


# ==================================================
# REPAIR PROMPT
# ==================================================

def build_repair_prompt(prompt, response, error):

    return f"""{prompt}

========================================
YOUR PREVIOUS ANSWER WAS REJECTED
========================================

PROBLEM:
{error}

Return the complete corrected JSON in the same required structure
(a top-level "videos" list). Fix the problem; keep what was already good.

PREVIOUS ANSWER:
{response}
"""


# ==================================================
# GENERATION
# ==================================================

def generate_video(today, kind, trends, used, competitor_titles):
    """Write one video, asking again with the exact problem until it passes."""

    print("\nWriting the", kind, "video")

    prompt = (
        build_prompt(today, [kind])
        + "\n\n"
        + trends
        + "\n\nALREADY PRODUCED (do not repeat these topics):\n"
        + "\n".join("- " + str(v.get("topic", "")) for v in used)
    )

    # Long scripts need the stronger model; it is also tried after two rejections.
    stronger = MODELS[::-1]
    models = stronger if kind == "long" else MODELS

    response = call_gemini(prompt, temperature=0.55, models=models)
    last_error = None

    for attempt in range(MAX_REPAIR_ATTEMPTS + 1):

        print("\nValidation attempt:", attempt + 1)

        try:
            data = normalize(parse_json(response), kind)
            validate_content(data, [kind])
            validate_originality(data, used, competitor_titles)
            validate_seo(data)
            print("CONTENT VALIDATION SUCCESSFUL")
            return data

        except Exception as error:
            last_error = error
            print("Validation failed:", str(error))

        if attempt < MAX_REPAIR_ATTEMPTS:
            print("Requesting complete AI repair...")
            response = call_gemini(
                build_repair_prompt(prompt, response, last_error),
                temperature=0.3,
                models=stronger if attempt >= 1 else models,
            )

    raise RuntimeError(f"Could not write the {kind} video: {last_error}")


def generate_content():

    today = get_today()

    print("================================")
    print("AI CREATIVE DIRECTOR")
    print("================================")
    print("Date:", today)
    print("Models:", MODELS)

    existing = Path("output") / f"content_{today}.json"
    plan = video_plan(today)
    print("Plan:", ", ".join(plan))

    if existing.is_file() and os.getenv("FORCE_REGENERATE") != "1":
        saved = json.loads(existing.read_text(encoding="utf-8"))
        kinds = [v.get("type") for v in saved.get("videos", [])]
        shorts_animated = all(
            v.get("animation") == "stickman"
            for v in saved.get("videos", []) if v.get("type") == "short"
        )
        if sorted(kinds) == sorted(plan) and shorts_animated:
            print("Content for today already exists; not producing duplicates.")
            return saved
        print("Saved content does not match today's plan; writing new scripts.")

    history = previous_videos(today)
    competitor_titles = observed_titles(today)
    trends = load_trend_context()

    data = None
    videos = []

    for kind in plan:
        result = generate_video(
            today, kind, trends, history + videos, competitor_titles
        )
        videos.extend(result["videos"])
        data = data or result

    data["videos"] = videos

    data["date"] = today

    os.makedirs(
        "output",
        exist_ok=True
    )

    filename = (
        f"output/content_{today}.json"
    )

    temporary = filename + ".tmp"

    with open(
        temporary,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2
        )

    os.replace(
        temporary,
        filename
    )

    print("\n================================")
    print("AI STORYBOARD CREATED")
    print("================================")

    print(
        "Recommended niche:",
        data.get("recommended_niche")
    )

    print(
        "Reason:",
        data.get("reason")
    )

    for index, video in enumerate(
        data["videos"],
        start=1
    ):

        print("\nVIDEO:", index)
        print("Type:", video["type"])
        print("Title:", video["title"])
        print("Category:", video["category"])
        print("Style:", video["visual_style"])
        print("Words:", word_count(video["script"]))
        print("Scenes:", len(video["scene_plan"]))

        for scene_number, scene in enumerate(
            video["scene_plan"],
            start=1
        ):

            print(
                "SCENE",
                scene_number,
                "|",
                str(scene.get("visual") or scene.get("action"))[:150]
            )

    print("\nSaved:", filename)

    return data


# ==================================================
# MAIN
# ==================================================

if __name__ == "__main__":

    try:

        generate_content()

        print(
            "\nAI CONTENT GENERATION SUCCESSFUL"
        )

    except Exception as error:

        print(
            "\nCONTENT GENERATION FAILED:",
            str(error)
        )

        raise
