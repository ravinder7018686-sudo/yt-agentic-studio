
import os
import re
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
PUBLIC = ROOT / "public"

API_URL = "https://pixabay.com/api/videos/"
API_KEY = os.getenv("PIXABAY_API_KEY", "")
USER_AGENT = "YTAgenticStudio/2.0"

MAX_DOWNLOAD_BYTES = 15 * 1024 * 1024
MAX_RESULTS = 20
MIN_RELEVANCE = 2

STOPWORDS = {
    "the", "and", "with", "from", "into", "over",
    "under", "this", "that", "there", "their",
    "show", "shows", "showing", "scene", "visual",
    "cinematic", "camera", "slow", "motion",
    "close", "wide", "shot", "beautiful",
    "dramatic", "atmosphere", "environment",
    "background", "light", "lighting"
}


def clean(value, limit=180):
    value = re.sub(r"\s+", " ", str(value or ""))
    return value.strip()[:limit]


def tokens(value):
    words = re.findall(
        r"[a-zA-Z0-9]+",
        str(value or "").lower()
    )

    return {
        word for word in words
        if len(word) > 2 and word not in STOPWORDS
    }


def make_query(video, scene):
    # Use scene-specific visual information first.
    visual = clean(scene.get("visual", ""), 160)
    action = clean(scene.get("action", ""), 100)
    topic = clean(video.get("topic", ""), 80)

    primary = visual + " " + action

    primary_tokens = tokens(primary)
    topic_tokens = tokens(topic)

    # Add only a small amount of topic context.
    combined = list(primary_tokens)

    for word in topic_tokens:
        if word not in combined:
            combined.append(word)

    query = " ".join(combined[:7])

    # Pixabay works best with concise English search terms.
    if not query:
        query = " ".join(list(topic_tokens)[:5])

    return query


def search_pixabay(query):
    if not API_KEY:
        raise RuntimeError(
            "PIXABAY_API_KEY GitHub Secret is missing"
        )

    params = {
        "key": API_KEY,
        "q": query,
        "video_type": "all",
        "per_page": MAX_RESULTS,
        "safesearch": "true",
        "order": "popular"
    }

    url = API_URL + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(
        request,
        timeout=30
    ) as response:
        data = json.loads(
            response.read().decode("utf-8")
        )

    return data.get("hits", [])


def score_hit(hit, query, is_short):
    tags = str(hit.get("tags", "")).lower()
    title_tokens = tokens(tags)
    query_tokens = tokens(query)

    if not query_tokens:
        return 0

    overlap = len(query_tokens & title_tokens)

    # Reward clips matching multiple scene-specific words.
    score = overlap * 3

    width = 0
    height = 0
    duration = int(hit.get("duration", 0))

    videos = hit.get("videos", {})

    selected = (
        videos.get("medium")
        or videos.get("small")
        or videos.get("large")
    )

    if not selected:
        return 0

    width = int(selected.get("width", 0))
    height = int(selected.get("height", 0))

    if width < 400 or height < 220 or duration < 3:
        return 0

    ratio = width / max(1, height)

    if is_short:
        if ratio < 1.0:
            score += 2
        elif ratio > 2.2:
            score -= 2
    else:
        if 1.3 <= ratio <= 2.0:
            score += 2
        elif ratio < 1.0:
            score -= 2

    if duration >= 5:
        score += 1

    return score


def choose_video(hits, query, is_short, used_ids):
    candidates = []

    for hit in hits:
        clip_id = str(hit.get("id", ""))

        if not clip_id or clip_id in used_ids:
            continue

        score = score_hit(
            hit,
            query,
            is_short
        )

        if score < MIN_RELEVANCE:
            continue

        videos = hit.get("videos", {})

        selected = (
            videos.get("medium")
            or videos.get("small")
            or videos.get("large")
        )

        if not selected:
            continue

        candidates.append({
            "score": score,
            "url": selected.get("url"),
            "width": int(selected.get("width", 0)),
            "height": int(selected.get("height", 0)),
            "duration": int(hit.get("duration", 0)),
            "id": clip_id,
            "page": hit.get("pageURL", ""),
            "user": hit.get("user", "Unknown"),
            "tags": hit.get("tags", "")
        })

    if not candidates:
        return None

    candidates.sort(
        key=lambda item: (
            item["score"],
            min(item["duration"], 30),
            item["width"] * item["height"]
        ),
        reverse=True
    )

    return candidates[0]


def download_clip(info, destination):
    url = info.get("url")

    if not url:
        return False

    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(
        request,
        timeout=60
    ) as response:

        content_length = response.headers.get(
            "Content-Length"
        )

        if (
            content_length
            and int(content_length) > MAX_DOWNLOAD_BYTES
        ):
            print("Clip skipped: file too large")
            return False

        data = response.read(
            MAX_DOWNLOAD_BYTES + 1
        )

    if len(data) > MAX_DOWNLOAD_BYTES:
        print("Clip skipped: download limit exceeded")
        return False

    if len(data) < 10000 or data[4:8] != b"ftyp":
        print("Clip skipped: invalid MP4")
        return False

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    destination.write_bytes(data)

    return True


def attach_stock_footage(videos, date):
    if not API_KEY:
        print(
            "Pixabay key unavailable. "
            "Using image-based fallback."
        )
        return videos

    folder = PUBLIC / "stock" / date
    folder.mkdir(
        parents=True,
        exist_ok=True
    )

    used_ids = set()
    credits = []
    downloaded = 0
    skipped = 0

    for video_number, video in enumerate(
        videos,
        start=1
    ):
        scenes = video.get("scene_plan", [])

        is_short = video.get("type") == "short"

        print(
            "\nVIDEO",
            video_number,
            "TYPE:",
            video.get("type"),
            "SCENES:",
            len(scenes)
        )

        for scene_number, scene in enumerate(
            scenes,
            start=1
        ):
            if not isinstance(scene, dict):
                continue

            # Do not overwrite an already attached clip.
            if scene.get("video_clip"):
                continue

            query = make_query(video, scene)

            if not query:
                print(
                    "Scene", scene_number,
                    "has no useful search description"
                )
                skipped += 1
                continue

            print(
                "Scene",
                scene_number,
                "search:",
                query
            )

            try:
                hits = search_pixabay(query)

                selected = choose_video(
                    hits,
                    query,
                    is_short,
                    used_ids
                )

                if not selected:
                    print(
                        "No relevant clip found. "
                        "Keeping fallback:",
                        scene_number
                    )
                    skipped += 1
                    continue

                clip_id = selected["id"]

                filename = (
                    f"video_{video_number}_"
                    f"scene_{scene_number}_"
                    f"{clip_id}.mp4"
                )

                destination = folder / filename

                if not destination.exists():
                    success = download_clip(
                        selected,
                        destination
                    )

                    if not success:
                        skipped += 1
                        continue

                relative_path = (
                    Path("stock")
                    / date
                    / filename
                ).as_posix()

                scene["video_clip"] = relative_path
                used_ids.add(clip_id)
                downloaded += 1

                credits.append({
                    "video_number": video_number,
                    "scene_number": scene_number,
                    "pixabay_id": clip_id,
                    "creator": selected["user"],
                    "source_page": selected["page"],
                    "tags": selected["tags"],
                    "search_query": query,
                    "relevance_score": selected["score"],
                    "duration_seconds": selected["duration"]
                })

                print(
                    "Selected:",
                    relative_path,
                    "score:",
                    selected["score"],
                    "tags:",
                    selected["tags"]
                )

                time.sleep(0.35)

            except Exception as error:
                print(
                    "Stock footage error:",
                    str(error)[:250]
                )
                skipped += 1

    credit_file = folder / "stock_credits.json"

    with open(
        credit_file,
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            credits,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("\nSTOCK FOOTAGE SUMMARY")
    print("Downloaded:", downloaded)
    print("Skipped:", skipped)
    print("Unique clips:", len(used_ids))

    return videos
