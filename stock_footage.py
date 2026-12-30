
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
USER_AGENT = "YTAgenticStudio/4.0"

MAX_DOWNLOAD_BYTES = 15 * 1024 * 1024
MAX_RESULTS = 20
MIN_RELEVANCE = 7
MAX_CANDIDATES = 8

STOPWORDS = {
    "the", "and", "with", "from", "into", "over", "under",
    "this", "that", "there", "their", "show", "shows",
    "showing", "scene", "visual", "cinematic", "camera",
    "slow", "motion", "close", "wide", "shot", "beautiful",
    "dramatic", "atmosphere", "environment", "background",
    "light", "lighting", "video", "footage", "image",
    "person", "people", "someone", "something", "around",
    "through", "while", "after", "before", "being", "where",
    "which", "what", "when", "make", "made", "making",
    "looks", "looking", "moves", "moving", "appears",
    "appearing", "slowly", "quickly", "carefully",
    "beautifully", "happy", "sad", "emotional", "family",
    "mother", "father", "kids", "children", "shot",
    "high", "quality", "realistic", "professional"
}


def clean(value, limit=200):
    value = re.sub(r"\s+", " ", str(value or ""))
    return value.strip()[:limit]


def tokens(value):
    words = re.findall(r"[a-zA-Z0-9]+", str(value or "").lower())
    result = []

    for word in words:
        if len(word) > 2 and word not in STOPWORDS:
            if word not in result:
                result.append(word)

    return result


def make_queries(video, scene):
    visual = clean(scene.get("visual", ""))
    action = clean(scene.get("action", ""))
    topic = clean(video.get("topic", ""))

    scene_words = tokens(visual + " " + action)
    topic_words = tokens(topic)

    if not scene_words:
        return []

    queries = []

    # First search: most specific scene description.
    queries.append(" ".join(scene_words[:5]))

    # Alternative searches using fewer scene keywords.
    if len(scene_words) >= 4:
        queries.append(" ".join(scene_words[:4]))

    if len(scene_words) >= 3:
        queries.append(" ".join(scene_words[:3]))

    if len(scene_words) >= 2:
        queries.append(" ".join(scene_words[:2]))

    # Add topic context only as a secondary alternative.
    if topic_words:
        combined = scene_words[:3] + topic_words[:2]
        queries.append(" ".join(dict.fromkeys(combined)))

    unique = []
    for query in queries:
        query = clean(query, 100)
        if query and query not in unique:
            unique.append(query)

    return unique[:5]


def search_pixabay(query):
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

    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))

    return data.get("hits", [])


def safe_int(value, default=0):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return default


def score_hit(hit, video, scene, is_short):
    tag_words = set(tokens(hit.get("tags", "")))

    scene_words = set(tokens(
        clean(scene.get("visual", "")) + " " +
        clean(scene.get("action", ""))
    ))

    topic_words = set(tokens(video.get("topic", "")))

    if not tag_words or not scene_words:
        return 0

    scene_matches = scene_words & tag_words
    topic_matches = topic_words & tag_words

    # Scene relevance is mandatory. Topic relevance alone
    # must never make an unrelated clip acceptable.
    if not scene_matches:
        return 0

    # Require at least two direct scene matches when possible.
    if len(scene_words) >= 2 and len(scene_matches) < 2:
        return 0

    score = len(scene_matches) * 7
    score += len(topic_matches - scene_matches)

    duration = safe_int(hit.get("duration"))

    if duration < 3:
        return 0

    if duration >= 5:
        score += 1

    variants = hit.get("videos", {})
    usable = []

    for name in ("medium", "small", "tiny", "large"):
        variant = variants.get(name) or {}
        width = safe_int(variant.get("width"))
        height = safe_int(variant.get("height"))

        if variant.get("url") and width >= 300 and height >= 180:
            usable.append(variant)

    if not usable:
        return 0

    # Prefer the medium variant for aspect-ratio evaluation.
    preferred = variants.get("medium") or variants.get("small") or {}
    width = safe_int(preferred.get("width"))
    height = max(1, safe_int(preferred.get("height"), 1))
    ratio = width / height

    if is_short:
        if ratio < 1.0:
            score += 3
        elif ratio > 2.2:
            score -= 2
    else:
        if 1.3 <= ratio <= 2.0:
            score += 3
        elif ratio < 1.0:
            score -= 2

    return score


def collect_candidates(video, scene, is_short, used_ids):
    all_hits = {}
    queries = make_queries(video, scene)

    if not queries:
        print("No usable English scene keywords.")
        return [], queries

    for query in queries:
        print("Pixabay search:", query)

        try:
            hits = search_pixabay(query)

            for hit in hits:
                clip_id = str(hit.get("id", ""))

                if clip_id and clip_id not in used_ids:
                    all_hits[clip_id] = hit

            # Stop searching if enough possible results exist.
            if len(all_hits) >= MAX_CANDIDATES * 2:
                break

            time.sleep(0.25)

        except Exception as error:
            print("Search attempt failed:", str(error)[:160])

    candidates = []

    for clip_id, hit in all_hits.items():
        score = score_hit(hit, video, scene, is_short)

        if score < MIN_RELEVANCE:
            continue

        candidates.append({
            "score": score,
            "id": clip_id,
            "videos": hit.get("videos", {}),
            "duration": safe_int(hit.get("duration")),
            "page": hit.get("pageURL", ""),
            "user": hit.get("user", "Unknown"),
            "tags": hit.get("tags", "")
        })

    candidates.sort(
        key=lambda item: (
            item["score"],
            min(item["duration"], 30)
        ),
        reverse=True
    )

    return candidates[:MAX_CANDIDATES], queries


def download_variant(variant, destination):
    url = variant.get("url")

    if not url:
        return False

    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT}
    )

    temporary = destination.with_suffix(".part")

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content_length = response.headers.get("Content-Length")

            if content_length:
                try:
                    if int(content_length) > MAX_DOWNLOAD_BYTES:
                        print("File too large. Trying another variant.")
                        return False
                except ValueError:
                    pass

            data = response.read(MAX_DOWNLOAD_BYTES + 1)

        if len(data) > MAX_DOWNLOAD_BYTES:
            print("Download limit exceeded.")
            return False

        if len(data) < 10000 or data[4:8] != b"ftyp":
            print("Invalid MP4 file.")
            return False

        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_bytes(data)
        temporary.replace(destination)

        return True

    except Exception as error:
        print("Download failed:", str(error)[:160])
        temporary.unlink(missing_ok=True)
        return False


def download_clip(candidate, destination):
    variants = candidate.get("videos", {})

    for name in ("medium", "small", "tiny", "large"):
        variant = variants.get(name) or {}

        width = safe_int(variant.get("width"))
        height = safe_int(variant.get("height"))
        size = safe_int(variant.get("size"))

        if not variant.get("url"):
            continue

        if width < 300 or height < 180:
            continue

        if size > MAX_DOWNLOAD_BYTES:
            continue

        print("Trying video quality:", name)

        if download_variant(variant, destination):
            return name

    return None


def attach_stock_footage(videos, date):
    if not API_KEY:
        print("PIXABAY_API_KEY missing. Using fallback visuals.")
        return videos

    folder = PUBLIC / "stock" / date
    folder.mkdir(parents=True, exist_ok=True)

    used_ids = set()
    credits = []
    downloaded = 0
    skipped = 0

    for video_number, video in enumerate(videos, start=1):
        scenes = video.get("scene_plan", [])
        is_short = video.get("type") == "short"

        print(
            "\nVIDEO", video_number,
            "| TYPE:", video.get("type"),
            "| SCENES:", len(scenes)
        )

        for scene_number, scene in enumerate(scenes, start=1):
            if not isinstance(scene, dict):
                skipped += 1
                continue

            if scene.get("video_clip"):
                continue

            candidates, queries = collect_candidates(
                video, scene, is_short, used_ids
            )

            if not candidates:
                print(
                    "No strong scene match. "
                    "Keeping fallback instead of unrelated footage."
                )
                skipped += 1
                continue

            selected = None
            selected_variant = None
            destination = None

            for candidate in candidates:
                clip_id = candidate["id"]

                filename = (
                    f"video_{video_number}_"
                    f"scene_{scene_number}_"
                    f"{clip_id}.mp4"
                )

                candidate_path = folder / filename

                # Reuse only a valid existing file.
                if candidate_path.exists():
                    size = candidate_path.stat().st_size

                    if 10000 <= size <= MAX_DOWNLOAD_BYTES:
                        selected = candidate
                        selected_variant = "existing"
                        destination = candidate_path
                        break

                    candidate_path.unlink(missing_ok=True)

                variant = download_clip(candidate, candidate_path)

                if variant:
                    selected = candidate
                    selected_variant = variant
                    destination = candidate_path
                    break

                print("Candidate failed. Trying next match.")

            if not selected:
                print("No candidate downloaded. Using fallback.")
                skipped += 1
                continue

            clip_id = selected["id"]

            relative_path = (
                Path("stock") / date / destination.name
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
                "search_queries": queries,
                "relevance_score": selected["score"],
                "duration_seconds": selected["duration"],
                "download_variant": selected_variant,
                "file_size_bytes": destination.stat().st_size
            })

            print(
                "SELECTED:", relative_path,
                "| SCORE:", selected["score"],
                "| TAGS:", selected["tags"]
            )

            time.sleep(0.3)

    credit_file = folder / "stock_credits.json"

    with open(credit_file, "w", encoding="utf-8") as file:
        json.dump(credits, file, ensure_ascii=False, indent=2)

    print("\nSTOCK FOOTAGE SUMMARY")
    print("Downloaded:", downloaded)
    print("Skipped:", skipped)
    print("Unique clips:", len(used_ids))
    print("Maximum clip size:", MAX_DOWNLOAD_BYTES)

    return videos
