import json
import re
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
AUDIO_DIR = ROOT / "public" / "audio"
CREDITS_DIR = ROOT / "output"

API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "YTAgenticStudio/1.0 (licensed audio search)"


def clean(value):
    value = re.sub(r"<[^>]+>", " ", str(value or ""))
    return re.sub(r"\s+", " ", value).strip()


def request_api(params):
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))


def license_allowed(name):
    name = clean(name).lower()

    if "noncommercial" in name or "nc " in name:
        return False
    if "no derivatives" in name or "nd " in name:
        return False

    return (
        name.startswith("cc0")
        or name.startswith("public domain")
        or name.startswith("pd")
        or name.startswith("cc by")
    )


def probe_duration(path):
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path)
            ],
            capture_output=True,
            text=True,
            timeout=20
        )
        return float(result.stdout.strip())
    except Exception:
        return 0


def search_audio(query, minimum=2.0, maximum=180.0):
    try:
        data = request_api({
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": "filetype:audio " + query,
            "gsrnamespace": 6,
            "gsrlimit": 15,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata"
        })

        pages = data.get("query", {}).get("pages", {})
        pages = sorted(
            pages.values(),
            key=lambda item: item.get("index", 999)
        )

        for page in pages:
            info_list = page.get("imageinfo", [])
            if not info_list:
                continue

            info = info_list[0]
            metadata = info.get("extmetadata", {})

            license_name = clean(
                metadata.get("LicenseShortName", {}).get("value", "")
            )

            if not license_allowed(license_name):
                continue

            audio_url = info.get("url", "")
            if not audio_url:
                continue

            title = clean(page.get("title", "audio"))
            filename = re.sub(
                r"[^a-zA-Z0-9_-]+", "_", title
            )[:70]

            AUDIO_DIR.mkdir(parents=True, exist_ok=True)
            destination = AUDIO_DIR / (filename + ".audio")

            req = urllib.request.Request(
                audio_url,
                headers={"User-Agent": USER_AGENT}
            )

            with urllib.request.urlopen(req, timeout=35) as response:
                raw = response.read(20 * 1024 * 1024 + 1)

            if len(raw) > 20 * 1024 * 1024:
                continue

            destination.write_bytes(raw)

            duration = probe_duration(destination)

            if duration < minimum or duration > maximum:
                destination.unlink(missing_ok=True)
                continue

            artist = clean(
                metadata.get("Artist", {}).get(
                    "value", "Unknown creator"
                )
            )

            license_url = clean(
                metadata.get("LicenseUrl", {}).get("value", "")
            )

            source_page = (
                "https://commons.wikimedia.org/wiki/"
                + urllib.parse.quote(
                    title.replace(" ", "_")
                )
            )

            credit = {
                "title": title,
                "creator": artist,
                "license": license_name,
                "license_url": license_url,
                "source": source_page,
                "duration_seconds": round(duration, 2),
                "downloaded_file": str(destination.relative_to(ROOT))
            }

            print("Licensed audio found:", title)
            return destination, credit

    except Exception as error:
        print("Audio search failed:", str(error)[:250])

    return None, None


def get_audio(kind, style, date, number):
    style = str(style or "general").lower()

    if kind == "music":
        queries = {
            "horror": [
                "dark ambient music",
                "suspense instrumental music"
            ],
            "funny": [
                "comedy instrumental music",
                "playful background music"
            ],
            "science": [
                "space ambient instrumental music",
                "electronic ambient music"
            ],
            "documentary": [
                "cinematic documentary instrumental music",
                "orchestral ambient music"
            ],
            "education": [
                "calm technology ambient music",
                "soft instrumental background music"
            ],
            "general": [
                "cinematic instrumental background music",
                "ambient instrumental music"
            ]
        }
        minimum, maximum = 20, 180
    else:
        queries = {
            "horror": [
                "horror suspense sound effect",
                "dark whoosh sound effect"
            ],
            "funny": [
                "cartoon pop sound effect",
                "comedy boing sound effect"
            ],
            "science": [
                "electronic transition sound effect",
                "science technology sound effect"
            ],
            "documentary": [
                "cinematic whoosh sound effect",
                "dramatic impact sound effect"
            ],
            "education": [
                "soft notification sound effect",
                "transition whoosh sound effect"
            ],
            "general": [
                "cinematic transition sound effect",
                "soft whoosh sound effect"
            ]
        }
        minimum, maximum = 0.15, 20

    selected = queries.get(style, queries["general"])

    for query in selected:
        path, credit = search_audio(
            query,
            minimum,
            maximum
        )
        if path:
            credit["kind"] = kind
            credit["style"] = style
            credit["date"] = date
            credit["video_number"] = number
            return path, credit

    return None, None


def save_credits(date, credits):
    if not credits:
        return

    folder = CREDITS_DIR / date
    folder.mkdir(parents=True, exist_ok=True)

    path = folder / "audio_credits.json"

    existing = []
    if path.exists():
        try:
            existing = json.loads(
                path.read_text(encoding="utf-8")
            )
        except Exception:
            existing = []

    existing.extend(credits)

    path.write_text(
        json.dumps(
            existing,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )
