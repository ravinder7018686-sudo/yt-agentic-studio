
import os
import re
import json
import time
import base64
import shutil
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


# =========================================================
# CONFIGURATION
# =========================================================

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "videos"
PUBLIC = ROOT / "public"

FPS = 30
AUDIO_RATE = 48000
TRANSITION_FRAMES = 18

GEMINI_TTS_MODEL = os.getenv(
    "GEMINI_TTS_MODEL",
    "gemini-2.5-flash-tts"
)

GEMINI_TTS_VOICE = os.getenv(
    "GEMINI_TTS_VOICE",
    "Kore"
)

GEMINI_SAMPLE_RATE = 24000
GEMINI_MAX_CHARS = 1200

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "YTAgenticStudio/7.0"

OUTPUT.mkdir(parents=True, exist_ok=True)
PUBLIC.mkdir(parents=True, exist_ok=True)


# =========================================================
# GENERAL HELPERS
# =========================================================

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
            "Command failed:\n"
            + " ".join(map(str, command[:5]))
            + "\n"
            + result.stderr[-3000:]
        )

    return result


def clean_text(value, limit=500):
    value = str(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()[:limit]


def verify_file(path, minimum_size=10000):
    path = Path(path)

    if not path.is_file():
        raise RuntimeError(f"Missing file: {path}")

    if path.stat().st_size < minimum_size:
        raise RuntimeError(f"File too small: {path}")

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
        raise RuntimeError("Invalid media duration.")

    return duration


def valid_public_asset(value):
    if not value:
        return None

    candidate = Path(str(value))

    if candidate.is_absolute() or ".." in candidate.parts:
        return None

    full = (PUBLIC / candidate).resolve()

    try:
        full.relative_to(PUBLIC.resolve())
    except ValueError:
        return None

    if not full.is_file():
        return None

    return candidate.as_posix()


def category_type(video):
    text = " ".join([
        str(video.get("category", "")),
        str(video.get("topic", "")),
        str(video.get("visual_style", ""))
    ]).lower()

    categories = {
        "horror": ["horror", "ghost", "scary", "mystery"],
        "funny": ["funny", "comedy", "humor"],
        "anime": ["anime"],
        "cartoon": ["cartoon", "2d animation"],
        "science": ["science", "space", "technology", "universe"],
        "documentary": ["history", "documentary", "ancient"],
        "nature": ["nature", "wildlife", "animals", "travel"],
        "education": ["education", "psychology"]
    }

    for category, words in categories.items():
        if any(word in text for word in words):
            return category

    return "general"


# =========================================================
# NARRATION CHUNKING
# =========================================================

def split_tts_text(text):
    text = re.sub(r"\s+", " ", str(text or "")).strip()

    if not text:
        return []

    sentences = re.split(r"(?<=[.!?।])\s+", text)

    chunks = []
    current = ""

    for sentence in sentences:
        sentence = sentence.strip()

        if not sentence:
            continue

        if len(sentence) > GEMINI_MAX_CHARS:
            if current:
                chunks.append(current)
                current = ""

            for start in range(0, len(sentence), GEMINI_MAX_CHARS):
                piece = sentence[start:start + GEMINI_MAX_CHARS].strip()
                if piece:
                    chunks.append(piece)

            continue

        candidate = (current + " " + sentence).strip()

        if len(candidate) > GEMINI_MAX_CHARS:
            if current:
                chunks.append(current)
            current = sentence
        else:
            current = candidate

    if current:
        chunks.append(current)

    return chunks


# =========================================================
# GEMINI TEXT TO SPEECH
# =========================================================

def gemini_tts_chunk(text, api_key):
    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{GEMINI_TTS_MODEL}:generateContent"
    )

    instruction = (
        "Read this narration exactly as written. "
        "Use a natural, warm, expressive Indian documentary "
        "narrator voice. Speak clearly with natural pauses, "
        "conversational rhythm and controlled emotion. "
        "Pronounce Hindi and English words naturally. "
        "Do not add or remove words.\n\n"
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
                raise RuntimeError("Gemini returned no candidates.")

            candidate = candidates[0]
            parts = candidate.get("content", {}).get("parts", [])

            for part in parts:
                audio = (
                    part.get("inlineData")
                    or part.get("inline_data")
                    or {}
                )

                encoded = audio.get("data")

                if not encoded:
                    continue

                raw = base64.b64decode(encoded, validate=True)

                if len(raw) < 1000:
                    raise RuntimeError("Generated audio is too small.")

                mime = (
                    audio.get("mimeType")
                    or audio.get("mime_type")
                    or ""
                )

                return raw, mime

            raise RuntimeError("Gemini response has no audio data.")

        except urllib.error.HTTPError as error:
            detail = error.read().decode(
                "utf-8",
                errors="replace"
            )

            last_error = RuntimeError(
                f"Gemini TTS HTTP {error.code}: {detail[:800]}"
            )

            if error.code in (400, 401, 403, 404):
                break

            if error.code not in (429, 500, 502, 503, 504):
                break

        except Exception as error:
            last_error = error

        if attempt < 2:
            time.sleep([4, 10][attempt])

    raise RuntimeError("Gemini TTS failed: " + str(last_error))


def convert_tts_chunk(raw, mime, destination):
    temporary = destination.with_suffix(".input")
    temporary.write_bytes(raw)

    try:
        if raw.startswith(b"RIFF"):
            command = [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(temporary),
                "-map", "0:a:0",
                "-ac", "2",
                "-ar", str(AUDIO_RATE),
                "-c:a", "pcm_s16le",
                str(destination)
            ]

        else:
            mime_lower = str(mime).lower()

            if "pcm" not in mime_lower and "l16" not in mime_lower:
                raise RuntimeError(
                    "Unsupported Gemini audio format: " + str(mime)
                )

            rate_match = re.search(r"rate\s*=\s*(\d+)", mime_lower)
            channel_match = re.search(r"channels\s*=\s*(\d+)", mime_lower)

            sample_rate = (
                int(rate_match.group(1))
                if rate_match else GEMINI_SAMPLE_RATE
            )

            channels = (
                int(channel_match.group(1))
                if channel_match else 1
            )

            if not 8000 <= sample_rate <= 96000:
                raise RuntimeError("Invalid audio sample rate.")

            if channels not in (1, 2):
                raise RuntimeError("Invalid audio channel count.")

            command = [
                "ffmpeg", "-y", "-v", "error",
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


def create_voice(script, audio_path):
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY secret is missing.")

    chunks = split_tts_text(script)

    if not chunks:
        raise ValueError("Narration is empty.")

    audio_path.parent.mkdir(parents=True, exist_ok=True)

    print("Generating Gemini narration...")
    print("Model:", GEMINI_TTS_MODEL)
    print("Voice:", GEMINI_TTS_VOICE)
    print("Chunks:", len(chunks))

    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        normalized = []

        for index, chunk in enumerate(chunks, start=1):
            print(f"Voice chunk {index}/{len(chunks)}")

            raw, mime = gemini_tts_chunk(chunk, api_key)

            destination = folder / f"chunk_{index:03d}.wav"

            convert_tts_chunk(raw, mime, destination)
            normalized.append(destination)

        concat_file = folder / "concat.txt"

        with concat_file.open("w", encoding="utf-8") as file:
            for item in normalized:
                file.write(
                    "file '" + str(item).replace("'", "'\\''") + "'\n"
                )

        run([
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
            "-ac", "2",
            "-ar", str(AUDIO_RATE),
            "-c:a", "pcm_s16le",
            str(audio_path)
        ], timeout=600)

    verify_file(audio_path)

    audio_streams = [
        stream for stream in probe(audio_path).get("streams", [])
        if stream.get("codec_type") == "audio"
    ]

    if not audio_streams:
        raise RuntimeError("Narration audio validation failed.")

    return audio_path


# =========================================================
# WIKIMEDIA COMMONS IMAGE FALLBACK
# =========================================================

def commons_search(query):
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": "filetype:bitmap " + query,
        "gsrnamespace": 6,
        "gsrlimit": 12,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 1600
    }

    url = COMMONS_API + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(request, timeout=35) as response:
        return json.loads(response.read().decode("utf-8"))


def metadata_text(metadata, key):
    value = metadata.get(key, {})

    if isinstance(value, dict):
        value = value.get("value", "")

    return clean_text(value, 500)


def license_allowed(name):
    value = str(name or "").lower()

    if any(term in value for term in (
        "non-commercial", "noncommercial",
        "no derivatives", "all rights reserved",
        "cc by-nc", "cc-by-nc", "cc by-nd", "cc-by-nd"
    )):
        return False

    return (
        "cc0" in value
        or "public domain" in value
        or value.startswith("pd")
        or "cc by" in value
        or "cc-by" in value
    )


def scene_query(scene):
    visual = clean_text(scene.get("visual", ""), 300)
    action = clean_text(scene.get("action", ""), 120)

    text = re.sub(r"[^\w\s-]", " ", visual + " " + action)

    return " ".join(text.split()[:12])[:180]


def download_scene_image(scene, date, video_number, scene_number):
    query = scene_query(scene)

    if not query:
        return None

    try:
        data = commons_search(query)

        pages = (
            data.get("query", {})
            .get("pages", {})
        )

        candidates = sorted(
            pages.values(),
            key=lambda item: item.get("index", 999)
        )

        for page in candidates:
            image_info = page.get("imageinfo", [])

            if not image_info:
                continue

            info = image_info[0]
            metadata = info.get("extmetadata", {})

            license_name = metadata_text(
                metadata,
                "LicenseShortName"
            )

            if not license_allowed(license_name):
                continue

            creator = metadata_text(metadata, "Artist")
            license_url = metadata_text(metadata, "LicenseUrl")

            if (
                "cc by" in license_name.lower()
                or "cc-by" in license_name.lower()
            ):
                if not creator or not license_url:
                    continue

            image_url = info.get("thumburl") or info.get("url")

            if not image_url:
                continue

            request = urllib.request.Request(
                image_url,
                headers={"User-Agent": USER_AGENT}
            )

            with urllib.request.urlopen(request, timeout=35) as response:
                raw = response.read(8 * 1024 * 1024 + 1)

            if len(raw) > 8 * 1024 * 1024:
                continue

            try:
                image = Image.open(BytesIO(raw))
                image.verify()

                image = Image.open(BytesIO(raw)).convert("RGB")
            except Exception:
                continue

            if image.width < 500 or image.height < 300:
                continue

            folder = PUBLIC / "media" / date
            folder.mkdir(parents=True, exist_ok=True)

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

            attribution = (
                f"File: {page.get('title', '')}\n"
                f"Creator: {creator}\n"
                f"License: {license_name}\n"
                f"License URL: {license_url}\n"
                f"Source: {info.get('descriptionurl', '')}\n"
            )

            credits_file = OUTPUT / date / "media_credits.txt"
            credits_file.parent.mkdir(parents=True, exist_ok=True)

            with credits_file.open("a", encoding="utf-8") as file:
                file.write(attribution + "\n")

            return f"media/{date}/{filename}"

    except Exception as error:
        print("Image search failed:", str(error)[:200])

    return None



def prepare_scene_images(video, date, number):
    scenes = video.get("scene_plan", [])

    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Invalid or empty scene plan.")

    missing_scenes = []

    for index, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict):
            raise ValueError(f"Invalid scene {index}.")

        # First, validate existing stock footage.
        clip = valid_public_asset(scene.get("video_clip", ""))

        if clip:
            clip_path = PUBLIC / clip

            if not clip_path.is_file():
                clip = None

        if clip:
            scene["video_clip"] = clip
            scene["image"] = ""
            continue

        scene["video_clip"] = ""

        # Next, validate an existing image.
        existing_image = valid_public_asset(
            scene.get("image", "")
        )

        image_valid = False

        if existing_image:
            try:
                image_path = PUBLIC / existing_image

                with Image.open(image_path) as img:
                    img.verify()

                with Image.open(image_path) as img:
                    image_valid = (
                        img.width >= 500
                        and img.height >= 300
                    )

            except Exception:
                image_valid = False

        if image_valid:
            scene["image"] = existing_image
            continue

        # Search Wikimedia Commons for a fallback image.
        scene["image"] = ""

        image_path = download_scene_image(
            scene,
            date,
            number,
            index
        )

        if image_path:
            verified_path = valid_public_asset(image_path)

            if verified_path:
                try:
                    with Image.open(PUBLIC / verified_path) as img:
                        img.verify()

                    scene["image"] = verified_path
                    continue

                except Exception:
                    pass

        missing_scenes.append(index)

    if missing_scenes:
        raise RuntimeError(
            "MEDIA QUALITY GATE FAILED. "
            "No valid video or image for scene(s): "
            + ", ".join(map(str, missing_scenes))
            + ". Production stopped to prevent blank visuals."
        )

    print(
        "MEDIA QUALITY GATE PASSED:",
        len(scenes),
        "scenes have valid visual assets."
    )

    return scenes



# =========================================================
# SCENE TIMING
# =========================================================

def allocate_scene_frames(scenes, duration):
    if not scenes or duration <= 0:
        raise ValueError("Invalid scene timing input.")

    weights = [
        max(1, len(str(scene.get("narration", "")).split()))
        for scene in scenes
    ]

    transition_total = (
        max(0, len(scenes) - 1) * TRANSITION_FRAMES
    )

    target_frames = round(duration * FPS) + transition_total
    minimum_frames = len(scenes) * 30

    if target_frames < minimum_frames:
        raise RuntimeError("Narration is too short for scene count.")

    remaining = target_frames - minimum_frames
    total_weight = sum(weights)

    exact = [
        remaining * weight / total_weight
        for weight in weights
    ]

    extras = [int(value) for value in exact]
    leftover = remaining - sum(extras)

    order = sorted(
        range(len(weights)),
        key=lambda i: exact[i] - extras[i],
        reverse=True
    )

    for index in order[:leftover]:
        extras[index] += 1

    frames = [30 + value for value in extras]

    if sum(frames) != target_frames:
        raise RuntimeError("Scene timing mismatch.")

    return frames


# =========================================================
# LICENSED AUDIO
# =========================================================

def prepare_audio(video, date, number, scenes, scene_frames):
    style = category_type(video)

    music = None
    effects = []
    credits = []

    # 1. Background music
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

    except Exception as error:
        print("Music unavailable:", str(error)[:200])

    # 2. Scene-by-scene sound effects
    current_frame = 0

    for index, scene in enumerate(scenes):
        cue = clean_text(
            scene.get("sound_effect", ""),
            200
        )

        if cue:
            try:
                print(
                    f"Searching sound effect for scene {index + 1}:",
                    cue
                )

                effect_path, effect_credit = get_audio(
                    "effect",
                    style,
                    date,
                    number,
                    query_hint=cue
                )

                if (
                    effect_path
                    and Path(effect_path).is_file()
                ):
                    offset = max(0, current_frame / FPS)

                    effects.append((
                        Path(effect_path),
                        offset
                    ))

                    if effect_credit:
                        effect_credit["scene_number"] = index + 1
                        credits.append(effect_credit)

            except Exception as error:
                print(
                    f"Scene {index + 1} sound effect unavailable:",
                    str(error)[:200]
                )

        # Account for overlapping scene transitions.
        current_frame += scene_frames[index]

        if index < len(scenes) - 1:
            current_frame -= TRANSITION_FRAMES

    # 3. Save audio credits
    if credits:
        save_credits(date, credits)

    print("Background music:", bool(music))
    print("Scene sound effects:", len(effects))

    return music, effects


# =========================================================
# REMOTION RENDER
# =========================================================

def render_remotion(video, scenes, scene_frames, output_path, is_short):
    composition = "ShortVideo" if is_short else "LongVideo"

    props = {
        "video": {
            "title": clean_text(video.get("title", "Video"), 180),
            "category": clean_text(video.get("category", "general"), 80),
            "topic": clean_text(video.get("topic", ""), 180),
            "visual_style": clean_text(
                video.get("visual_style", "cinematic"),
                100
            ),
            "type": video.get("type", "short"),
            "channel_label": ""
        },
        "scenes": scenes,
        "sceneDurations": scene_frames
    }

    props_path = output_path.parent / (
        output_path.stem + "_props.json"
    )

    props_path.write_text(
        json.dumps(props, ensure_ascii=False),
        encoding="utf-8"
    )

    try:
        run([
            "npx", "remotion",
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


# =========================================================
# AUDIO MIXING
# =========================================================

def mix_final(visual, voice, music, effects, output, duration):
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

    # Background music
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
            "asetpts=PTS-STARTPTS,"
            "aresample=48000,"
            "volume=0.065,"
            f"afade=t=out:st={fade_start:.3f}:d={fade_duration:.3f}"
            "[music]"
        )

        labels.append("[music]")
        next_input += 1

    # Scene sound effects
    for index, (effect_path, offset) in enumerate(effects):
        if not Path(effect_path).is_file():
            continue

        offset = max(0.0, float(offset))
        remaining = duration - offset

        if remaining <= 0.05:
            continue

        inputs.extend(["-i", str(effect_path)])

        delay = int(offset * 1000)
        fade_duration = min(0.5, remaining)
        fade_start = max(0, remaining - fade_duration)

        filters.append(
            f"[{next_input}:a]"
            f"atrim=duration={remaining:.3f},"
            "asetpts=PTS-STARTPTS,"
            "aresample=48000,"
            "volume=0.12,"
            f"afade=t=out:st={fade_start:.3f}:d={fade_duration:.3f},"
            f"adelay={delay}|{delay}"
            f"[sfx{index}]"
        )

        labels.append(f"[sfx{index}]")
        next_input += 1

    # Final audio mix
    if len(labels) > 1:
        filters.append(
            "".join(labels)
            + f"amix=inputs={len(labels)}:"
            "duration=first:dropout_transition=2,"
            "alimiter=limit=0.95[a]"
        )
    else:
        filters.append(
            "[voice]alimiter=limit=0.95[a]"
        )

    run([
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filters),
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


# =========================================================
# FINAL VALIDATION
# =========================================================

def validate_final_video(path, is_short):
    info = probe(path)
    streams = info.get("streams", [])

    video = next(
        (s for s in streams if s.get("codec_type") == "video"),
        None
    )

    audio = next(
        (s for s in streams if s.get("codec_type") == "audio"),
        None
    )

    if not video or not audio:
        raise RuntimeError("Video or audio stream is missing.")

    width = int(video.get("width", 0))
    height = int(video.get("height", 0))

    duration = float(
        info.get("format", {}).get("duration", 0)
    )

    if duration <= 0:
        raise RuntimeError("Invalid final video duration.")

    if is_short:
        if width < 720 or height < 1280 or height <= width:
            raise RuntimeError(
                f"Incorrect Shorts resolution: {width}x{height}"
            )

        if duration > 180:
            raise RuntimeError("Short exceeds 180 seconds.")

    else:
        if width < 1280 or height < 720 or width <= height:
            raise RuntimeError(
                f"Incorrect long video resolution: {width}x{height}"
            )

    decode = subprocess.run(
        [
            "ffmpeg", "-v", "error",
            "-i", str(path),
            "-f", "null", "-"
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=900
    )

    if decode.returncode != 0:
        raise RuntimeError(
            "Video decode failed: " + decode.stderr[-1500:]
        )

    audio_check = subprocess.run(
        [
            "ffmpeg", "-hide_banner",
            "-i", str(path),
            "-vn",
            "-af", "volumedetect",
            "-f", "null", "-"
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=300
    )

    report = audio_check.stderr + audio_check.stdout

    match = re.search(
        r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB",
        report
    )

    if match and float(match.group(1)) < -40:
        raise RuntimeError("Final audio volume is too low.")

    print(
        "VIDEO VALIDATED:",
        path.name,
        f"{width}x{height}",
        round(duration, 2),
        "seconds"
    )

    return True


# =========================================================
# RENDER ONE VIDEO
# =========================================================

def render_video(video, date, number):
    is_short = video.get("type") == "short"

    title = clean_text(video.get("title", "Video"), 180)
    script = str(video.get("script", "")).strip()
    scenes = video.get("scene_plan", [])

    if len(script.split()) < 20:
        raise ValueError("Narration is too short.")

    if not isinstance(scenes, list) or len(scenes) < 4:
        raise ValueError("At least four scenes are required.")

    folder = OUTPUT / date
    folder.mkdir(parents=True, exist_ok=True)

    kind = "short" if is_short else "long"
    final_path = folder / f"{kind}_{number}.mp4"

    print("\n================================")
    print("VIDEO:", title)
    print("TYPE:", kind)
    print("STYLE:", video.get("visual_style"))
    print("SCENES:", len(scenes))
    print("================================")

    scenes = prepare_scene_images(video, date, number)

    with tempfile.TemporaryDirectory() as temporary:
        temp = Path(temporary)

        voice = temp / "voice.wav"
        visual = temp / "visual.mp4"

        create_voice(script, voice)

        duration = media_duration(voice)

        scene_frames = allocate_scene_frames(
            scenes,
            duration
        )

        visual_duration = (
            sum(scene_frames)
            - max(0, len(scene_frames) - 1) * TRANSITION_FRAMES
        ) / FPS

        if abs(visual_duration - duration) > 1.0:
            raise RuntimeError("Visual and narration duration mismatch.")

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

    validate_final_video(final_path, is_short)

    print("VIDEO COMPLETED:", final_path)

    return final_path


# =========================================================
# MAIN
# =========================================================

def main():
    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    content_file = ROOT / "output" / f"content_{today}.json"

    if not content_file.exists():
        raise FileNotFoundError(
            "Today's content JSON is missing: " + str(content_file)
        )

    with content_file.open("r", encoding="utf-8") as file:
        data = json.load(file)

    videos = data.get("videos", [])

    if not isinstance(videos, list) or len(videos) != 3:
        raise ValueError("Exactly three videos are required.")

    print("Attaching stock footage...")

    videos = attach_stock_footage(videos, today)

    if not isinstance(videos, list):
        raise ValueError("Stock footage returned invalid data.")

    shorts = [
        item for item in videos
        if isinstance(item, dict) and item.get("type") == "short"
    ]

    longs = [
        item for item in videos
        if isinstance(item, dict) and item.get("type") == "long"
    ]

    if len(shorts) != 2 or len(longs) != 1:
        raise ValueError("Expected exactly 2 Shorts and 1 Long.")

    print("\n================================")
    print("AI VIDEO PRODUCTION")
    print("================================")
    print("TTS:", GEMINI_TTS_MODEL)
    print("Voice:", GEMINI_TTS_VOICE)
    print("Footage: Pixabay")
    print("Image fallback: Wikimedia Commons")
    print("Audio: Licensed assets")
    print("Captions: Disabled")

    created = []

    for index, video in enumerate(shorts, start=1):
        created.append(render_video(video, today, index))

    created.append(render_video(longs[0], today, 1))

    if len(created) != 3:
        raise RuntimeError("Production did not create three videos.")

    print("\n================================")
    print("ALL THREE VIDEOS COMPLETED")
    print("================================")

    for path in created:
        print(path)

    return created


# =========================================================
# ENTRY POINT
# =========================================================

if __name__ == "__main__":
    try:
        main()
        print("\nVIDEO PRODUCTION SUCCESSFUL")

    except Exception as error:
        print("\nVIDEO PRODUCTION FAILED:", str(error))
        raise
