
import json
import re
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AUDIO_DIR = ROOT / "public" / "audio"
OUTPUT_DIR = ROOT / "output"

API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "YTAgenticStudio/2.0 (licensed audio downloader)"

MAX_DOWNLOAD = 20 * 1024 * 1024

SUPPORTED_EXTENSIONS = {
    ".mp3", ".ogg", ".oga", ".wav",
    ".flac", ".opus", ".m4a"
}

STYLE_ALIASES = {
    "comedy": "funny",
    "humour": "funny",
    "humor": "funny",
    "educational": "education",
    "history": "documentary",
    "technology": "science",
    "tech": "science",
    "facts": "education",
    "motivational": "general",
    "anime": "general",
    "cartoon": "funny",
    "animation": "general",
    "animals": "general",
    "sports": "general",
    "business": "documentary"
}

MUSIC_QUERIES = {
    "horror": [
        "dark ambient instrumental music",
        "suspense cinematic background music",
        "mysterious atmospheric instrumental"
    ],
    "funny": [
        "playful comedy instrumental music",
        "quirky upbeat background music",
        "funny cartoon instrumental music"
    ],
    "science": [
        "space ambient electronic instrumental music",
        "futuristic technology background music",
        "electronic atmospheric instrumental"
    ],
    "documentary": [
        "cinematic documentary instrumental music",
        "dramatic orchestral background music",
        "emotional cinematic instrumental music"
    ],
    "education": [
        "calm ambient instrumental background music",
        "soft educational background music",
        "relaxing piano instrumental music"
    ],
    "general": [
        "cinematic instrumental background music",
        "ambient instrumental background music",
        "uplifting background instrumental music"
    ]
}

EFFECT_QUERIES = {
    "horror": [
        "horror suspense sound effect",
        "dark atmospheric sound effect",
        "cinematic impact sound effect"
    ],
    "funny": [
        "cartoon pop sound effect",
        "comedy boing sound effect",
        "funny cartoon sound effect"
    ],
    "science": [
        "electronic technology sound effect",
        "futuristic digital sound effect",
        "electronic transition sound effect"
    ],
    "documentary": [
        "cinematic whoosh sound effect",
        "dramatic impact sound effect",
        "cinematic transition sound effect"
    ],
    "education": [
        "soft notification sound effect",
        "subtle transition sound effect",
        "short whoosh sound effect"
    ],
    "general": [
        "cinematic transition sound effect",
        "soft whoosh sound effect",
        "subtle impact sound effect"
    ]
}


def clean(value):
    value = re.sub(r"<[^>]+>", " ", str(value or ""))
    return re.sub(r"\s+", " ", value).strip()


def api_request(params):
    url = API + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def get_metadata(metadata, key):
    item = metadata.get(key, {})

    if isinstance(item, dict):
        return clean(item.get("value", ""))

    return clean(item)


def license_allowed(name):
    name = clean(name).lower()
    normalized = name.replace("_", " ").strip()

    # Explicitly reject non-commercial and no-derivatives licences.
    if re.search(r"non[\s-]*commercial|\bby[\s-]*nc\b|\bnd\b|no derivatives", normalized):
        return False

    if normalized.startswith("cc0"):
        return True

    if normalized.startswith("public domain"):
        return True

    if normalized == "pd" or normalized.startswith("pd "):
        return True

    # CC BY and CC BY-SA are generally reusable with attribution.
    if re.match(r"^cc[\s-]*by(?:[\s-]*sa)?(?:\s|$)", normalized):
        return True

    return False


def get_extension(url, title):
    url_extension = Path(
        urllib.parse.urlparse(url).path
    ).suffix.lower()

    if url_extension in SUPPORTED_EXTENSIONS:
        return url_extension

    title_extension = Path(title).suffix.lower()

    if title_extension in SUPPORTED_EXTENSIONS:
        return title_extension

    return None


def probe_duration(path):
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path)
            ],
            capture_output=True,
            text=True,
            timeout=25
        )

        if result.returncode != 0:
            return 0

        return float(result.stdout.strip())

    except Exception:
        return 0


def safe_filename(title):
    name = Path(title).stem
    name = re.sub(r"[^a-zA-Z0-9_-]+", "_", name)
    name = name.strip("_")[:65]

    return name or "licensed_audio"


def download_file(url, destination):
    temporary = destination.with_suffix(
        destination.suffix + ".tmp"
    )

    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT}
    )

    total = 0

    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            with open(temporary, "wb") as output:
                while True:
                    chunk = response.read(256 * 1024)

                    if not chunk:
                        break

                    total += len(chunk)

                    if total > MAX_DOWNLOAD:
                        raise ValueError("Audio exceeds 20 MB")

                    output.write(chunk)

        if total < 1000:
            raise ValueError("Audio file is too small")

        return temporary

    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def unique_destination(filename, extension):
    destination = AUDIO_DIR / (filename + extension)
    counter = 2

    while destination.exists():
        destination = AUDIO_DIR / (
            filename + "_" + str(counter) + extension
        )
        counter += 1

    return destination


def search_audio(query, minimum=2, maximum=180):
    try:
        data = api_request({
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": "filetype:audio " + query,
            "gsrnamespace": 6,
            "gsrlimit": 25,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata"
        })

        pages = data.get(
            "query", {}
        ).get("pages", {})

        candidates = sorted(
            pages.values(),
            key=lambda item: item.get("index", 999)
        )

        AUDIO_DIR.mkdir(parents=True, exist_ok=True)

        for page in candidates:
            imageinfo = page.get("imageinfo", [])

            if not imageinfo:
                continue

            info = imageinfo[0]
            metadata = info.get("extmetadata", {})

            license_name = get_metadata(
                metadata, "LicenseShortName"
            )

            if not license_allowed(license_name):
                continue

            audio_url = info.get("url", "")

            if not audio_url:
                continue

            title = clean(page.get("title", "audio"))
            extension = get_extension(audio_url, title)

            if not extension:
                continue

            destination = unique_destination(
                safe_filename(title),
                extension
            )

            temporary = None

            try:
                temporary = download_file(
                    audio_url,
                    destination
                )

                duration = probe_duration(temporary)

                if duration < minimum or duration > maximum:
                    temporary.unlink(missing_ok=True)
                    continue

                temporary.replace(destination)

            except Exception as error:
                if temporary:
                    temporary.unlink(missing_ok=True)

                print(
                    "Audio candidate skipped:",
                    str(error)[:160]
                )
                continue

            source = (
                "https://commons.wikimedia.org/wiki/"
                + urllib.parse.quote(title.replace(" ", "_"))
            )

            credit = {
                "title": title,
                "creator": get_metadata(metadata, "Artist")
                    or "Unknown creator",
                "license": license_name,
                "license_url": get_metadata(metadata, "LicenseUrl"),
                "source": source,
                "duration_seconds": round(duration, 2),
                "downloaded_file": str(
                    destination.relative_to(ROOT)
                )
            }

            print(
                "Licensed audio downloaded:",
                title,
                "|",
                license_name
            )

            return destination, credit

    except Exception as error:
        print("Audio search error:", str(error)[:200])

    return None, None


def get_audio(kind, style, date, number):
    style = str(style or "general").lower().strip()
    style = STYLE_ALIASES.get(style, style)

    if kind == "music":
        queries = MUSIC_QUERIES.get(
            style, MUSIC_QUERIES["general"]
        )
        minimum, maximum = 20, 180

    elif kind in ("effect", "sfx"):
        queries = EFFECT_QUERIES.get(
            style, EFFECT_QUERIES["general"]
        )
        minimum, maximum = 0.15, 20

    else:
        print("Unknown audio kind:", kind)
        return None, None

    for query in queries:
        print(
            "\nSearching",
            kind,
            "| style:",
            style,
            "| query:",
            query
        )

        path, credit = search_audio(
            query,
            minimum,
            maximum
        )

        if path:
            credit.update({
                "kind": kind,
                "style": style,
                "date": date,
                "video_number": number,
                "search_query": query
            })

            return path, credit

    print(
        "No suitable licensed",
        kind,
        "found for style:",
        style
    )

    return None, None


def save_credits(date, credits):
    if not credits:
        return

    folder = OUTPUT_DIR / str(date)
    folder.mkdir(parents=True, exist_ok=True)

    path = folder / "audio_credits.json"
    existing = []

    if path.exists():
        try:
            loaded = json.loads(
                path.read_text(encoding="utf-8")
            )

            if isinstance(loaded, list):
                existing = loaded

        except Exception:
            existing = []

    known = {
        (
            item.get("source"),
            item.get("kind"),
            str(item.get("video_number"))
        )
        for item in existing
        if isinstance(item, dict)
    }

    for item in credits:
        if not isinstance(item, dict):
            continue

        key = (
            item.get("source"),
            item.get("kind"),
            str(item.get("video_number"))
        )

        if key not in known:
            existing.append(item)
            known.add(key)

    path.write_text(
        json.dumps(
            existing,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("Audio credits saved:", path)
