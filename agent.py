
import os
import json
import urllib.request
import urllib.error
from datetime import datetime, timezone

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing")

def generate_content():

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    prompt = """
You are an expert YouTube content strategist and scriptwriter.

Create a daily YouTube content package for a Hindi + English audience.

First suggest a promising niche based on:
- Audience interest
- Long-term content potential
- Ability to produce original videos
- Educational and entertainment value

Create exactly:
1. Two YouTube Shorts scripts, approximately 35-55 seconds each.
2. One long-form YouTube script, approximately 5-7 minutes.

For every video provide:
- Topic
- Catchy title
- Opening hook
- Complete narration script
- Visual suggestions for each section
- Description
- Relevant hashtags
- Thumbnail concept

Important:
- Use natural Hindi/Hinglish narration.
- Make scripts engaging and original.
- Do not invent statistics, facts, quotes or sources.
- Mark claims that need verification.
- Avoid copyrighted scripts and copied content.
- Make all three video ideas meaningfully different.
- Do not claim that a topic is trending without verified evidence.

Return valid JSON only in this structure:

{
  "date": "YYYY-MM-DD",
  "recommended_niche": "",
  "reason": "",
  "videos": [
    {
      "type": "short",
      "topic": "",
      "title": "",
      "hook": "",
      "script": "",
      "visual_suggestions": [],
      "description": "",
      "hashtags": [],
      "thumbnail_concept": "",
      "claims_to_verify": []
    }
  ]
}

Include exactly 3 videos: two shorts and one long video.
For the long video use type "long".
"""

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        + MODEL
        + ":generateContent?key="
        + API_KEY
    )

    payload = {
        "contents": [
            {
                "parts": [{"text": prompt}]
            }
        ],
        "generationConfig": {
            "temperature": 0.8,
            "responseMimeType": "application/json"
        }
    }

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        print("Connecting to Gemini AI...")
        print("Selected model:", MODEL)

        with urllib.request.urlopen(request, timeout=180) as response:
            result = json.loads(response.read().decode("utf-8"))

        candidates = result.get("candidates", [])

        if not candidates:
            raise RuntimeError("Gemini returned no content candidates")

        parts = candidates[0].get("content", {}).get("parts", [])
        response_text = "".join(
            part.get("text", "") for part in parts
        ).strip()

        if not response_text:
            raise RuntimeError("Gemini returned an empty response")

        data = json.loads(response_text)

        videos = data.get("videos", [])
        shorts = [v for v in videos if v.get("type") == "short"]
        long_videos = [v for v in videos if v.get("type") == "long"]

        if len(shorts) != 2 or len(long_videos) != 1:
            raise RuntimeError(
                "Invalid output: expected exactly 2 shorts and 1 long video"
            )

        data["date"] = today

        os.makedirs("output", exist_ok=True)

        filename = "output/content_" + today + ".json"

        with open(filename, "w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=2
            )

        print("--------------------------------")
        print("AI CONTENT GENERATED SUCCESSFULLY")
        print("--------------------------------")
        print("Recommended niche:", data.get("recommended_niche"))
        print("Short videos:", len(shorts))
        print("Long videos:", len(long_videos))
        print("Saved file:", filename)

    except urllib.error.HTTPError as error:
        print("Gemini API error:", error.code)
        print(error.read().decode("utf-8"))
        raise

    except Exception as error:
        print("Generation failed:", str(error))
        raise


if __name__ == "__main__":
    generate_content()
