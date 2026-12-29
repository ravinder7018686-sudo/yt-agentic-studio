
import os
import json
import re
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing")


def call_gemini(prompt, temperature=0.4):
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        + MODEL
        + ":generateContent?key="
        + API_KEY
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json"
        }
    }

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urllib.request.urlopen(request, timeout=180) as response:
        result = json.loads(response.read().decode("utf-8"))

    candidates = result.get("candidates", [])
    if not candidates:
        raise RuntimeError("Gemini returned no content candidates")

    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts).strip()

    if not text:
        raise RuntimeError("Gemini returned an empty response")

    return text


def parse_json(text):
    text = text.strip()

    # Remove Markdown code fences if present.
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    # First try the complete response.
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try extracting the main JSON object.
    start = text.find("{")
    end = text.rfind("}")

    if start != -1 and end > start:
        return json.loads(text[start:end + 1])

    raise ValueError("No valid JSON object found")


def validate_content(data):
    if not isinstance(data, dict):
        raise ValueError("AI output must be a JSON object")

    videos = data.get("videos")

    if not isinstance(videos, list):
        raise ValueError("Videos must be a list")

    shorts = [v for v in videos if v.get("type") == "short"]
    longs = [v for v in videos if v.get("type") == "long"]

    if len(shorts) != 2 or len(longs) != 1:
        raise ValueError("Expected exactly 2 Shorts and 1 Long video")

    for video in videos:
        for field in ("title", "script"):
            if not isinstance(video.get(field), str) or not video[field].strip():
                raise ValueError(f"Missing or invalid field: {field}")

        if not isinstance(video.get("visual_suggestions", []), list):
            raise ValueError("visual_suggestions must be a list")

        if len(video["script"].split()) < 20:
            raise ValueError("Video script is too short: " + video["title"])

    if len(longs[0]["script"].split()) < 500:
        raise ValueError("Long video script must contain at least 500 words")

    return True


def repair_json(bad_response):
    repair_prompt = """
You are a JSON repair system.

Convert the supplied content into valid JSON.
Do not invent new facts.
Do not remove important content.
Use double quotes for every JSON key and string.
Escape quotation marks and newlines correctly.
Remove trailing commas.
Return JSON only, without Markdown fences or explanations.

The required structure is:
{
  "date": "YYYY-MM-DD",
  "recommended_niche": "text",
  "reason": "text",
  "videos": [
    {
      "type": "short",
      "topic": "text",
      "title": "text",
      "hook": "text",
      "script": "text",
      "visual_suggestions": ["text"],
      "description": "text",
      "hashtags": ["text"],
      "thumbnail_concept": "text",
      "claims_to_verify": ["text"]
    }
  ]
}

The videos array must contain exactly two objects with type "short"
and one object with type "long".

CONTENT TO REPAIR:
""" + bad_response

    return call_gemini(repair_prompt, temperature=0.1)


def generate_content():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    prompt = """
You are an expert YouTube content strategist and scriptwriter.

Create a daily original YouTube content package for Hindi and Hinglish viewers.

Choose one promising long-term niche based on audience interest,
educational value, entertainment value and originality.

Create exactly THREE videos:
1. Two Shorts, each with approximately 70-110 Hindi/Hinglish words.
2. One Long video with approximately 650-900 Hindi/Hinglish words.

For every video provide:
- type: short or long
- topic
- title
- hook
- complete narration script
- visual_suggestions: an array of visual scene descriptions
- description
- hashtags: an array
- thumbnail_concept
- claims_to_verify: an array

Rules:
- Use natural spoken Hindi/Hinglish.
- Make all three topics meaningfully different.
- Do not invent statistics, scientific claims, studies or quotations.
- Never present body-language myths or unsupported psychology claims as facts.
- Mark uncertain factual claims in claims_to_verify.
- Do not claim a topic is trending without evidence.
- Create original scripts, not copied content.
- Long script must be detailed enough for a 5-7 minute narration.
- Do not use placeholder text.
- Return valid JSON only.
- All JSON keys and string values must use double quotes.
- Do not add Markdown fences or explanations.

Required JSON structure:
{
  "date": "YYYY-MM-DD",
  "recommended_niche": "text",
  "reason": "text",
  "videos": [
    {
      "type": "short",
      "topic": "text",
      "title": "text",
      "hook": "text",
      "script": "text",
      "visual_suggestions": ["scene 1", "scene 2"],
      "description": "text",
      "hashtags": ["tag1", "tag2"],
      "thumbnail_concept": "text",
      "claims_to_verify": []
    }
  ]
}

Include exactly two short objects and one long object.
The long object's type must be "long".
"""

    print("Connecting to Gemini AI...")
    print("Selected model:", MODEL)

    response_text = None
    data = None

    for attempt in range(1, 3):
        print("Generation attempt:", attempt)

        response_text = call_gemini(prompt, temperature=0.5)

        try:
            data = parse_json(response_text)
            validate_content(data)
            break
        except (ValueError, json.JSONDecodeError) as error:
            print("Invalid AI output:", str(error))

            if attempt == 2:
                print("Trying automatic JSON repair...")
                repaired = repair_json(response_text)
                data = parse_json(repaired)
                validate_content(data)

        if data is None:
            time.sleep(2)

    data["date"] = today

    os.makedirs("output", exist_ok=True)
    filename = f"output/content_{today}.json"

    with open(filename, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)

    print("--------------------------------")
    print("AI CONTENT GENERATED SUCCESSFULLY")
    print("--------------------------------")
    print("Recommended niche:", data.get("recommended_niche"))
    print("Videos:", len(data["videos"]))
    print("Saved:", filename)


if __name__ == "__main__":
    try:
        generate_content()
    except urllib.error.HTTPError as error:
        print("Gemini API error:", error.code)
        print(error.read().decode("utf-8"))
        raise
    except Exception as error:
        print("Generation failed:", str(error))
        raise
