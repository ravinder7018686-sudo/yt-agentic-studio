import os
import re
import json
import time
import urllib.parse
import urllib.request
import urllib.error

from pathlib import Path

ROOT = Path(__file__).parent
PUBLIC = ROOT / "public"
API_URL = "https://pixabay.com/api/videos/"

API_KEY = os.getenv("PIXABAY_API_KEY", "")

USER_AGENT = "YTAgenticStudio/1.0"

MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
MAX_CLIPS_PER_VIDEO = 8


def clean(value, limit=180):
    value = re.sub(r"\s+", " ", str(value or ""))
    return value.strip()[:limit]


def make_query(video, scene):
    parts = [
        video.get("topic", ""),
        scene.get("visual", ""),
        scene.get("action", "")
    ]

    text = " ".join(clean(x) for x in parts if x)

    text = re.sub(r"[^\w\s-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    words = text.split()

    return " ".join(words[:8])


def search_pixabay(query):
    if not API_KEY:
        raise RuntimeError("PIXABAY_API_KEY GitHub Secret is missing")

    params = {
        "key": API_KEY,
        "q": query,
        "video_type": "all",
        "per_page": 8,
        "safesearch": "true"
    }

    url = API_URL + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))

    return data.get("hits", [])


def choose_video(hits):
    candidates = []

    for hit in hits:
        videos = hit.get("videos", {})

        # Medium is a reasonable balance of quality and file size.
        selected = (
            videos.get("medium")
            or videos.get("small")
            or videos.get("large")
        )

        if not selected:
            continue

        width = int(selected.get("width", 0))
        height = int(selected.get("height", 0))
        duration = int(hit.get("duration", 0))

        if width < 400 or height < 220:
            continue

        if duration < 3:
            continue

        candidates.append({
            "url": selected.get("url"),
            "width": width,
            "height": height,
            "duration": duration,
            "id": hit.get("id"),
            "page": hit.get("pageURL", ""),
            "user": hit.get("user", "Unknown"),
            "tags": hit.get("tags", "")
        })

    if not candidates:
        return None

    # Prefer landscape clips for both horizontal and vertical reframing.
    candidates.sort(
        key=lambda item: (
            item["width"] * item["height"],
            item["duration"]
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

    with urllib.request.urlopen(request, timeout=60) as response:
        content_length = response.headers.get("Content-Length")

        if content_length and int(content_length) > MAX_DOWNLOAD_BYTES:
            print("Clip skipped: file too large")
            return False

        data = response.read(MAX_DOWNLOAD_BYTES + 1)

    if len(data) > MAX_DOWNLOAD_BYTES:
        print("Clip skipped: download exceeded size limit")
        return False

    if len(data) < 10_000:
        print("Clip skipped: invalid or too small")
        return False

    if not data[4:8] == b"ftyp":
        print("Clip skipped: response is not an MP4 file")
        return False

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)

    return True


def attach_stock_footage(videos, date):
    if not API_KEY:
        print("Pixabay key unavailable. Keeping image-based scenes.")
        return videos

    folder = PUBLIC / "stock" / date
    folder.mkdir(parents=True, exist_ok=True)

    used_ids = set()
    credits = []
    downloaded = 0

    for video_number, video in enumerate(videos, start=1):
        scenes = video.get("scene_plan", [])
        count_for_video = 0

        for scene_number, scene in enumerate(scenes, start=1):
            if count_for_video >= MAX_CLIPS_PER_VIDEO:
                break

            if not isinstance(scene, dict):
                continue

            query = make_query(video, scene)

            if not query:
                continue

            try:
                print("Pixabay search:", query)

                hits = search_pixabay(query)

                selected = None

                for hit in hits:
                    if str(hit.get("id")) in used_ids:
                        continue

                    selected = choose_video([hit])

                    if selected:
                        break

                if not selected:
                    print("No suitable video found:", query)
                    continue

                clip_id = str(selected["id"])

                filename = (
                    f"video_{video_number}_scene_{scene_number}_"
                    f"{clip_id}.mp4"
                )

                destination = folder / filename

                if not destination.exists():
                    success = download_clip(
                        selected,
                        destination
                    )

                    if not success:
                        continue

                relative_path = (
                    Path("stock") / date / filename
                ).as_posix()

                scene["video_clip"] = relative_path
                used_ids.add(clip_id)

                count_for_video += 1
                downloaded += 1

                credits.append({
                    "video_number": video_number,
                    "scene_number": scene_number,
                    "pixabay_id": clip_id,
                    "creator": selected["user"],
                    "source_page": selected["page"],
                    "tags": selected["tags"],
                    "duration_seconds": selected["duration"]
                })

                print("Downloaded stock clip:", relative_path)

                # Avoid making rapid repeated API requests.
                time.sleep(0.3)

            except Exception as error:
                print(
                    "Stock footage error:",
                    str(error)[:250]
                )

                scene["video_clip"] = ""

    credit_file = folder / "stock_credits.json"

    with open(credit_file, "w", encoding="utf-8") as file:
        json.dump(
            credits,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("TOTAL STOCK CLIPS:", downloaded)

    return videos
