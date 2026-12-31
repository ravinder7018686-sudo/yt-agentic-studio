import os
import re
import json
import math
import time
import urllib.request
import urllib.parse
import urllib.error

from datetime import datetime, timezone, timedelta
from pathlib import Path
from collections import defaultdict
from statistics import median

from common import run_date, has_term


# =========================================
# CONFIGURATION
# =========================================

ROOT = Path(__file__).parent
OUTPUT_DIR = ROOT / "output"

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

TRENDS_URL = "https://trends.google.com/trending/rss?geo=IN"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; YTResearch/3.0)"
}

MAX_RESULTS = 5
MAX_TREND_QUERIES = 5
REQUEST_TIMEOUT = 25
MAX_RETRIES = 2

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


# =========================================
# HTTP REQUEST HANDLING
# =========================================

def fetch_url(url, timeout=REQUEST_TIMEOUT):

    last_error = None

    for attempt in range(MAX_RETRIES + 1):

        try:
            request = urllib.request.Request(
                url,
                headers=HEADERS
            )

            with urllib.request.urlopen(
                request,
                timeout=timeout
            ) as response:

                return response.read()

        except urllib.error.HTTPError as error:

            last_error = error

            try:
                details = error.read().decode(
                    "utf-8",
                    errors="replace"
                )
            except Exception:
                details = ""

            if error.code in (400, 401, 403, 404):
                raise RuntimeError(
                    f"HTTP {error.code}: {details[:300]}"
                )

        except Exception as error:
            last_error = error

        if attempt < MAX_RETRIES:
            time.sleep(2 * (attempt + 1))

    raise RuntimeError(
        f"Request failed: {str(last_error)[:300]}"
    )


def fetch_json(url):

    raw = fetch_url(url)

    try:
        return json.loads(raw.decode("utf-8"))
    except Exception as error:
        raise RuntimeError(
            f"Invalid API JSON: {str(error)[:200]}"
        )


# =========================================
# GOOGLE TRENDS
# =========================================

def fetch_google_trends():

    print("Fetching Google Trends India...")

    try:
        import xml.etree.ElementTree as ET

        content = fetch_url(TRENDS_URL)
        root = ET.fromstring(content)

        results = []
        seen = set()

        for item in root.findall(".//item"):

            topic = item.findtext("title")

            if not topic:
                continue

            topic = topic.strip()

            if topic.lower() in seen:
                continue

            seen.add(topic.lower())

            traffic = ""

            for element in item:

                if element.tag.endswith("approx_traffic"):
                    traffic = element.text or ""

            results.append({
                "topic": topic,
                "traffic": traffic
            })

        print("Google Trends topics:", len(results))

        return results[:20]

    except Exception as error:

        print(
            "Google Trends unavailable:",
            str(error)[:250]
        )

        return []


def traffic_number(value):

    if not value:
        return 0

    value = str(value).replace(",", "").upper()

    match = re.search(
        r"(\d+(?:\.\d+)?)\s*([KMB]?)",
        value
    )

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


# =========================================
# TREND CLASSIFICATION
# =========================================

def classify_trend(topic):

    value = topic.lower()

    keywords = {
        "Sports": [
            "cricket", "ipl", "match", "football",
            "world cup", "player", "team", "olympics"
        ],
        "Entertainment": [
            "actor", "actress", "celebrity", "song",
            "trailer", "show", "film", "movie"
        ],
        "Technology": [
            "ai", "technology", "mobile", "phone",
            "app", "software", "computer", "robot"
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
        ],
        "Psychology": [
            "psychology", "human behaviour",
            "brain", "mind", "memory"
        ]
    }

    for category, words in keywords.items():

        if has_term(value, words):
            return category

    return "Unclassified"


# =========================================
# YOUTUBE DATA API
# =========================================

def youtube_search(query):

    if not YOUTUBE_API_KEY:
        return [], 0

    published_after = (
        datetime.now(timezone.utc)
        - timedelta(days=30)
    ).isoformat().replace("+00:00", "Z")

    params = {
        "part": "snippet",
        "q": query,
        "type": "video",
        "order": "viewCount",
        "publishedAfter": published_after,
        "regionCode": "IN",
        "relevanceLanguage": "hi",
        "maxResults": MAX_RESULTS,
        "key": YOUTUBE_API_KEY
    }

    search_url = (
        "https://www.googleapis.com/youtube/v3/search?"
        + urllib.parse.urlencode(params)
    )

    search_data = fetch_json(search_url)

    items = search_data.get("items", [])

    total_results = search_data.get(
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

    stats_data = fetch_json(stats_url)

    videos = []

    for video in stats_data.get("items", []):

        snippet = video.get("snippet", {})
        statistics = video.get("statistics", {})

        try:
            views = int(statistics.get("viewCount", 0))
        except (ValueError, TypeError):
            views = 0

        published = snippet.get("publishedAt", "")

        try:
            published_date = datetime.fromisoformat(
                published.replace("Z", "+00:00")
            )

            age_seconds = max(
                1,
                (
                    datetime.now(timezone.utc)
                    - published_date
                ).total_seconds()
            )

            age_days = max(
                1,
                math.ceil(age_seconds / 86400)
            )

        except Exception:
            age_days = 30

        views_per_day = round(views / age_days)

        video_id = video.get("id", "")

        videos.append({
            "title": snippet.get("title", ""),
            "channel": snippet.get("channelTitle", ""),
            "published_at": published,
            "views": views,
            "age_days": age_days,
            "views_per_day": views_per_day,
            "video_id": video_id,
            "url": (
                "https://www.youtube.com/watch?v="
                + video_id
            )
        })

    videos.sort(
        key=lambda item: item["views_per_day"],
        reverse=True
    )

    return videos, total_results


# =========================================
# SCORING
# =========================================

def normalize_score(value, maximum):

    if maximum <= 0:
        return 0

    return round(
        min(
            100,
            (
                math.log1p(value)
                / math.log1p(maximum)
            ) * 100
        ),
        1
    )


def competition_signal(total):

    if total > 100000:
        return "high"

    if total > 10000:
        return "moderate"

    return "lower"


def unique_videos(videos):

    result = []
    seen = set()

    for video in videos:

        video_id = video.get("video_id")

        if not video_id or video_id in seen:
            continue

        seen.add(video_id)
        result.append(video)

    return result


# Editorial judgements (0-100), NOT measurements. Edit to taste.
# (evergreen, production feasibility, advertiser suitability)
EDITORIAL = {
    "Education": (85, 85, 90),
    "Science and Space": (80, 70, 85),
    "Technology": (50, 70, 85),
    "Business and Money": (65, 75, 90),
    "History and Documentary": (90, 70, 70),
    "Psychology": (85, 80, 75),
    "Mystery and Horror": (70, 65, 45),
    "Entertainment": (30, 35, 55),
    "Animals and Nature": (80, 75, 80),
    "Motivation and Career": (70, 80, 75),
    "Anime and Movies": (35, 20, 45),
    "Current Affairs": (20, 45, 35),
}


def previous_medians(today):
    """Median views/day per category from the latest earlier report."""
    reports = sorted(
        p for p in OUTPUT_DIR.glob("trend_research_*.json")
        if p.stem.rsplit("_", 1)[-1] < today
    )
    if not reports:
        return {}
    try:
        summary = json.loads(reports[-1].read_text(encoding="utf-8"))["category_summary"]
        return {
            name: item["median_views_per_day"]
            for name, item in summary.items()
            if item.get("median_views_per_day")
        }
    except Exception:
        return {}


def score_category(category, summary, maximum, previous_median):
    evergreen, feasibility, advertiser = EDITORIAL.get(category, (50, 50, 50))
    typical = summary["median_views_per_day"]
    demand = normalize_score(typical, maximum)
    parts = {
        "demand_measured": demand,
        "channel_spread_measured": (
            round(100 * summary["distinct_channels"] / summary["videos_analyzed"])
            if summary["videos_analyzed"] else 0
        ),
        "evergreen_editorial": evergreen,
        "feasibility_editorial": feasibility,
        "advertiser_editorial": advertiser,
    }
    weights = (0.40, 0.10, 0.20, 0.15, 0.15)
    score = round(sum(v * w for v, w in zip(parts.values(), weights)), 1) if typical else 0
    growth = (
        round(100 * (typical - previous_median) / previous_median, 1)
        if typical and previous_median else None
    )
    return {
        "score": score,
        "momentum_score": demand,
        "growth_vs_previous_run_percent": growth,
        "score_parts": parts,
        "explanation": (
            f"Median {typical} views/day in this sample; "
            f"growth {'unknown (no earlier run)' if growth is None else f'{growth}%'}; "
            "evergreen, feasibility and advertiser values are editorial estimates."
        ),
    }


# =========================================
# MAIN RESEARCH
# =========================================

def research_trends():

    today = run_date()

    print("================================")
    print("INTELLIGENT TREND RESEARCH")
    print("================================")

    google_trends = fetch_google_trends()

    category_videos = defaultdict(list)
    category_candidates = defaultdict(list)

    trend_data = []
    search_errors = []

    all_category_results = []

    # -------------------------------------
    # Research YouTube categories
    # -------------------------------------

    for category, query in CATEGORIES.items():

        print("\nResearching category:", category)

        try:

            videos, total = youtube_search(query)

            category_videos[category].extend(videos)

            category_candidates[category].extend(
                videos
            )

            all_category_results.append({
                "category": category,
                "query": query,
                "search_result_count": total,
                "competition_signal": competition_signal(
                    total
                ),
                "videos": videos
            })

            print("Videos found:", len(videos))

        except Exception as error:

            message = str(error)[:250]

            print(
                "Category research failed:",
                category,
                message
            )

            search_errors.append({
                "category": category,
                "error": message
            })

    # -------------------------------------
    # Research live Google Trends topics
    # -------------------------------------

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

            # Add live trend examples to the
            # relevant category candidate list.
            if category != "Unclassified":

                category_candidates[category].extend(
                    videos
                )

        except Exception as error:

            message = str(error)[:250]

            print(
                "Trend query failed:",
                topic,
                message
            )

            trend_data.append({
                "topic": topic,
                "category": category,
                "google_trend_traffic": trend["traffic"],
                "google_traffic_number": traffic_number(
                    trend["traffic"]
                ),
                "youtube_videos": [],
                "research_error": message
            })

    # -------------------------------------
    # Remove duplicate videos
    # -------------------------------------

    for category in list(category_videos.keys()):

        category_videos[category] = unique_videos(
            category_videos[category]
        )

    for category in list(category_candidates.keys()):

        category_candidates[category] = unique_videos(
            category_candidates[category]
        )

    # -------------------------------------
    # Calculate category momentum
    # -------------------------------------

    observed_values = []

    for videos in category_videos.values():

        for video in videos:
            observed_values.append(
                video["views_per_day"]
            )

    maximum_momentum = max(
        observed_values,
        default=0
    )

    category_summary = {}

    category_summary_ranked = []

    previous = previous_medians(today)

    for category in CATEGORIES:

        videos = category_videos.get(
            category,
            []
        )

        if videos:

            average_momentum = round(
                sum(
                    video["views_per_day"]
                    for video in videos
                ) / len(videos)
            )

            best_video = max(
                videos,
                key=lambda item: item["views_per_day"]
            )

            total_views = sum(
                video["views"]
                for video in videos
            )

        else:

            average_momentum = 0
            best_video = {}
            total_views = 0

        summary = {
            "category": category,
            "videos_analyzed": len(videos),
            "total_views": total_views,
            "average_views_per_day": average_momentum,
            "avg_views_per_day": average_momentum,
            "median_views_per_day": (
                round(median(v["views_per_day"] for v in videos)) if videos else 0
            ),
            "distinct_channels": len({v.get("channel") for v in videos}),
            "best_observed_views_per_day": best_video.get("views_per_day", 0),
            "best_video_title": best_video.get("title", ""),
            "best_video_url": best_video.get("url", ""),
        }
        summary.update(score_category(
            category, summary, maximum_momentum, previous.get(category)
        ))

        category_summary[category] = summary

        category_summary_ranked.append(summary)

    category_summary_ranked.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    # -------------------------------------
    # Prepare candidate lists for AI Director
    # -------------------------------------

    for category in CATEGORIES:

        videos = category_candidates.get(
            category,
            []
        )

        videos.sort(
            key=lambda item: item["views_per_day"],
            reverse=True
        )

        category_candidates[category] = [
            {
                "title": video["title"],
                "views": video["views"],
                "views_per_day": video["views_per_day"],
                "channel": video["channel"],
                "url": video["url"],
                "video_id": video["video_id"]
            }
            for video in videos[:10]
        ]

    # -------------------------------------
    # Additional live trend candidates
    # -------------------------------------

    for trend in trend_data:

        category = trend.get(
            "category",
            "Unclassified"
        )

        if category not in category_candidates:
            category_candidates[category] = []

        for video in trend.get("youtube_videos", []):

            category_candidates[category].append({
                "title": video.get("title", ""),
                "views": video.get("views", 0),
                "views_per_day": video.get(
                    "views_per_day", 0
                ),
                "channel": video.get("channel", ""),
                "url": video.get("url", ""),
                "video_id": video.get("video_id", "")
            })

        category_candidates[category] = (
            category_candidates[category][:15]
        )

    # -------------------------------------
    # Final report
    # -------------------------------------

    report = {

        "date": today,

        "country": "India",

        "youtube_api_configured": bool(
            YOUTUBE_API_KEY
        ),

        "google_trend_topics_found": len(
            google_trends
        ),

        "youtube_categories_researched": len(
            CATEGORIES
        ),

        # Dictionary format for AI Director.
        "category_summary": category_summary,

        # Ranked list for reporting and review.
        "category_summary_ranked": (
            category_summary_ranked
        ),

        "live_google_trends": trend_data,

        # Category name -> video candidate list.
        "category_candidates": dict(
            category_candidates
        ),

        "category_research_details": (
            all_category_results
        ),

        "research_errors": search_errors,

        "scoring_notes": [

            "Views per day are calculated from public video views and upload age.",

            "Momentum scores are relative comparisons within this research run.",

            "Google Trends RSS availability may vary.",

            "Search result count is a rough supply signal, not verified competition.",

            "Views do not reveal click-through rate or audience retention.",

            "Recent video performance does not guarantee future performance.",

            "No missing API data or unavailable trends are fabricated."

        ]

    }

    # -------------------------------------
    # Save report
    # -------------------------------------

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

    print("\n================================")
    print("TREND RESEARCH COMPLETED")
    print("================================")

    print(
        "Categories:",
        len(category_summary)
    )

    print(
        "Live trends:",
        len(trend_data)
    )

    print(
        "YouTube API:",
        bool(YOUTUBE_API_KEY)
    )

    print("Saved:", filename)

    print("\nTOP CATEGORY SIGNALS:")

    for item in category_summary_ranked[:5]:

        print(
            item["category"],
            "| Score:",
            item["score"],
            "| Average views/day:",
            item["average_views_per_day"]
        )

    return report


if __name__ == "__main__":

    research_trends()
