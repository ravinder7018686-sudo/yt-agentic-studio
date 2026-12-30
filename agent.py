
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
    os.getenv(
        "GEMINI_MODEL",
        "gemini-3.8-flash,gemini-3.5-flash-lite"
    )
)

MODELS = list(dict.fromkeys(
    x.strip()
    for x in MODEL_LIST.split(",")
    if x.strip()
))

MAX_REPAIR_ATTEMPTS = 3
MAX_OUTPUT_TOKENS = 16000
REQUEST_TIMEOUT = 180

if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing")


# -----------------------------------------
# GEMINI API
# -----------------------------------------

def call_gemini(prompt, temperature=0.5):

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

        print("\nTrying Gemini model:", model)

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
                    timeout=REQUEST_TIMEOUT
                ) as response:

                    result = json.loads(
                        response.read().decode("utf-8")
                    )

                candidates = result.get(
                    "candidates",
                    []
                )

                if not candidates:
                    raise RuntimeError(
                        "Gemini returned no candidates"
                    )

                candidate = candidates[0]

                finish_reason = candidate.get(
                    "finishReason",
                    ""
                )

                if finish_reason == "MAX_TOKENS":
                    raise RuntimeError(
                        "Gemini output was truncated: MAX_TOKENS"
                    )

                parts = candidate.get(
                    "content",
                    {}
                ).get(
                    "parts",
                    []
                )

                answer = "".join(
                    part.get("text", "")
                    for part in parts
                ).strip()

                if not answer:
                    raise RuntimeError(
                        "Gemini returned empty text"
                    )

                print(
                    "Gemini success:",
                    model
                )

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
                    404,
                    429,
                    500,
                    502,
                    503,
                    504
                ):
                    raise

                if attempt < 2:
                    wait = [10, 20][attempt]
                    print(
                        "Retrying after",
                        wait,
                        "seconds..."
                    )
                    time.sleep(wait)

            except (
                urllib.error.URLError,
                TimeoutError,
                RuntimeError
            ) as error:

                last_error = error

                print(
                    "Gemini error:",
                    str(error)
                )

                if attempt < 2:
                    wait = [10, 20][attempt]
                    time.sleep(wait)

    raise RuntimeError(
        "All Gemini models failed: "
        + str(last_error)
    )


# -----------------------------------------
# JSON PARSER
# -----------------------------------------

def parse_json(raw):

    if not isinstance(raw, str):
        raise ValueError(
            "Gemini response is not text"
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

        return json.loads(raw)

    except json.JSONDecodeError:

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
            "Gemini did not return valid JSON"
        )


# -----------------------------------------
# SCENE NORMALIZER
# -----------------------------------------

def split_script_into_scenes(script, count):

    words = str(script).split()

    if not words:
        return ["Continue the story."] * count

    segments = []

    for index in range(count):

        start = round(
            index * len(words) / count
        )

        end = round(
            (index + 1) * len(words) / count
        )

        segment = " ".join(
            words[start:end]
        )

        segments.append(
            segment or "Continue the story."
        )

    return segments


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

        script = video.get(
            "script",
            ""
        )

        if not isinstance(script, str):
            continue

        original_scenes = video.get(
            "scene_plan",
            []
        )

        if not isinstance(original_scenes, list):
            original_scenes = []

        old_scenes = [
            scene
            for scene in original_scenes
            if isinstance(scene, dict)
        ]

        narration_segments = split_script_into_scenes(
            script,
            target_count
        )

        rebuilt_scenes = []

        topic = video.get(
            "topic",
            "this topic"
        )

        visual_style = video.get(
            "visual_style",
            "cinematic animation"
        )

        for index, narration in enumerate(
            narration_segments
        ):

            if old_scenes:

                source_index = min(
                    int(
                        index * len(old_scenes)
                        / target_count
                    ),
                    len(old_scenes) - 1
                )

                scene = dict(
                    old_scenes[source_index]
                )

            else:
                scene = {}

            visual = scene.get("visual")

            if not isinstance(visual, str) or not visual.strip():

                visual = (
                    "Create a detailed "
                    + visual_style
                    + " visual showing "
                    + topic
                    + ". Clearly illustrate: "
                    + narration[:180]
                )

            action = scene.get("action")

            if not isinstance(action, str) or not action.strip():

                action = (
                    "Animate the main subject and "
                    "important objects to illustrate "
                    "the narration naturally."
                )

            camera = scene.get("camera")

            if not isinstance(camera, str) or not camera.strip():

                camera = (
                    "Use a smooth cinematic camera "
                    "movement with clear framing."
                )

            text = scene.get("on_screen_text")

            if not isinstance(text, str) or not text.strip():

                text = narration[:65]

            sound = scene.get("sound_effect")

            if not isinstance(sound, str) or not sound.strip():

                sound = "Subtle cinematic transition sound"

            mood = scene.get("mood")

            if not isinstance(mood, str) or not mood.strip():

                mood = "Engaging and cinematic"

            rebuilt_scenes.append({

                "narration": narration,

                "visual": visual,

                "action": action,

                "camera": camera,

                "on_screen_text": text,

                "sound_effect": sound,

                "mood": mood

            })

        video["scene_plan"] = rebuilt_scenes

    return data


# -----------------------------------------
# CONTENT VALIDATION
# -----------------------------------------

def validate_content(data):

    if not isinstance(data, dict):
        raise ValueError(
            "Output must be a JSON object"
        )

    videos = data.get("videos")

    if not isinstance(videos, list):
        raise ValueError(
            "videos must be a list"
        )

    shorts = [
        video
        for video in videos
        if isinstance(video, dict)
        and video.get("type") == "short"
    ]

    longs = [
        video
        for video in videos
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

    required_scene_fields = (

        "narration",
        "visual",
        "action",
        "camera",
        "on_screen_text",
        "sound_effect",
        "mood"

    )

    for video in videos:

        for field in required_video_fields:

            value = video.get(field)

            if (
                not isinstance(value, str)
                or not value.strip()
            ):

                raise ValueError(
                    "Missing or invalid video field: "
                    + field
                )

        if not isinstance(
            video.get("hashtags"),
            list
        ):

            raise ValueError(
                "hashtags must be a list"
            )

        if not isinstance(
            video.get("claims_to_verify"),
            list
        ):

            raise ValueError(
                "claims_to_verify must be a list"
            )

        script_words = len(
            video["script"].split()
        )

        scenes = video.get(
            "scene_plan"
        )

        if not isinstance(scenes, list):

            raise ValueError(
                "scene_plan must be a list"
            )

        if video["type"] == "short":

            if not 4 <= len(scenes) <= 6:

                raise ValueError(
                    "Short videos need 4-6 scenes"
                )

            if script_words < 50:

                raise ValueError(
                    "Short script is too short"
                )

        elif video["type"] == "long":

            if not 8 <= len(scenes) <= 12:

                raise ValueError(
                    "Long video needs 8-12 scenes"
                )

            if script_words < 500:

                raise ValueError(
                    "Long video needs at least 500 words"
                )

        for scene in scenes:

            if not isinstance(scene, dict):

                raise ValueError(
                    "Every scene must be an object"
                )

            for field in required_scene_fields:

                value = scene.get(field)

                if (
                    not isinstance(value, str)
                    or not value.strip()
                ):

                    raise ValueError(
                        "Scene is missing: "
                        + field
                    )

    return True


# -----------------------------------------
# AI DIRECTOR PROMPT
# -----------------------------------------

def build_prompt(today):

    return f"""
You are an expert YouTube creative director,
animation director, storyteller and Hindi scriptwriter.

TODAY'S DATE: {today}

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
   Never produce fewer than 500 words.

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

- narration: exact narration segment from the script.
- visual: detailed visible elements.
- action: actual movement or action.
- camera: camera movement or framing.
- on_screen_text: short readable text.
- sound_effect: suitable sound cue.
- mood: emotional atmosphere.

IMPORTANT SCENE RULE:

Divide the complete script into scenes in the correct order.
Do not skip important narration.
Do not repeat the same narration.
Every scene must contain its corresponding narration.
The combined scene narration must cover the entire script.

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

WRITING QUALITY:

Write narration as natural spoken Hindi or Hinglish.
Avoid robotic textbook language.
Use short, clear sentences.
Use natural transitions and storytelling.
The Long video must have a complete beginning,
middle and ending.

OUTPUT RULES:

- Return valid JSON only.
- No Markdown fences.
- No explanation outside JSON.
- Exactly 2 Shorts and 1 Long.
- Long script must have at least 500 words.
- Each Short script must have at least 50 words.
- Every scene must contain all seven required fields.
- Do not leave scene fields empty.

REQUIRED STRUCTURE:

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

Create exactly 2 Shorts and 1 Long video.
The Long video must have at least 500 words.
The Shorts should each have approximately 70-110 words.
Every video must have a complete scene plan.
"""


# -----------------------------------------
# REPAIR PROMPT
# -----------------------------------------

def build_repair_prompt(response, error):

    return f"""
The previous AI response failed validation.

VALIDATION ERROR:

{error}

Repair the complete content.

IMPORTANT RULES:

- Return one complete valid JSON object.
- Preserve useful original topics.
- Preserve useful original scripts.
- Do not invent facts.
- Exactly 2 Shorts and 1 Long video.
- Each Short needs 4-6 scenes.
- Each Short script needs at least 50 words.
- Long video needs 8-12 scenes.
- Long script must contain at least 500 words.
- Prefer 650-900 words for the Long script.
- Every video needs all required video fields.
- Every scene needs all seven required scene fields.
- Scene narration must match the complete script.
- Do not shorten the Long script.
- Do not leave any required field empty.
- Return JSON only.
- No Markdown fences.
- No explanation outside JSON.

PREVIOUS RESPONSE:

{response}
"""


# -----------------------------------------
# CONTENT GENERATION
# -----------------------------------------

def generate_content():

    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    print("--------------------------------")
    print("STARTING AI DIRECTOR")
    print("--------------------------------")

    print("Date:", today)

    print("Available models:", MODELS)

    response = call_gemini(
        build_prompt(today),
        temperature=0.65
    )

    data = None
    validated = False
    last_error = None

    for attempt in range(
        MAX_REPAIR_ATTEMPTS + 1
    ):

        try:

            print(
                "\nValidation attempt:",
                attempt + 1
            )

            data = parse_json(response)

            # Automatically repair scene counts
            # and missing scene descriptions.
            data = normalize_scene_plans(data)

            validate_content(data)

            validated = True

            print(
                "\nCONTENT VALIDATION SUCCESSFUL"
            )

            break

        except Exception as error:

            last_error = error

            print(
                "\nValidation failed:",
                str(error)
            )

            if attempt >= MAX_REPAIR_ATTEMPTS:
                break

            print(
                "Requesting Gemini content repair..."
            )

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

    print("\n--------------------------------")
    print("AI DIRECTOR STORYBOARD CREATED")
    print("--------------------------------")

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

        print("Category:", video["category"])

        print("Title:", video["title"])

        print("Visual style:", video["visual_style"])

        print(
            "Scenes:",
            len(video["scene_plan"])
        )

        print(
            "Words:",
            len(video["script"].split())
        )

    print("\nSaved:", filename)

    return data


# -----------------------------------------
# MAIN
# -----------------------------------------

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
