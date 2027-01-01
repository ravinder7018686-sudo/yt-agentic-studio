
import os
import re
import json
import time
import subprocess
import urllib.parse
import urllib.request

from pathlib import Path
from statistics import pstdev
from datetime import datetime, timezone

ROOT = Path(__file__).parent
PUBLIC = ROOT / "public"
API_URL = "https://pixabay.com/api/videos/"
API_KEY = os.getenv("PIXABAY_API_KEY", "")
USER_AGENT = "YTAgenticStudio/6.0"

MAX_DOWNLOAD_BYTES = 15 * 1024 * 1024
MAX_RESULTS = 20
MAX_CANDIDATES = 10
MIN_CLIP_DURATION = 3
MIN_RELEVANCE = 22

STOPWORDS = {
    "the", "and", "with", "from", "into", "over", "under",
    "this", "that", "there", "their", "show", "shows",
    "showing", "scene", "visual", "cinematic", "camera",
    "slow", "motion", "close", "wide", "shot", "beautiful",
    "dramatic", "atmosphere", "environment", "background",
    "light", "lighting", "video", "footage", "image",
    "someone", "something", "around", "through", "while",
    "after", "before", "being", "where", "which", "what",
    "when", "make", "made", "making", "looks", "looking",
    "moves", "moving", "appears", "appearing", "slowly",
    "quickly", "carefully", "beautifully", "high", "quality",
    "realistic", "professional", "original", "animation",
    "animated", "illustration", "style", "appropriate",
    "relevant", "natural", "actual", "specific", "primary",
    "subject", "objects", "details", "exact", "view",
    "frame", "framing", "movement", "action", "using",
    "create", "created", "depict", "depicts"
}

SUBJECT_GROUPS = {
    "cricket": {"cricket", "batsman", "batter", "bowler", "wicket", "stumps"},
    "football": {"football", "soccer", "goalkeeper", "goalpost", "footballer"},
    "basketball": {"basketball", "hoop", "dunk", "layup"},
    "tennis": {"tennis", "tennisball", "racket", "racquet"},
    "rabbit": {"rabbit", "bunny", "hare"},
    "fox": {"fox", "foxes"},
    "wolf": {"wolf", "wolves"},
    "dog": {"dog", "puppy", "canine"},
    "cat": {"cat", "kitten", "feline"},
    "elephant": {"elephant", "elephants"},
    "tiger": {"tiger", "tigers"},
    "lion": {"lion", "lions"},
    "bear": {"bear", "bears"},
    "deer": {"deer", "fawn"},
    "snake": {"snake", "serpent"},
    "eagle": {"eagle", "eagles"},
    "horse": {"horse", "horses"},
    "monkey": {"monkey", "monkeys"},
}


def clean(value, limit=250):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def tokens(value):
    words = re.findall(r"[a-zA-Z0-9]+", str(value or "").lower())
    result = []

    for word in words:
        if len(word) > 2 and word not in STOPWORDS:
            if word not in result:
                result.append(word)

    return result


def normalize(words):
    result = set()

    for word in words:
        result.add(word)

        if len(word) > 4 and word.endswith("ies"):
            result.add(word[:-3] + "y")
        elif len(word) > 4 and word.endswith("s"):
            result.add(word[:-1])

    return result


def safe_int(value, default=0):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return default


def subject_groups(words):
    return {
        name for name, terms in SUBJECT_GROUPS.items()
        if words & terms
    }


def has_subject_conflict(scene_words, tag_words):
    expected = subject_groups(scene_words)
    actual = subject_groups(tag_words)

    return bool(expected and actual and not expected.intersection(actual))


def make_queries(video, scene):
    wanted = tokens(scene.get("stock_query", ""))

    if wanted:
        return list(dict.fromkeys(
            [" ".join(wanted[:3]), " ".join(wanted[:2]), wanted[0]]
        ))

    visual = tokens(scene.get("visual", ""))
    action = tokens(scene.get("action", ""))
    topic = tokens(video.get("topic", ""))

    if not visual:
        visual = action

    if not visual:
        return []

    queries = [
        " ".join(visual[:5]),
        " ".join(visual[:4]),
        " ".join(visual[:3]),
    ]

    if action:
        queries.append(" ".join(visual[:3] + action[:2]))

    if topic:
        queries.append(" ".join(visual[:3] + topic[:2]))

    return list(dict.fromkeys(clean(q, 100) for q in queries if q))[:5]


def search_pixabay(query):
    params = {
        "key": API_KEY,
        "q": query,
        # real camera footage only: cartoon silhouettes rarely fit narration
        "video_type": "film",
        "per_page": MAX_RESULTS,
        "safesearch": "true",
        "order": "popular",
    }

    url = API_URL + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))

    return data.get("hits", [])


def usable_variants(hit):
    variants = hit.get("videos", {})
    usable = []

    for name in ("large", "medium", "small", "tiny"):
        variant = variants.get(name) or {}
        width = safe_int(variant.get("width"))
        height = safe_int(variant.get("height"))

        if (
            variant.get("url")
            and width >= 480
            and height >= 270
        ):
            usable.append((name, variant))

    return usable


def score_hit(hit, video, scene, is_short):
    tag_words = normalize(tokens(hit.get("tags", "").replace(",", " ")))
    visual_words = normalize(tokens(scene.get("visual", "")))
    action_words = normalize(tokens(scene.get("action", "")))
    topic_words = normalize(tokens(video.get("topic", "")))

    if not tag_words or not visual_words:
        return 0

    wanted = tokens(scene.get("stock_query", ""))

    if wanted and not normalize(wanted[:1]) & tag_words:
        return 0

    if has_subject_conflict(visual_words | action_words, tag_words):
        return 0

    visual_matches = visual_words & tag_words
    action_matches = action_words & tag_words
    topic_matches = topic_words & tag_words

    if not wanted:
        if not visual_matches:
            return 0

        # Stronger matching: require multiple subject terms when possible.
        if len(visual_words) >= 3 and len(visual_matches) < 2:
            return 0

    score = len(visual_matches) * 10
    if wanted:
        score += 30 + 10 * len(normalize(wanted[1:]) & tag_words)
    score += min(len(action_matches), 3) * 4
    score += min(len(topic_matches), 2) * 2

    duration = safe_int(hit.get("duration"))

    if duration < MIN_CLIP_DURATION:
        return 0

    if duration >= 6:
        score += 3

    variants = usable_variants(hit)

    if not variants:
        return 0

    best = variants[0][1]
    width = safe_int(best.get("width"))
    height = max(1, safe_int(best.get("height")))
    ratio = width / height

    if is_short:
        if ratio < 1.0:
            score += 5
        elif ratio > 2.2:
            score -= 4
    else:
        if 1.3 <= ratio <= 2.0:
            score += 5
        elif ratio < 1.0:
            score -= 3

    return score


def collect_candidates(video, scene, is_short, used_ids):
    all_hits = {}
    queries = make_queries(video, scene)

    for query in queries:
        print("Pixabay search:", query)

        try:
            for hit in search_pixabay(query):
                clip_id = str(hit.get("id", ""))

                if clip_id and clip_id not in used_ids:
                    all_hits[clip_id] = hit

            if len(all_hits) >= MAX_CANDIDATES * 3:
                break

            time.sleep(0.25)

        except Exception as error:
            print("Search failed:", str(error)[:160])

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
            "tags": hit.get("tags", ""),
        })

    candidates.sort(
        key=lambda item: (item["score"], min(item["duration"], 30)),
        reverse=True,
    )

    return candidates[:MAX_CANDIDATES], queries


def verify_mp4(path):
    if not path.exists() or path.stat().st_size < 10000:
        return False

    try:
        with open(path, "rb") as file:
            header = file.read(12)

        if len(header) < 12 or header[4:8] != b"ftyp":
            return False

        result = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )

        if result.returncode != 0:
            return False

        return float(result.stdout.strip()) >= MIN_CLIP_DURATION

    except Exception as error:
        print("Video verification failed:", str(error)[:120])
        return False


def clip_seconds(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, timeout=20,
    )
    try:
        return round(float(result.stdout.strip()), 3)
    except ValueError:
        return 0


def has_blank_frames(path):
    """True if the opening seconds contain an empty (single colour) picture."""
    for second in (0.1, 1.0, 2.0):
        frame = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", str(second), "-i", str(path),
             "-frames:v", "1", "-vf", "scale=64:64", "-pix_fmt", "gray",
             "-f", "rawvideo", "-"],
            capture_output=True, timeout=30,
        ).stdout

        if frame and pstdev(frame) < 8:
            return True

    return False


def fill_gaps(video_number, scenes, credits):
    """Give unmatched scenes the nearest clip of the same video."""
    matched = [i for i, s in enumerate(scenes) if s.get("video_clip")]

    for index, scene in enumerate(scenes):
        if scene.get("video_clip") or not matched:
            continue

        nearest = min(matched, key=lambda i: abs(i - index))
        scene["video_clip"] = scenes[nearest]["video_clip"]
        scene["clip_seconds"] = scenes[nearest].get("clip_seconds", 0)

        for item in list(credits):
            if (item["video_number"] == video_number
                    and item["scene_number"] == nearest + 1):
                credits.append(dict(item, scene_number=index + 1))
                break


def download_variant(variant, destination):
    url = variant.get("url")

    if not url:
        return False

    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT}
    )

    temporary = destination.with_suffix(".part")

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content_length = response.headers.get("Content-Length")

            if content_length and int(content_length) > MAX_DOWNLOAD_BYTES:
                return False

            data = response.read(MAX_DOWNLOAD_BYTES + 1)

        if len(data) > MAX_DOWNLOAD_BYTES or len(data) < 10000:
            return False

        if data[4:8] != b"ftyp":
            return False

        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_bytes(data)
        temporary.replace(destination)

        if not verify_mp4(destination) or has_blank_frames(destination):
            destination.unlink(missing_ok=True)
            return False

        return True

    except Exception as error:
        print("Download failed:", str(error)[:160])
        temporary.unlink(missing_ok=True)
        return False


def download_clip(candidate, destination):
    variants = usable_variants(candidate)

    # Prefer the highest available resolution under the size limit.
    for name, variant in variants:
        size = safe_int(variant.get("size"))

        if size and size > MAX_DOWNLOAD_BYTES:
            continue

        print("Trying quality:", name)

        if download_variant(variant, destination):
            return name

    return None


def attach_stock_footage(videos, date):
    if not API_KEY:
        print("PIXABAY_API_KEY missing. Stock search skipped.")
        return videos

    folder = PUBLIC / "stock" / date
    folder.mkdir(parents=True, exist_ok=True)

    used_ids = set()
    credits = []
    failures = []
    downloaded = 0

    for video_number, video in enumerate(videos, start=1):
        if video.get("animation"):
            continue

        scenes = video.get("scene_plan", [])
        is_short = video.get("type") == "short"

        print(
            f"\nVIDEO {video_number} | "
            f"TYPE: {video.get('type')} | SCENES: {len(scenes)}"
        )

        for scene_number, scene in enumerate(scenes, start=1):
            if not isinstance(scene, dict):
                continue

            existing_clip = scene.get("video_clip")

            if existing_clip:
                existing_path = PUBLIC / existing_clip

                if verify_mp4(existing_path):
                    scene["clip_seconds"] = clip_seconds(existing_path)
                    print("Valid existing scene clip.")
                    continue

                scene.pop("video_clip", None)

            candidates, queries = collect_candidates(
                video, scene, is_short, used_ids
            )

            if not candidates:
                reason = "No candidate passed strict relevance checks."
                print(reason)

                failures.append({
                    "video_number": video_number,
                    "scene_number": scene_number,
                    "reason": reason,
                    "queries": queries,
                })
                continue

            selected = None
            selected_variant = None
            destination = None

            for candidate in candidates:
                clip_id = candidate["id"]
                filename = (
                    f"video_{video_number}_scene_{scene_number}_"
                    f"{clip_id}.mp4"
                )
                candidate_path = folder / filename

                if candidate_path.exists():
                    if verify_mp4(candidate_path):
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

            if not selected:
                reason = "No candidate could be downloaded and verified."
                print(reason)

                failures.append({
                    "video_number": video_number,
                    "scene_number": scene_number,
                    "reason": reason,
                    "queries": queries,
                })
                continue

            clip_id = selected["id"]
            relative_path = (
                Path("stock") / date / destination.name
            ).as_posix()

            scene["video_clip"] = relative_path
            scene["clip_seconds"] = clip_seconds(destination)
            used_ids.add(clip_id)
            downloaded += 1

            credits.append({
                "video_number": video_number,
                "scene_number": scene_number,
                "pixabay_id": clip_id,
                "license": "Pixabay Content License",
                "license_url": "https://pixabay.com/service/license-summary/",
                "attribution_required": False,
                "downloaded_at": datetime.now(timezone.utc).isoformat(),
                "creator": selected["user"],
                "source_page": selected["page"],
                "tags": selected["tags"],
                "search_queries": queries,
                "relevance_score": selected["score"],
                "duration_seconds": selected["duration"],
                "download_variant": selected_variant,
                "file_size_bytes": destination.stat().st_size,
            })

            print(
                "SELECTED:", relative_path,
                "| SCORE:", selected["score"],
                "| TAGS:", selected["tags"],
            )

            time.sleep(0.3)

        fill_gaps(video_number, scenes, credits)

    records = ROOT / "output" / date
    records.mkdir(parents=True, exist_ok=True)

    with open(records / "stock_credits.json", "w", encoding="utf-8") as file:
        json.dump(credits, file, ensure_ascii=False, indent=2)

    with open(folder / "stock_failures.json", "w", encoding="utf-8") as file:
        json.dump(failures, file, ensure_ascii=False, indent=2)

    print("\nSTOCK FOOTAGE SUMMARY")
    print("Downloaded:", downloaded)
    print("Unmatched scenes:", len(failures))
    print("Unique clips:", len(used_ids))
    print("Credits:", records / "stock_credits.json")
    print("Failures:", folder / "stock_failures.json")

    return videos
