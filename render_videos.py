
import os
import re
import json
import html
import time
import base64
import wave
import asyncio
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

ROOT = Path(__file__).parent
OUTPUT = ROOT / "videos"
PUBLIC = ROOT / "public"

FPS = 30

GEMINI_TTS_MODEL = os.getenv(
    "GEMINI_TTS_MODEL",
    "gemini-2.5-flash-preview-tts"
)

GEMINI_TTS_VOICE = os.getenv(
    "GEMINI_TTS_VOICE",
    "Kore"
)

GEMINI_SAMPLE_RATE = 24000
GEMINI_MAX_CHARS = 2200

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "YTAgenticStudio/4.0"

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
        print(result.stderr[-5000:])
        raise RuntimeError(
            "Command failed: " + str(command[0])
        )

    return result


def safe_text(value, limit=500):

    return re.sub(
        r"\s+",
        " ",
        str(value or "")
    ).strip()[:limit]


def clean_html(value):

    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)

    return safe_text(value, 1000)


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
        "science": [
            "science", "space", "planet",
            "universe"
        ],
        "documentary": [
            "history", "documentary", "ancient"
        ],
        "education": [
            "education", "psychology",
            "technology", "ai"
        ]
    }

    for category, keywords in categories.items():

        if any(word in value for word in keywords):
            return category

    return "general"


def verify_file(path, minimum_size=10000):

    path = Path(path)

    if not path.exists():
        raise RuntimeError("File does not exist: " + str(path))

    if path.stat().st_size < minimum_size:
        raise RuntimeError("File is too small: " + str(path))

    return path


# ==================================================
# GEMINI TTS TEXT CHUNKING
# ==================================================

def split_tts_text(text):

    text = re.sub(r"\s+", " ", str(text)).strip()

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

        words = sentence.split()

        for word in words:

            candidate = (current + " " + word).strip()

            if len(candidate) > GEMINI_MAX_CHARS:

                if current:
                    chunks.append(current)

                current = word

            else:
                current = candidate

    if current:
        chunks.append(current)

    return chunks


# ==================================================
# GEMINI TTS API
# ==================================================

def gemini_tts_chunk(text, api_key):

    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{GEMINI_TTS_MODEL}:generateContent"
    )

    instruction = (
        "Read the following text exactly as written. "
        "Use a natural, warm, expressive Indian Hindi "
        "and Hinglish documentary narrator voice. "
        "Sound like a real professional presenter. "
        "Use natural rhythm, clear pronunciation, "
        "human-like pacing and meaningful pauses. "
        "Avoid robotic, flat or exaggerated delivery. "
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
                    "Gemini TTS returned no candidates"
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

                raw = base64.b64decode(encoded)

                if len(raw) < 1000:
                    raise RuntimeError(
                        "Gemini returned insufficient audio"
                    )

                mime = audio.get(
                    "mimeType",
                    audio.get("mime_type", "")
                )

                return raw, mime

            raise RuntimeError(
                "Gemini response contained no audio data"
            )

        except urllib.error.HTTPError as error:

            detail = error.read().decode(
                "utf-8",
                errors="replace"
            )

            last_error = RuntimeError(
                f"Gemini TTS HTTP {error.code}: "
                + detail[:1000]
            )

            print(str(last_error))

            if error.code in (400, 401, 403, 404):
                break

            if error.code not in (
                429, 500, 502, 503, 504
            ):
                break

        except Exception as error:

            last_error = error
            print("TTS error:", str(error))

        if attempt < 2:
            time.sleep([3, 8][attempt])

    raise RuntimeError(
        "Gemini TTS failed: " + str(last_error)
    )


# ==================================================
# AUDIO FORMAT HANDLING
# ==================================================

def decode_gemini_audio(raw, mime):

    if raw.startswith(b"RIFF"):

        with wave.open(BytesIO(raw), "rb") as source:

            channels = source.getnchannels()
            sample_width = source.getsampwidth()
            sample_rate = source.getframerate()
            frames = source.readframes(
                source.getnframes()
            )

        return frames, sample_rate, channels, sample_width

    rate_match = re.search(
        r"rate\s*=\s*(\d+)",
        str(mime),
        flags=re.IGNORECASE
    )

    sample_rate = (
        int(rate_match.group(1))
        if rate_match
        else GEMINI_SAMPLE_RATE
    )

    return raw, sample_rate, 1, 2


def create_voice(script, audio_path, vtt_path):

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY secret is missing"
        )

    chunks = split_tts_text(script)

    if not chunks:
        raise ValueError("Narration script is empty")

    print("================================")
    print("GEMINI NATURAL VOICE GENERATION")
    print("================================")
    print("Model:", GEMINI_TTS_MODEL)
    print("Voice:", GEMINI_TTS_VOICE)
    print("Chunks:", len(chunks))

    audio_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    decoded_chunks = []

    for index, chunk in enumerate(chunks, start=1):

        print(
            f"Generating voice chunk {index}/{len(chunks)}"
        )

        raw, mime = gemini_tts_chunk(
            chunk,
            api_key
        )

        pcm, rate, channels, width = decode_gemini_audio(
            raw,
            mime
        )

        if rate <= 0 or channels <= 0:
            raise RuntimeError("Invalid Gemini audio format")

        if width not in (1, 2, 3, 4):
            raise RuntimeError("Unsupported audio sample width")

        decoded_chunks.append((
            pcm,
            rate,
            channels,
            width
        ))

    # All chunks must have a compatible audio format.
    formats = {
        (rate, channels, width)
        for _, rate, channels, width in decoded_chunks
    }

    if len(formats) != 1:
        raise RuntimeError(
            "Gemini returned inconsistent audio formats"
        )

    rate, channels, width = next(iter(formats))

    combined = bytearray()

    for pcm, _, _, _ in decoded_chunks:

        if len(pcm) % (channels * width) != 0:
            raise RuntimeError(
                "Gemini returned incomplete PCM audio frames"
            )

        combined.extend(pcm)

        # Add a short natural pause between spoken chunks.
        silence_frames = int(rate * 0.12)

        combined.extend(
            b"\x00" * silence_frames * channels * width
        )

    if len(combined) < 10000:
        raise RuntimeError("Generated voice is too short")

    with wave.open(str(audio_path), "wb") as output:

        output.setnchannels(channels)
        output.setsampwidth(width)
        output.setframerate(rate)
        output.writeframes(bytes(combined))

    verify_file(audio_path)

    # Empty subtitle file: no burned-in captions.
    Path(vtt_path).write_text(
        "WEBVTT\n",
        encoding="utf-8"
    )

    print("Gemini voice saved:", audio_path)


# ==================================================
# WIKIMEDIA COMMONS IMAGE SEARCH
# ==================================================

def commons_request(params):

    request = urllib.request.Request(
        COMMONS_API + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(
        request,
        timeout=30
    ) as response:

        return json.loads(
            response.read().decode("utf-8")
        )


def allowed_license(name):

    value = safe_text(name, 100).lower()

    if any(word in value for word in [
        "noncommercial",
        "no derivatives",
        "nc-",
        "nd-"
    ]):
        return False

    return (
        value.startswith("cc0")
        or value.startswith("public domain")
        or value.startswith("pd")
        or value.startswith("cc by")
    )


def scene_search_text(scene):

    # Use the actual visual description first.
    # Avoid mixing narration into the image search query.
    visual = safe_text(
        scene.get("visual", ""),
        500
    )

    action = safe_text(
        scene.get("action", ""),
        150
    )

    text = visual + " " + action

    text = re.sub(
        r"[^\w\s-]",
        " ",
        text
    )

    text = re.sub(
        r"\s+",
        " ",
        text
    ).strip()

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

        print("Wikimedia image search:", query)

        data = commons_request({
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": "filetype:bitmap " + query,
            "gsrnamespace": 6,
            "gsrlimit": 10,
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

            license_name = clean_html(
                metadata.get(
                    "LicenseShortName", {}
                ).get("value", "")
            )

            if not allowed_license(license_name):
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
                timeout=30
            ) as response:

                raw = response.read(
                    8 * 1024 * 1024 + 1
                )

            if len(raw) > 8 * 1024 * 1024:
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

            title = clean_html(
                page.get("title", "Wikimedia image")
            )

            artist = clean_html(
                metadata.get(
                    "Artist", {}
                ).get("value", "Unknown creator")
            )

            source_page = (
                "https://commons.wikimedia.org/wiki/"
                + urllib.parse.quote(
                    page.get("title", "").replace(" ", "_")
                )
            )

            license_url = clean_html(
                metadata.get(
                    "LicenseUrl", {}
                ).get("value", "")
            )

            description = clean_html(
                metadata.get(
                    "ImageDescription", {}
                ).get("value", "")
            )

            attribution = (
                f"Image: {title}\n"
                f"Creator: {artist}\n"
                f"License: {license_name}\n"
                f"License URL: {license_url}\n"
                f"Source: {source_page}\n"
                f"Description: {description}\n"
            )

            print("Image downloaded:", relative_path)

            return relative_path, attribution

    except Exception as error:

        print(
            "Wikimedia search failed:",
            str(error)[:300]
        )

    return None, None


def prepare_scene_images(video, date, video_number):

    scenes = video.get("scene_plan", [])
    credits = []

    for index, scene in enumerate(scenes, start=1):

        if not isinstance(scene, dict):
            continue

        if scene.get("video_clip"):

            scene["image"] = ""

            print(
                "Using stock footage:",
                scene["video_clip"]
            )

            continue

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
                "No suitable Commons image found for scene:",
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
# VIDEO TIMING
# ==================================================

def get_duration(path):

    result = run([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path)
    ])

    duration = float(result.stdout.strip())

    if duration <= 0:
        raise RuntimeError("Invalid audio duration")

    return duration


def allocate_scene_frames(scenes, duration):

    if not scenes:
        raise ValueError("No scenes available")

    weights = [
        max(
            1,
            len(str(scene.get("narration", "")).split())
        )
        for scene in scenes
    ]

    total_weight = sum(weights)

    total_frames = max(
        FPS,
        round(duration * FPS),
        len(scenes) * 15
    )

    frames = [
        max(
            15,
            round(
                total_frames * weight / total_weight
            )
        )
        for weight in weights
    ]

    difference = total_frames - sum(frames)

    largest = max(
        range(len(frames)),
        key=lambda index: frames[index]
    )

    frames[largest] += difference

    if any(frame < 1 for frame in frames):
        raise RuntimeError("Invalid scene frame allocation")

    return frames


# ==================================================
# LICENSED MUSIC AND SOUND EFFECTS
# ==================================================

def prepare_audio(video, date, number, duration):

    style = category_type(video)

    credits = []
    music = None
    effects = []

    try:

        licensed_music, music_credit = get_audio(
            "music",
            style,
            date,
            number
        )

        if (
            licensed_music
            and Path(licensed_music).exists()
        ):

            music = Path(licensed_music)

            if music_credit:
                credits.append(music_credit)

            print("Licensed music:", music)

        else:

            print("No licensed music available.")

    except Exception as error:

        print("Music unavailable:", str(error)[:250])

    try:

        licensed_effect, effect_credit = get_audio(
            "effect",
            style,
            date,
            number
        )

        if (
            licensed_effect
            and Path(licensed_effect).exists()
        ):

            effects.append((
                Path(licensed_effect),
                min(0.7, max(0, duration * 0.05))
            ))

            if effect_credit:
                credits.append(effect_credit)

            print("Licensed sound effect:", licensed_effect)

        else:

            print("No licensed sound effect available.")

    except Exception as error:

        print("Sound effect unavailable:", str(error)[:250])

    if credits:
        save_credits(date, credits)

    return music, effects


# ==================================================
# REMOTION RENDERING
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

    with open(
        props_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            props,
            file,
            ensure_ascii=False
        )

    print("Rendering Remotion:", composition)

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

    verify_file(output_path)

    return output_path


# ==================================================
# FINAL AUDIO + VIDEO MIX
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
        "[1:a]aresample=48000,"
        "loudnorm=I=-16:TP=-1.5:LRA=11[voice]"
    ]

    labels = ["[voice]"]
    next_input = 2

    if music and Path(music).exists():

        inputs.extend([
            "-stream_loop", "-1",
            "-i", str(music)
        ])

        filters.append(
            f"[{next_input}:a]"
            f"atrim=duration={duration},"
            "volume=0.07,"
            "afade=t=out:st="
            + str(max(0, duration - 2))
            + ":d=2[music]"
        )

        labels.append("[music]")
        next_input += 1

    for index, item in enumerate(effects):

        effect_path, offset = item

        if not Path(effect_path).exists():
            continue

        inputs.extend([
            "-i", str(effect_path)
        ])

        delay = int(max(0, offset) * 1000)

        filters.append(
            f"[{next_input}:a]"
            f"aresample=48000,"
            f"adelay={delay}|{delay},"
            "volume=0.15,"
            "afade=t=out:st=1.5:d=0.5"
            f"[sfx{index}]"
        )

        labels.append(f"[sfx{index}]")
        next_input += 1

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

    result = run([
        "ffprobe",
        "-v", "error",
        "-show_streams",
        "-show_format",
        "-of", "json",
        str(path)
    ])

    info = json.loads(result.stdout)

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
        raise RuntimeError("Final video has no video stream")

    if not audio:
        raise RuntimeError("Final video has no audio stream")

    width = int(video.get("width", 0))
    height = int(video.get("height", 0))

    duration = float(
        info.get("format", {}).get("duration", 0)
    )

    if duration <= 0:
        raise RuntimeError("Final video has invalid duration")

    if is_short:

        if width < 720 or height < 1280 or height <= width:
            raise RuntimeError(
                f"Short resolution is incorrect: {width}x{height}"
            )

    else:

        if width < 1280 or height < 720 or width <= height:
            raise RuntimeError(
                f"Long resolution is incorrect: {width}x{height}"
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
            "Final video decode failed: "
            + decode.stderr[-1500:]
        )

    print(
        "FINAL VIDEO PASS:",
        path.name,
        width,
        "x",
        height,
        round(duration, 1),
        "seconds"
    )

    return True


# ==================================================
# SINGLE VIDEO RENDER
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

    if not script or len(script.split()) < 20:
        raise ValueError("Video script is too short")

    if not isinstance(scenes, list) or len(scenes) < 4:
        raise ValueError("At least four scenes are required")

    folder = OUTPUT / date

    folder.mkdir(
        parents=True,
        exist_ok=True
    )

    kind = "short" if is_short else "long"

    final_path = folder / f"{kind}_{number}.mp4"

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

        duration = get_duration(voice)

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

    print("VIDEO COMPLETED:", final_path)

    return final_path


# ==================================================
# MAIN PRODUCTION PIPELINE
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
            "Today's AI content file is missing: "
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
        raise ValueError("Videos must be a list")

    if len(videos) != 3:
        raise ValueError("Exactly three videos are required")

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
            "Expected exactly 2 Shorts and 1 Long video"
        )

    print("\n================================")
    print("AI VIDEO PRODUCTION ENGINE")
    print("================================")

    print("Voice provider: Gemini TTS")
    print("Gemini model:", GEMINI_TTS_MODEL)
    print("Gemini voice:", GEMINI_TTS_VOICE)
    print("Stock footage: Pixabay")
    print("Image fallback: Wikimedia Commons")
    print("Audio: Licensed music and effects only")
    print("Synthetic music: Disabled")
    print("Synthetic sound effects: Disabled")
    print("Burned-in captions: Disabled")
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

        print("\nVIDEO PRODUCTION SUCCESSFUL")

    except Exception as error:

        print("\nVIDEO PRODUCTION FAILED:", str(error))
        raise
