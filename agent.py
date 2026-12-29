
import os
import json
import re
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

API_KEY = os.getenv("GEMINI_API_KEY")

MODEL_LIST = os.getenv(
    "GEMINI_MODELS",
    os.getenv(
        "GEMINI_MODEL",
        "gemini-3.8-flash"
    )
)

MODELS = list(dict.fromkeys(
    x.strip()
    for x in MODEL_LIST.split(",")
    if x.strip()
))

if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing")


def call_gemini(prompt, temperature=0.5):

    payload = {
        "contents": [
            {"parts": [{"text": prompt}]}
        ],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json"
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
                    timeout=180
                ) as response:

                    result = json.loads(
                        response.read().decode("utf-8")
                    )

                candidates = result.get(
                    "candidates", []
                )

                if not candidates:
                    raise RuntimeError(
                        "Gemini returned no candidates"
                    )

                parts = candidates[0].get(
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
                    time.sleep(
                        [10, 20][attempt]
                    )

            except (
                urllib.error.URLError,
                TimeoutError
            ) as error:

                last_error = error

                print("Network error:", error)

                if attempt < 2:
                    time.sleep(
                        [10, 20][attempt]
                    )

    raise RuntimeError(
        "All Gemini models failed: "
        + str(last_error)
    )


def parse_json(raw):

    raw = raw.strip()

    raw = re.sub(
        r"^```(?:json)?\s*",
        "",
        raw
    )

    raw = re.sub(
        r"\s*```$",
        "",
        raw
    )

    try:
        return json.loads(raw)

    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")

        if start >= 0 and end > start:
            return json.loads(
                raw[start:end + 1]
            )

        raise


def validate_content(data):

    if not isinstance(data, dict):
        raise ValueError("Output must be a JSON object")

    videos = data.get("videos")

    if not isinstance(videos, list):
        raise ValueError("videos must be a list")

    shorts = [
        v for v in videos
        if v.get("type") == "short"
    ]

    longs = [
        v for v in videos
        if v.get("type") == "long"
    ]

    if len(videos) != 3 or len(shorts) != 2 or len(longs) != 1:
        raise ValueError(
            "Expected exactly 2 Shorts and 1 Long video"
        )

    for video in videos:

        for field in (
            "title",
            "script",
            "category",
            "visual_style"
        ):

            if not isinstance(
                video.get(field), str
            ) or not video[field].strip():

                raise ValueError(
                    "Missing field: " + field
                )

        scenes = video.get("scene_plan")

        if not isinstance(scenes, list) or len(scenes) < 4:
            raise ValueError(
                "Every video needs at least 4 planned scenes"
            )

        for scene in scenes:

            required = (
                "narration",
                "visual",
                "action",
                "camera",
                "on_screen_text",
                "sound_effect",
                "mood"
            )

            for field in required:

                if not isinstance(
                    scene.get(field), str
                ) or not scene[field].strip():

                    raise ValueError(
                        "Scene is missing: " + field
                    )

        if len(video["script"].split()) < 20:
            raise ValueError(
                "Video script is too short"
            )

        if video["type"] == "long":
            if len(video["script"].split()) < 500:
                raise ValueError(
                    "Long video needs at least 500 words"
                )

    return True


def build_prompt():

    return """
You are an expert YouTube creative director,
animation director, storyteller and Hindi scriptwriter.

Create an original daily YouTube production package
for Hindi and Hinglish viewers.

IMPORTANT:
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

Choose styles based on the topic.
Do not force 3D style on every video.

CREATE EXACTLY THREE VIDEOS:

1. Two Shorts.
   Each script approximately 70-110 Hindi/Hinglish words.

2. One Long video.
   Script approximately 650-900 Hindi/Hinglish words.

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

- narration: the exact narration segment for this scene.
- visual: a detailed description of what viewers see.
- action: what the character, object or environment does.
- camera: camera movement or framing.
- on_screen_text: short readable text.
- sound_effect: a suitable sound cue.
- mood: emotional atmosphere.

SHORTS:
Create 4-6 scenes.

LONG VIDEO:
Create 8-12 scenes.

VISUAL DIRECTOR RULES:

1. Horror:
Use suspense, shadows, fog, silhouettes,
dramatic reveals and carefully timed sound cues.
Do not use random comedy visuals.

2. Funny:
Use expressive characters, reactions,
visual jokes and well-timed comic effects.

3. Educational:
Use diagrams, animated objects,
labels, examples, demonstrations and visual explanations.

4. Science:
Use suitable scientific illustrations,
space scenes, molecules, planets or experiments.

5. Documentary:
Use cinematic environments,
maps, timelines, relevant images and explanatory graphics.

6. Storytelling:
Maintain consistent character appearance,
clothing, colours and environment across scenes.

7. 2D animation:
Describe shapes, characters, expressions,
poses and movement clearly.

8. 3D animation:
Describe depth, lighting, camera angle,
environment and object movement.

CHARACTER CONSISTENCY:

If a video has a recurring character,
give the character a consistent name,
appearance, clothing and colour scheme.

Do not randomly change character identity
between scenes.

SOUND DESIGN:

Choose sound effects according to the scene:
whoosh, impact, footsteps, ambience,
wind, suspense riser, comic pop,
notification, transition or silence.

Do not put loud effects over narration.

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
- No false claim that a topic is trending.
- Do not imitate copyrighted characters
  or copy another creator's video.

For current events or trending topics,
do not invent current facts.
Mark facts that need verification.

The visual plan must describe actual visible actions,
not vague phrases like "make it interesting".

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

Create exactly two short videos and one long video.
The long video must have at least 500 words.
Every video must have a complete scene_plan.
"""


def generate_content():

    today = datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%d")

    print("Starting AI Director...")
    print("Available models:", MODELS)

    prompt = build_prompt()

    response = call_gemini(
        prompt,
        temperature=0.65
    )

    try:

        data = parse_json(response)

        validate_content(data)

    except Exception as error:

        print("Initial output validation failed:", error)
        print("Requesting structured repair...")

        repair_prompt = """
Repair the supplied JSON to satisfy this exact structure.

Preserve the original topic and useful script.
Do not invent facts.
Do not shorten the long narration.
Add missing scene_plan fields using the existing narration.
Return JSON only.

Required video fields:
type, topic, category, title, hook, script,
visual_style, character_design, environment_design,
scene_plan, description, hashtags,
thumbnail_concept, claims_to_verify.

Every scene requires:
narration, visual, action, camera,
on_screen_text, sound_effect, mood.

Exactly two short videos and one long video.
At least four scenes per video.
Long script at least 500 words.

CONTENT:
""" + response

        repaired = call_gemini(
            repair_prompt,
            temperature=0.2
        )

        data = parse_json(repaired)
        validate_content(data)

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

    print("--------------------------------")
    print("AI DIRECTOR STORYBOARD CREATED")
    print("--------------------------------")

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
            len(video["scene_plan"])
        )

    print("Saved:", filename)


if __name__ == "__main__":

    try:
        generate_content()

    except Exception as error:
        print("CONTENT GENERATION FAILED:", error)
        raise
