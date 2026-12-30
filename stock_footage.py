
import os
import re
import json
import time
import subprocess
import urllib.parse
import urllib.request

from pathlib import Path

ROOT = Path(__file__).parent
PUBLIC = ROOT / "public"

API_URL = "https://pixabay.com/api/videos/"
API_KEY = os.getenv("PIXABAY_API_KEY", "")
USER_AGENT = "YTAgenticStudio/5.0"

MAX_DOWNLOAD_BYTES = 15 * 1024 * 1024
MAX_RESULTS = 20
MIN_RELEVANCE = 14
MAX_CANDIDATES = 8
MIN_CLIP_DURATION = 3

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
    "mother", "father", "kids", "children", "high",
    "quality", "realistic", "professional", "original",
    "animation", "animated", "illustration", "style",
    "appropriate", "relevant", "natural", "actual",
    "specific", "primary", "subject", "objects",
    "details", "exact", "view", "frame", "framing",
    "movement", "action", "use", "using", "relevant",
    "create", "created", "depict", "depicts"
}

# Prevent obvious sports substitutions.
SPORT_GROUPS = {
    "cricket": {
        "cricket", "batsman", "batter", "bowler",
        "wicket", "wickets", "stumps", "innings"
    },
    "football": {
        "football", "soccer", "goalkeeper",
        "goalpost", "footballer", "soccerball"
    },
    "basketball": {
        "basketball", "basketballer", "hoop",
        "dunk", "layup"
    },
    "tennis": {
        "tennis", "tennisball", "racket", "racquet"
    }
}

# Avoid replacing a specific animal with a different animal.
ANIMAL_GROUPS = {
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
    "monkey": {"monkey", "monkeys"}
}


def clean(value, limit=250):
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


def normalize_words(words):
    result = set()

    for word in words:
        word = word.lower()

        result.add(word)

        # Simple plural normalization.
        if len(word) > 4 and word.endswith("ies"):
            result.add(word[:-3] + "y")

        elif len(word) > 4 and word.endswith("s"):
            result.add(word[:-1])

    return result


def get_subject_groups(words, groups):
    found = set()

    for group_name, terms in groups.items():
        if words & terms:
            found.add(group_name)

    return found


def make_queries(video, scene):
    visual = clean(scene.get("visual", ""))
    action = clean(scene.get("action", ""))
    topic = clean(video.get("topic", ""))

    scene_words = tokens(visual)
    action_words = tokens(action)
    topic_words = tokens(topic)

    if not scene_words:
        scene_words = action_words

    if not scene_words:
        return []

    queries = []

    # First words of visual are expected to identify
    # the main subject, so search them first.
    queries.append(" ".join(scene_words[:5]))

    if len(scene_words) >= 4:
        queries.append(" ".join(scene_words[:4]))

    if len(scene_words) >= 3:
        queries.append(" ".join(scene_words[:3]))

    # Add action terms only as a secondary search.
    if action_words:
        queries.append(
            " ".join(scene_words[:3] + action_words[:2])
        )

    # Topic is only supporting context.
    if topic_words:
        queries.append(
            " ".join(scene_words[:3] + topic_words[:2])
        )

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

    with urllib.request.urlopen(
        request,
        timeout=30
    ) as response:

        data = json.loads(
            response.read().decode("utf-8")
        )

    return data.get("hits", [])


def safe_int(value, default=0):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return default


def check_subject_conflicts(scene_words, tag_words):
    scene_sports = get_subject_groups(
        scene_words,
        SPORT_GROUPS
    )

    tag_sports = get_subject_groups(
        tag_words,
        SPORT_GROUPS
    )

    # If a scene clearly describes one sport,
    # reject footage tagged as a different sport.
    if scene_sports and tag_sports:
        if not scene_sports.intersection(tag_sports):
            return True

    scene_animals = get_subject_groups(
        scene_words,
        ANIMAL_GROUPS
    )

    tag_animals = get_subject_groups(
        tag_words,
        ANIMAL_GROUPS
    )

    # A specific animal scene must not be replaced
    # by footage of an entirely different animal.
    if scene_animals and tag_animals:
        if not scene_animals.intersection(tag_animals):
            return True

    return False


def score_hit(hit, video, scene, is_short):
    raw_tags = hit.get("tags", "")

    tag_words = normalize_words(
        tokens(raw_tags.replace(",", " "))
    )

    visual_words = normalize_words(
        tokens(scene.get("visual", ""))
    )

    action_words = normalize_words(
        tokens(scene.get("action", ""))
    )

    topic_words = normalize_words(
        tokens(video.get("topic", ""))
    )

    scene_words = visual_words | action_words

    if not tag_words or not scene_words:
        return 0

    # Reject obvious mismatched sports and animals.
    if check_subject_conflicts(scene_words, tag_words):
        return 0

    visual_matches = visual_words & tag_words
    action_matches = action_words & tag_words
    topic_matches = topic_words & tag_words

    # Main visual subject must match.
    if not visual_matches:
        return 0

    # Require at least two visual matches where possible.
    if len(visual_words) >= 2 and len(visual_matches) < 2:
        return 0

    score = len(visual_matches) * 8
    score += len(action_matches) * 3

    # Topic is supporting evidence only.
    score += min(len(topic_matches), 2)

    duration = safe_int(hit.get("duration"))

    if duration < MIN_CLIP_DURATION:
        return 0

    if duration >= 5:
        score += 2

    variants = hit.get("videos", {})
    usable = []

    for name in ("medium", "small", "tiny", "large"):
        variant = variants.get(name) or {}

        width = safe_int(variant.get("width"))
        height = safe_int(variant.get("height"))

        if (
            variant.get("url")
            and width >= 300
            and height >= 180
        ):
            usable.append(variant)

    if not usable:
        return 0

    preferred = (
        variants.get("medium")
        or variants.get("small")
        or {}
    )

    width = safe_int(preferred.get("width"))
    height = max(
        1,
        safe_int(preferred.get("height"), 1)
    )

    ratio = width / height

    if is_short:
        if ratio < 1.0:
            score += 4
        elif ratio > 2.2:
            score -= 2
    else:
        if 1.3 <= ratio <= 2.0:
            score += 4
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

            if len(all_hits) >= MAX_CANDIDATES * 2:
                break

            time.sleep(0.25)

        except Exception as error:
            print(
                "Search failed:",
                str(error)[:160]
            )

    candidates = []

    for clip_id, hit in all_hits.items():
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


def verify_mp4(path):
    if not path.exists():
        return False

    if path.stat().st_size < 10000:
        return False

    # MP4 container signature check.
    try:
        with open(path, "rb") as file:
            header = file.read(12)

        if len(header) < 12 or header[4:8] != b"ftyp":
            return False

    except OSError:
        return False

    # Decode check when ffprobe is available.
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v", "error",
                "-show_entries",
                "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path)
            ],
            capture_output=True,
            text=True,
            timeout=20
        )

        if result.returncode != 0:
            return False

        duration = float(result.stdout.strip())

        if duration < MIN_CLIP_DURATION:
            return False

    except FileNotFoundError:
        # Header and size checks still apply.
        pass

    except Exception:
        return False

    return True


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
                        print("File too large.")
                        return False
                except ValueError:
                    pass

            data = response.read(
                MAX_DOWNLOAD_BYTES + 1
            )

        if len(data) > MAX_DOWNLOAD_BYTES:
            print("Download limit exceeded.")
            return False

        if len(data) < 10000:
            print("Downloaded file too small.")
            return False

        if data[4:8] != b"ftyp":
            print("Invalid MP4 container.")
            return False

        destination.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temporary.write_bytes(data)
        temporary.replace(destination)

        if not verify_mp4(destination):
            print("MP4 validation failed.")
            destination.unlink(missing_ok=True)
            return False

        return True

    except Exception as error:
        print(
            "Download failed:",
            str(error)[:160]
        )

        temporary.unlink(missing_ok=True)

        return False


def download_clip(candidate, destination):
    variants = candidate.get("videos", {})

    # Prefer quality without exceeding size limit.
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
        print(
            "PIXABAY_API_KEY missing. "
            "Using fallback visuals."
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
            "\nVIDEO", video_number,
            "| TYPE:", video.get("type"),
            "| SCENES:", len(scenes)
        )

        for scene_number, scene in enumerate(
            scenes,
            start=1
        ):
            if not isinstance(scene, dict):
                skipped += 1
                continue

            if scene.get("video_clip"):
                existing = (
                    ROOT / "public" / scene["video_clip"]
                )

                if verify_mp4(existing):
                    print("Valid existing scene clip.")
                    continue

                scene.pop("video_clip", None)

            candidates, queries = collect_candidates(
                video,
                scene,
                is_short,
                used_ids
            )

            if not candidates:
                print(
                    "No strong scene match. "
                    "Using fallback visual."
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

                if candidate_path.exists():
                    if verify_mp4(candidate_path):
                        selected = candidate
                        selected_variant = "existing"
                        destination = candidate_path
                        break

                    candidate_path.unlink(
                        missing_ok=True
                    )

                variant = download_clip(
                    candidate,
                    candidate_path
                )

                if variant:
                    selected = candidate
                    selected_variant = variant
                    destination = candidate_path
                    break

                print("Candidate failed. Trying next match.")

            if not selected:
                print(
                    "No valid matching clip downloaded. "
                    "Using fallback."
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
    print("Credits:", credit_file)

    return videos
