
import os
import os
import re
import json
import html
import time
import base64
import subprocess
import tempfile
import urllib.request
import urllib.parse
import urllib.error

from io import BytesIO
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import Image

from stock_footage import attach_stock_footage
from audio_assets import get_audio, save_credits


# ==================================================
# CONFIGURATION
# ==================================================

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "videos"
PUBLIC = ROOT / "public"

FPS = 30
AUDIO_RATE = 48000
TRANSITION_FRAMES = 12

GEMINI_TTS_MODEL = os.getenv(
    "GEMINI_TTS_MODEL",
    "gemini-3.8-flash-tts"
)

GEMINI_TTS_VOICE = os.getenv(
    "GEMINI_TTS_VOICE",
    "Kore"
)

GEMINI_SAMPLE_RATE = 24000
GEMINI_MAX_CHARS = 1200

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "YTAgenticStudio/6.0"

MAX_IMAGE_BYTES = 8 * 1024 * 1024

OUTPUT.mkdir(parents=True, exist_ok=True)


# ==================================================
# GENERAL HELPERS
# ==================================================

def run(command, timeout=900):

    result = subprocess.run(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout
    )

    if result.returncode != 0:
        raise RuntimeError(
            "Command failed: "
            + str(command[0])
            + "\n"
            + result.stderr[-3000:]
        )

    return result


def safe_text(value, limit=500):

    value = str(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()[:limit]


def verify_file(path, minimum_size=10000):

    path = Path(path)

    if not path.is_file():
        raise RuntimeError(
            "File does not exist: " + str(path)
        )

    if path.stat().st_size < minimum_size:
        raise RuntimeError(
            "File is too small: " + str(path)
        )

    return path


def probe(path):

    result = run([
        "ffprobe",
        "-v", "error",
        "-show_streams",
        "-show_format",
        "-of", "json",
        str(path)
    ])

    return json.loads(result.stdout)


def media_duration(path):

    info = probe(path)

    duration = float(
        info.get("format", {}).get("duration", 0)
    )

    if duration <= 0:
        raise RuntimeError(
            "Invalid media duration: " + str(path)
        )

    return duration


def valid_public_asset(relative_path):

    if not relative_path:
        return None

    candidate = Path(str(relative_path))

    if candidate.is_absolute():
        return None

    if ".." in candidate.parts:
        return None

    full_path = (PUBLIC / candidate).resolve()

    try:
        full_path.relative_to(PUBLIC.resolve())
    except ValueError:
        return None

    if not full_path.is_file():
        return None

    return candidate.as_posix()


def category_type(video):

    value = " ".join([
        str(video.get("category", "")),
        str(video.get("topic", "")),
        str(video.get("visual_style", ""))
    ]).lower()

    categories = {
        "horror": [
            "horror", "ghost", "scary",
            "mystery", "thriller"
        ],
        "funny": [
            "funny", "comedy", "humor"
        ],
        "cartoon": [
            "cartoon", "2d animation"
        ],
        "anime": ["anime"],
        "science": [
            "science", "space", "planet",
            "universe", "technology", "ai"
        ],
        "documentary": [
            "history", "documentary", "ancient"
        ],
        "education": [
            "education", "psychology"
        ],
        "nature": [
            "nature", "wildlife", "travel",
            "animals"
        ]
    }

    for category, keywords in categories.items():
        if any(word in value for word in keywords):
            return category

    return "general"


# ==================================================
# TTS TEXT CHUNKING
# ==================================================

def split_tts_text(text):

    text = re.sub(
        r"\s+",
        " ",
        str(text or "")
    ).strip()

    if not text:
        return []

    sentences = re.split(
        r"(?<=[.!?।])\s+",
        text
    )

    chunks = []
    current = ""

    for sentence in sentences:

        sentence = sentence.strip()

        if not sentence:
            continue

        # Split unusually long sentences safely.
        if len(sentence) > GEMINI_MAX_CHARS:

            if current:
                chunks.append(current)
                current = ""

            for start in range(
                0,
                len(sentence),
                GEMINI_MAX_CHARS
            ):
                piece = sentence[
                    start:start + GEMINI_MAX_CHARS
                ].strip()

                if piece:
                    chunks.append(piece)

            continue

        candidate = (
            current + " " + sentence
        ).strip()

        if len(candidate) > GEMINI_MAX_CHARS:

            if current:
                chunks.append(current)

            current = sentence

        else:
            current = candidate

    if current:
        chunks.append(current)

    return chunks


# ==================================================
# GEMINI TTS
# ==================================================

def gemini_tts_chunk(text, api_key):

    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{GEMINI_TTS_MODEL}:generateContent"
    )

    instruction = (
        "Read the following narration exactly as written. "
        "Use a natural, warm, expressive Indian documentary "
        "narrator voice. Speak clearly with conversational "
        "rhythm, natural pauses and controlled emotion. "
        "Pronounce Hindi and English words naturally. "
        "Avoid robotic, flat, exaggerated or rushed delivery. "
        "Do not add, translate or remove any spoken words. "
        "Narration:\n\n"
        + text
    )

    payload = {
        "contents": [{
            "parts": [{
                "text": instruction
            }]
        }],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": GEMINI_TTS_VOICE
                    }
                }
            }
        }
    }

    last_error = None

    for attempt in range(3):

        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key
            },
            method="POST"
        )

        try:

            with urllib.request.urlopen(
                request,
                timeout=300
            ) as response:

                result = json.loads(
                    response.read().decode("utf-8")
                )

            candidates = result.get("candidates", [])

            if not candidates:
                raise RuntimeError(
                    "Gemini returned no candidates."
                )

            candidate = candidates[0]

            finish_reason = candidate.get("finishReason")

            if finish_reason and finish_reason != "STOP":
                raise RuntimeError(
                    "Gemini TTS did not finish normally: "
                    + str(finish_reason)
                )

            parts = (
                candidate
                .get("content", {})
                .get("parts", [])
            )

            for part in parts:

                audio = (
                    part.get("inlineData")
                    or part.get("inline_data")
                    or {}
                )

                encoded = audio.get("data")

                if not encoded:
                    continue

                raw = base64.b64decode(
                    encoded,
                    validate=True
                )

                if len(raw) < 1000:
                    raise RuntimeError(
                        "Gemini audio is too small."
                    )

                mime = (
                    audio.get("mimeType")
                    or audio.get("mime_type")
                    or ""
                )

                return raw, mime

            raise RuntimeError(
                "Gemini response contains no audio."
            )

        except urllib.error.HTTPError as error:

            detail = error.read().decode(
                "utf-8",
                errors="replace"
            )

            last_error = RuntimeError(
                f"Gemini TTS HTTP {error.code}: "
                + detail[:800]
            )

            print(last_error)

            if error.code in (400, 401, 403, 404):
                break

            if error.code not in (
                429, 500, 502, 503, 504
            ):
                break

        except Exception as error:

            last_error = error

            print(
                "Gemini TTS attempt failed:",
                str(error)[:300]
            )

        if attempt < 2:
            time.sleep([4, 10][attempt])

    raise RuntimeError(
        "Gemini TTS failed: " + str(last_error)
    )


# ==================================================
# GEMINI AUDIO DECODING
# ==================================================

def convert_tts_chunk(raw, mime, destination):

    mime_lower = str(mime).lower()

    temporary = destination.with_suffix(".input")
    temporary.write_bytes(raw)

    try:

        # Gemini 3.8 may return a complete WAV.
        if raw.startswith(b"RIFF"):

            command = [
                "ffmpeg",
                "-y",
                "-v", "error",
                "-i", str(temporary),
                "-map", "0:a:0",
                "-ac", "2",
                "-ar", str(AUDIO_RATE),
                "-c:a", "pcm_s16le",
                str(destination)
            ]

        else:

            if (
                "pcm" not in mime_lower
                and "l16" not in mime_lower
            ):
                raise RuntimeError(
                    "Unsupported Gemini audio format: "
                    + str(mime)
                )

            rate_match = re.search(
                r"rate\s*=\s*(\d+)",
                mime_lower
            )

            channels_match = re.search(
                r"channels\s*=\s*(\d+)",
                mime_lower
            )

            sample_rate = (
                int(rate_match.group(1))
                if rate_match
                else GEMINI_SAMPLE_RATE
            )

            channels = (
                int(channels_match.group(1))
                if channels_match
                else 1
            )

            if not 8000 <= sample_rate <= 96000:
                raise RuntimeError(
                    "Invalid Gemini sample rate."
                )

            if channels not in (1, 2):
                raise RuntimeError(
                    "Unsupported Gemini channel count."
                )

            command = [
                "ffmpeg",
                "-y",
                "-v", "error",
                "-f", "s16le",
                "-ar", str(sample_rate),
                "-ac", str(channels),
                "-i", str(temporary),
                "-ac", "2",
                "-ar", str(AUDIO_RATE),
                "-c:a", "pcm_s16le",
                str(destination)
            ]

        run(command, timeout=180)

        verify_file(destination, 1000)

        return destination

    finally:
        temporary.unlink(missing_ok=True)


# ==================================================
# NATURAL VOICE CREATION
# ==================================================

def create_voice(script, audio_path, vtt_path):

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY secret is missing."
        )

    chunks = split_tts_text(script)

    if not chunks:
        raise ValueError(
            "Narration script is empty."
        )

    print("\n================================")
    print("GEMINI NATURAL VOICE GENERATION")
    print("================================")
    print("Model:", GEMINI_TTS_MODEL)
    print("Voice:", GEMINI_TTS_VOICE)
    print("Chunks:", len(chunks))

    audio_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with tempfile.TemporaryDirectory() as temporary:

        folder = Path(temporary)
        normalized_chunks = []

        for index, chunk in enumerate(chunks, start=1):

            print(
                f"Generating narration {index}/{len(chunks)}"
            )

            raw, mime = gemini_tts_chunk(
                chunk,
                api_key
            )

            normalized = folder / (
                f"chunk_{index:03d}.wav"
            )

            convert_tts_chunk(
                raw,
                mime,
                normalized
            )

            normalized_chunks.append(normalized)

        silence = folder / "silence.wav"

        run([
            "ffmpeg",
            "-y",
            "-v", "error",
            "-f", "lavfi",
            "-i", "anullsrc=r=48000:cl=stereo",
            "-t", "0.18",
            "-c:a", "pcm_s16le",
            str(silence)
        ])

        concat_file = folder / "concat.txt"

        with open(
            concat_file,
            "w",
            encoding="utf-8"
        ) as file:

            for index, chunk in enumerate(normalized_chunks):

                file.write(
                    "file '"
                    + str(chunk).replace("'", "'\\''")
                    + "'\n"
                )

                if index < len(normalized_chunks) - 1:

                    file.write(
                        "file '"
                        + str(silence).replace("'", "'\\''")
                        + "'\n"
                    )

        run([
            "ffmpeg",
            "-y",
            "-v", "error",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
            "-ac", "2",
            "-ar", str(AUDIO_RATE),
            "-c:a", "pcm_s16le",
            str(audio_path)
        ], timeout=600)

    verify_file(audio_path)

    info = probe(audio_path)

    audio_stream = next(
        (
            stream for stream in info.get("streams", [])
            if stream.get("codec_type") == "audio"
        ),
        None
    )

    if not audio_stream:
        raise RuntimeError(
            "Generated narration has no audio stream."
        )

    if str(audio_stream.get("sample_rate")) != "48000":
        raise RuntimeError(
            "Narration sample rate validation failed."
        )

    if int(audio_stream.get("channels", 0)) != 2:
        raise RuntimeError(
            "Narration stereo validation failed."
        )

    Path(vtt_path).write_text(
        "WEBVTT\n",
        encoding="utf-8"
    )

    print("Natural narration ready:", audio_path)


# ==================================================
# WIKIMEDIA COMMONS
# ==================================================

def commons_request(params):

    request = urllib.request.Request(
        COMMONS_API + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(
        request,
        timeout=35
    ) as response:

        return json.loads(
            response.read().decode("utf-8")
        )


def allowed_license(name):

    value = safe_text(name, 100).lower()

    if re.search(
        r"non[\s-]*commercial|\bby[\s-]*nc\b|\bnd\b|"
        r"no derivatives|all rights reserved",
        value
    ):
        return False

    return bool(
        re.search(r"\bcc0\b", value)
        or "public domain" in value
        or re.match(r"^pd(?:\s|$|-)", value)
        or re.match(
            r"^cc[\s-]*by(?:[\s-]*sa)?(?:\s|$|-)",
            value
        )
    )


def metadata_value(metadata, key):

    item = metadata.get(key, {})

    if isinstance(item, dict):
        return clean_html(item.get("value", ""))

    return clean_html(item)


def scene_search_text(scene):

    visual = safe_text(
        scene.get("visual", ""),
        400
    )

    action = safe_text(
        scene.get("action", ""),
        120
    )

    text = re.sub(
        r"[^\w\s-]",
        " ",
        visual + " " + action
    )

    return " ".join(text.split()[:12])[:180]


def download_scene_image(
    scene,
    date,
    video_number,
    scene_number
):

    query = scene_search_text(scene)

    if not query:
        return None, None

    try:

        print("Searching scene image:", query)

        data = commons_request({
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": "filetype:bitmap " + query,
            "gsrnamespace": 6,
            "gsrlimit": 15,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": 1600
        })

        pages = (
            data.get("query", {})
            .get("pages", {})
        )

        candidates = sorted(
            pages.values(),
            key=lambda item: item.get("index", 999)
        )

        for page in candidates:

            info_list = page.get("imageinfo", [])

            if not info_list:
                continue

            info = info_list[0]
            metadata = info.get("extmetadata", {})

            license_name = metadata_value(
                metadata,
                "LicenseShortName"
            )

            if not allowed_license(license_name):
                continue

            creator = metadata_value(
                metadata,
                "Artist"
            )

            license_url = metadata_value(
                metadata,
                "LicenseUrl"
            )

            license_lower = license_name.lower()

            requires_attribution = (
                "cc by" in license_lower
                or "cc-by" in license_lower
            )

            if requires_attribution and (
                not creator or not license_url
            ):
                continue

            image_url = (
                info.get("thumburl")
                or info.get("url")
            )

            if not image_url:
                continue

            request = urllib.request.Request(
                image_url,
                headers={"User-Agent": USER_AGENT}
            )

            with urllib.request.urlopen(
                request,
                timeout=35
            ) as response:

                raw = response.read(
                    MAX_IMAGE_BYTES + 1
                )

            if len(raw) > MAX_IMAGE_BYTES:
                continue

            try:

                image = Image.open(BytesIO(raw))
                image.verify()

                image = Image.open(
                    BytesIO(raw)
                ).convert("RGB")

            except Exception:
                continue

            if image.width < 500 or image.height < 300:
                continue

            folder = PUBLIC / "media" / date

            folder.mkdir(
                parents=True,
                exist_ok=True
            )

            filename = (
                f"video_{video_number}_scene_{scene_number}.jpg"
            )

            destination = folder / filename

            image.thumbnail(
                (1800, 1800),
                Image.Resampling.LANCZOS
            )

            image.save(
                destination,
                "JPEG",
                quality=92,
                optimize=True
            )

            relative_path = (
                Path("media") / date / filename
            ).as_posix()

            title = safe_text(
                page.get("title", "Wikimedia image"),
                250
            )

            source = (
                "https://commons.wikimedia.org/wiki/"
                + urllib.parse.quote(
                    page.get("title", "").replace(" ", "_")
                )
            )

            attribution = (
                f"Image: {title}\n"
                f"Creator: {creator or 'Not specified'}\n"
                f"License: {license_name}\n"
                f"License URL: {license_url or 'Not applicable'}\n"
                f"Source: {source}\n"
            )

            print("Scene image saved:", relative_path)

            return relative_path, attribution

    except Exception as error:

        print(
            "Commons image search failed:",
            str(error)[:250]
        )

    return None, None


def prepare_scene_images(video, date, video_number):

    scenes = video.get("scene_plan", [])

    if not isinstance(scenes, list):
        raise ValueError("Invalid scene plan.")

    credits = []

    for index, scene in enumerate(scenes, start=1):

        if not isinstance(scene, dict):
            raise ValueError(
                f"Invalid scene data at scene {index}"
            )

        clip = valid_public_asset(
            scene.get("video_clip", "")
        )

        if clip:

            scene["video_clip"] = clip
            scene["image"] = ""

            print("Using stock video:", index)
            continue

        scene["video_clip"] = ""

        image_path, attribution = download_scene_image(
            scene,
            date,
            video_number,
            index
        )

        if image_path:

            scene["image"] = image_path

            credits.append(
                f"VIDEO {video_number} — SCENE {index}\n"
                + attribution
            )

        else:

            scene["image"] = ""

            print("No matching image:", index)

    if credits:

        folders = [
            OUTPUT / date,
            ROOT / "output" / date
        ]

        for folder in folders:

            folder.mkdir(
                parents=True,
                exist_ok=True
            )

            with open(
                folder / "media_credits.txt",
                "a",
                encoding="utf-8"
            ) as file:

                file.write(
                    "\n\n" + "\n\n".join(credits)
                )

    return scenes


# ==================================================
# SCENE TIMING
# ==================================================

def allocate_scene_frames(scenes, duration):

    if not scenes:
        raise ValueError("No scenes available.")

    if duration <= 0:
        raise ValueError("Invalid narration duration.")

    weights = [
        max(
            1,
            len(
                str(scene.get("narration", "")).split()
            )
        )
        for scene in scenes
    ]

    # Add transition frames so the final Remotion
    # duration matches the narration duration.
    transition_total = (
        max(0, len(scenes) - 1)
        * TRANSITION_FRAMES
    )

    target_frames = (
        round(duration * FPS)
        + transition_total
    )

    minimum_frames = len(scenes) * 30

    if target_frames < minimum_frames:
        raise RuntimeError(
            "Narration is too short for the scene count."
        )

    remaining = target_frames - minimum_frames
    total_weight = sum(weights)

    exact_extra = [
        remaining * weight / total_weight
        for weight in weights
    ]

    extra_frames = [
        int(value)
        for value in exact_extra
    ]

    leftover = remaining - sum(extra_frames)

    order = sorted(
        range(len(weights)),
        key=lambda index: (
            exact_extra[index] - extra_frames[index]
        ),
        reverse=True
    )

    for index in order[:leftover]:
        extra_frames[index] += 1

    frames = [
        30 + value
        for value in extra_frames
    ]

    if sum(frames) != target_frames:
        raise RuntimeError(
            "Scene frame total validation failed."
        )

    return frames


def scene_start_times(scene_frames):

    starts = []
    current = 0

    for index, frames in enumerate(scene_frames):

        starts.append(current / FPS)

        current += frames

        if index < len(scene_frames) - 1:
            current -= TRANSITION_FRAMES

    return starts


# ==================================================
# LICENSED AUDIO
# ==================================================

def prepare_audio(
    video,
    date,
    number,
    duration,
    scenes,
    scene_frames
):

    style = category_type(video)

    credits = []
    music = None
    effects = []

    # Background music.
    try:

        music_path, music_credit = get_audio(
            "music",
            style,
            date,
            number
        )

        if music_path and Path(music_path).is_file():

            music = Path(music_path)

            if music_credit:
                credits.append(music_credit)

            print("Music ready:", music)

    except Exception as error:

        print("Music unavailable:", str(error)[:200])

    # Use storyboard cue to select effect search style
    # and place the downloaded effect at that scene.
    try:

        cue_index = next(
            (
                index
                for index, scene in enumerate(scenes)
                if safe_text(
                    scene.get("sound_effect", ""),
                    200
                )
            ),
            None
        )

        if cue_index is not None:

            cue = safe_text(
                scenes[cue_index].get("sound_effect", ""),
                200
            )

            effect_style = style + " " + cue

            effect_path, effect_credit = get_audio(
                "effect",
                effect_style,
                date,
                number
            )

            if effect_path and Path(effect_path).is_file():

                offset = scene_start_times(
                    scene_frames
                )[cue_index]

                effects.append((
                    Path(effect_path),
                    offset
                ))

                if effect_credit:
                    credits.append(effect_credit)

                print(
                    "Storyboard sound effect:",
                    cue,
                    "at",
                    round(offset, 2)
                )

    except Exception as error:

        print("Sound effect unavailable:", str(error)[:200])

    if credits:
        save_credits(date, credits)

    return music, effects


# ==================================================
# REMOTION
# ==================================================

def render_remotion(
    video,
    scenes,
    scene_frames,
    output_path,
    is_short
):

    composition = (
        "ShortVideo"
        if is_short
        else "LongVideo"
    )

    props = {
        "video": {
            "title": safe_text(
                video.get("title", "Video"),
                180
            ),
            "category": safe_text(
                video.get("category", "general"),
                80
            ),
            "topic": safe_text(
                video.get("topic", ""),
                180
            ),
            "visual_style": safe_text(
                video.get("visual_style", "cinematic"),
                100
            ),
            "type": video.get("type", "short"),
            "channel_label": ""
        },
        "scenes": scenes,
        "sceneDurations": scene_frames
    }

    props_path = (
        output_path.parent
        / (output_path.stem + "_props.json")
    )

    props_path.write_text(
        json.dumps(
            props,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("Rendering composition:", composition)

    try:

        run([
            "npx",
            "remotion",
            "render",
            "src/index.jsx",
            composition,
            str(output_path),
            "--props=" + str(props_path),
            "--codec=h264",
            "--crf=18",
            "--log=error"
        ], timeout=1800)

    finally:

        props_path.unlink(missing_ok=True)

    verify_file(output_path, 100000)

    return output_path


# ==================================================
# FINAL AUDIO MIX
# ==================================================

def mix_final(
    visual,
    voice,
    music,
    effects,
    output,
    duration
):

    inputs = [
        "-i", str(visual),
        "-i", str(voice)
    ]

    filters = [
        "[1:a]"
        "aresample=48000,"
        "aformat=sample_fmts=fltp:"
        "sample_rates=48000:channel_layouts=stereo,"
        "loudnorm=I=-16:TP=-1.5:LRA=11"
        "[voice]"
    ]

    labels = ["[voice]"]
    next_input = 2

    if music and Path(music).is_file():

        inputs.extend([
            "-stream_loop", "-1",
            "-i", str(music)
        ])

        fade_duration = min(2.0, duration)
        fade_start = max(0, duration - fade_duration)

        filters.append(
            f"[{next_input}:a]"
            f"atrim=duration={duration:.3f},"
            "aresample=48000,"
            "volume=0.065,"
            "afade=t=out:"
            f"st={fade_start:.3f}:d={fade_duration:.3f}"
            "[music]"
        )

        labels.append("[music]")
        next_input += 1

    for index, item in enumerate(effects):

        effect_path, offset = item

        if not Path(effect_path).is_file():
            continue

        inputs.extend([
            "-i", str(effect_path)
        ])

        delay = int(max(0, offset) * 1000)

        filters.append(
            f"[{next_input}:a]"
            "aresample=48000,"
            f"adelay={delay}|{delay},"
            "volume=0.12,"
            "afade=t=out:st=1:d=0.5"
            f"[sfx{index}]"
        )

        labels.append(f"[sfx{index}]")
        next_input += 1

    if len(labels) > 1:

        filters.append(
            "".join(labels)
            + f"amix=inputs={len(labels)}:"
            "duration=first:"
            "dropout_transition=2,"
            "alimiter=limit=0.95[a]"
        )

    else:

        filters.append(
            "[voice]alimiter=limit=0.95[a]"
        )

    run([
        "ffmpeg",
        "-y",
        *inputs,
        "-filter_complex",
        ";".join(filters),
        "-map", "0:v:0",
        "-map", "[a]",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(output)
    ], timeout=1800)

    verify_file(output, 100000)

    print("Final audio/video mix completed.")


# ==================================================
# FINAL VIDEO VALIDATION
# ==================================================

def validate_final_video(path, is_short):

    info = probe(path)
    streams = info.get("streams", [])

    video = next(
        (
            stream for stream in streams
            if stream.get("codec_type") == "video"
        ),
        None
    )

    audio = next(
        (
            stream for stream in streams
            if stream.get("codec_type") == "audio"
        ),
        None
    )

    if not video:
        raise RuntimeError(
            "Final video has no video stream."
        )

    if not audio:
        raise RuntimeError(
            "Final video has no audio stream."
        )

    width = int(video.get("width", 0))
    height = int(video.get("height", 0))

    duration = float(
        info.get("format", {}).get("duration", 0)
    )

    if duration <= 0:
        raise RuntimeError(
            "Final video duration is invalid."
        )

    if is_short:

        if (
            width < 720
            or height < 1280
            or height <= width
        ):
            raise RuntimeError(
                f"Short resolution incorrect: {width}x{height}"
            )

        if duration > 180:
            raise RuntimeError(
                "Short exceeds 180 seconds."
            )

    else:

        if (
            width < 1280
            or height < 720
            or width <= height
        ):
            raise RuntimeError(
                f"Long resolution incorrect: {width}x{height}"
            )

    if int(audio.get("channels", 0)) < 1:
        raise RuntimeError(
            "Final audio channel validation failed."
        )

    # Full video decode test.
    decode = subprocess.run(
        [
            "ffmpeg",
            "-v", "error",
            "-i", str(path),
            "-f", "null",
            "-"
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=900
    )

    if decode.returncode != 0:
        raise RuntimeError(
            "Final video decoding failed: "
            + decode.stderr[-1500:]
        )

    # Audio loudness test.
    audio_check = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i", str(path),
            "-vn",
            "-af", "volumedetect",
            "-f", "null",
            "-"
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=300
    )

    audio_report = (
        audio_check.stderr
        + audio_check.stdout
    )

    mean_match = re.search(
        r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB",
        audio_report
    )

    if mean_match:

        mean_volume = float(mean_match.group(1))

        if mean_volume < -40:
            raise RuntimeError(
                "Final audio is too quiet: "
                + str(mean_volume)
                + " dB"
            )

    # Detect excessive black frames.
    black_check = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i", str(path),
            "-vf", "blackdetect=d=1:pix_th=0.10",
            "-an",
            "-f", "null",
            "-"
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=600
    )

    black_report = (
        black_check.stderr
        + black_check.stdout
    )

    black_durations = re.findall(
        r"black_duration:([0-9.]+)",
        black_report
    )

    total_black = sum(
        float(value)
        for value in black_durations
    )

    if total_black > duration * 0.35:
        raise RuntimeError(
            "Excessive black frames detected."
        )

    print(
        "FINAL VIDEO PASS:",
        path.name,
        f"{width}x{height}",
        round(duration, 2),
        "seconds"
    )

    return True


# ==================================================
# SINGLE VIDEO PRODUCTION
# ==================================================

def render_video(video, date, number):

    is_short = video.get("type") == "short"

    title = safe_text(
        video.get("title", "Video"),
        180
    )

    script = str(
        video.get("script", "")
    ).strip()

    scenes = video.get("scene_plan", [])

    if len(script.split()) < 20:
        raise ValueError(
            "Video narration is too short."
        )

    if not isinstance(scenes, list) or len(scenes) < 4:
        raise ValueError(
            "At least four scenes are required."
        )

    folder = OUTPUT / date
    folder.mkdir(
        parents=True,
        exist_ok=True
    )

    kind = "short" if is_short else "long"

    final_path = (
        folder / f"{kind}_{number}.mp4"
    )

    print("\n================================")
    print("VIDEO:", title)
    print("TYPE:", kind)
    print("STYLE:", video.get("visual_style"))
    print("SCENES:", len(scenes))
    print("================================")

    scenes = prepare_scene_images(
        video,
        date,
        number
    )

    with tempfile.TemporaryDirectory() as temporary:

        temp = Path(temporary)

        voice = temp / "voice.wav"
        captions = temp / "captions.vtt"
        visual = temp / "visual.mp4"

        create_voice(
            script,
            voice,
            captions
        )

        duration = media_duration(voice)

        scene_frames = allocate_scene_frames(
            scenes,
            duration
        )

        expected_visual_duration = (
            sum(scene_frames)
            - max(0, len(scene_frames) - 1)
            * TRANSITION_FRAMES
        ) / FPS

        if abs(expected_visual_duration - duration) > 1.0:
            raise RuntimeError(
                "Visual duration does not match narration."
            )

        render_remotion(
            video,
            scenes,
            scene_frames,
            visual,
            is_short
        )

        music, effects = prepare_audio(
            video,
            date,
            number,
            duration,
            scenes,
            scene_frames
        )

        mix_final(
            visual,
            voice,
            music,
            effects,
            final_path,
            duration
        )

    validate_final_video(
        final_path,
        is_short
    )

    print("VIDEO COMPLETED:", final_path)

    return final_path


# ==================================================
# MAIN PRODUCTION
# ==================================================

def main():

    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    content_file = (
        ROOT
        / "output"
        / f"content_{today}.json"
    )

    if not content_file.exists():
        raise FileNotFoundError(
            "Today's content file is missing: "
            + str(content_file)
        )

    with open(
        content_file,
        "r",
        encoding="utf-8"
    ) as file:

        data = json.load(file)

    videos = data.get("videos", [])

    if not isinstance(videos, list):
        raise ValueError(
            "Videos must be a list."
        )

    if len(videos) != 3:
        raise ValueError(
            "Exactly three videos are required."
        )

    print("Connecting stock footage...")

    videos = attach_stock_footage(
        videos,
        today
    )

    if not isinstance(videos, list):
        raise ValueError(
            "Stock footage returned invalid video data."
        )

    shorts = [
        video for video in videos
        if isinstance(video, dict)
        and video.get("type") == "short"
    ]

    longs = [
        video for video in videos
        if isinstance(video, dict)
        and video.get("type") == "long"
    ]

    if len(shorts) != 2 or len(longs) != 1:
        raise ValueError(
            "Expected exactly 2 Shorts and 1 Long."
        )

    print("\n================================")
    print("AI VIDEO PRODUCTION ENGINE")
    print("================================")
    print("Voice: Gemini TTS")
    print("TTS model:", GEMINI_TTS_MODEL)
    print("Voice preset:", GEMINI_TTS_VOICE)
    print("Footage: Pixabay")
    print("Image fallback: Wikimedia Commons")
    print("Audio: Licensed assets")
    print("Captions: Disabled")
    print("Date:", today)

    created = []

    for index, video in enumerate(shorts, start=1):

        created.append(
            render_video(
                video,
                today,
                index
            )
        )

    created.append(
        render_video(
            longs[0],
            today,
            1
        )
    )

    if len(created) != 3:
        raise RuntimeError(
            "Production did not create exactly three videos."
        )

    print("\n================================")
    print("ALL THREE VIDEOS COMPLETED")
    print("================================")

    for path in created:
        print(path)

    return created


# ==================================================
# ENTRY POINT
# ==================================================

if __name__ == "__main__":

    try:

        main()

        print("\nVIDEO PRODUCTION SUCCESSFUL")

    except Exception as error:

        print(
            "\nVIDEO PRODUCTION FAILED:",
            str(error)
        )

        raise

import re
import json
import html
import time
import base64
import subprocess
import tempfile
import urllib.request
import urllib.parse
import urllib.error

from io import BytesIO
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import Image

from stock_footage import attach_stock_footage
from audio_assets import get_audio, save_credits


# ==================================================
# CONFIGURATION
# ==================================================

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "videos"
PUBLIC = ROOT / "public"

FPS = 30
AUDIO_RATE = 48000

GEMINI_TTS_MODEL = os.getenv(
    "GEMINI_TTS_MODEL",
    "gemini-2.5-flash-preview-tts"
)

GEMINI_TTS_VOICE = os.getenv(
    "GEMINI_TTS_VOICE",
    "Kore"
)

GEMINI_SAMPLE_RATE = 24000
GEMINI_MAX_CHARS = 2000

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "YTAgenticStudio/5.1"

MAX_IMAGE_BYTES = 8 * 1024 * 1024

OUTPUT.mkdir(parents=True, exist_ok=True)


# ==================================================
# GENERAL HELPERS
# ==================================================

def run(command, timeout=900):

    result = subprocess.run(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout
    )

    if result.returncode != 0:
        print(result.stderr[-4000:])
        raise RuntimeError(
            "Command failed: " + str(command[0])
        )

    return result


def safe_text(value, limit=500):

    value = str(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()[:limit]


def clean_html(value):

    return safe_text(value, 2000)


def verify_file(path, minimum_size=10000):

    path = Path(path)

    if not path.exists():
        raise RuntimeError(
            "File does not exist: " + str(path)
        )

    if path.stat().st_size < minimum_size:
        raise RuntimeError(
            "File is too small: " + str(path)
        )

    return path


def probe(path):

    result = run([
        "ffprobe",
        "-v", "error",
        "-show_streams",
        "-show_format",
        "-of", "json",
        str(path)
    ])

    return json.loads(result.stdout)


def media_duration(path):

    info = probe(path)

    duration = float(
        info.get("format", {}).get("duration", 0)
    )

    if duration <= 0:
        raise RuntimeError(
            "Invalid media duration: " + str(path)
        )

    return duration


def valid_public_asset(relative_path):

    if not relative_path:
        return None

    candidate = Path(str(relative_path))

    if candidate.is_absolute():
        return None

    if ".." in candidate.parts:
        return None

    full_path = (PUBLIC / candidate).resolve()

    try:
        full_path.relative_to(PUBLIC.resolve())
    except ValueError:
        return None

    if not full_path.is_file():
        return None

    return candidate.as_posix()


def category_type(video):

    value = " ".join([
        str(video.get("category", "")),
        str(video.get("topic", "")),
        str(video.get("visual_style", ""))
    ]).lower()

    categories = {
        "horror": [
            "horror", "ghost", "scary",
            "mystery", "thriller"
        ],
        "funny": [
            "funny", "comedy", "humor"
        ],
        "cartoon": [
            "cartoon", "2d animation"
        ],
        "anime": ["anime"],
        "science": [
            "science", "space", "planet",
            "universe", "technology", "ai"
        ],
        "documentary": [
            "history", "documentary", "ancient"
        ],
        "education": [
            "education", "psychology"
        ],
        "nature": [
            "nature", "wildlife", "travel",
            "animals"
        ]
    }

    for category, keywords in categories.items():
        if any(word in value for word in keywords):
            return category

    return "general"


# ==================================================
# TEXT CHUNKING
# ==================================================

def split_tts_text(text):

    text = re.sub(
        r"\s+",
        " ",
        str(text or "")
    ).strip()

    sentences = re.split(
        r"(?<=[.!?।])\s+",
        text
    )

    chunks = []
    current = ""

    for sentence in sentences:

        sentence = sentence.strip()

        if not sentence:
            continue

        if len(sentence) > GEMINI_MAX_CHARS:

            words = sentence.split()

            for word in words:

                candidate = (
                    current + " " + word
                ).strip()

                if len(candidate) > GEMINI_MAX_CHARS:

                    if current:
                        chunks.append(current)

                    current = word

                else:
                    current = candidate

            continue

        candidate = (
            current + " " + sentence
        ).strip()

        if len(candidate) > GEMINI_MAX_CHARS:

            if current:
                chunks.append(current)

            current = sentence

        else:
            current = candidate

    if current:
        chunks.append(current)

    return chunks


# ==================================================
# GEMINI TTS
# ==================================================

def gemini_tts_chunk(text, api_key):

    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{GEMINI_TTS_MODEL}:generateContent"
    )

    instruction = (
        "Speak the following text exactly as written. "
        "Use a natural, warm, expressive Indian narrator voice. "
        "Use clear Hindi and Hinglish pronunciation when needed. "
        "Sound like a professional documentary presenter. "
        "Use natural rhythm, meaningful pauses and human pacing. "
        "Avoid robotic, flat, exaggerated or rushed delivery. "
        "Do not add, translate or remove words. "
        "Text to speak: " + text
    )

    payload = {
        "contents": [{
            "parts": [{
                "text": instruction
            }]
        }],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": GEMINI_TTS_VOICE
                    }
                }
            }
        }
    }

    last_error = None

    for attempt in range(3):

        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key
            },
            method="POST"
        )

        try:

            with urllib.request.urlopen(
                request,
                timeout=240
            ) as response:

                result = json.loads(
                    response.read().decode("utf-8")
                )

            candidates = result.get("candidates", [])

            if not candidates:
                raise RuntimeError(
                    "Gemini returned no candidates"
                )

            parts = (
                candidates[0]
                .get("content", {})
                .get("parts", [])
            )

            for part in parts:

                audio = (
                    part.get("inlineData")
                    or part.get("inline_data")
                    or {}
                )

                encoded = audio.get("data")

                if not encoded:
                    continue

                raw = base64.b64decode(
                    encoded,
                    validate=True
                )

                if len(raw) < 1000:
                    raise RuntimeError(
                        "Gemini audio is too small"
                    )

                mime = (
                    audio.get("mimeType")
                    or audio.get("mime_type")
                    or ""
                )

                return raw, mime

            raise RuntimeError(
                "No audio data in Gemini response"
            )

        except urllib.error.HTTPError as error:

            detail = error.read().decode(
                "utf-8",
                errors="replace"
            )

            last_error = RuntimeError(
                f"Gemini TTS HTTP {error.code}: "
                + detail[:800]
            )

            print(last_error)

            if error.code in (400, 401, 403, 404):
                break

            if error.code not in (
                429, 500, 502, 503, 504
            ):
                break

        except Exception as error:

            last_error = error

            print(
                "Gemini TTS attempt failed:",
                str(error)[:300]
            )

        if attempt < 2:
            time.sleep([3, 8][attempt])

    raise RuntimeError(
        "Gemini TTS failed: " + str(last_error)
    )


# ==================================================
# GEMINI AUDIO DECODING
# ==================================================

def convert_tts_chunk(raw, mime, destination):

    mime_lower = str(mime).lower()

    temporary = destination.with_suffix(".input")
    temporary.write_bytes(raw)

    try:

        if raw.startswith(b"RIFF"):

            command = [
                "ffmpeg",
                "-y",
                "-v", "error",
                "-i", str(temporary),
                "-map", "0:a:0",
                "-ac", "2",
                "-ar", str(AUDIO_RATE),
                "-c:a", "pcm_s16le",
                str(destination)
            ]

        else:

            if (
                "pcm" not in mime_lower
                and "l16" not in mime_lower
            ):
                raise RuntimeError(
                    "Unsupported Gemini audio format: "
                    + str(mime)
                )

            rate_match = re.search(
                r"rate\s*=\s*(\d+)",
                mime_lower
            )

            channels_match = re.search(
                r"channels\s*=\s*(\d+)",
                mime_lower
            )

            sample_rate = (
                int(rate_match.group(1))
                if rate_match
                else GEMINI_SAMPLE_RATE
            )

            channels = (
                int(channels_match.group(1))
                if channels_match
                else 1
            )

            if not 8000 <= sample_rate <= 96000:
                raise RuntimeError(
                    "Invalid Gemini sample rate"
                )

            if channels not in (1, 2):
                raise RuntimeError(
                    "Unsupported Gemini channel count"
                )

            command = [
                "ffmpeg",
                "-y",
                "-v", "error",
                "-f", "s16le",
                "-ar", str(sample_rate),
                "-ac", str(channels),
                "-i", str(temporary),
                "-ac", "2",
                "-ar", str(AUDIO_RATE),
                "-c:a", "pcm_s16le",
                str(destination)
            ]

        run(command, timeout=180)

        verify_file(destination, 1000)

        return destination

    finally:
        temporary.unlink(missing_ok=True)


# ==================================================
# NATURAL VOICE CREATION
# ==================================================

def create_voice(script, audio_path, vtt_path):

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY secret is missing"
        )

    chunks = split_tts_text(script)

    if not chunks:
        raise ValueError(
            "Narration script is empty"
        )

    print("\n================================")
    print("GEMINI NATURAL VOICE GENERATION")
    print("================================")

    print("Model:", GEMINI_TTS_MODEL)
    print("Voice:", GEMINI_TTS_VOICE)
    print("Chunks:", len(chunks))

    audio_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with tempfile.TemporaryDirectory() as temporary:

        folder = Path(temporary)
        normalized_chunks = []

        for index, chunk in enumerate(chunks, start=1):

            print(
                f"Generating narration {index}/{len(chunks)}"
            )

            raw, mime = gemini_tts_chunk(
                chunk,
                api_key
            )

            normalized = folder / (
                f"chunk_{index:03d}.wav"
            )

            convert_tts_chunk(
                raw,
                mime,
                normalized
            )

            normalized_chunks.append(normalized)

        silence = folder / "silence.wav"

        run([
            "ffmpeg",
            "-y",
            "-v", "error",
            "-f", "lavfi",
            "-i", "anullsrc=r=48000:cl=stereo",
            "-t", "0.18",
            "-c:a", "pcm_s16le",
            str(silence)
        ])

        concat_file = folder / "concat.txt"

        with open(
            concat_file,
            "w",
            encoding="utf-8"
        ) as file:

            for index, chunk in enumerate(normalized_chunks):

                file.write(
                    "file '"
                    + str(chunk).replace("'", "'\\''")
                    + "'\n"
                )

                if index < len(normalized_chunks) - 1:

                    file.write(
                        "file '"
                        + str(silence).replace("'", "'\\''")
                        + "'\n"
                    )

        run([
            "ffmpeg",
            "-y",
            "-v", "error",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
            "-ac", "2",
            "-ar", str(AUDIO_RATE),
            "-c:a", "pcm_s16le",
            str(audio_path)
        ], timeout=300)

    verify_file(audio_path)

    info = probe(audio_path)

    audio_stream = next(
        (
            stream for stream in info.get("streams", [])
            if stream.get("codec_type") == "audio"
        ),
        None
    )

    if not audio_stream:
        raise RuntimeError(
            "Generated narration has no audio stream"
        )

    if str(audio_stream.get("sample_rate")) != "48000":
        raise RuntimeError(
            "Narration sample rate validation failed"
        )

    if int(audio_stream.get("channels", 0)) != 2:
        raise RuntimeError(
            "Narration stereo validation failed"
        )

    Path(vtt_path).write_text(
        "WEBVTT\n",
        encoding="utf-8"
    )

    print("Natural narration ready:", audio_path)


# ==================================================
# WIKIMEDIA COMMONS
# ==================================================

def commons_request(params):

    request = urllib.request.Request(
        COMMONS_API + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(
        request,
        timeout=35
    ) as response:

        return json.loads(
            response.read().decode("utf-8")
        )


def allowed_license(name):

    value = safe_text(name, 100).lower()

    if re.search(
        r"non[\s-]*commercial|\bby[\s-]*nc\b|\bnd\b|"
        r"no derivatives|all rights reserved",
        value
    ):
        return False

    return bool(
        re.search(r"\bcc0\b", value)
        or "public domain" in value
        or re.match(r"^pd(?:\s|$|-)", value)
        or re.match(
            r"^cc[\s-]*by(?:[\s-]*sa)?(?:\s|$|-)",
            value
        )
    )


def metadata_value(metadata, key):

    item = metadata.get(key, {})

    if isinstance(item, dict):
        return clean_html(item.get("value", ""))

    return clean_html(item)


def scene_search_text(scene):

    visual = safe_text(
        scene.get("visual", ""),
        400
    )

    action = safe_text(
        scene.get("action", ""),
        120
    )

    text = re.sub(
        r"[^\w\s-]",
        " ",
        visual + " " + action
    )

    return " ".join(text.split()[:12])[:180]


def download_scene_image(
    scene,
    date,
    video_number,
    scene_number
):

    query = scene_search_text(scene)

    if not query:
        return None, None

    try:

        print("Searching scene image:", query)

        data = commons_request({
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": "filetype:bitmap " + query,
            "gsrnamespace": 6,
            "gsrlimit": 15,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": 1600
        })

        pages = (
            data.get("query", {})
            .get("pages", {})
        )

        candidates = sorted(
            pages.values(),
            key=lambda item: item.get("index", 999)
        )

        for page in candidates:

            info_list = page.get("imageinfo", [])

            if not info_list:
                continue

            info = info_list[0]
            metadata = info.get("extmetadata", {})

            license_name = metadata_value(
                metadata,
                "LicenseShortName"
            )

            if not allowed_license(license_name):
                continue

            creator = metadata_value(
                metadata,
                "Artist"
            )

            license_url = metadata_value(
                metadata,
                "LicenseUrl"
            )

            license_lower = license_name.lower()

            requires_attribution = (
                "cc by" in license_lower
                or "cc-by" in license_lower
            )

            if requires_attribution and (
                not creator or not license_url
            ):
                print(
                    "Skipping CC image with incomplete attribution."
                )
                continue

            image_url = (
                info.get("thumburl")
                or info.get("url")
            )

            if not image_url:
                continue

            request = urllib.request.Request(
                image_url,
                headers={"User-Agent": USER_AGENT}
            )

            with urllib.request.urlopen(
                request,
                timeout=35
            ) as response:

                raw = response.read(
                    MAX_IMAGE_BYTES + 1
                )

            if len(raw) > MAX_IMAGE_BYTES:
                continue

            try:

                image = Image.open(BytesIO(raw))
                image.verify()

                image = Image.open(
                    BytesIO(raw)
                ).convert("RGB")

            except Exception:
                continue

            if image.width < 500 or image.height < 300:
                continue

            folder = PUBLIC / "media" / date

            folder.mkdir(
                parents=True,
                exist_ok=True
            )

            filename = (
                f"video_{video_number}_scene_{scene_number}.jpg"
            )

            destination = folder / filename

            image.thumbnail(
                (1800, 1800),
                Image.Resampling.LANCZOS
            )

            image.save(
                destination,
                "JPEG",
                quality=92,
                optimize=True
            )

            relative_path = (
                Path("media") / date / filename
            ).as_posix()

            title = safe_text(
                page.get("title", "Wikimedia image"),
                250
            )

            source = (
                "https://commons.wikimedia.org/wiki/"
                + urllib.parse.quote(
                    page.get("title", "").replace(" ", "_")
                )
            )

            attribution = (
                f"Image: {title}\n"
                f"Creator: {creator or 'Not specified'}\n"
                f"License: {license_name}\n"
                f"License URL: {license_url or 'Not applicable'}\n"
                f"Source: {source}\n"
            )

            print("Scene image saved:", relative_path)

            return relative_path, attribution

    except Exception as error:

        print(
            "Commons image search failed:",
            str(error)[:250]
        )

    return None, None


def prepare_scene_images(video, date, video_number):

    scenes = video.get("scene_plan", [])

    credits = []

    for index, scene in enumerate(scenes, start=1):

        if not isinstance(scene, dict):
            raise ValueError(
                f"Invalid scene data at scene {index}"
            )

        clip = valid_public_asset(
            scene.get("video_clip", "")
        )

        if clip:

            scene["video_clip"] = clip
            scene["image"] = ""

            print(
                "Using stock video for scene:",
                index
            )

            continue

        scene["video_clip"] = ""

        image_path, attribution = download_scene_image(
            scene,
            date,
            video_number,
            index
        )

        if image_path:

            scene["image"] = image_path

            credits.append(
                f"VIDEO {video_number} — SCENE {index}\n"
                + attribution
            )

        else:

            scene["image"] = ""

            print(
                "No matching image found for scene:",
                index
            )

    if credits:

        folder = OUTPUT / date

        folder.mkdir(
            parents=True,
            exist_ok=True
        )

        with open(
            folder / "media_credits.txt",
            "a",
            encoding="utf-8"
        ) as file:

            file.write(
                "\n\n" + "\n\n".join(credits)
            )

    return scenes


# ==================================================
# SCENE TIMING
# ==================================================

def allocate_scene_frames(scenes, duration):

    if not scenes:
        raise ValueError("No scenes available")

    if duration <= 0:
        raise ValueError("Invalid narration duration")

    weights = [
        max(
            1,
            len(
                str(scene.get("narration", "")).split()
            )
        )
        for scene in scenes
    ]

    total_frames = round(duration * FPS)

    minimum_frames = len(scenes) * 15

    if total_frames < minimum_frames:
        raise RuntimeError(
            "Narration is too short for the number of scenes."
        )

    remaining = total_frames - minimum_frames
    total_weight = sum(weights)

    exact_extra = [
        remaining * weight / total_weight
        for weight in weights
    ]

    extra_frames = [
        int(value)
        for value in exact_extra
    ]

    leftover = remaining - sum(extra_frames)

    order = sorted(
        range(len(weights)),
        key=lambda index: (
            exact_extra[index] - extra_frames[index]
        ),
        reverse=True
    )

    for index in order[:leftover]:
        extra_frames[index] += 1

    frames = [
        15 + value
        for value in extra_frames
    ]

    if sum(frames) != total_frames:
        raise RuntimeError(
            "Scene frame total does not match narration duration."
        )

    if any(value < 15 for value in frames):
        raise RuntimeError(
            "Scene frame allocation is invalid."
        )

    return frames


# ==================================================
# LICENSED AUDIO
# ==================================================

def prepare_audio(video, date, number, duration):

    style = category_type(video)

    credits = []
    music = None
    effects = []

    try:

        music_path, music_credit = get_audio(
            "music",
            style,
            date,
            number
        )

        if music_path and Path(music_path).is_file():

            music = Path(music_path)

            if music_credit:
                credits.append(music_credit)

            print("Music ready:", music)

        else:
            print("No licensed background music found.")

    except Exception as error:

        print(
            "Music unavailable:",
            str(error)[:200]
        )

    try:

        effect_path, effect_credit = get_audio(
            "effect",
            style,
            date,
            number
        )

        if effect_path and Path(effect_path).is_file():

            offset = min(
                1.0,
                max(0.0, duration * 0.06)
            )

            effects.append((
                Path(effect_path),
                offset
            ))

            if effect_credit:
                credits.append(effect_credit)

            print("Sound effect ready:", effect_path)

        else:
            print("No licensed sound effect found.")

    except Exception as error:

        print(
            "Sound effect unavailable:",
            str(error)[:200]
        )

    if credits:
        save_credits(date, credits)

    return music, effects


# ==================================================
# REMOTION
# ==================================================

def render_remotion(
    video,
    scenes,
    scene_frames,
    output_path,
    is_short
):

    composition = (
        "ShortVideo"
        if is_short
        else "LongVideo"
    )

    props = {
        "video": {
            "title": safe_text(
                video.get("title", "AI Video"),
                180
            ),
            "category": safe_text(
                video.get("category", "general"),
                80
            ),
            "topic": safe_text(
                video.get("topic", ""),
                180
            ),
            "visual_style": safe_text(
                video.get("visual_style", "cinematic"),
                100
            ),
            "type": video.get("type", "short"),
            "channel_label": ""
        },
        "scenes": scenes,
        "sceneDurations": scene_frames
    }

    props_path = (
        output_path.parent
        / (output_path.stem + "_props.json")
    )

    props_path.write_text(
        json.dumps(
            props,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("Rendering composition:", composition)

    try:

        run([
            "npx",
            "remotion",
            "render",
            "src/index.jsx",
            composition,
            str(output_path),
            "--props=" + str(props_path),
            "--codec=h264",
            "--crf=18",
            "--log=error"
        ], timeout=1800)

    finally:

        props_path.unlink(missing_ok=True)

    verify_file(output_path, 100000)

    return output_path


# ==================================================
# FINAL AUDIO MIX
# ==================================================

def mix_final(
    visual,
    voice,
    music,
    effects,
    output,
    duration
):

    inputs = [
        "-i", str(visual),
        "-i", str(voice)
    ]

    filters = [
        "[1:a]"
        "aresample=48000,"
        "aformat=sample_fmts=fltp:"
        "sample_rates=48000:channel_layouts=stereo,"
        "loudnorm=I=-16:TP=-1.5:LRA=11"
        "[voice]"
    ]

    labels = ["[voice]"]
    next_input = 2

    if music and Path(music).is_file():

        inputs.extend([
            "-stream_loop", "-1",
            "-i", str(music)
        ])

        music_end = max(
            0,
            duration - 2
        )

        filters.append(
            f"[{next_input}:a]"
            f"atrim=duration={duration:.3f},"
            "aresample=48000,"
            "volume=0.065,"
            "afade=t=out:"
            f"st={music_end:.3f}:d=2"
            "[music]"
        )

        labels.append("[music]")
        next_input += 1

    for index, item in enumerate(effects):

        effect_path, offset = item

        if not Path(effect_path).is_file():
            continue

        inputs.extend([
            "-i", str(effect_path)
        ])

        delay = int(
            max(0, offset) * 1000
        )

        filters.append(
            f"[{next_input}:a]"
            "aresample=48000,"
            f"adelay={delay}|{delay},"
            "volume=0.12,"
            "afade=t=out:st=1:d=0.5"
            f"[sfx{index}]"
        )

        labels.append(
            f"[sfx{index}]"
        )

        next_input += 1

    if len(labels) > 1:

        filters.append(
            "".join(labels)
            + f"amix=inputs={len(labels)}:"
            "duration=first:"
            "dropout_transition=2,"
            "alimiter=limit=0.95[a]"
        )

    else:

        filters.append(
            "[voice]alimiter=limit=0.95[a]"
        )

    run([
        "ffmpeg",
        "-y",
        *inputs,
        "-filter_complex",
        ";".join(filters),
        "-map", "0:v:0",
        "-map", "[a]",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(output)
    ], timeout=1800)

    verify_file(output, 100000)

    print("Final audio/video mix completed.")


# ==================================================
# FINAL VIDEO VALIDATION
# ==================================================

def validate_final_video(path, is_short):

    info = probe(path)

    streams = info.get("streams", [])

    video = next(
        (
            stream for stream in streams
            if stream.get("codec_type") == "video"
        ),
        None
    )

    audio = next(
        (
            stream for stream in streams
            if stream.get("codec_type") == "audio"
        ),
        None
    )

    if not video:
        raise RuntimeError(
            "Final video has no video stream"
        )

    if not audio:
        raise RuntimeError(
            "Final video has no audio stream"
        )

    width = int(video.get("width", 0))
    height = int(video.get("height", 0))

    duration = float(
        info.get("format", {}).get("duration", 0)
    )

    if duration <= 0:
        raise RuntimeError(
            "Final video duration is invalid"
        )

    if is_short:

        if (
            width < 720
            or height < 1280
            or height <= width
        ):
            raise RuntimeError(
                f"Short resolution incorrect: {width}x{height}"
            )

    else:

        if (
            width < 1280
            or height < 720
            or width <= height
        ):
            raise RuntimeError(
                f"Long resolution incorrect: {width}x{height}"
            )

    if int(audio.get("channels", 0)) < 1:
        raise RuntimeError(
            "Final audio channel validation failed"
        )

    decode = subprocess.run(
        [
            "ffmpeg",
            "-v", "error",
            "-i", str(path),
            "-f", "null",
            "-"
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    if decode.returncode != 0:
        raise RuntimeError(
            "Final video decoding failed: "
            + decode.stderr[-1500:]
        )

    print(
        "FINAL VIDEO PASS:",
        path.name,
        f"{width}x{height}",
        round(duration, 2),
        "seconds"
    )

    return True


# ==================================================
# SINGLE VIDEO PRODUCTION
# ==================================================

def render_video(video, date, number):

    is_short = video.get("type") == "short"

    title = safe_text(
        video.get("title", "AI Video"),
        180
    )

    script = str(
        video.get("script", "")
    ).strip()

    scenes = video.get("scene_plan", [])

    if len(script.split()) < 20:
        raise ValueError(
            "Video narration is too short"
        )

    if not isinstance(scenes, list) or len(scenes) < 4:
        raise ValueError(
            "At least four scenes are required"
        )

    folder = OUTPUT / date

    folder.mkdir(
        parents=True,
        exist_ok=True
    )

    kind = "short" if is_short else "long"

    final_path = (
        folder / f"{kind}_{number}.mp4"
    )

    print("\n================================")
    print("VIDEO:", title)
    print("TYPE:", kind)
    print("STYLE:", video.get("visual_style"))
    print("SCENES:", len(scenes))
    print("================================")

    scenes = prepare_scene_images(
        video,
        date,
        number
    )

    with tempfile.TemporaryDirectory() as temporary:

        temp = Path(temporary)

        voice = temp / "voice.wav"
        captions = temp / "captions.vtt"
        visual = temp / "visual.mp4"

        create_voice(
            script,
            voice,
            captions
        )

        duration = media_duration(voice)

        scene_frames = allocate_scene_frames(
            scenes,
            duration
        )

        render_remotion(
            video,
            scenes,
            scene_frames,
            visual,
            is_short
        )

        music, effects = prepare_audio(
            video,
            date,
            number,
            duration
        )

        mix_final(
            visual,
            voice,
            music,
            effects,
            final_path,
            duration
        )

    validate_final_video(
        final_path,
        is_short
    )

    print(
        "VIDEO COMPLETED:",
        final_path
    )

    return final_path


# ==================================================
# MAIN PRODUCTION
# ==================================================

def main():

    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    content_file = (
        ROOT
        / "output"
        / f"content_{today}.json"
    )

    if not content_file.exists():
        raise FileNotFoundError(
            "Today's content file is missing: "
            + str(content_file)
        )

    with open(
        content_file,
        "r",
        encoding="utf-8"
    ) as file:

        data = json.load(file)

    videos = data.get("videos", [])

    if not isinstance(videos, list):
        raise ValueError(
            "Videos must be a list"
        )

    if len(videos) != 3:
        raise ValueError(
            "Exactly three videos are required"
        )

    print("Connecting stock footage...")

    videos = attach_stock_footage(
        videos,
        today
    )

    shorts = [
        video for video in videos
        if video.get("type") == "short"
    ]

    longs = [
        video for video in videos
        if video.get("type") == "long"
    ]

    if len(shorts) != 2 or len(longs) != 1:
        raise ValueError(
            "Expected exactly 2 Shorts and 1 Long"
        )

    print("\n================================")
    print("AI VIDEO PRODUCTION ENGINE")
    print("================================")

    print("Voice: Gemini TTS")
    print("TTS model:", GEMINI_TTS_MODEL)
    print("Voice preset:", GEMINI_TTS_VOICE)
    print("Footage: Pixabay")
    print("Image fallback: Wikimedia Commons")
    print("Audio: Licensed assets only")
    print("Captions: Disabled")
    print("Date:", today)

    created = []

    for index, video in enumerate(shorts, start=1):

        created.append(
            render_video(
                video,
                today,
                index
            )
        )

    created.append(
        render_video(
            longs[0],
            today,
            1
        )
    )

    if len(created) != 3:
        raise RuntimeError(
            "Production did not create exactly three videos"
        )

    print("\n================================")
    print("ALL THREE VIDEOS COMPLETED")
    print("================================")

    for path in created:
        print(path)

    return created


# ==================================================
# ENTRY POINT
# ==================================================

if __name__ == "__main__":

    try:

        main()

        print(
            "\nVIDEO PRODUCTION SUCCESSFUL"
        )

    except Exception as error:

        print(
            "\nVIDEO PRODUCTION FAILED:",
            str(error)
        )

        raise
