
import os
import json
import re
import time
import urllib.request
import urllib.error

from datetime import datetime
from zoneinfo import ZoneInfo


# =========================================
# CONFIGURATION
# =========================================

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


# =========================================
# GEMINI API
# =========================================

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

                print("Gemini error:", str(error))

                if attempt < 2:
                    time.sleep([10, 20][attempt])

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


# =========================================
# TREND RESEARCH HELPERS
# =========================================

def safe_list(value):

    if isinstance(value, list):
        return value

    if isinstance(value, dict):
        return list(value.values())

    return []


def format_video_research(video):

    if not isinstance(video, dict):
        return []

    lines = []

    title = video.get("title", "")

    channel = video.get(
        "channel",
        video.get("channel_title", "")
    )

    views = video.get("views", 0)

    views_per_day = video.get(
        "views_per_day",
        video.get("views_per_day_estimate", 0)
    )

    url = video.get(
        "url",
        video.get("video_url", "")
    )

    if title:
        lines.append("- Title: " + str(title))

    if channel:
        lines.append("- Channel: " + str(channel))

    if views:
        lines.append("- Views: " + str(views))

    if views_per_day:
        lines.append(
            "- Views per day: " + str(views_per_day)
        )

    if url:
        lines.append("- URL: " + str(url))

    return lines


# =========================================
# TREND RESEARCH CONTEXT
# =========================================

def load_trend_context():

    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    filename = os.path.join(
        "output",
        f"trend_research_{today}.json"
    )

    if not os.path.exists(filename):

        print(
            "No trend report found. "
            "Using evergreen research."
        )

        return """

TREND RESEARCH STATUS:
No verified trend report is available today.

Do not claim that a topic is currently trending.
Choose strong evergreen topics where appropriate.
Do not invent search volume, views or popularity.

"""

    try:

        with open(
            filename,
            "r",
            encoding="utf-8"
        ) as file:

            report = json.load(file)

        if not isinstance(report, dict):
            raise ValueError(
                "Trend report must be a JSON object"
            )

        lines = [
            "",
            "====================================",
            "TODAY'S INDIA TREND RESEARCH",
            "====================================",
            "",
            "Research date: " + str(
                report.get("date", today)
            ),
            "",
            "IMPORTANT RESEARCH RULES:",
            "- Use the supplied data as research signals.",
            "- Google Trends traffic is not YouTube search volume.",
            "- YouTube views are observations, not guarantees.",
            "- Do not invent CTR or retention figures.",
            "- Do not copy titles, scripts or thumbnails.",
            "- Create original topics and storytelling.",
            ""
        ]

        category_summary = report.get(
            "category_summary",
            {}
        )

        lines.append("CATEGORY PERFORMANCE SUMMARY")
        lines.append("-----------------------------")

        if isinstance(category_summary, dict):

            for category, details in category_summary.items():

                lines.append("")
                lines.append("Category: " + str(category))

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
                                str(key) + ": " + str(value)
                            )

                    best_video = details.get(
                        "best_video",
                        {}
                    )

                    if isinstance(best_video, dict):

                        lines.extend(
                            format_video_research(best_video)
                        )

                else:

                    lines.append(str(details))

        elif isinstance(category_summary, list):

            for item in category_summary:

                if isinstance(item, dict):

                    lines.append(
                        "Category: "
                        + str(item.get("category", "Unknown"))
                    )

                    for key, value in item.items():

                        if key != "category":

                            lines.append(
                                str(key) + ": " + str(value)
                            )

        else:

            lines.append(
                "Category summary is not available."
            )

        # LIVE GOOGLE TRENDS

        lines.extend([
            "",
            "LIVE GOOGLE TRENDS",
            "------------------"
        ])

        live_trends = safe_list(
            report.get("live_google_trends", [])
        )

        if live_trends:

            for trend in live_trends[:15]:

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

                    lines.append("")
                    lines.append("Topic: " + str(topic))

                traffic = trend.get(
                    "google_trend_traffic",
                    trend.get(
                        "traffic",
                        trend.get(
                            "approx_traffic",
                            "Not available"
                        )
                    )
                )

                lines.append(
                    "Google traffic: " + str(traffic)
                )

                videos = safe_list(
                    trend.get(
                        "youtube_videos",
                        trend.get("videos", [])
                    )
                )

                for video in videos[:3]:

                    lines.extend(
                        format_video_research(video)
                    )

        else:

            lines.append(
                "No live Google Trends topics available."
            )

        # CATEGORY CANDIDATES

        lines.extend([
            "",
            "YOUTUBE CATEGORY CANDIDATES",
            "---------------------------"
        ])

        candidates = report.get(
            "category_candidates",
            {}
        )

        if isinstance(candidates, dict):

            for category, videos in candidates.items():

                lines.append("")
                lines.append("Category: " + str(category))

                for video in safe_list(videos)[:5]:

                    lines.extend(
                        format_video_research(video)
                    )

        elif isinstance(candidates, list):

            for item in candidates[:50]:

                if not isinstance(item, dict):
                    continue

                lines.append("")

                lines.append(
                    "Category: "
                    + str(item.get("category", "Unknown"))
                )

                lines.extend(
                    format_video_research(item)
                )

        # RESEARCH NOTES

        scoring_notes = report.get(
            "scoring_notes",
            []
        )

        if scoring_notes:

            lines.extend([
                "",
                "RESEARCH SCORING NOTES",
                "----------------------"
            ])

            for note in safe_list(scoring_notes)[:15]:
                lines.append("- " + str(note))

        # API STATUS

        lines.extend([
            "",
            "YOUTUBE API CONFIGURED: "
            + str(
                report.get(
                    "youtube_api_configured",
                    "Unknown"
                )
            ),
            "",
            "TOPIC SELECTION INSTRUCTIONS:",
            "1. Compare all available categories.",
            "2. Prefer strong evidence over assumptions.",
            "3. Do not select all three videos from one category.",
            "4. Avoid unrelated trends.",
            "5. Use evergreen topics when trend evidence is weak.",
            "6. Find unanswered audience questions.",
            "7. Create an original angle.",
            "8. Do not claim a topic is trending unless the report supports it.",
            ""
        ])

        print("Trend research report loaded:", filename)
        print("Live trends found:", len(live_trends))

        if isinstance(category_summary, dict):

            print(
                "Categories researched:",
                len(category_summary)
            )

        return "\n".join(lines)

    except Exception as error:

        print("Trend context error:", error)

        return """

TREND RESEARCH:
The report could not be read correctly.
Use evergreen topics.
Do not claim that a topic is trending without evidence.

"""


# =========================================
# SCENE NORMALIZER
# =========================================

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

        script = video.get("script", "")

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
                    "Specific subject and environment: "
                    + topic
                    + ". "
                    + visual_style
                    + " illustration showing: "
                    + narration[:180]
                )

            action = scene.get("action")

            if not isinstance(action, str) or not action.strip():

                action = (
                    "Animate the exact primary subject "
                    "and relevant objects to illustrate "
                    "the narration naturally."
                )

            camera = scene.get("camera")

            if not isinstance(camera, str) or not camera.strip():

                camera = (
                    "Use clear subject-focused framing "
                    "and smooth appropriate camera movement."
                )

            text = scene.get("on_screen_text")

            if not isinstance(text, str) or not text.strip():

                text = narration[:65]

            sound = scene.get("sound_effect")

            if not isinstance(sound, str) or not sound.strip():

                sound = "Subtle scene-appropriate sound"

            mood = scene.get("mood")

            if not isinstance(mood, str) or not mood.strip():

                mood = "Engaging and appropriate to the story"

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

        if not isinstance(video.get("hashtags"), list):
            raise ValueError("hashtags must be a list")

        if not isinstance(video.get("claims_to_verify"), list):
            raise ValueError("claims_to_verify must be a list")

        script_words = len(
            video["script"].split()
        )

        scenes = video.get("scene_plan")

        if not isinstance(scenes, list):
            raise ValueError("scene_plan must be a list")

        if video["type"] == "short":

            if not 4 <= len(scenes) <= 6:
                raise ValueError("Short videos need 4-6 scenes")

            if script_words < 50:
                raise ValueError("Short script is too short")

        elif video["type"] == "long":

            if not 8 <= len(scenes) <= 12:
                raise ValueError("Long video needs 8-12 scenes")

            if script_words < 500:
                raise ValueError("Long video needs at least 500 words")

        for scene in scenes:

            if not isinstance(scene, dict):
                raise ValueError("Every scene must be an object")

            for field in required_scene_fields:

                value = scene.get(field)

                if (
                    not isinstance(value, str)
                    or not value.strip()
                ):

                    raise ValueError(
                        "Scene is missing: " + field
                    )

    return True


# =========================================
# AI DIRECTOR PROMPT
# =========================================

def build_prompt(today):

    base_prompt = f"""
You are an expert YouTube creative director,
trend researcher, storyteller, animation director,
Hindi scriptwriter and audience-retention strategist.

TODAY'S DATE: {today}

TARGET AUDIENCE:
Hindi and Hinglish viewers in India.

MAIN OBJECTIVE:
Create original, entertaining, valuable and
high-quality YouTube videos that people genuinely
want to watch.

Do not make videos merely to fill a daily quota.
Prefer strong ideas over generic content.

SUPPORTED CONTENT CATEGORIES:

1. Horror and mystery stories.
2. Anime and movie explanations.
3. Education videos.
4. Animation and cartoon stories.
5. Historical and real-world documentaries.
6. Business, money and career.
7. Motivational videos.
8. Interesting facts.
9. Science and space.
10. Technology and AI.
11. Psychology and human behaviour.
12. Animal and nature stories.
13. Real-life stories.
14. Crime and investigation explainers.
15. Travel and culture.
16. Practical tutorials.
17. Current affairs explainers.
18. Comedy and entertainment.
19. Mythology and folklore.
20. Other promising topics.

SUPPORTED VISUAL STYLES:

- 2D cartoon animation.
- 3D cartoon animation.
- Anime-inspired original artwork.
- 2D motion graphics.
- 3D cinematic scenes.
- Infographic animation.
- Whiteboard explainer.
- Comic-book animation.
- Documentary visual style.
- Cinematic storytelling.
- Horror atmosphere.
- Funny character animation.
- Screen-recording tutorials.
- Mixed animation and real footage.

TREND SELECTION:

Use the supplied trend research below.

Prefer topics with:
- Strong audience interest.
- Clear storytelling potential.
- A timely reason to watch.
- Search or discovery potential.
- A fresh angle not already overused.
- Relevance to Hindi-speaking viewers.

Do not assume every trending search is a good YouTube video.
Do not label an evergreen idea as trending.
Do not invent trend data or search volumes.

SUCCESSFUL VIDEO ANALYSIS:

When YouTube research is available:

- Study recent video titles and view velocity.
- Identify broad topic patterns.
- Identify useful storytelling approaches.
- Look for unanswered audience questions.
- Find a fresh angle for a new video.
- Create original titles and scripts.

Never copy another creator's script, thumbnail,
video footage, unique character or exact presentation.

A high view count does not prove high CTR or retention.
Do not claim to know CTR or audience retention
unless actual channel analytics provide those metrics.

VIDEO PRODUCTION:

Create EXACTLY THREE VIDEOS:

1. Two Shorts.
   Each script approximately 70-110 words.

2. One Long video.
   Script approximately 650-900 words.
   Never produce fewer than 500 words.

For every video include:

type, topic, category, title, hook, script,
visual_style, character_design, environment_design,
scene_plan, description, hashtags,
thumbnail_concept, claims_to_verify.

SHORTS:

Create 4-6 scenes.

LONG VIDEO:

Create 8-12 scenes.

EVERY SCENE MUST CONTAIN:

- narration: exact narration segment from script.
- visual: detailed visible elements.
- action: actual movement or action.
- camera: camera movement or framing.
- on_screen_text: short readable text.
- sound_effect: suitable sound cue.
- mood: emotional atmosphere.

SCENE STORYTELLING:

- Strong visual opening.
- No long unnecessary introduction.
- Create curiosity naturally.
- Give viewers a reason to continue watching.
- Maintain logical story progression.
- Use meaningful scene changes.
- Deliver the promised payoff.
- End with a satisfying conclusion.
- Do not use fake cliffhangers.
- Do not repeat the same point unnecessarily.

RETENTION RULES:

- First few seconds must establish the main question,
  mystery, benefit or emotional conflict.
- Use short and clear narration.
- Change visuals when the story requires it.
- Use open loops only when they are honestly resolved.
- Avoid unnecessary filler.
- Keep the pacing appropriate to the subject.
- Do not artificially stretch a short idea.

HIGH CTR PACKAGING:

- Create curiosity without misleading viewers.
- Make title and thumbnail communicate the same promise.
- Use a clear focal subject.
- Avoid clutter and tiny text.
- Do not use fake shocking claims.
- Do not promise something the video does not deliver.

========================================
ADVANCED AI VISUAL DIRECTOR
========================================

CORE RULE — SUBJECT FIRST:

Every scene must have one clearly identifiable
primary visual subject.

The FIRST meaningful words in the visual description
must identify the actual subject and its environment.

Do not begin with generic words such as:
cinematic, atmosphere, beautiful, dramatic,
animation, lighting or background.

Every scene visual description must include:

1. Exact primary subject.
2. Specific environment or location.
3. Visible action.
4. Important objects and details.
5. Appropriate framing or camera view.

Write descriptions that can work as precise
stock-footage search queries.

Do not write vague descriptions.

BAD:
"Animated diagram showing a sports field."

GOOD:
"Cricket ground, central cricket pitch,
wooden wickets, batsman, red cricket ball,
green outfield and stadium."

BAD:
"Person using a phone in a dark room."

GOOD:
"Smartphone showing an incoming fake police
video call, worried victim, home interior,
close-up of the phone screen."

BAD:
"Animal running through nature."

GOOD:
"Wild rabbit near a rabbit burrow,
green forest floor, fox approaching the nest."

SCENE-SPECIFIC SEARCH QUALITY:

The visual description must prioritise
specific searchable nouns and actions.

Use:
- Exact animal species.
- Exact sports and equipment.
- Exact devices and technology.
- Specific vehicles and machines.
- Specific locations and environments.
- Real objects relevant to the narration.

Avoid relying on broad topic keywords alone.

Do not use unrelated words merely to increase
the number of search terms.

Do not use generic words like:
family, people, nature, sports, technology,
animation, cinematic or background as the
main subject when a specific subject is known.

SUBJECT CONSISTENCY:

A scene must not change the subject into
a different object, animal, sport or activity.

For cricket:
Use cricket bat, cricket ball, wickets,
cricket pitch, batsman, bowler, fielder,
cricket stadium and actual cricket actions.

Never use football, soccer or generic sports
as substitutes for cricket.

For animals:
Identify the exact species and behaviour.
A rabbit must not become a dog or fox.
A fox must not become a wolf.

For technology:
Identify the actual device, software,
screen or technology being discussed.

For crime stories:
Show relevant phones, documents, police
stations, cybercrime interfaces and
other relevant objects.

For history:
Identify the actual historical period,
location, people and relevant objects.
Do not invent archival footage.

For science:
Identify the exact scientific subject,
experiment, molecule, planet or process.

NARRATION MATCH:

Every scene must visually illustrate
its own narration segment.

Do not select a visual merely because
one or two words overlap with the topic.

Do not repeat unrelated footage across scenes.

Each scene must have a meaningful visual purpose.

If exact footage is unavailable, prefer:
- Original explanatory graphics.
- Clearly labelled diagrams.
- Maps and timelines.
- Relevant illustrations.
- Neutral establishing shots only when appropriate.

Never pretend unrelated footage depicts
a real event or person.

VISUAL STYLE RULES:

HORROR:

Use specific locations, original characters,
objects, shadows, silhouettes, fog and
suspenseful movement.

ANIME OR MOVIE EXPLANATION:

Use original commentary, analysis,
story summaries and original illustrations.

Do not recreate copyrighted scenes or characters.
Do not make a substitute for watching the original film.

FUNNY:

Use expressive original characters,
reactions, physical comedy and visual jokes.

EDUCATIONAL:

Use accurate diagrams, labelled objects,
step-by-step demonstrations and examples.

SCIENCE:

Use accurate scientific illustrations,
molecules, planets, experiments and processes.
Never invent scientific facts.

DOCUMENTARY:

Use relevant locations, real-world objects,
maps, timelines and explanatory graphics.

BUSINESS:

Use relevant companies, workplaces, products,
financial charts and timelines.
Never invent company events or financial data.

MOTIVATION:

Use meaningful real-world situations,
specific activities and practical examples.
Avoid unrelated inspirational stock footage.

ANIMALS AND NATURE:

Identify the correct animal species,
habitat, behaviour and physical action.

Do not present fictional scenes as real footage.

TUTORIALS:

Show the actual software, device, interface
or process being explained.

Never invent software features.

2D ANIMATION:

Describe original characters, shapes,
expressions, poses and exact movements.

3D ANIMATION:

Describe original 3D subjects, depth,
lighting, environment and object movement.

CHARACTER CONSISTENCY:

Recurring characters must maintain the same
name, appearance, clothing and colours.

SOUND DESIGN:

Use sound effects appropriate to the actual action.

Examples:
whoosh, impact, footsteps, ambience, wind,
suspense riser, comic pop, transition or silence.

Do not use random effects merely to fill silence.

========================================
CONTENT AND POLICY QUALITY
========================================

- Original scripts and meaningful commentary.
- No copied scripts.
- No mass-produced repetitive filler.
- No fake statistics.
- No invented scientific studies.
- No unsupported claims.
- No misleading titles or thumbnails.
- No impersonation.
- No unauthorized copyrighted music.
- Do not imitate copyrighted characters.
- Mark current facts that need verification.
- Respect privacy and applicable YouTube policies.
- Identify synthetic or altered content requiring disclosure.
- Do not hide required platform disclosures.

WRITING QUALITY:

Write narration as natural spoken Hindi or Hinglish.
Avoid robotic textbook language.
Use short, clear sentences.
Use natural transitions and storytelling.

The Long video must have a complete beginning,
middle and ending.

SEO:

Write a natural searchable title.
Write a useful description.
Use relevant hashtags only.
Do not stuff unrelated keywords.
Do not promise ranking or guaranteed views.

OUTPUT RULES:

- Return valid JSON only.
- No Markdown fences.
- No explanation outside JSON.
- Exactly 2 Shorts and 1 Long.
- Long script must have at least 500 words.
- Each Short script must have at least 50 words.
- Every scene must contain all seven required fields.
- Do not leave any required field empty.
- Every visual must identify a specific primary subject.
- Visuals must match their narration.
- Avoid generic stock-footage descriptions.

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
          "visual": "Exact subject, environment and visible details",
          "action": "Specific visible action",
          "camera": "Camera framing or movement",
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

    return base_prompt + "\n\n" + load_trend_context()


# =========================================
# REPAIR PROMPT
# =========================================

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
- Every scene visual must identify a specific subject.
- Put the exact primary subject at the beginning
  of each visual description.
- Visuals must directly illustrate their narration.
- Use specific objects, species, locations and actions.
- Do not replace cricket with football or soccer.
- Do not use generic visuals where exact subjects
  are known.
- Do not shorten the Long script.
- Do not leave any required field empty.
- Return JSON only.
- No Markdown fences.
- No explanation outside JSON.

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

    print("--------------------------------")
    print("STARTING AI DIRECTOR")
    print("--------------------------------")

    print("Date:", today)
    print("Available models:", MODELS)

    prompt = build_prompt(today)

    print("Trend research context loaded.")

    response = call_gemini(
        prompt,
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

            data = normalize_scene_plans(data)

            validate_content(data)

            validated = True

            print("\nCONTENT VALIDATION SUCCESSFUL")

            break

        except Exception as error:

            last_error = error

            print(
                "\nValidation failed:",
                str(error)
            )

            if attempt >= MAX_REPAIR_ATTEMPTS:
                break

            print("Requesting Gemini content repair...")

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
        print("Scenes:", len(video["scene_plan"]))
        print("Words:", len(video["script"].split()))

        for scene_number, scene in enumerate(
            video["scene_plan"],
            start=1
        ):

            print(
                "SCENE",
                scene_number,
                "VISUAL:",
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

        print(
            "\nCONTENT GENERATION FAILED:",
            str(error)
        )

        raise
