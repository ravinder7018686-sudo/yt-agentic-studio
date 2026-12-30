
import os
import re
import json
import time
import urllib.request
import urllib.error

from datetime import datetime
from zoneinfo import ZoneInfo


# =========================================
# CONFIGURATION
# =========================================

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

MODEL_LIST = os.getenv(
    "GEMINI_MODELS",
    "gemini-3.5-flash-lite,gemini-3.8-flash"
)

MODELS = list(dict.fromkeys(
    model.strip()
    for model in MODEL_LIST.split(",")
    if model.strip()
))

MAX_REPAIR_ATTEMPTS = 3
MAX_OUTPUT_TOKENS = 16000
REQUEST_TIMEOUT = 180

if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing")


# =========================================
# GEMINI API
# =========================================

def call_gemini(prompt, temperature=0.5):

    payload = {
        "contents": [{
            "parts": [{"text": prompt}]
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

    for model in MODELS:

        url = (
            "https://generativelanguage.googleapis.com/"
            "v1beta/models/"
            + model
            + ":generateContent?key="
            + API_KEY
        )

        print("\nTrying Gemini model:", model)

        for attempt in range(3):

            request = urllib.request.Request(
                url,
                data=request_data,
                headers={"Content-Type": "application/json"},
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
                        "Gemini returned no candidates"
                    )

                candidate = candidates[0]

                if candidate.get("finishReason") == "MAX_TOKENS":
                    raise RuntimeError(
                        "Gemini output was truncated"
                    )

                parts = candidate.get(
                    "content", {}
                ).get("parts", [])

                answer = "".join(
                    part.get("text", "")
                    for part in parts
                ).strip()

                if not answer:
                    raise RuntimeError(
                        "Gemini returned empty text"
                    )

                print("Gemini success:", model)
                return answer

            except urllib.error.HTTPError as error:

                last_error = error

                details = error.read().decode(
                    "utf-8",
                    errors="replace"
                )

                print(
                    "Gemini HTTP error:",
                    error.code,
                    details[:700]
                )

                if error.code not in (
                    400, 401, 403, 404,
                    429, 500, 502, 503, 504
                ):
                    raise

                # Do not retry authentication or invalid requests.
                if error.code in (400, 401, 403):
                    break

                if attempt < 2:
                    wait = [10, 25][attempt]
                    print("Retrying after", wait, "seconds")
                    time.sleep(wait)

            except (
                urllib.error.URLError,
                TimeoutError,
                RuntimeError
            ) as error:

                last_error = error
                print("Gemini error:", str(error))

                if attempt < 2:
                    time.sleep([10, 25][attempt])

    raise RuntimeError(
        "All Gemini models failed: " + str(last_error)
    )


# =========================================
# JSON PARSER
# =========================================

def parse_json(raw):

    if not isinstance(raw, str):
        raise ValueError("Gemini response is not text")

    raw = raw.strip()

    raw = re.sub(
        r"^```(?:json)?\s*",
        "",
        raw,
        flags=re.IGNORECASE
    )

    raw = re.sub(r"\s*```$", "", raw)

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
            data, _ = decoder.raw_decode(raw[index:])

            if isinstance(data, dict):
                return data

        except json.JSONDecodeError:
            continue

    raise ValueError("Gemini did not return valid JSON")


# =========================================
# TREND RESEARCH
# =========================================

def safe_list(value):

    if isinstance(value, list):
        return value

    if isinstance(value, dict):
        return list(value.values())

    return []


def load_trend_context():

    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    filename = os.path.join(
        "output",
        f"trend_research_{today}.json"
    )

    if not os.path.exists(filename):

        print("No trend report. Using evergreen research.")

        return """
TREND DATA STATUS:
No verified trend report is available today.
Do not claim that any topic is currently trending.
Use evergreen topics when appropriate.
Never invent views, search volume or popularity.
"""

    try:

        with open(filename, "r", encoding="utf-8") as file:
            report = json.load(file)

        if not isinstance(report, dict):
            raise ValueError("Invalid trend report")

        lines = [
            "TODAY'S RESEARCH DATA",
            "Research date: " + str(report.get("date", today)),
            "",
            "Research rules:",
            "- Treat this data as research signals.",
            "- Google Trends traffic is not YouTube search volume.",
            "- Views are observations, not guarantees.",
            "- Do not invent CTR or retention.",
            "- Never copy titles or scripts.",
            ""
        ]

        summary = report.get("category_summary", {})

        lines.append("CATEGORY PERFORMANCE")

        if isinstance(summary, dict):

            for category, details in summary.items():

                lines.append("\nCategory: " + str(category))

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

                else:
                    lines.append(str(details))

        lines.extend([
            "",
            "LIVE GOOGLE TRENDS"
        ])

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
                trend.get("title", trend.get("query", ""))
            )

            if topic:
                lines.append("Topic: " + str(topic))

            traffic = trend.get(
                "google_trend_traffic",
                trend.get("traffic", "Not available")
            )

            lines.append("Google traffic: " + str(traffic))

            videos = safe_list(
                trend.get(
                    "youtube_videos",
                    trend.get("videos", [])
                )
            )

            for video in videos[:3]:

                if not isinstance(video, dict):
                    continue

                title = video.get("title", "")
                views = video.get("views", "")
                velocity = video.get("views_per_day", "")

                if title:
                    lines.append("Video: " + str(title))

                if views:
                    lines.append("Views: " + str(views))

                if velocity:
                    lines.append(
                        "Views per day: " + str(velocity)
                    )

        lines.extend([
            "",
            "CATEGORY CANDIDATES"
        ])

        candidates = report.get(
            "category_candidates", {}
        )

        if isinstance(candidates, dict):

            for category, items in candidates.items():

                lines.append("\nCategory: " + str(category))

                for item in safe_list(items)[:5]:

                    if isinstance(item, dict):
                        lines.append(
                            "Title: " + str(item.get("title", ""))
                        )
                        lines.append(
                            "Views: " + str(item.get("views", ""))
                        )

        lines.extend([
            "",
            "TOPIC SELECTION:",
            "- Compare available categories.",
            "- Prefer strong evidence over assumptions.",
            "- Do not select all videos from one category.",
            "- Avoid unrelated trends.",
            "- Use evergreen topics if trend evidence is weak.",
            "- Find unanswered audience questions.",
            "- Create an original angle."
        ])

        print("Trend research loaded:", filename)
        print("Live trends:", len(trends))

        return "\n".join(lines)

    except Exception as error:

        print("Trend report error:", str(error))

        return """
Trend report could not be read.
Use evergreen topics.
Do not claim unverified trends.
"""


# =========================================
# SCRIPT AND SCENE HELPERS
# =========================================

def split_script_into_scenes(script, count):

    words = str(script).split()

    if not words:
        return [""] * count

    segments = []

    for index in range(count):

        start = round(index * len(words) / count)
        end = round((index + 1) * len(words) / count)

        segments.append(
            " ".join(words[start:end])
        )

    return segments


def clean_text(value, limit=1200):

    if not isinstance(value, str):
        return ""

    return re.sub(
        r"\s+",
        " ",
        value
    ).strip()[:limit]


def normalize_scene_plans(data):

    if not isinstance(data, dict):
        return data

    videos = data.get("videos", [])

    if not isinstance(videos, list):
        return data

    for video in videos:

        if not isinstance(video, dict):
            continue

        video_type = video.get("type")

        if video_type == "short":
            target_count = 5

        elif video_type == "long":
            target_count = 10

        else:
            continue

        script = video.get("script", "")

        if not isinstance(script, str):
            continue

        original_scenes = video.get("scene_plan", [])

        if not isinstance(original_scenes, list):
            original_scenes = []

        old_scenes = [
            scene for scene in original_scenes
            if isinstance(scene, dict)
        ]

        narration_segments = split_script_into_scenes(
            script,
            target_count
        )

        rebuilt = []

        for index, narration in enumerate(narration_segments):

            if old_scenes:

                source_index = min(
                    int(index * len(old_scenes) / target_count),
                    len(old_scenes) - 1
                )

                scene = dict(old_scenes[source_index])

            else:
                scene = {}

            visual = clean_text(scene.get("visual"))
            action = clean_text(scene.get("action"))
            camera = clean_text(scene.get("camera"))
            sound = clean_text(scene.get("sound_effect"))
            mood = clean_text(scene.get("mood"))

            # Do not invent a specific subject when the AI omitted it.
            # The validator will reject weak scene descriptions.
            rebuilt.append({
                "narration": narration,
                "visual": visual,
                "action": action,
                "camera": camera,
                "on_screen_text": "",
                "sound_effect": sound,
                "mood": mood
            })

        video["scene_plan"] = rebuilt

    return data


# =========================================
# CONTENT VALIDATION
# =========================================

def validate_content(data):

    if not isinstance(data, dict):
        raise ValueError("Output must be a JSON object")

    videos = data.get("videos")

    if not isinstance(videos, list):
        raise ValueError("videos must be a list")

    shorts = [
        v for v in videos
        if isinstance(v, dict) and v.get("type") == "short"
    ]

    longs = [
        v for v in videos
        if isinstance(v, dict) and v.get("type") == "long"
    ]

    if len(videos) != 3 or len(shorts) != 2 or len(longs) != 1:
        raise ValueError(
            "Expected exactly 2 Shorts and 1 Long video"
        )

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
        "mood"
    ]

    for video in videos:

        if not isinstance(video, dict):
            raise ValueError("Each video must be an object")

        for field in required_video_fields:

            if not clean_text(video.get(field)):
                raise ValueError(
                    "Missing video field: " + field
                )

        if not isinstance(video.get("hashtags"), list):
            raise ValueError("hashtags must be a list")

        if not isinstance(video.get("claims_to_verify"), list):
            raise ValueError("claims_to_verify must be a list")

        script = video["script"]
        words = len(script.split())

        scenes = video.get("scene_plan")

        if not isinstance(scenes, list):
            raise ValueError("scene_plan must be a list")

        if video["type"] == "short":

            if not 4 <= len(scenes) <= 6:
                raise ValueError("Short needs 4-6 scenes")

            if words < 50:
                raise ValueError("Short script needs at least 50 words")

        elif video["type"] == "long":

            if not 8 <= len(scenes) <= 12:
                raise ValueError("Long needs 8-12 scenes")

            if words < 500:
                raise ValueError(
                    "Long script needs at least 500 words"
                )

        for index, scene in enumerate(scenes, start=1):

            if not isinstance(scene, dict):
                raise ValueError("Scene must be an object")

            for field in required_scene_fields:

                if not clean_text(scene.get(field)):
                    raise ValueError(
                        f"Scene {index} is missing: {field}"
                    )

            visual = scene["visual"].strip()

            if len(visual.split()) < 7:
                raise ValueError(
                    f"Scene {index} visual is too vague"
                )

            if len(scene["narration"].split()) < 3:
                raise ValueError(
                    f"Scene {index} narration is too short"
                )

    return True


# =========================================
# AI DIRECTOR PROMPT
# =========================================

def build_prompt(today):

    return f"""
You are a professional YouTube creative director,
Hindi storyteller, animation director, documentary
writer, visual researcher and audience-retention strategist.

DATE: {today}

TARGET AUDIENCE:
Hindi and Hinglish viewers in India.

MISSION:
Create three original, high-quality videos that have
a clear reason to be watched and a meaningful payoff.

Do not create generic AI filler.
Do not sacrifice quality just to fill a quota.

========================================
CONTENT CATEGORIES
========================================

Choose promising topics from:

- Horror and mystery
- Science and space
- Technology and AI
- Psychology and human behaviour
- History and forgotten stories
- Education and practical learning
- Business, money and careers
- Animals and nature
- Real-world documentaries
- Travel and culture
- Mythology and folklore
- Crime and investigation explainers
- Animation and original cartoon stories
- Entertainment and comedy
- Practical tutorials
- Current affairs explainers
- Interesting facts
- Motivation with practical value
- Other promising categories

Use the research data supplied at the end.

Do not claim a topic is trending without evidence.
Do not invent search volume, views or popularity.
A popular Google search is not automatically a good video idea.

========================================
EXACT VIDEO REQUIREMENTS
========================================

Create exactly:

1. Two Shorts.
2. One Long video.

SHORTS:
- Approximately 70-110 spoken words each.
- 4-6 scenes each.
- Strong opening.
- One clear idea.
- Quick storytelling.
- Satisfying ending.

LONG:
- Approximately 650-900 spoken words.
- Never fewer than 500 words.
- 8-12 scenes.
- Complete beginning, middle and ending.
- No unnecessary filler.
- A meaningful final payoff.

All narration must sound natural when spoken aloud.
Write in conversational Hindi or Hinglish.
Avoid textbook language and robotic sentences.

========================================
TREND AND ORIGINALITY
========================================

When research is available:

- Compare categories and topic momentum.
- Look for unanswered audience questions.
- Find a fresh angle.
- Study broad storytelling patterns.
- Prefer recent evidence over assumptions.
- Avoid repeating the same topic across all videos.

Never copy another creator's title, script, thumbnail,
unique character, or exact presentation.

High views do not prove CTR or retention.
Do not invent channel analytics.

========================================
ADVANCED VISUAL DIRECTOR
========================================

THIS IS THE MOST IMPORTANT PRODUCTION RULE.

Every scene must visually explain its own narration.

The visual description must start with the exact
primary subject, not with generic cinematic language.

BAD:
"Cinematic atmosphere with beautiful lighting."

BAD:
"Animated sports field."

GOOD:
"Cricket batsman standing on a cricket pitch,
wooden wickets behind him, red cricket ball
approaching the bat, green stadium outfield."

GOOD:
"Smartphone displaying an incoming fake police
video call, worried victim holding the phone,
small apartment interior, close-up of the screen."

GOOD:
"Red fox approaching a rabbit burrow,
wild rabbit beside the entrance, forest floor
covered with leaves and dry grass."

Each scene visual must include:

1. Exact primary subject.
2. Specific location or environment.
3. Visible action.
4. Important objects and details.
5. Useful framing or viewpoint.

Use specific searchable English descriptions.
The narration can be Hindi/Hinglish, but visual,
action and camera descriptions must be English.

Do not use vague descriptions.
Do not add unrelated keywords.
Do not use the topic name as a substitute for a real visual.

========================================
STRICT SUBJECT MATCHING
========================================

CRICKET:
Use cricket bat, cricket ball, wickets, cricket pitch,
batsman, bowler, fielder and cricket stadium.
Never replace cricket with football or soccer.

ANIMALS:
Name the exact animal species and behaviour.
A rabbit must not become a dog.
A fox must not become a wolf.

TECHNOLOGY:
Identify the actual device, software, screen or process.

HISTORY:
Identify the actual period, place, objects and people.
Do not invent archival footage.

SCIENCE:
Identify the actual planet, molecule, experiment,
scientific process or physical object.
Do not invent scientific facts.

CRIME EXPLAINERS:
Use relevant phones, documents, police stations,
cybercrime interfaces and other relevant objects.
Do not portray fictional footage as a real event.

BUSINESS:
Use relevant workplaces, products, charts and documents.
Do not invent company events or financial data.

TUTORIALS:
Show the actual software, device, interface or process.
Never invent software features.

HORROR:
Use original characters, specific locations, objects,
shadows, silhouettes and suspenseful movement.

ANIMATION:
Describe original characters, poses, expressions,
clothing, colours, shapes and physical movement.
Do not imitate copyrighted characters.

DOCUMENTARY:
Use relevant locations, maps, timelines and objects.
Do not pretend unrelated footage depicts real events.

========================================
SCENE STORYBOARD
========================================

Every scene must contain:

- narration: exact section of the complete script.
- visual: detailed, specific English visual description.
- action: exact visible movement.
- camera: framing or camera movement.
- on_screen_text: always an empty string.
- sound_effect: suitable sound cue or "silence".
- mood: appropriate emotional atmosphere.

The narration segments together must cover the complete script.

Each scene must have a different visual purpose.
Do not repeat the same visual in every scene.
Do not use generic filler visuals.

The visual must match the actual narration segment.
Do not select visuals just because one word overlaps.

If exact footage is unavailable, use an appropriate
original illustration, diagram, map or timeline concept.
Do not describe unrelated stock footage as an exact event.

========================================
VISUAL STYLE SELECTION
========================================

Choose the most suitable style for each topic:

- 2D cartoon animation
- 3D cartoon animation
- Original anime-inspired artwork
- 2D motion graphics
- 3D cinematic scenes
- Infographic animation
- Whiteboard explainer
- Comic-book animation
- Documentary visual style
- Cinematic storytelling
- Horror atmosphere
- Funny character animation
- Screen-recording tutorial
- Mixed animation and real footage

Choose the style based on the topic, not randomly.

Maintain recurring character appearance, clothing,
colours and environment throughout the video.

========================================
RETENTION AND STORYTELLING
========================================

- Start with a strong question, mystery, benefit or conflict.
- Avoid long introductions.
- Give viewers a reason to continue.
- Use meaningful scene changes.
- Keep narration clear and concise.
- Build curiosity honestly.
- Resolve every promise made in the opening.
- Avoid fake cliffhangers.
- Avoid repeating the same point.
- End with a satisfying conclusion.

========================================
THUMBNAIL AND SEO
========================================

For each video:

- Write a clear, searchable title.
- Write a useful description.
- Add relevant hashtags only.
- Create a thumbnail concept with one strong focal subject.
- Keep thumbnail concepts uncluttered.
- Avoid tiny text and unnecessary boxes.
- Make the thumbnail match the actual video promise.
- Never use misleading or fake shocking claims.

========================================
FACTUAL AND PLATFORM SAFETY
========================================

- Use original scripts and commentary.
- No copied scripts.
- No fake statistics.
- No invented studies.
- No unsupported claims.
- No misleading titles.
- No impersonation.
- No unauthorized copyrighted music.
- Do not imitate copyrighted characters.
- Add uncertain current facts to claims_to_verify.
- Respect privacy and YouTube policies.
- Identify synthetic or altered content that may require disclosure.
- Never hide a required platform disclosure.

========================================
OUTPUT FORMAT
========================================

Return valid JSON only.
No Markdown fences.
No explanation outside JSON.

Required structure:

{{
  "date": "{today}",
  "recommended_niche": "text",
  "reason": "text",
  "videos": [
    {{
      "type": "short",
      "topic": "text",
      "category": "education",
      "title": "text",
      "hook": "text",
      "script": "text",
      "visual_style": "2D motion graphics",
      "character_design": "text",
      "environment_design": "text",
      "scene_plan": [
        {{
          "narration": "exact spoken script segment",
          "visual": "Specific English subject and environment",
          "action": "Specific visible movement",
          "camera": "Framing and camera movement",
          "on_screen_text": "",
          "sound_effect": "Suitable sound or silence",
          "mood": "text"
        }}
      ],
      "description": "text",
      "hashtags": ["tag1", "tag2"],
      "thumbnail_concept": "text",
      "claims_to_verify": []
    }}
  ]
}}

Return exactly 2 Shorts and 1 Long.
Long script must contain at least 500 words.
Each Short must contain at least 50 words.
Every video must have all required fields.
Every scene must have all seven scene fields.
Do not leave any required field empty except on_screen_text.
Every visual must begin with a specific primary subject.
Every visual must directly match its narration.
"""


# =========================================
# REPAIR PROMPT
# =========================================

def build_repair_prompt(response, error):

    return f"""
The previous response failed validation.

VALIDATION ERROR:
{error}

Repair the complete JSON response.

STRICT REQUIREMENTS:

- Exactly 2 Shorts and 1 Long.
- Each Short must contain at least 50 words.
- Long must contain at least 500 words.
- Prefer 650-900 words for Long.
- Shorts need 4-6 scenes each.
- Long needs 8-12 scenes.
- Every required video field must be present.
- Every scene must contain all seven fields.
- on_screen_text must be an empty string.
- Narration segments must cover the complete script.
- Every visual must directly match its narration.
- Start each visual with its exact primary subject.
- Write visual, action and camera in English.
- Use specific objects, species, locations and actions.
- Do not replace cricket with football or soccer.
- Do not use unrelated stock-footage descriptions.
- Do not invent facts or statistics.
- Do not shorten the Long script.
- Preserve useful original ideas and scripts.
- Return valid JSON only.
- No Markdown fences.
- No explanation.

PREVIOUS RESPONSE:
{response}
"""


# =========================================
# CONTENT GENERATION
# =========================================

def generate_content():

    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    print("================================")
    print("STARTING AI CREATIVE DIRECTOR")
    print("================================")

    print("Date:", today)
    print("Models:", MODELS)

    prompt = (
        build_prompt(today)
        + "\n\n"
        + load_trend_context()
    )

    response = call_gemini(
        prompt,
        temperature=0.65
    )

    data = None
    validated = False
    last_error = None

    for attempt in range(MAX_REPAIR_ATTEMPTS + 1):

        print("\nValidation attempt:", attempt + 1)

        try:

            data = parse_json(response)

            data = normalize_scene_plans(data)

            validate_content(data)

            validated = True

            print("CONTENT VALIDATION SUCCESSFUL")
            break

        except Exception as error:

            last_error = error

            print("Validation failed:", str(error))

            if attempt >= MAX_REPAIR_ATTEMPTS:
                break

            print("Requesting AI content repair...")

            response = call_gemini(
                build_repair_prompt(response, error),
                temperature=0.2
            )

    if not validated:

        raise RuntimeError(
            "Content failed validation after repairs: "
            + str(last_error)
        )

    data["date"] = today

    os.makedirs("output", exist_ok=True)

    filename = f"output/content_{today}.json"

    with open(filename, "w", encoding="utf-8") as file:

        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("\n================================")
    print("AI STORYBOARD CREATED")
    print("================================")

    print("Recommended niche:", data.get("recommended_niche"))
    print("Reason:", data.get("reason"))

    for index, video in enumerate(data["videos"], start=1):

        print("\nVIDEO:", index)
        print("Type:", video["type"])
        print("Category:", video["category"])
        print("Title:", video["title"])
        print("Style:", video["visual_style"])
        print("Script words:", len(video["script"].split()))
        print("Scenes:", len(video["scene_plan"]))

        for scene_number, scene in enumerate(
            video["scene_plan"],
            start=1
        ):

            print(
                "SCENE",
                scene_number,
                "| VISUAL:",
                scene["visual"][:180]
            )

    print("\nSaved:", filename)

    return data


# =========================================
# MAIN
# =========================================

if __name__ == "__main__":

    try:

        generate_content()

        print("\nAI CONTENT GENERATION SUCCESSFUL")

    except Exception as error:

        print("\nCONTENT GENERATION FAILED:", str(error))
        raise
