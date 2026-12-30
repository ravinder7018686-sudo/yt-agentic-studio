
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
GEMINI_MAX_CHARS = 2500

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "YTAgenticStudio/3.0"

OUTPUT.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# GENERAL HELPERS
# --------------------------------------------------

def run(command):
    result = subprocess.run(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    if result.returncode != 0:
        print(result.stderr[-5000:])
        raise RuntimeError(
            "Command failed: " + str(command[0])
        )

    return result


def safe_text(value, limit=500):
    return re.sub(
        r"\s+", " ", str(value or "")
    ).strip()[:limit]


def clean_html(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return safe_text(value, 500)


def category_type(video):
    value = " ".join([
        str(video.get("category", "")),
        str(video.get("topic", "")),
        str(video.get("visual_style", ""))
    ]).lower()

    if any(x in value for x in [
        "horror", "ghost", "scary", "mystery", "thriller"
    ]):
        return "horror"

    if any(x in value for x in [
        "funny", "comedy", "humor", "cartoon"
    ]):
        return "funny"

    if any(x in value for x in [
        "science", "space", "planet", "universe"
    ]):
        return "science"

    if any(x in value for x in [
        "history", "documentary", "ancient"
    ]):
        return "documentary"

    if any(x in value for x in [
        "education", "psychology", "technology", "ai"
    ]):
        return "education"

    return "general"


# --------------------------------------------------
# GEMINI NATURAL VOICE
# --------------------------------------------------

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

        if len(sentence) > GEMINI_MAX_CHARS:
            words = sentence.split()

            for word in words:
                candidate = (current + " " + word).strip()

                if len(candidate) > GEMINI_MAX_CHARS:
                    if current:
                        chunks.append(current)
                    current = word
                else:
                    current = candidate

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


def gemini_tts_chunk(text, api_key):
    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{GEMINI_TTS_MODEL}:generateContent"
    )

    instruction = (
        "Read the following text exactly as written. "
        "Use a natural, warm, expressive Indian Hindi "
        "documentary narrator voice. Speak like a real "
        "professional presenter. Use natural breathing, "
        "human rhythm, clear pronunciation and meaningful "
        "pauses. Avoid robotic or flat delivery. "
        "Do not add or remove words. Transcript: " + text
    )

    payload = {
        "contents": [{
            "parts": [{"text": instruction}]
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

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key
        },
        method="POST"
    )

    last_error = None

    for attempt in range(3):
        try:
            with urllib.request.urlopen(
                request, timeout=240
            ) as response:
                result = json.loads(
                    response.read().decode("utf-8")
                )

            parts = (
                result.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [])
            )

            for part in parts:
                audio = (
                    part.get("inlineData")
                    or part.get("inline_data")
                    or {}
                )

                if audio.get("data"):
                    pcm = base64.b64decode(audio["data"])

                    if pcm.startswith(b"RIFF"):
                        return pcm

                    if len(pcm) < 1000:
                        raise RuntimeError(
                            "Gemini returned invalid audio"
                        )

                    return pcm

            raise RuntimeError(
                "Gemini response contained no audio"
            )

        except urllib.error.HTTPError as error:
            detail = error.read().decode(
                "utf-8", errors="replace"
            )

            last_error = RuntimeError(
                f"Gemini TTS HTTP {error.code}: {detail[:1200]}"
            )

            if error.code not in (429, 500, 502, 503, 504):
                raise last_error

        except Exception as error:
            last_error = error

        if attempt < 2:
            time.sleep(2 ** (attempt + 1))

    raise RuntimeError(
        "Gemini TTS failed: " + str(last_error)
    )


async def create_voice(script, audio_path, vtt_path):
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY secret is missing"
        )

    chunks = split_tts_text(script)

    if not chunks:
        raise ValueError("Narration script is empty")

    print("GEMINI NATURAL VOICE")
    print("Model:", GEMINI_TTS_MODEL)
    print("Voice:", GEMINI_TTS_VOICE)
    print("Chunks:", len(chunks))

    audio_path.parent.mkdir(
        parents=True, exist_ok=True
    )

    all_pcm = bytearray()
    wav_response = False

    for index, chunk in enumerate(chunks, start=1):
        print(f"Generating narration {index}/{len(chunks)}")

        audio = gemini_tts_chunk(chunk, api_key)

        if audio.startswith(b"RIFF"):
            wav_response = True

        all_pcm.extend(audio)

    if len(all_pcm) < 10000:
        raise RuntimeError(
            "Gemini generated insufficient audio"
        )

    if wav_response:
        if len(chunks) != 1:
            raise RuntimeError(
                "Gemini returned WAV for multiple chunks"
            )

        audio_path.write_bytes(bytes(all_pcm))

    else:
        with wave.open(str(audio_path), "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(GEMINI_SAMPLE_RATE)
            output.writeframes(bytes(all_pcm))

    Path(vtt_path).write_text(
        "WEBVTT\n",
        encoding="utf-8"
    )

    print("Gemini voice created:", audio_path)


# --------------------------------------------------
# WIKIMEDIA IMAGE SEARCH
# --------------------------------------------------

def commons_request(params):
    request = urllib.request.Request(
        COMMONS_API + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(
        request, timeout=25
    ) as response:
        return json.loads(
            response.read().decode("utf-8")
        )


def allowed_license(name):
    license_name = safe_text(name, 100).lower()

    if any(x in license_name for x in [
        "noncommercial", "no derivatives",
        "nc ", "nd "
    ]):
        return False

    return (
        license_name.startswith("cc0")
        or license_name.startswith("public domain")
        or license_name.startswith("pd")
        or license_name.startswith("cc by")
    )


def scene_search_text(video, scene):
    parts = [
        video.get("topic", ""),
        scene.get("visual", ""),
        scene.get("action", ""),
        scene.get("narration", "")
    ]

    text = " ".join(
        safe_text(x, 180)
        for x in parts if x
    )

    text = re.sub(r"[^\w\s-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    return " ".join(text.split()[:12])[:180]


def download_scene_image(
    video, scene, date, video_number, scene_number
):
    query = scene_search_text(video, scene)

    if not query:
        return None, None

    try:
        print("Searching Wikimedia:", query)

        data = commons_request({
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": "filetype:bitmap " + query,
            "gsrnamespace": 6,
            "gsrlimit": 8,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": 1600
        })

        pages = data.get(
            "query", {}
        ).get("pages", {})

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
                info.get("thumburl") or info.get("url")
            )

            if not image_url:
                continue

            request = urllib.request.Request(
                image_url,
                headers={"User-Agent": USER_AGENT}
            )

            with urllib.request.urlopen(
                request, timeout=30
            ) as response:
                raw = response.read(8 * 1024 * 1024 + 1)

            if len(raw) > 8 * 1024 * 1024:
                continue

            image = Image.open(BytesIO(raw))
            image.verify()

            image = Image.open(
                BytesIO(raw)
            ).convert("RGB")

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

            description = clean_html(
                metadata.get(
                    "ImageDescription", {}
                ).get("value", "")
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
        print("Image search failed:", str(error)[:250])

    return None, None


def prepare_scene_images(video, date, video_number):
    scenes = video.get("scene_plan", [])
    credits = []

    for index, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict):
            continue

        if scene.get("video_clip"):
            scene["image"] = ""
            print("Using Pixabay video:", scene["video_clip"])
            continue

        image_path, attribution = download_scene_image(
            video, scene, date, video_number, index
        )

        if image_path:
            scene["image"] = image_path
            credits.append(
                f"VIDEO {video_number} — SCENE {index}\n"
                + attribution
            )
        else:
            scene["image"] = ""
            print("Using visual fallback:", index)

    if credits:
        folder = OUTPUT / date
        folder.mkdir(parents=True, exist_ok=True)

        with open(
            folder / "media_credits.txt",
            "a",
            encoding="utf-8"
        ) as file:
            file.write("\n\n" + "\n\n".join(credits))

    return scenes


# --------------------------------------------------
# VIDEO TIMING
# --------------------------------------------------

def get_duration(path):
    result = run([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path)
    ])

    return float(result.stdout.strip())


def allocate_scene_frames(scenes, duration):
    if not scenes:
        raise ValueError("No scenes available")

    weights = [
        max(1, len(str(
            scene.get("narration", "")
        ).split()))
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
            round(total_frames * weight / total_weight)
        )
        for weight in weights
    ]

    difference = total_frames - sum(frames)

    largest = max(
        range(len(frames)),
        key=lambda index: frames[index]
    )

    frames[largest] += difference

    return frames


# --------------------------------------------------
# LICENSED MUSIC AND SOUND EFFECTS ONLY
# --------------------------------------------------

def prepare_audio(video, scenes, date, number, temp, duration):
    style = category_type(video)
    credits = []

    music = None
    effects = []

    # Music: never create artificial fallback music.
    try:
        licensed_music, music_credit = get_audio(
            "music", style, date, number
        )

        if (
            licensed_music
            and Path(licensed_music).exists()
        ):
            music = Path(licensed_music)

            if music_credit:
                credits.append(music_credit)

            print("Using licensed music:", music)

        else:
            print(
                "No licensed music found. "
                "Narration will play without background music."
            )

    except Exception as error:
        print("Music unavailable:", str(error)[:250])

    # Effects: use a real licensed effect only.
    # Do not generate synthetic noise, tones or boings.
    try:
        licensed_effect, effect_credit = get_audio(
            "effect", style, date, number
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

            print("Using licensed sound effect:", licensed_effect)

        else:
            print(
                "No licensed sound effect found. "
                "No artificial effect will be generated."
            )

    except Exception as error:
        print("Sound effect unavailable:", str(error)[:250])

    if credits:
        save_credits(date, credits)

    return music, effects, credits


# --------------------------------------------------
# REMOTION RENDERING
# --------------------------------------------------

def render_remotion(
    video, scenes, scene_frames, output_path, is_short
):
    composition = (
        "ShortVideo" if is_short else "LongVideo"
    )

    props = {
        "video": {
            "title": safe_text(
                video.get("title", "AI Video"), 180
            ),
            "category": safe_text(
                video.get("category", "general"), 80
            ),
            "topic": safe_text(
                video.get("topic", ""), 180
            ),
            "visual_style": safe_text(
                video.get("visual_style", "cinematic"), 100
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

    with open(props_path, "w", encoding="utf-8") as file:
        json.dump(props, file, ensure_ascii=False)

    print("Rendering with Remotion:", composition)

    try:
        run([
            "npx", "remotion", "render",
            "src/index.jsx",
            composition,
            str(output_path),
            "--props=" + str(props_path),
            "--codec=h264",
            "--crf=18",
            "--log=error"
        ])
    finally:
        props_path.unlink(missing_ok=True)

    if (
        not output_path.exists()
        or output_path.stat().st_size < 10000
    ):
        raise RuntimeError(
            "Remotion did not create a valid video"
        )

    return output_path


# --------------------------------------------------
# FINAL AUDIO + VIDEO MIX
# --------------------------------------------------

def mix_final(visual, voice, music, effects, output):
    inputs = [
        "-i", str(visual),
        "-i", str(voice)
    ]

    filters = [
        "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[voice]"
    ]

    audio_labels = ["[voice]"]
    next_input = 2

    # Add music only when a real licensed track exists.
    if music and Path(music).exists():
        inputs += [
            "-stream_loop", "-1",
            "-i", str(music)
        ]

        filters.append(
            f"[{next_input}:a]"
            "volume=0.08[music]"
        )

        audio_labels.append("[music]")
        next_input += 1

    # Each licensed effect has its own selected offset.
    for index, item in enumerate(effects):
        effect_path, offset = item

        if not Path(effect_path).exists():
            continue

        inputs += ["-i", str(effect_path)]

        delay = int(max(0, offset) * 1000)

        filters.append(
            f"[{next_input}:a]"
            f"adelay={delay}|{delay},"
            "volume=0.18,"
            "afade=t=out:st=1.5:d=0.5"
            f"[sfx{index}]"
        )

        audio_labels.append(f"[sfx{index}]")
        next_input += 1

    # Mix only the audio sources that actually exist.
    if len(audio_labels) > 1:
        filters.append(
            "".join(audio_labels)
            + f"amix=inputs={len(audio_labels)}:"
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
    ])


# --------------------------------------------------
# SINGLE VIDEO RENDER
# --------------------------------------------------

def render_video(video, date, number):
    is_short = video.get("type") == "short"

    title = safe_text(
        video.get("title", "AI Video"), 180
    )

    script = str(
        video.get("script", "")
    ).strip()

    scenes = video.get("scene_plan", [])

    if not script or len(script.split()) < 20:
        raise ValueError(
            "Video script is missing or too short"
        )

    if not isinstance(scenes, list) or len(scenes) < 4:
        raise ValueError(
            "At least four scene_plan scenes are required"
        )

    folder = OUTPUT / date
    folder.mkdir(parents=True, exist_ok=True)

    kind = "short" if is_short else "long"
    final_path = folder / f"{kind}_{number}.mp4"

    print("--------------------------------")
    print("VIDEO:", title)
    print("TYPE:", kind)
    print("STYLE:", video.get("visual_style"))
    print("SCENES:", len(scenes))
    print("--------------------------------")

    scenes = prepare_scene_images(
        video, date, number
    )

    with tempfile.TemporaryDirectory() as temporary:
        temp = Path(temporary)

        voice = temp / "voice.wav"
        captions = temp / "captions.vtt"
        visual = temp / "visual.mp4"

        asyncio.run(
            create_voice(script, voice, captions)
        )

        duration = get_duration(voice)

        scene_frames = allocate_scene_frames(
            scenes, duration
        )

        render_remotion(
            video,
            scenes,
            scene_frames,
            visual,
            is_short
        )

        music, effects, credits = prepare_audio(
            video,
            scenes,
            date,
            number,
            temp,
            duration
        )

        mix_final(
            visual,
            voice,
            music,
            effects,
            final_path
        )

    print("CREATED:", final_path)
    print("VOICE DURATION:", round(duration, 1), "seconds")

    return final_path


# --------------------------------------------------
# MAIN PRODUCTION PIPELINE
# --------------------------------------------------

def main():
    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    content_file = (
        ROOT / "output" / f"content_{today}.json"
    )

    if not content_file.exists():
        raise FileNotFoundError(
            "Today's AI content file is missing: "
            + str(content_file)
        )

    with open(
        content_file, "r", encoding="utf-8"
    ) as file:
        data = json.load(file)

    videos = data.get("videos", [])

    print("Connecting Pixabay stock footage...")

    videos = attach_stock_footage(videos, today)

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

    print("================================")
    print("AI VIDEO PRODUCTION ENGINE")
    print("================================")
    print("Voice provider: Gemini TTS")
    print("Gemini model:", GEMINI_TTS_MODEL)
    print("Gemini voice:", GEMINI_TTS_VOICE)
    print("Video source: Pixabay")
    print("Image fallback: Wikimedia Commons")
    print("Audio source: Licensed Wikimedia Commons")
    print("Synthetic music: DISABLED")
    print("Synthetic sound effects: DISABLED")
    print("Subtitles: DISABLED")
    print("Date:", today)

    for index, video in enumerate(shorts, start=1):
        render_video(video, today, index)

    render_video(longs[0], today, 1)

    print("================================")
    print("ALL VIDEOS RENDERED")
    print("================================")


if __name__ == "__main__":
    main()
