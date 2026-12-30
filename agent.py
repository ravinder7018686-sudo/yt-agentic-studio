
import os
import json
import re
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone


# ==========================================
# CONFIGURATION
# ==========================================

API_KEY = os.getenv("GEMINI_API_KEY")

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

MAX_REPAIR_ATTEMPTS = 3
MAX_OUTPUT_TOKENS = 16000

if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing")

if not MODELS:
    raise RuntimeError("No Gemini models configured")


# ==========================================
# GEMINI API
# ==========================================

def call_gemini(prompt, temperature=0.4):

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ],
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

        print("Trying model:", model)

        for attempt in range(3):

            request = urllib.request.Request(
                url,
                data=request_data,
                headers={
                    "Content-Type": "application/json"
                },
                method="POST"
            )

            try:

                with urllib.request.urlopen(
                    request,
                    timeout=240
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

                finish_reason = candidate.get(
                    "finishReason", ""
                )

                if finish_reason == "MAX_TOKENS":
                    raise RuntimeError(
                        "Gemini response was truncated by token limit"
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
                print("Response characters:", len(answer))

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
                    details[:1200]
                )

                if error.code not in (
                    400, 404, 408, 429,
                    500, 502, 503, 504
                ):
                    raise

                if attempt < 2:
                    time.sleep([10, 20][attempt])

            except (
                urllib.error.URLError,
                TimeoutError,
                RuntimeError
            ) as error:

                last_error = error

                print(
                    "Gemini request error:",
                    str(error)[:500]
                )

                if attempt < 2:
                    time.sleep([10, 20][attempt])

    raise RuntimeError(
        "All Gemini models failed: " + str(last_error)
    )


# ==========================================
# JSON PARSER
# ==========================================

def parse_json(raw):

    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Empty AI response")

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

    # First try complete JSON.
    try:
        return json.loads(raw)

    except json.JSONDecodeError:
        pass

    # Try finding a valid JSON object inside the response.
    decoder = json.JSONDecoder()

    for index, character in enumerate(raw):

        if character != "{":
            continue

        try:
            data, end = decoder.raw_decode(raw[index:])

            if isinstance(data, dict):
                return data

        except json.JSONDecodeError:
            continue

    raise ValueError(
        "Could not parse a complete valid JSON object"
    )


# ==========================================
# CONTENT VALIDATION
# ==========================================

def validate_content(data):

    if not isinstance(data, dict):
        raise ValueError("Output must be a JSON object")

    videos = data.get("videos")

    if not isinstance(videos, list):
        raise ValueError("videos must be a list")

    shorts = [
        video for video in videos
        if isinstance(video, dict)
        and video.get("type") == "short"
    ]

    longs = [
        video for video in videos
        if isinstance(video, dict)
        and video.get("type") == "long"
    ]

    if (
        len(videos) != 3
        or len(shorts) != 2
        or len(longs) != 1
    ):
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
        "hashtags",
        "thumbnail_concept",
        "claims_to_verify"
    ]

    required_scene_fields = [
        "narration",
        "visual",
        "action",
        "camera",
        "on_screen_text",
        "sound_effect",
        "mood"
    ]

    for video in videos:

        for field in required_video_fields:

            if field not in video:
                raise ValueError(
                    "Missing video field: " + field
                )

        for field in (
            "title",
            "script",
            "category",
            "visual_style",
            "topic"
        ):

            if (
                not isinstance(video.get(field), str)
                or not video[field].strip()
            ):
                raise ValueError(
                    "Invalid video field: " + field
                )

        if not isinstance(video["hashtags"], list):
            raise ValueError("hashtags must be a list")

        if not isinstance(video["claims_to_verify"], list):
            raise ValueError(
                "claims_to_verify must be a list"
            )

        scenes = video.get("scene_plan")

        if not isinstance(scenes, list):
            raise ValueError("scene_plan must be a list")

        if video["type"] == "short":

            if not 4 <= len(scenes) <= 6:
                raise ValueError(
                    "Short videos need 4-6 scenes"
                )

            if len(video["script"].split()) < 50:
                raise ValueError(
                    "Short script needs at least 50 words"
                )

        elif video["type"] == "long":

            if not 8 <= len(scenes) <= 12:
                raise ValueError(
                    "Long videos need 8-12 scenes"
                )

            word_count = len(video["script"].split())

            if word_count < 500:
                raise ValueError(
                    "Long video needs at least 500 words. "
                    "Current words: " + str(word_count)
                )

        for scene in scenes:

            if not isinstance(scene, dict):
                raise ValueError(
                    "Every scene must be a JSON object"
                )

            for field in required_scene_fields:

                if (
                    not isinstance(scene.get(field), str)
                    or not scene[field].strip()
                ):
                    raise ValueError(
                        "Scene is missing or has empty field: "
                        + field
                    )

    return True


# ==========================================
# AI DIRECTOR PROMPT
# ==========================================

def build_prompt(today):

    return f"""
You are an expert YouTube creative director,
animation director, storyteller and Hindi scriptwriter.

TODAY'S DATE: {today}

Create an original daily YouTube production package
for Hindi and Hinglish viewers.

Your task is to select interesting topics and create
complete scripts and scene-by-scene visual plans.

Do not use one fixed visual template for all videos.

First choose suitable topics and categories.
Then select the best visual style for each topic.

SUPPORTED CATEGORIES:

- Horror and mystery
- Funny and comedy
- Educational explainers
- Science and space
- Technology and AI
- Psychology and human behaviour
- History and mythology
- Interesting facts
- Documentary
- Motivation and life lessons
- Storytelling
- Current affairs and trending subjects
- Other suitable original topics

SUPPORTED VISUAL STYLES:

- 2D cartoon animation
- 2D motion graphics
- 3D animated scene
- 3D cinematic environment
- Infographic animation
- Whiteboard explainer
- Comic-book animation
- Documentary visual style
- Cinematic storytelling
- Horror atmosphere
- Funny character animation
- Mixed animation

Choose the visual style according to the topic.

IMPORTANT:
Do not claim that a topic is currently trending
unless you have reliable evidence.
Do not invent current news or statistics.

CREATE EXACTLY THREE VIDEOS:

VIDEO 1:
type = "short"

VIDEO 2:
type = "short"

VIDEO 3:
type = "long"

SHORT VIDEO REQUIREMENTS:

- Target 70-110 words per script.
- Minimum 50 words.
- 4-6 scenes.
- Strong opening hook.
- One clear central idea.
- Engaging ending.

LONG VIDEO REQUIREMENTS:

- Target 650-850 words.
- ABSOLUTE MINIMUM 500 WORDS.
- 8-12 scenes.
- Strong introduction.
- Detailed explanation or storytelling.
- Practical examples.
- Meaningful conclusion.

CRITICAL WORD COUNT RULE:

Before returning JSON, count the words in each script.

The Long video script MUST contain at least 500 words.
Prefer 650-850 words.

Never replace the Long script with a short summary.
Never return a Long script below 500 words.

FOR EVERY VIDEO INCLUDE:

- type
- topic
- category
- title
- hook
- script
- visual_style
- character_design
- environment_design
- scene_plan
- description
- hashtags
- thumbnail_concept
- claims_to_verify

SCENE PLAN:

Every scene must contain:

- narration: exact narration segment from the script.
- visual: detailed description of what viewers see.
- action: what the character, object or environment does.
- camera: camera movement or framing.
- on_screen_text: short readable text.
- sound_effect: suitable sound cue.
- mood: emotional atmosphere.

Scene narration must follow the script in the correct order.
Do not invent unrelated narration.

VISUAL DIRECTOR RULES:

HORROR:
Use suspense, shadows, fog, silhouettes,
dramatic reveals and atmospheric lighting.

FUNNY:
Use expressive characters, reactions,
visual jokes and comic timing.

EDUCATIONAL:
Use diagrams, animated objects,
labels, examples and visual demonstrations.

SCIENCE:
Use scientific illustrations,
space scenes, molecules, planets or experiments.

DOCUMENTARY:
Use cinematic environments,
maps, timelines and explanatory graphics.

STORYTELLING:
Maintain consistent character appearance,
clothing, colours and environment across scenes.

2D ANIMATION:
Describe characters, expressions,
poses and movement clearly.

3D ANIMATION:
Describe depth, lighting,
camera angle and object movement.

CHARACTER CONSISTENCY:

If a video has a recurring character,
give the character a consistent name,
appearance, clothing and colour scheme.

Do not randomly change character identity
between scenes.

SOUND DESIGN:

Select effects according to the scene:
whoosh, impact, footsteps, ambience,
wind, suspense riser, comic pop,
notification, transition or silence.

Do not place loud effects over narration.

CONTENT QUALITY:

- Natural spoken Hindi/Hinglish.
- Strong opening hook.
- Clear explanation or story.
- No unnecessary repetition.
- Original scripts.
- No copied scripts.
- No fake statistics.
- No invented scientific studies.
- No unsupported claims.
- No copyrighted character imitation.
- No copying another creator's video.

For uncertain facts, add them to claims_to_verify.

OUTPUT RULES:

Return valid JSON only.
No Markdown fences.
No explanation outside JSON.
Use valid JSON quotation marks.
Escape special characters correctly.
Do not leave trailing commas.
Do not truncate the output.

REQUIRED JSON STRUCTURE:

{{
  "date": "{today}",
  "recommended_niche": "text",
  "reason": "text",
  "videos": [
    {{
      "type": "short",
      "topic": "text",
      "category": "educational",
      "title": "text",
      "hook": "text",
      "script": "text",
      "visual_style": "2D motion graphics",
      "character_design": "text",
      "environment_design": "text",
      "scene_plan": [
        {{
          "narration": "text",
          "visual": "text",
          "action": "text",
          "camera": "text",
          "on_screen_text": "text",
          "sound_effect": "text",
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

Create exactly:
- Two short videos.
- One long video.
- 4-6 scenes in each Short.
- 8-12 scenes in the Long video.

The Long script must have at least 500 words.
"""


# ==========================================
# REPAIR PROMPT
# ==========================================

def build_repair_prompt(previous_response, error, today):

    return f"""
You are a professional JSON repair engine
and YouTube Hindi scriptwriter.

The previous AI response failed validation.

ERROR:
{str(error)}

TODAY:
{today}

YOUR TASK:

Rebuild and repair the previous response.

Return one complete valid JSON object.
Do not return markdown.
Do not explain anything.

STRICT REQUIREMENTS:

1. Exactly 3 videos.
2. Exactly 2 Shorts.
3. Exactly 1 Long video.
4. Each Short must have at least 50 words.
5. Prefer 70-110 words per Short.
6. The Long script MUST have at least 500 words.
7. Prefer 650-850 words for the Long script.
8. Long video must have 8-12 scenes.
9. Each Short must have 4-6 scenes.
10. Every video must contain all required fields.
11. Every scene must contain all required fields.
12. Preserve the original useful topics and facts.
13. Do not invent statistics or sources.
14. Do not shorten the Long script.
15. Count the Long script words before returning it.
16. Do not truncate JSON.
17. Use valid JSON escaping.
18. No trailing commas.

If the original Long script is below 500 words,
expand it with a detailed introduction,
explanation, examples, middle sections and conclusion.

If the original response is invalid JSON,
recover the useful information and rebuild
the entire JSON object.

Required video fields:

type, topic, category, title, hook, script,
visual_style, character_design, environment_design,
scene_plan, description, hashtags,
thumbnail_concept, claims_to_verify.

Required scene fields:

narration, visual, action, camera,
on_screen_text, sound_effect, mood.

The scene narration must follow the script.

REQUIRED OUTPUT STRUCTURE:

{{
  "date": "{today}",
  "recommended_niche": "text",
  "reason": "text",
  "videos": [
    {{
      "type": "short",
      "topic": "text",
      "category": "educational",
      "title": "text",
      "hook": "text",
      "script": "text",
      "visual_style": "2D motion graphics",
      "character_design": "text",
      "environment_design": "text",
      "scene_plan": [
        {{
          "narration": "text",
          "visual": "text",
          "action": "text",
          "camera": "text",
          "on_screen_text": "text",
          "sound_effect": "text",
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

PREVIOUS RESPONSE:

{previous_response[:45000]}
"""


# ==========================================
# GENERATE AND VALIDATE
# ==========================================

def generate_content():

    today = datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%d")

    print("================================")
    print("STARTING AI DIRECTOR")
    print("================================")

    print("Date:", today)
    print("Available models:", MODELS)

    prompt = build_prompt(today)

    response = call_gemini(
        prompt,
        temperature=0.45
    )

    data = None
    last_error = None

    # Initial response + up to 3 repairs.
    for attempt in range(MAX_REPAIR_ATTEMPTS + 1):

        try:

            data = parse_json(response)

            validate_content(data)

            print("CONTENT VALIDATION SUCCESSFUL")
            break

        except Exception as error:

            last_error = error

            print(
                "Content validation failed:",
                str(error)
            )

            if attempt >= MAX_REPAIR_ATTEMPTS:
                break

            print(
                "Requesting repair:",
                attempt + 1,
                "of",
                MAX_REPAIR_ATTEMPTS
            )

            repair_prompt = build_repair_prompt(
                response,
                error,
                today
            )

            response = call_gemini(
                repair_prompt,
                temperature=0.15
            )

    if data is None:

        raise RuntimeError(
            "AI failed to produce valid content after "
            + str(MAX_REPAIR_ATTEMPTS)
            + " repair attempts. Last error: "
            + str(last_error)
        )

    # Keep the actual current date.
    data["date"] = today

    # Ensure output folder exists.
    os.makedirs(
        "output",
        exist_ok=True
    )

    filename = (
        f"output/content_{today}.json"
    )

    with open(
        filename,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("--------------------------------")
    print("AI DIRECTOR STORYBOARD CREATED")
    print("--------------------------------")

    print(
        "Recommended niche:",
        data.get("recommended_niche", "Not specified")
    )

    for index, video in enumerate(
        data["videos"],
        start=1
    ):

        print(
            index,
            video["type"],
            "|",
            video["category"],
            "|",
            video["visual_style"],
            "| words:",
            len(video["script"].split()),
            "| scenes:",
            len(video["scene_plan"])
        )

    print("--------------------------------")
    print("Saved:", filename)
    print("ALL CONTENT VALIDATED")
    print("--------------------------------")


# ==========================================
# MAIN
# ==========================================

if __name__ == "__main__":

    try:

        generate_content()

    except Exception as error:

        print("CONTENT GENERATION FAILED:", error)

        raise
