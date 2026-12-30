
import os
import json
import re
import time
import urllib.request
import urllib.error
from datetime import datetime
from zoneinfo import ZoneInfo

API_KEY = os.getenv("GEMINI_API_KEY")

MODEL_LIST = os.getenv(
    "GEMINI_MODELS",
    os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
)

MODELS = list(dict.fromkeys(
    x.strip() for x in MODEL_LIST.split(",") if x.strip()
))

MAX_REPAIR_ATTEMPTS = 3
MAX_OUTPUT_TOKENS = 16000

if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing")


def call_gemini(prompt, temperature=0.5):

    payload = {
        "contents": [
            {"parts": [{"text": prompt}]}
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
                headers={"Content-Type": "application/json"},
                method="POST"
            )

            try:

                with urllib.request.urlopen(
                    request,
                    timeout=180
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
                        "Gemini output was truncated: MAX_TOKENS"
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
                    details[:1000]
                )

                if error.code not in (
                    404, 429, 500, 502, 503, 504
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

                print("Gemini error:", error)

                if attempt < 2:
                    time.sleep([10, 20][attempt])

    raise RuntimeError(
        "All Gemini models failed: " + str(last_error)
    )


def parse_json(raw):

    raw = raw.strip()

    raw = re.sub(
        r"^```(?:json)?\s*",
        "",
        raw,
        flags=re.IGNORECASE
    )

    raw = re.sub(r"\s*```$", "", raw)

    try:
        return json.loads(raw)

    except json.JSONDecodeError:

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

    required_video_fields = (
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
    )

    for video in videos:

        for field in required_video_fields:

            if not isinstance(video.get(field), str) or not video[field].strip():
                raise ValueError(
                    "Missing or invalid video field: " + field
                )

        if not isinstance(video.get("hashtags"), list):
            raise ValueError("hashtags must be a list")

        if not isinstance(video.get("claims_to_verify"), list):
            raise ValueError("claims_to_verify must be a list")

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
                    "Short script is too short"
                )

        elif video["type"] == "long":
            if not 8 <= len(scenes) <= 12:
                raise ValueError(
                    "Long video needs 8-12 scenes"
                )

            if len(video["script"].split()) < 500:
                raise ValueError(
                    "Long video needs at least 500 words"
                )

        for scene in scenes:

            if not isinstance(scene, dict):
                raise ValueError("Every scene must be an object")

            required_scene_fields = (
                "narration",
                "visual",
                "action",
                "camera",
                "on_screen_text",
                "sound_effect",
                "mood"
            )

            for field in required_scene_fields:

                if not isinstance(scene.get(field), str) or not scene[field].strip():
                    raise ValueError(
                        "Scene is missing: " + field
                    )

    return True


def build_prompt():

    return """
You are an expert YouTube creative director,
animation director, storyteller and Hindi scriptwriter.

Create an original daily YouTube production package
for Hindi and Hinglish viewers.

Choose topics and categories yourself.
Do not use one fixed visual template for every video.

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

CREATE EXACTLY THREE VIDEOS:

1. Two Shorts.
   Each script approximately 70-110 words.

2. One Long video.
   Script approximately 650-900 words.
   It must never be shorter than 500 words.

FOR EVERY VIDEO INCLUDE:
type, topic, category, title, hook, script,
visual_style, character_design, environment_design,
scene_plan, description, hashtags,
thumbnail_concept, claims_to_verify.

SHORTS:
Create 4-6 scenes.

LONG VIDEO:
Create 8-12 scenes.

EVERY SCENE MUST CONTAIN:
- narration: exact narration segment.
- visual: detailed visible elements.
- action: actual movement or action.
- camera: camera movement or framing.
- on_screen_text: short readable text.
- sound_effect: suitable sound cue.
- mood: emotional atmosphere.

VISUAL DIRECTOR RULES:

HORROR:
Use suspense, shadows, fog, silhouettes,
dramatic reveals and carefully timed sound cues.

FUNNY:
Use expressive characters, reactions,
visual jokes and comic effects.

EDUCATIONAL:
Use diagrams, animated objects,
labels, examples and demonstrations.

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
Describe shapes, characters, expressions,
poses and movement clearly.

3D ANIMATION:
Describe depth, lighting, camera angle,
environment and object movement.

CHARACTER CONSISTENCY:
Recurring characters must maintain the same
name, appearance, clothing and colours.

SOUND DESIGN:
Use suitable sound effects such as whoosh,
impact, footsteps, ambience, wind, suspense riser,
comic pop, notification, transition or silence.

CONTENT QUALITY:
- Natural spoken Hindi/Hinglish.
- Strong opening hook.
- Clear story or explanation.
- No unnecessary repetition.
- Original scripts.
- No copied scripts.
- No fake statistics.
- No invented scientific studies.
- No unsupported claims.
- No false claims that a topic is trending.
- Do not imitate copyrighted characters.
- Mark current facts that need verification.

IMPORTANT:
Each scene narration must match the corresponding
part of the complete script.
Do not leave scenes with vague visual descriptions.
Return valid JSON only.
No Markdown fences.
No explanation outside JSON.

REQUIRED STRUCTURE:

{
  "date": "YYYY-MM-DD",
  "recommended_niche": "text",
  "reason": "text",
  "videos": [
    {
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
        {
          "narration": "text",
          "visual": "text",
          "action": "text",
          "camera": "text",
          "on_screen_text": "text",
          "sound_effect": "text",
          "mood": "text"
        }
      ],
      "description": "text",
      "hashtags": ["tag1", "tag2"],
      "thumbnail_concept": "text",
      "claims_to_verify": []
    }
  ]
}

Create exactly 2 Shorts and 1 Long video.
The Long video must have at least 500 words.
The Shorts should each have approximately 70-110 words.
Every video must have a complete scene plan.
"""


def build_repair_prompt(response, error):

    return f"""
The previous AI response failed validation.

VALIDATION ERROR:
{error}

REPAIR THE CONTENT.

Rules:
- Return one complete valid JSON object.
- Preserve useful original topics and scripts.
- Do not invent facts.
- Exactly 2 Shorts and 1 Long video.
- Each Short needs 4-6 scenes.
- Each Short script should have at least 50 words.
- Long video needs 8-12 scenes.
- Long script must contain at least 500 words.
- Every video needs all required video fields.
- Every scene needs all seven required scene fields.
- Scene narration must match the complete script.
- Do not shorten the Long script.
- Return JSON only, without Markdown fences.

PREVIOUS RESPONSE:
{response}
"""


def generate_content():

    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    print("Starting AI Director...")
    print("Available models:", MODELS)

    response = call_gemini(
        build_prompt(),
        temperature=0.65
    )

    data = None
    validated = False
    last_error = None

    for attempt in range(MAX_REPAIR_ATTEMPTS + 1):

        try:

            data = parse_json(response)

            validate_content(data)

            validated = True

            print("CONTENT VALIDATION SUCCESSFUL")
            break

        except Exception as error:

            last_error = error

            print(
                "Validation attempt",
                attempt + 1,
                "failed:",
                error
            )

            if attempt >= MAX_REPAIR_ATTEMPTS:
                break

            print("Requesting content repair...")

            repair_prompt = build_repair_prompt(
                response,
                error
            )

            response = call_gemini(
                repair_prompt,
                temperature=0.2
            )

    if not validated:
        raise RuntimeError(
            "AI content failed validation after "
            + str(MAX_REPAIR_ATTEMPTS)
            + " repair attempts. Last error: "
            + str(last_error)
        )

    data["date"] = today

    os.makedirs("output", exist_ok=True)

    filename = f"output/content_{today}.json"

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

    print("Date:", today)

    print(
        "Recommended niche:",
        data.get("recommended_niche")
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
            "| scenes:",
            len(video["scene_plan"]),
            "| words:",
            len(video["script"].split())
        )

    print("Saved:", filename)


if __name__ == "__main__":

    try:
        generate_content()

    except Exception as error:
        print("CONTENT GENERATION FAILED:", error)
        raise
