
import os
import json
import urllib.request
import urllib.parse
import urllib.error
import xml.etree.ElementTree as ET

from datetime import datetime, timezone, timedelta
from pathlib import Path


ROOT = Path(__file__).parent
OUTPUT_DIR = ROOT / "output"

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

TRENDS_URL = (
    "https://trends.google.com/trending/rss?geo=IN"
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; YouTubeResearchBot/1.0)"
}


def fetch_url(url, timeout=20):

    request = urllib.request.Request(
        url,
        headers=HEADERS
    )

    with urllib.request.urlopen(
        request,
        timeout=timeout
    ) as response:

        return response.read()


def fetch_google_trends():

    print("Fetching India Google Trends...")

    try:

        content = fetch_url(TRENDS_URL)

        root = ET.fromstring(content)

        trends = []

        for item in root.findall(".//item"):

            title = item.findtext("title")

            if not title:
                continue

            traffic = ""

            for element in item:

                if element.tag.endswith("approx_traffic"):
                    traffic = element.text or ""

            trends.append({
                "topic": title.strip(),
                "approx_traffic": traffic,
                "source": "Google Trends India"
            })

        print("Google trends found:", len(trends))

        return trends[:20]

    except Exception as error:

        print("Google Trends unavailable:", error)

        return []


def fetch_youtube_signals(topic):

    if not YOUTUBE_API_KEY:
        return []

    print("Researching YouTube topic:", topic)

    published_after = (
        datetime.now(timezone.utc)
        - timedelta(days=30)
    ).isoformat().replace("+00:00", "Z")

    search_params = {
        "part": "snippet",
        "q": topic,
        "type": "video",
        "order": "viewCount",
        "publishedAfter": published_after,
        "regionCode": "IN",
        "relevanceLanguage": "hi",
        "maxResults": 5,
        "key": YOUTUBE_API_KEY
    }

    search_url = (
        "https://www.googleapis.com/youtube/v3/search?"
        + urllib.parse.urlencode(search_params)
    )

    try:

        search_data = json.loads(
            fetch_url(search_url)
        )

        items = search_data.get("items", [])

        video_ids = [
            item.get("id", {}).get("videoId")
            for item in items
            if item.get("id", {}).get("videoId")
        ]

        if not video_ids:
            return []

        stats_params = {
            "part": "statistics,snippet",
            "id": ",".join(video_ids),
            "key": YOUTUBE_API_KEY
        }

        stats_url = (
            "https://www.googleapis.com/youtube/v3/videos?"
            + urllib.parse.urlencode(stats_params)
        )

        stats_data = json.loads(
            fetch_url(stats_url)
        )

        videos = []

        for video in stats_data.get("items", []):

            snippet = video.get("snippet", {})
            stats = video.get("statistics", {})

            views = int(
                stats.get("viewCount", 0)
            )

            published = snippet.get(
                "publishedAt",
                ""
            )

            try:

                published_date = datetime.fromisoformat(
                    published.replace("Z", "+00:00")
                )

                age_days = max(
                    1,
                    (
                        datetime.now(timezone.utc)
                        - published_date
                    ).days
                )

            except Exception:

                age_days = 30

            videos.append({

                "title": snippet.get("title", ""),
                "channel": snippet.get("channelTitle", ""),
                "published_at": published,
                "views": views,
                "views_per_day": round(
                    views / age_days
                ),
                "video_id": video.get("id", ""),
                "url": (
                    "https://www.youtube.com/watch?v="
                    + video.get("id", "")
                )

            })

        videos.sort(
            key=lambda item: item["views_per_day"],
            reverse=True
        )

        return videos

    except Exception as error:

        print(
            "YouTube research failed:",
            str(error)[:300]
        )

        return []


def research_trends():

    today = datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%d")

    trends = fetch_google_trends()

    results = []

    # Research a maximum of 5 trend topics.
    for trend in trends[:5]:

        topic = trend["topic"]

        youtube_videos = fetch_youtube_signals(
            topic
        )

        results.append({

            "topic": topic,

            "google_trend_traffic": trend.get(
                "approx_traffic",
                ""
            ),

            "google_source": trend.get(
                "source",
                ""
            ),

            "youtube_videos": youtube_videos,

            "youtube_research_available": bool(
                YOUTUBE_API_KEY
            )

        })

    report = {

        "date": today,

        "country": "India",

        "sources": [
            "Google Trends RSS",
            "YouTube Data API"
        ],

        "youtube_api_configured": bool(
            YOUTUBE_API_KEY
        ),

        "trend_count": len(results),

        "trends": results

    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    filename = (
        OUTPUT_DIR
        / f"trend_research_{today}.json"
    )

    with open(
        filename,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("--------------------------------")
    print("TREND RESEARCH COMPLETED")
    print("--------------------------------")

    print("Topics:", len(results))

    print("YouTube API:", bool(YOUTUBE_API_KEY))

    print("Saved:", filename)

    return report


if __name__ == "__main__":

    research_trends()
