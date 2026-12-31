
import json
import re
import subprocess
import urllib.parse
import urllib.request
import urllib.error
import time

from pathlib import Path
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parent
AUDIO_DIR = ROOT / "public" / "audio"
OUTPUT_DIR = ROOT / "output"

API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "YTAgenticStudio/5.0 (licensed audio downloader)"

MAX_DOWNLOAD = 20 * 1024 * 1024
MAX_RESULTS = 30
MAX_CANDIDATES = 15

SUPPORTED_EXTENSIONS = {
    ".mp3", ".ogg", ".oga", ".wav",
    ".flac", ".opus", ".m4a", ".aac"
}

# Prevent duplicate sources before credits are saved.
RESERVED_SOURCES = {}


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
    "anime-inspired": "anime",
    "2d": "cartoon",
    "2d cartoon": "cartoon",
    "3d": "cinematic",
    "3d cartoon": "cinematic",
    "animation": "cartoon",
    "animals": "nature",
    "wildlife": "nature",
    "travel": "nature",
    "sports": "cinematic",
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
    "cartoon": [
        "playful animated cartoon instrumental music",
        "quirky orchestral cartoon background music",
        "lighthearted animated comedy soundtrack",
        "fun upbeat orchestral instrumental music"
    ],
    "anime": [
        "emotional cinematic orchestral instrumental music",
        "dramatic fantasy orchestral background music",
        "energetic cinematic instrumental soundtrack",
        "emotional piano cinematic instrumental music"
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
    "nature": [
        "peaceful nature documentary instrumental music",
        "cinematic wildlife documentary background music",
        "calm travel cinematic instrumental soundtrack",
        "atmospheric landscape documentary music"
    ],
    "cinematic": [
        "cinematic orchestral instrumental soundtrack",
        "epic dramatic cinematic background music",
        "emotional cinematic instrumental music",
        "modern cinematic atmospheric soundtrack"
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
    "cartoon": [
        "cartoon pop sound effect",
        "animated boing sound effect",
        "playful cartoon transition sound",
        "cartoon impact sound effect"
    ],
    "anime": [
        "cinematic anime transition whoosh sound",
        "dramatic impact sound effect",
        "fantasy magic sound effect",
        "cinematic energy impact sound"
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
    "nature": [
        "forest nature ambience sound effect",
        "wildlife nature atmosphere sound",
        "wind nature ambience sound effect",
        "cinematic nature transition sound"
    ],
    "cinematic": [
        "cinematic whoosh transition sound effect",
        "dramatic cinematic impact sound effect",
        "deep cinematic boom sound effect",
        "cinematic trailer transition sound"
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


def get_metadata(metadata, key):
    item = metadata.get(key, {})

    if isinstance(item, dict):
        return clean(item.get("value", ""))

    return clean(item)


def api_request(params):
    url = API + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT}
    )

    last_error = None

    for attempt in range(3):
        try:
            with urllib.request.urlopen(
                request,
                timeout=35
            ) as response:
                return json.loads(
                    response.read().decode("utf-8")
                )

        except (
            urllib.error.URLError,
            urllib.error.HTTPError,
            TimeoutError,
            json.JSONDecodeError
        ) as error:

            last_error = error

            if attempt < 2:
                time.sleep(2 ** attempt)

    raise RuntimeError(
        "Wikimedia API failed: "
        + str(last_error)[:150]
    )


def license_allowed(name):
    """Only CC0, public domain and plain CC BY.

    ShareAlike is rejected: CC 4.0 treats music synced to video as adapted
    material, which would force the whole video under the same licence.
    """
    normalized = re.sub(r"[_\s-]+", " ", clean(name).lower()).strip()

    if re.search(r"non ?commercial|\bnc\b|\bnd\b|\bsa\b|share ?alike|"
                 r"no derivatives|all rights reserved", normalized):
        return False

    return bool(
        re.search(r"\bcc0\b", normalized)
        or "public domain" in normalized
        or re.match(r"pd(?: |$)", normalized)
        or re.match(r"cc by(?: |$)", normalized)
    )


def make_original_audio(kind, folder, index):
    """Synthesise a soft music pad or a whoosh with ffmpeg (original audio)."""
    destination = Path(folder) / f"original_{kind}_{index}.wav"

    if kind == "music":
        source = ("aevalsrc='0.20*sin(2*PI*110*t)+0.14*sin(2*PI*164.81*t)"
                  "+0.10*sin(2*PI*220*t)*(0.6+0.4*sin(2*PI*0.08*t))':d=32:s=48000")
        shaping = "lowpass=f=900,afade=t=in:d=2,afade=t=out:st=30:d=2"
    else:
        source = "anoisesrc=d=0.9:c=pink:r=48000:a=0.5:seed=7"
        shaping = "bandpass=f=1200:w=900,afade=t=in:d=0.45,afade=t=out:st=0.45:d=0.45"

    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", source,
         "-af", shaping, "-ac", "2", "-ar", "48000", str(destination)],
        check=True, capture_output=True, timeout=120
    )

    return destination, {
        "kind": kind,
        "title": f"Synthesised {kind}",
        "creator": "Generated by this project",
        "license": "Original",
        "license_url": "",
        "source": f"generated:{kind}",
    }


def creator_information(metadata):
    return (
        get_metadata(metadata, "Artist")
        or get_metadata(metadata, "Attribution")
        or get_metadata(metadata, "Credit")
    )


def attribution_is_sufficient(license_name, metadata):
    name = clean(license_name).lower()

    requires_credit = (
        "cc by" in name
        or "cc-by" in name
    )

    if not requires_credit:
        return True

    creator = creator_information(metadata)
    license_url = get_metadata(metadata, "LicenseUrl")

    return bool(creator and license_url)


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


def safe_filename(title):
    name = Path(title).stem

    name = re.sub(
        r"[^a-zA-Z0-9_-]+",
        "_",
        name
    )

    name = name.strip("_")[:65]

    return name or "licensed_audio"


def unique_destination(filename):
    destination = AUDIO_DIR / (filename + ".mp3")
    counter = 2

    while destination.exists():
        destination = AUDIO_DIR / (
            filename + "_" + str(counter) + ".mp3"
        )
        counter += 1

    return destination


def download_file(url, destination):
    temporary = destination.with_suffix(
        destination.suffix + ".download"
    )

    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT}
    )

    total = 0

    try:
        with urllib.request.urlopen(
            request,
            timeout=50
        ) as response:

            with open(temporary, "wb") as output:

                while True:
                    chunk = response.read(256 * 1024)

                    if not chunk:
                        break

                    total += len(chunk)

                    if total > MAX_DOWNLOAD:
                        raise ValueError(
                            "Audio exceeds 20 MB"
                        )

                    output.write(chunk)

        if total < 1000:
            raise ValueError("Audio file too small")

        return temporary

    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def probe_duration(path):
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v", "error",
                "-show_entries", "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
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


def normalize_audio(source, destination):
    command = [
        "ffmpeg",
        "-y",
        "-v", "error",
        "-i", str(source),
        "-map", "0:a:0",
        "-vn",
        "-ac", "2",
        "-ar", "48000",
        "-c:a", "libmp3lame",
        "-b:a", "192k",
        "-af", "loudnorm=I=-18:TP=-2:LRA=11",
        str(destination)
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=120
        )

        if result.returncode != 0:
            raise RuntimeError(result.stderr[-500:])

        if not destination.exists():
            raise RuntimeError(
                "Normalized audio not created"
            )

        if destination.stat().st_size < 1000:
            raise RuntimeError(
                "Normalized audio too small"
            )

        quality = probe_audio_quality(destination)

        if not quality:
            raise RuntimeError(
                "Audio verification failed"
            )

        if quality.get("codec_name") != "mp3":
            raise RuntimeError("Unexpected audio codec")

        if str(quality.get("sample_rate")) != "48000":
            raise RuntimeError("Incorrect sample rate")

        if int(quality.get("channels", 0)) != 2:
            raise RuntimeError("Audio is not stereo")

        return quality

    except Exception:
        destination.unlink(missing_ok=True)
        raise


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
        "and", "for", "with", "a", "an"
    }

    query_words -= ignored

    if not query_words:
        return 0

    return len(title_words & query_words) / len(query_words)


def get_used_sources(date):
    path = (
        OUTPUT_DIR
        / str(date)
        / "audio_credits.json"
    )

    used = set()

    if path.exists():
        try:
            data = json.loads(
                path.read_text(encoding="utf-8")
            )

            if isinstance(data, list):
                used.update(
                    item.get("source")
                    for item in data
                    if isinstance(item, dict)
                    and item.get("source")
                )

        except Exception:
            pass

    # Include sources selected earlier in this run,
    # even if save_credits has not run yet.
    used.update(
        RESERVED_SOURCES.get(str(date), set())
    )

    return used


def search_audio(
    query,
    minimum=2,
    maximum=180,
    used_sources=None
):
    used_sources = used_sources or set()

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
                metadata,
                "LicenseShortName"
            )

            if not license_allowed(license_name):
                continue

            if not attribution_is_sufficient(
                license_name,
                metadata
            ):
                continue

            audio_url = info.get("url", "")

            if not audio_url:
                continue

            title = clean(
                page.get("title", "audio")
            )

            extension = get_extension(
                audio_url,
                title
            )

            if not extension:
                continue

            size = int(info.get("size", 0) or 0)

            if size <= 0 or size > MAX_DOWNLOAD:
                continue

            source = (
                "https://commons.wikimedia.org/wiki/"
                + urllib.parse.quote(
                    title.replace(" ", "_")
                )
            )

            if source in used_sources:
                continue

            candidates.append({
                "title": title,
                "url": audio_url,
                "metadata": metadata,
                "license": license_name,
                "source": source,
                "score": relevance_score(title, query)
            })

        candidates.sort(
            key=lambda item: item["score"],
            reverse=True
        )
        
        candidates = [
    item for item in candidates
    if item["score"] >= 0.15
        ]
        
        AUDIO_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        for candidate in candidates[:MAX_CANDIDATES]:

            destination = unique_destination(
                safe_filename(candidate["title"])
            )

            original = None

            try:
                original = download_file(
                    candidate["url"],
                    destination
                )

                original_duration = probe_duration(original)

                if (
                    original_duration < minimum
                    or original_duration > maximum
                ):
                    raise ValueError(
                        "Audio duration outside allowed range"
                    )

                quality = normalize_audio(
                    original,
                    destination
                )

                duration = probe_duration(destination)

                if (
                    duration < minimum
                    or duration > maximum
                ):
                    raise ValueError(
                        "Normalized duration invalid"
                    )

                original.unlink(missing_ok=True)

            except Exception as error:

                if original:
                    original.unlink(missing_ok=True)

                destination.unlink(missing_ok=True)

                print(
                    "Audio candidate skipped:",
                    str(error)[:180]
                )

                continue

            metadata = candidate["metadata"]

            credit = {
                "title": candidate["title"],
                "creator": (
                    creator_information(metadata)
                    or "Not specified"
                ),
                "license": candidate["license"],
                "license_url": get_metadata(
                    metadata,
                    "LicenseUrl"
                ),
                "source": candidate["source"],
                "duration_seconds": round(duration, 2),
                "relevance_score": round(
                    candidate["score"], 3
                ),
                "audio_quality": {
                    "codec": quality.get("codec_name"),
                    "sample_rate": quality.get("sample_rate"),
                    "channels": quality.get("channels"),
                    "bit_rate": quality.get("bit_rate")
                },
                "normalized": True,
                "downloaded_file": str(
                    destination.relative_to(ROOT)
                )
            }

            print(
                "Licensed audio downloaded:",
                candidate["title"],
                "|",
                candidate["license"],
                "| relevance:",
                round(candidate["score"], 2)
            )

            return destination, credit

    except Exception as error:
        print(
            "Audio search error:",
            str(error)[:200]
        )

    return None, None


def get_audio(kind, style, date, number, query_hint=None):
    style = str(style or "general").lower().strip()
    style = STYLE_ALIASES.get(style, style)

    if kind == "music":
        queries = list(MUSIC_QUERIES.get(
            style, MUSIC_QUERIES["general"]
        ))
        minimum, maximum = 10, 240

    elif kind in ("effect", "sfx"):
        queries = list(EFFECT_QUERIES.get(
            style, EFFECT_QUERIES["general"]
        ))
        minimum, maximum = 0.1, 30

        # Search for the actual scene sound first.
        hint = clean(query_hint)

        if hint:
            queries.insert(
                0,
                hint[:120] + " sound effect"
            )

    else:
        print("Unknown audio kind:", kind)
        return None, None

    # Commons requires every word to match: add short forms, cap the attempts.
    short = [" ".join(q.split()[:2]) for q in queries]
    queries = list(dict.fromkeys(queries[:2] + short))[:5]
    used_sources = get_used_sources(date)

    def search_queries(source_filter):
        for query in queries:
            print(
                "\nSearching", kind,
                "| style:", style,
                "| query:", query
            )

            path, credit = search_audio(
                query,
                minimum,
                maximum,
                source_filter
            )

            if path and credit:
                credit.update({
                    "kind": kind,
                    "style": style,
                    "date": str(date),
                    "video_number": number,
                    "search_query": query,
                    "scene_cue": clean(query_hint)
                })

                RESERVED_SOURCES.setdefault(
                    str(date), set()
                ).add(credit["source"])

                return path, credit

        return None, None

    path, credit = search_queries(used_sources)

    if path:
        return path, credit

    print("Retrying with relaxed duplicate filter.")

    path, credit = search_queries(set())

    if path:
        return path, credit

    print("No suitable licensed", kind, "found.")
    return None, None


def save_credits(date, credits):
    if not credits:
        return

    folder = OUTPUT_DIR / str(date)

    folder.mkdir(
        parents=True,
        exist_ok=True
    )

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
            str(item.get("video", item.get("video_number"))),
            item.get("scene_number")
        )
        for item in existing
        if isinstance(item, dict)
    }

    for item in credits:

        if not isinstance(item, dict):
            continue

        item.setdefault("downloaded_at", datetime.now(timezone.utc).isoformat())

        key = (
            item.get("source"),
            item.get("kind"),
            str(item.get("video", item.get("video_number"))),
            item.get("scene_number")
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
