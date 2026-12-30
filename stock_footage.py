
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
USER_AGENT = "YTAgenticStudio/3.0"

MAX_DOWNLOAD_BYTES = 15 * 1024 * 1024
MAX_RESULTS = 20
MIN_RELEVANCE = 5

STOPWORDS = {
    "the", "and", "with", "from", "into", "over",
    "under", "this", "that", "there", "their",
    "show", "shows", "showing", "scene", "visual",
    "cinematic", "camera", "slow", "motion",
    "close", "wide", "shot", "beautiful",
    "dramatic", "atmosphere", "environment",
    "background", "light", "lighting", "video",
    "footage", "image", "person", "people",
    "someone", "something", "around", "through",
    "while", "after", "before", "being", "where",
    "which", "what", "when", "this", "that",
    "make", "made", "making", "looks", "looking",
    "moves", "moving", "appears", "appearing",
    "slowly", "quickly", "carefully", "beautifully",
    "happy", "sad", "emotional", "dramatic",
    "family", "mother", "father", "kids", "children"
}


def clean(value, limit=180):
    value = re.sub(r"\s+", " ", str(value or ""))
    return value.strip()[:limit]


def tokens(value):
    words = re.findall(
        r"[a-zA-Z0-9]+",
        str(value or "").lower()
    )

    result = []

    for word in words:
        if len(word) > 2 and word not in STOPWORDS:
            if word not in result:
                result.append(word)

    return result


def make_query(video, scene):
    visual = clean(scene.get("visual", ""), 180)
    action = clean(scene.get("action", ""), 120)
    topic = clean(video.get("topic", ""), 100)

    scene_words = tokens(visual + " " + action)
    topic_words = tokens(topic)

    # Scene-specific words come first.
    query_words = list(scene_words)

    # Add topic context only when useful.
    for word in topic_words:
        if word not in query_words:
            query_words.append(word)

    return " ".join(query_words[:7])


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


def score_hit(hit, video, scene, is_short):
    tag_words = set(tokens(hit.get("tags", "")))

    scene_words = set(tokens(
        str(scene.get("visual", "")) + " " +
        str(scene.get("action", ""))
    ))

    topic_words = set(tokens(video.get("topic", "")))

    if not tag_words or not scene_words:
        return 0

    scene_matches = scene_words & tag_words
    topic_matches = topic_words & tag_words

    # Reject unrelated clips even if the topic is broad.
    if not scene_matches:
        return 0

    # Require at least two meaningful matches overall
    # unless the scene has only one usable keyword.
    total_matches = scene_matches | topic_matches

    if len(scene_words) >= 2 and len(total_matches) < 2:
        return 0

    score = len(scene_matches) * 5
    score += len(topic_matches - scene_matches) * 2

    duration = int(hit.get("duration", 0))

    if duration < 3:
        return 0

    if duration >= 5:
        score += 1

    videos = hit.get("videos", {})

    usable_variant = False

    for name in ("medium", "small", "tiny", "large"):
        variant = videos.get(name)

        if not variant or not variant.get("url"):
            continue

        width = int(variant.get("width", 0))
        height = int(variant.get("height", 0))

        if width >= 300 and height >= 180:
            usable_variant = True
            break

    if not usable_variant:
        return 0

    # Prefer a useful aspect ratio for the final video.
    preferred = videos.get("medium") or videos.get("small") or {}

    width = int(preferred.get("width", 0))
    height = int(preferred.get("height", 0))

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

    return score


def choose_video(hits, video, scene, is_short, used_ids):
    candidates = []

    for hit in hits:
        clip_id = str(hit.get("id", ""))

        if not clip_id or clip_id in used_ids:
            continue

        score = score_hit(
            hit,
            video,
            scene,
            is_short
        )

        if score < MIN_RELEVANCE:
            continue

        candidates.append({
            "score": score,
            "id": clip_id,
            "videos": hit.get("videos", {}),
            "duration": int(hit.get("duration", 0)),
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

    return candidates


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
        with urllib.request.urlopen(
            request,
            timeout=60
        ) as response:

            content_length = response.headers.get(
                "Content-Length"
            )

            if content_length:
                try:
                    if int(content_length) > MAX_DOWNLOAD_BYTES:
                        print("Variant too large. Trying another size.")
                        return False
                except ValueError:
                    pass

            data = response.read(
                MAX_DOWNLOAD_BYTES + 1
            )

        if len(data) > MAX_DOWNLOAD_BYTES:
            print("Download limit exceeded. Trying another size.")
            return False

        if len(data) < 10000 or data[4:8] != b"ftyp":
            print("Invalid MP4 variant.")
            return False

        destination.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temporary.write_bytes(data)
        temporary.replace(destination)

        return True

    except Exception as error:
        print("Variant download failed:", str(error)[:180])
        temporary.unlink(missing_ok=True)
        return False


def download_clip(candidate, destination):
    videos = candidate.get("videos", {})

    # Try medium first. If it is too large, try smaller versions.
    variant_order = ("medium", "small", "tiny", "large")

    for variant_name in variant_order:
        variant = videos.get(variant_name)

        if not variant or not variant.get("url"):
            continue

        width = int(variant.get("width", 0))
        height = int(variant.get("height", 0))
        declared_size = int(variant.get("size", 0) or 0)

        if width < 300 or height < 180:
            continue

        if declared_size > MAX_DOWNLOAD_BYTES:
            print(
                variant_name,
                "variant exceeds size limit."
            )
            continue

        print("Trying Pixabay variant:", variant_name)

        if download_variant(variant, destination):
            return variant_name

    return None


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

    for video_number, video in enumerate(videos, start=1):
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

        for scene_number, scene in enumerate(scenes, start=1):
            if not isinstance(scene, dict):
                continue

            if scene.get("video_clip"):
                continue

            query = make_query(video, scene)

            if not query:
                print("No useful scene search terms.")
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

                candidates = choose_video(
                    hits,
                    video,
                    scene,
                    is_short,
                    used_ids
                )

                if not candidates:
                    print(
                        "No sufficiently relevant clip. "
                        "Keeping fallback."
                    )
                    skipped += 1
                    continue

                selected = None
                selected_variant = None
                destination = None

                # Try the best candidate first, then alternatives.
                for candidate in candidates:
                    clip_id = candidate["id"]

                    filename = (
                        f"video_{video_number}_"
                        f"scene_{scene_number}_"
                        f"{clip_id}.mp4"
                    )

                    candidate_path = folder / filename

                    if candidate_path.exists():
                        if (
                            candidate_path.stat().st_size > 10000
                            and candidate_path.stat().st_size <= MAX_DOWNLOAD_BYTES
                        ):
                            selected = candidate
                            selected_variant = "existing"
                            destination = candidate_path
                            break
                        else:
                            candidate_path.unlink(missing_ok=True)

                    variant = download_clip(
                        candidate,
                        candidate_path
                    )

                    if variant:
                        selected = candidate
                        selected_variant = variant
                        destination = candidate_path
                        break

                    print(
                        "Candidate failed. Trying next relevant clip."
                    )

                if not selected:
                    print(
                        "All candidate downloads failed. "
                        "Keeping fallback."
                    )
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
                    "search_query": query,
                    "relevance_score": selected["score"],
                    "duration_seconds": selected["duration"],
                    "download_variant": selected_variant,
                    "file_size_bytes": destination.stat().st_size
                })

                print(
                    "Selected:",
                    relative_path,
                    "variant:",
                    selected_variant,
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
    print("Maximum clip size:", MAX_DOWNLOAD_BYTES)

    return videos
