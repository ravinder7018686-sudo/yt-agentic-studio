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
USER_AGENT = "YTAgenticStudio/3.0 (licensed audio downloader)"

MAX_DOWNLOAD = 20 * 1024 * 1024
MAX_RESULTS = 30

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
        "dark cinematic ambient suspense music",
        "horror atmospheric instrumental soundtrack",
        "mysterious tension drone background music",
        "cinematic thriller orchestral music"
    ],
    "funny": [
        "playful comedy instrumental background music",
        "quirky upbeat cartoon instrumental music",
        "lighthearted funny background soundtrack",
        "comedy pizzicato instrumental music"
    ],
    "science": [
        "futuristic electronic technology background music",
        "space ambient cinematic instrumental music",
        "science documentary electronic soundtrack",
        "digital atmospheric instrumental music"
    ],
    "documentary": [
        "cinematic documentary orchestral background music",
        "emotional historical documentary soundtrack",
        "dramatic cinematic instrumental music",
        "inspiring documentary background music"
    ],
    "education": [
        "calm soft ambient educational background music",
        "gentle piano instrumental background music",
        "minimal relaxing documentary music",
        "subtle acoustic instrumental soundtrack"
    ],
    "general": [
        "cinematic instrumental background soundtrack",
        "uplifting ambient instrumental music",
        "professional documentary background music",
        "emotional cinematic instrumental soundtrack"
    ]
}

EFFECT_QUERIES = {
    "horror": [
        "cinematic horror suspense sound effect",
        "dark atmospheric horror sound effect",
        "deep cinematic impact sound effect",
        "horror transition whoosh sound"
    ],
    "funny": [
        "cartoon pop comedy sound effect",
        "funny boing cartoon sound effect",
        "comedy impact sound effect",
        "playful cartoon transition sound"
    ],
    "science": [
        "futuristic digital interface sound effect",
        "electronic technology transition sound",
        "science fiction whoosh sound effect",
        "digital notification sound effect"
    ],
    "documentary": [
        "cinematic transition whoosh sound effect",
        "dramatic orchestral impact sound effect",
        "deep cinematic boom sound effect",
        "documentary transition sound effect"
    ],
    "education": [
        "soft notification sound effect",
        "subtle transition whoosh sound effect",
        "gentle pop sound effect",
        "short clean interface sound effect"
    ],
    "general": [
        "cinematic whoosh transition sound effect",
        "subtle cinematic impact sound effect",
        "professional transition sound effect",
        "soft atmospheric whoosh sound"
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

    with urllib.request.urlopen(request, timeout=35) as response:
        return json.loads(response.read().decode("utf-8"))


def get_metadata(metadata, key):
    item = metadata.get(key, {})

    if isinstance(item, dict):
        return clean(item.get("value", ""))

    return clean(item)


def license_allowed(name):
    name = clean(name).lower()
    normalized = name.replace("_", " ").strip()

    if re.search(
        r"non[\s-]*commercial|\bby[\s-]*nc\b|\bnd\b|no derivatives",
        normalized
    ):
        return False

    if normalized.startswith("cc0"):
        return True

    if normalized.startswith("public domain"):
        return True

    if normalized == "pd" or normalized.startswith("pd "):
        return True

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


def probe_audio_quality(path):
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v", "error",
                "-select_streams", "a:0",
                "-show_entries",
                "stream=codec_name,sample_rate,channels,bit_rate",
                "-of", "json",
                str(path)
            ],
            capture_output=True,
            text=True,
            timeout=20
        )

        if result.returncode != 0:
            return None

        data = json.loads(result.stdout)
        streams = data.get("streams", [])

        return streams[0] if streams else None

    except Exception:
        return None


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
        with urllib.request.urlopen(request, timeout=50) as response:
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


def relevance_score(title, query):
    title_words = set(
        re.findall(r"[a-z0-9]+", title.lower())
    )

    query_words = set(
        re.findall(r"[a-z0-9]+", query.lower())
    )

    ignored = {
        "sound", "effect", "music", "audio",
        "background", "instrumental", "the",
        "and", "for", "with"
    }

    query_words -= ignored
    matches = title_words & query_words

    if not query_words:
        return 0

    return len(matches) / len(query_words)


def search_audio(query, minimum=2, maximum=180):
    try:
        data = api_request({
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": "filetype:audio " + query,
            "gsrnamespace": 6,
            "gsrlimit": MAX_RESULTS,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|size"
        })

        pages = data.get(
            "query", {}
        ).get("pages", {})

        candidates = []

        for page in pages.values():
            info_list = page.get("imageinfo", [])

            if not info_list:
                continue

            info = info_list[0]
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

            size = int(info.get("size", 0) or 0)

            if size > MAX_DOWNLOAD:
                continue

            score = relevance_score(title, query)

            candidates.append({
                "title": title,
                "url": audio_url,
                "extension": extension,
                "metadata": metadata,
                "license": license_name,
                "score": score
            })

        candidates.sort(
            key=lambda item: item["score"],
            reverse=True
        )

        AUDIO_DIR.mkdir(parents=True, exist_ok=True)

        for candidate in candidates[:15]:
            title = candidate["title"]

            destination = unique_destination(
                safe_filename(title),
                candidate["extension"]
            )

            temporary = None

            try:
                temporary = download_file(
                    candidate["url"],
                    destination
                )

                duration = probe_duration(temporary)

                if duration < minimum or duration > maximum:
                    temporary.unlink(missing_ok=True)
                    continue

                quality = probe_audio_quality(temporary)

                if not quality:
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

            metadata = candidate["metadata"]

            credit = {
                "title": title,
                "creator": get_metadata(metadata, "Artist")
                    or "Unknown creator",
                "license": candidate["license"],
                "license_url": get_metadata(metadata, "LicenseUrl"),
                "source": source,
                "duration_seconds": round(duration, 2),
                "relevance_score": round(candidate["score"], 3),
                "audio_quality": {
                    "codec": quality.get("codec_name"),
                    "sample_rate": quality.get("sample_rate"),
                    "channels": quality.get("channels"),
                    "bit_rate": quality.get("bit_rate")
                },
                "downloaded_file": str(
                    destination.relative_to(ROOT)
                )
            }

            print(
                "Licensed audio downloaded:",
                title,
                "|",
                candidate["license"],
                "| relevance:",
                round(candidate["score"], 2)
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
