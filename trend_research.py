
import os
import re
import json
import math
import urllib.request
import urllib.parse
import urllib.error

from datetime import datetime, timezone, timedelta
from pathlib import Path
from collections import defaultdict


ROOT = Path(__file__).parent
OUTPUT_DIR = ROOT / "output"

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

TRENDS_URL = "https://trends.google.com/trending/rss?geo=IN"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; YTResearch/2.0)"
}

# Twelve broad YouTube content categories.
CATEGORIES = {
    "Education": "educational facts explained Hindi",
    "Science and Space": "science space discoveries Hindi",
    "Technology": "technology gadgets AI explained Hindi",
    "Business and Money": "business success startup money Hindi",
    "History and Documentary": "history documentary real story Hindi",
    "Psychology": "psychology human behaviour facts Hindi",
    "Mystery and Horror": "mystery horror unexplained stories Hindi",
    "Entertainment": "entertainment interesting stories Hindi",
    "Animals and Nature": "animals wildlife nature facts Hindi",
    "Motivation and Career": "success motivation career stories Hindi",
    "Anime and Movies": "anime movie explained Hindi",
    "Current Affairs": "India current affairs explained Hindi"
}

MAX_RESULTS = 5
MAX_TREND_QUERIES = 5


def fetch_url(url, timeout=25):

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

    print("Fetching Google Trends India...")

    try:

        import xml.etree.ElementTree as ET

        content = fetch_url(TRENDS_URL)
        root = ET.fromstring(content)

        results = []

        for item in root.findall(".//item"):

            topic = item.findtext("title")

            if not topic:
                continue

            traffic = ""

            for element in item:

                if element.tag.endswith("approx_traffic"):
                    traffic = element.text or ""

            results.append({
                "topic": topic.strip(),
                "traffic": traffic
            })

        print("Google Trends topics:", len(results))

        return results[:20]

    except Exception as error:

        print("Google Trends error:", str(error)[:250])

        return []


def traffic_number(value):

    if not value:
        return 0

    value = str(value).replace(",", "").upper()

    match = re.search(r"(\d+(?:\.\d+)?)\s*([KMB]?)", value)

    if not match:
        return 0

    number = float(match.group(1))
    suffix = match.group(2)

    multiplier = {
        "": 1,
        "K": 1000,
        "M": 1000000,
        "B": 1000000000
    }.get(suffix, 1)

    return int(number * multiplier)


def classify_trend(topic):

    value = topic.lower()

    keywords = {
        "Sports": [
            "cricket", "ipl", "match", "football",
            "world cup", "player", "team"
        ],
        "Entertainment": [
            "actor", "actress", "celebrity", "song",
            "trailer", "show", "film", "movie"
        ],
        "Technology": [
            "ai", "technology", "mobile", "phone",
            "app", "software", "computer"
        ],
        "Business and Money": [
            "business", "company", "startup",
            "stock", "market", "money", "economy"
        ],
        "Current Affairs": [
            "india", "government", "election",
            "news", "policy", "minister"
        ],
        "Science and Space": [
            "space", "nasa", "science", "planet",
            "earth", "rocket", "isro"
        ],
        "Animals and Nature": [
            "animal", "wildlife", "forest",
            "nature", "tiger", "elephant"
        ],
        "History and Documentary": [
            "history", "historical", "war",
            "ancient", "fort", "civilization"
        ],
        "Anime and Movies": [
            "anime", "manga", "marvel",
            "movie explained", "series"
        ]
    }

    for category, words in keywords.items():

        if any(word in value for word in words):
            return category

    return "Unclassified"


def youtube_search(query):

    if not YOUTUBE_API_KEY:
        return [], 0

    params = {
        "part": "snippet",
        "q": query,
        "type": "video",
        "order": "viewCount",
        "publishedAfter": (
            datetime.now(timezone.utc)
            - timedelta(days=30)
        ).isoformat().replace("+00:00", "Z"),
        "regionCode": "IN",
        "relevanceLanguage": "hi",
        "maxResults": MAX_RESULTS,
        "key": YOUTUBE_API_KEY
    }

    url = (
        "https://www.googleapis.com/youtube/v3/search?"
        + urllib.parse.urlencode(params)
    )

    data = json.loads(fetch_url(url))

    items = data.get("items", [])

    total_results = data.get(
        "pageInfo", {}
    ).get("totalResults", 0)

    ids = [
        item.get("id", {}).get("videoId")
        for item in items
        if item.get("id", {}).get("videoId")
    ]

    if not ids:
        return [], total_results

    stats_params = {
        "part": "statistics,snippet",
        "id": ",".join(ids),
        "key": YOUTUBE_API_KEY
    }

    stats_url = (
        "https://www.googleapis.com/youtube/v3/videos?"
        + urllib.parse.urlencode(stats_params)
    )

    stats_data = json.loads(fetch_url(stats_url))

    videos = []

    for video in stats_data.get("items", []):

        snippet = video.get("snippet", {})
        statistics = video.get("statistics", {})

        views = int(statistics.get("viewCount", 0))

        published = snippet.get("publishedAt", "")

        try:

            published_date = datetime.fromisoformat(
                published.replace("Z", "+00:00")
            )

            age_days = max(
                1,
                (datetime.now(timezone.utc) - published_date).days
            )

        except Exception:

            age_days = 30

        views_per_day = round(views / age_days)

        videos.append({
            "title": snippet.get("title", ""),
            "channel": snippet.get("channelTitle", ""),
            "published_at": published,
            "views": views,
            "age_days": age_days,
            "views_per_day": views_per_day,
            "video_id": video.get("id", ""),
            "url": "https://www.youtube.com/watch?v=" + video.get("id", "")
        })

    videos.sort(
        key=lambda item: item["views_per_day"],
        reverse=True
    )

    return videos, total_results


def normalize_score(value, maximum):

    if maximum <= 0:
        return 0

    return round(
        min(100, (math.log1p(value) / math.log1p(maximum)) * 100),
        1
    )


def research_trends():

    today = datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%d")

    print("================================")
    print("INTELLIGENT TREND RESEARCH")
    print("================================")

    google_trends = fetch_google_trends()

    all_candidates = []
    category_data = defaultdict(list)
    trend_data = []

    # Research category demand.
    for category, query in CATEGORIES.items():

        print("\nResearching category:", category)

        try:

            videos, total = youtube_search(query)

            candidate = {
                "category": category,
                "query": query,
                "search_result_count": total,
                "competition_signal": (
                    "high" if total > 100000
                    else "moderate" if total > 10000
                    else "lower"
                ),
                "videos": videos
            }

            category_data[category].extend(videos)

            all_candidates.append(candidate)

            print("Videos found:", len(videos))

        except Exception as error:

            print(
                "Category research failed:",
                category,
                str(error)[:200]
            )

    # Research a few live Google trend topics.
    for trend in google_trends[:MAX_TREND_QUERIES]:

        topic = trend["topic"]

        print("\nResearching live trend:", topic)

        category = classify_trend(topic)

        try:

            videos, total = youtube_search(topic)

            trend_data.append({
                "topic": topic,
                "category": category,
                "google_trend_traffic": trend["traffic"],
                "google_traffic_number": traffic_number(
                    trend["traffic"]
                ),
                "youtube_search_result_count": total,
                "youtube_videos": videos
            })

        except Exception as error:

            print(
                "Trend query failed:",
                topic,
                str(error)[:200]
            )

            trend_data.append({
                "topic": topic,
                "category": category,
                "google_trend_traffic": trend["traffic"],
                "youtube_videos": [],
                "research_error": str(error)[:200]
            })

    # Calculate observed momentum.
    observed_values = []

    for category, videos in category_data.items():

        for video in videos:
            observed_values.append(video["views_per_day"])

    maximum_momentum = max(observed_values, default=0)

    category_summary = []

    for category, videos in category_data.items():

        if videos:

            average_momentum = round(
                sum(v["views_per_day"] for v in videos)
                / len(videos)
            )

            best_video = max(
                videos,
                key=lambda v: v["views_per_day"]
            )

        else:

            average_momentum = 0
            best_video = {}

        category_summary.append({

            "category": category,

            "videos_analyzed": len(videos),

            "average_views_per_day": average_momentum,

            "best_observed_views_per_day": best_video.get(
                "views_per_day", 0
            ),

            "best_video_title": best_video.get(
                "title", ""
            ),

            "best_video_url": best_video.get(
                "url", ""
            ),

            "momentum_score": normalize_score(
                average_momentum,
                maximum_momentum
            )

        })

    category_summary.sort(
        key=lambda item: item["momentum_score"],
        reverse=True
    )

    # Build a concise candidate list for the AI Director.
    candidate_topics = []

    for item in category_summary:

        if item["videos_analyzed"] == 0:
            continue

        candidate_topics.append({

            "topic_direction": item["category"],

            "category": item["category"],

            "observed_average_views_per_day": (
                item["average_views_per_day"]
            ),

            "momentum_score": item["momentum_score"],

            "research_basis": "Recent YouTube video observations",

            "best_example_title": item["best_video_title"],

            "best_example_url": item["best_video_url"]

        })

    # Add live trend candidates separately.
    for trend in trend_data:

        candidate_topics.append({

            "topic_direction": trend["topic"],

            "category": trend["category"],

            "google_trend_traffic": trend.get(
                "google_trend_traffic", ""
            ),

            "google_traffic_number": trend.get(
                "google_traffic_number", 0
            ),

            "youtube_videos": trend.get(
                "youtube_videos", []
            ),

            "research_basis": "Google Trends India"

        })

    report = {

        "date": today,

        "country": "India",

        "youtube_api_configured": bool(YOUTUBE_API_KEY),

        "google_trend_topics_found": len(google_trends),

        "youtube_categories_researched": len(CATEGORIES),

        "category_summary": category_summary,

        "live_google_trends": trend_data,

        "category_candidates": candidate_topics,

        "scoring_notes": [
            "Momentum score is based on observed views per day.",
            "It is a relative comparison within this research run.",
            "Search result count is only a rough supply signal.",
            "It is not a verified measure of competition.",
            "Views do not reveal CTR or audience retention.",
            "Research does not guarantee future video performance."
        ]

    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    filename = (
        OUTPUT_DIR / f"trend_research_{today}.json"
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

    print("\n================================")
    print("TREND RESEARCH COMPLETED")
    print("================================")

    print("Categories:", len(category_summary))
    print("Live trends:", len(trend_data))
    print("YouTube API:", bool(YOUTUBE_API_KEY))
    print("Saved:", filename)

    print("\nTOP CATEGORY SIGNALS:")

    for item in category_summary[:5]:

        print(
            item["category"],
            "| Score:",
            item["momentum_score"],
            "| Average views/day:",
            item["average_views_per_day"]
        )

    return report


if __name__ == "__main__":

    research_trends()
