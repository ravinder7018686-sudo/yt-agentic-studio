
import os
import re
import json
import html
import asyncio
import subprocess
import tempfile
import urllib.request
import urllib.parse
from io import BytesIO
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

import edge_tts
from PIL import Image

from stock_footage import attach_stock_footage
from audio_assets import get_audio, save_credits

ROOT = Path(__file__).parent
OUTPUT = ROOT / "videos"
PUBLIC = ROOT / "public"

VOICE = os.getenv("TTS_VOICE", "hi-IN-MadhurNeural")
BACKUP_VOICE = os.getenv("TTS_BACKUP_VOICE", "hi-IN-SwaraNeural")
CHANNEL_LABEL = os.getenv("CHANNEL_LABEL", "AI EXPLAINED")

FPS = 30

SHORT_SIZE = (720, 1280)
LONG_SIZE = (1280, 720)

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "YTAgenticStudio/1.0 (educational video project)"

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
        r"\s+",
        " ",
        str(value or "")
    ).strip()[:limit]


def clean_html(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return safe_text(value, 500)


def slug(value):
    value = re.sub(
        r"[^a-zA-Z0-9]+",
        "_",
        str(value)
    )
    return value.strip("_").lower()[:50] or "scene"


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


def make_vtt_time(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    remaining = seconds % 60

    return (
        f"{hours:02d}:{minutes:02d}:"
        f"{remaining:06.3f}"
    )


# --------------------------------------------------
# WIKIMEDIA IMAGE SEARCH
# --------------------------------------------------

def commons_request(params):
    query = urllib.parse.urlencode(params)

    request = urllib.request.Request(
        COMMONS_API + "?" + query,
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(request, timeout=25) as response:
        return json.loads(
            response.read().decode("utf-8")
        )


def allowed_license(name):
    license_name = safe_text(name, 100).lower()

    if "noncommercial" in license_name or "nc " in license_name:
        return False

    if "no derivatives" in license_name or "nd " in license_name:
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
        scene.get("on_screen_text", ""),
        scene.get("narration", "")
    ]

    text = " ".join(
        safe_text(x, 180)
        for x in parts
        if x
    )

    text = re.sub(r"[^\w\s-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    return " ".join(text.split()[:12])[:180]


def download_scene_image(
    video,
    scene,
    date,
    video_number,
    scene_number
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

            image = Image.open(BytesIO(raw))
            image.verify()

            image = Image.open(
                BytesIO(raw)
            ).convert("RGB")

            if image.width < 500 or image.height < 300:
                continue

            folder = (
                PUBLIC / "media" / date
            )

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
                quality=90,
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
        print(
            "Image search failed:",
            str(error)[:250]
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
                "Using Pixabay video:",
                scene["video_clip"]
            )

            continue

        image_path, attribution = download_scene_image(
            video,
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
                "Using visual fallback for scene:",
                index
            )

    if credits:
        folder = OUTPUT / date
        folder.mkdir(parents=True, exist_ok=True)

        credit_file = folder / "media_credits.txt"

        with open(
            credit_file,
            "a",
            encoding="utf-8"
        ) as file:
            file.write(
                "\n\n" + "\n\n".join(credits)
            )

    return scenes


# --------------------------------------------------
# NATURALER NEURAL VOICE + CAPTIONS
# --------------------------------------------------

async def create_voice(script, audio_path, vtt_path):
    last_error = None

    for voice in dict.fromkeys([
        VOICE,
        BACKUP_VOICE
    ]):
        for attempt in range(1, 4):
            words = []

            audio_path.unlink(missing_ok=True)
            vtt_path.unlink(missing_ok=True)

            try:
                print(
                    "Creating voice:",
                    voice,
                    "attempt:",
                    attempt
                )

                communicate = edge_tts.Communicate(
                    text=script,
                    voice=voice,
                    rate="-2%",
                    pitch="+0Hz"
                )

                with open(audio_path, "wb") as audio:
                    async for chunk in communicate.stream():

                        if chunk["type"] == "audio":
                            audio.write(chunk["data"])

                        elif chunk["type"] == "WordBoundary":
                            start = (
                                chunk["offset"] / 10_000_000
                            )

                            end = (
                                chunk["offset"]
                                + chunk["duration"]
                            ) / 10_000_000

                            word = chunk.get(
                                "text", ""
                            ).strip()

                            if word:
                                words.append(
                                    (start, end, word)
                                )

                if (
                    not audio_path.exists()
                    or audio_path.stat().st_size < 1000
                ):
                    raise RuntimeError(
                        "Voice file is empty"
                    )

                with open(
                    vtt_path,
                    "w",
                    encoding="utf-8"
                ) as file:

                    file.write("WEBVTT\n\n")

                    for i in range(0, len(words), 4):
                        group = words[i:i + 4]

                        if not group:
                            continue

                        caption = html.escape(
                            " ".join(
                                item[2] for item in group
                            )
                        )

                        file.write(
                            f"{make_vtt_time(group[0][0])} --> "
                            f"{make_vtt_time(group[-1][1])}\n"
                        )

                        file.write(
                            caption + "\n\n"
                        )

                print("Voice created successfully:", voice)
                return

            except Exception as error:
                last_error = error

                audio_path.unlink(missing_ok=True)
                vtt_path.unlink(missing_ok=True)

                print(
                    "Voice error:",
                    str(error)[:300]
                )

                await asyncio.sleep(2 ** attempt)

    raise RuntimeError(
        "All voice attempts failed: "
        + str(last_error)
    )


# --------------------------------------------------
# VIDEO TIMING
# --------------------------------------------------

def get_duration(path):
    result = run([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path)
    ])

    return float(result.stdout.strip())


def allocate_scene_frames(scenes, duration):
    if not scenes:
        raise ValueError("No scenes available")

    weights = [
        max(
            1,
            len(
                str(scene.get("narration", "")).split()
            )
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

    # Keep the total frame count exact.
    largest = max(
        range(len(frames)),
        key=lambda index: frames[index]
    )

    frames[largest] += difference

    return frames


# --------------------------------------------------
# FALLBACK MUSIC
# --------------------------------------------------

def create_music(path, duration, style):
    tones = {
        "horror":
            "0.035*sin(2*PI*55*t)+0.018*sin(2*PI*82*t)",

        "funny":
            "0.025*sin(2*PI*330*t)+0.015*sin(2*PI*440*t)",

        "science":
            "0.025*sin(2*PI*196*t)+0.015*sin(2*PI*293*t)",

        "documentary":
            "0.025*sin(2*PI*146*t)+0.015*sin(2*PI*220*t)",

        "education":
            "0.022*sin(2*PI*196*t)+0.014*sin(2*PI*246*t)",

        "general":
            "0.022*sin(2*PI*196*t)+0.014*sin(2*PI*246*t)"
    }

    expression = tones.get(
        style,
        tones["general"]
    )

    run([
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i",
        f"aevalsrc={expression}:s=44100:d={duration}",
        "-af",
        "afade=t=in:st=0:d=2,"
        f"afade=t=out:st={max(0, duration - 3)}:d=3",
        "-c:a", "pcm_s16le",
        str(path)
    ])


# --------------------------------------------------
# FALLBACK SOUND EFFECTS
# --------------------------------------------------

def create_effect(path, cue):
    cue = str(cue or "").lower()

    if any(x in cue for x in [
        "horror", "scary", "suspense", "ghost", "wind"
    ]):
        source = (
            "anoisesrc=color=pink:duration=0.65:"
            "sample_rate=44100"
        )

        filters = (
            "highpass=f=80,lowpass=f=900,"
            "afade=t=out:st=0.15:d=0.5,volume=0.7"
        )

    elif any(x in cue for x in [
        "impact", "hit", "boom", "explosion"
    ]):
        source = (
            "anoisesrc=color=white:duration=0.5:"
            "sample_rate=44100"
        )

        filters = (
            "lowpass=f=1600,"
            "afade=t=out:st=0.05:d=0.4,volume=0.7"
        )

    elif any(x in cue for x in [
        "funny", "comic", "pop", "boing"
    ]):
        source = (
            "sine=frequency=620:duration=0.45:"
            "sample_rate=44100"
        )

        filters = (
            "afade=t=in:st=0:d=0.02,"
            "afade=t=out:st=0.15:d=0.3,volume=0.6"
        )

    else:
        source = (
            "anoisesrc=color=pink:duration=0.5:"
            "sample_rate=44100"
        )

        filters = (
            "highpass=f=500,lowpass=f=5000,"
            "afade=t=out:st=0.12:d=0.38,volume=0.45"
        )

    run([
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", source,
        "-af", filters,
        "-c:a", "pcm_s16le",
        str(path)
    ])


# --------------------------------------------------
# LICENSED AUDIO
# --------------------------------------------------

def prepare_audio(video, scenes, date, number, temp, duration):
    style = category_type(video)
    credits = []

    # Always prepare a fallback music file first.
    fallback_music = temp / "fallback_music.wav"

    create_music(
        fallback_music,
        duration,
        style
    )

    music = fallback_music

    # Search for licensed background music once per video.
    try:
        licensed_music, music_credit = get_audio(
            "music",
            style,
            date,
            number
        )

        if licensed_music and Path(licensed_music).exists():
            music = Path(licensed_music)

            if music_credit:
                credits.append(music_credit)

            print(
                "Using licensed music:",
                music
            )

        else:
            print(
                "No suitable licensed music found. "
                "Using fallback."
            )

    except Exception as error:
        print(
            "Licensed music unavailable:",
            str(error)[:250]
        )

    effects = []
    offsets = []
    current_time = 0

    # Search for one licensed effect per video.
    # It is used once to avoid repeating the same sound
    # at every scene.
    licensed_effect = None
    effect_credit = None

    try:
        licensed_effect, effect_credit = get_audio(
            "effect",
            style,
            date,
            number
        )

        if licensed_effect:
            licensed_effect = Path(licensed_effect)

            if licensed_effect.exists():
                if effect_credit:
                    credits.append(effect_credit)
            else:
                licensed_effect = None

    except Exception as error:
        print(
            "Licensed effect unavailable:",
            str(error)[:250]
        )

    for index, scene in enumerate(scenes):
        effect = temp / f"effect_{index}.wav"

        cue = scene.get(
            "sound_effect",
            "whoosh"
        )

        # Use the licensed effect on the first scene.
        # Use scene-specific fallback effects for the rest.
        if index == 0 and licensed_effect:
            effects.append(licensed_effect)

            print(
                "Using licensed sound effect:",
                licensed_effect
            )

        else:
            create_effect(
                effect,
                cue
            )

            effects.append(effect)

        offsets.append(current_time)

        current_time += (
            scene_frames_for_offset[index] / FPS
        ) if False else 0

    # Rebuild accurate offsets from scene durations.
    offsets = []
    current_time = 0

    for index, scene in enumerate(scenes):
        offsets.append(current_time)

        current_time += (
            len(str(scene.get("narration", "")).split())
        )

    # Actual offsets are set by the caller below.
    if credits:
        save_credits(date, credits)

    return music, effects, credits


# --------------------------------------------------
# REMOTION RENDERING
# --------------------------------------------------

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

            "channel_label": CHANNEL_LABEL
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

    print(
        "Rendering with Remotion:",
        composition
    )

    try:
        run([
            "npx", "remotion", "render",
            "src/index.jsx",
            composition,
            str(output_path),
            "--props=" + str(props_path),
            "--codec=h264",
            "--crf=20",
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

def mix_final(
    visual,
    voice,
    music,
    effects,
    offsets,
    captions,
    output
):
    inputs = [
        "-i", str(visual),
        "-i", str(voice),

        # Loop background music until the video ends.
        "-stream_loop", "-1",
        "-i", str(music)
    ]

    for effect in effects:
        inputs += [
            "-i", str(effect)
        ]

    filters = [
        "[1:a]volume=1.0[voice]",
        "[2:a]volume=0.10[music]"
    ]

    audio_labels = [
        "[voice]",
        "[music]"
    ]

    for i, offset in enumerate(offsets):
        input_index = i + 3
        delay = int(offset * 1000)

        filters.append(
            f"[{input_index}:a]"
            f"adelay={delay}|{delay},"
            f"volume=0.35[sfx{i}]"
        )

        audio_labels.append(
            f"[sfx{i}]"
        )

    filters.append(
        "".join(audio_labels)
        + f"amix=inputs={len(audio_labels)}:"
        "duration=first:dropout_transition=2,"
        "alimiter=limit=0.95[a]"
    )

    subtitle_path = (
        str(captions.resolve())
        .replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
    )

    subtitle_filter = (
        f"subtitles='{subtitle_path}':"
        "force_style='"
        "FontName=Noto Sans Devanagari,"
        "FontSize=22,"
        "Bold=1,"
        "PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00101010,"
        "Outline=3,"
        "Shadow=1,"
        "Alignment=2,"
        "MarginV=90'"
    )

    run([
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filters),
        "-vf", subtitle_filter,
        "-map", "0:v:0",
        "-map", "[a]",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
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
    is_short = (
        video.get("type") == "short"
    )

    title = safe_text(
        video.get("title", "AI Video"),
        180
    )

    script = str(
        video.get("script", "")
    ).strip()

    scenes = video.get(
        "scene_plan",
        []
    )

    if not script or len(script.split()) < 20:
        raise ValueError(
            "Video script is missing or too short"
        )

    if (
        not isinstance(scenes, list)
        or len(scenes) < 4
    ):
        raise ValueError(
            "At least four scene_plan scenes are required"
        )

    folder = OUTPUT / date
    folder.mkdir(
        parents=True,
        exist_ok=True
    )

    kind = (
        "short"
        if is_short
        else "long"
    )

    final_path = (
        folder / f"{kind}_{number}.mp4"
    )

    print("--------------------------------")
    print("VIDEO:", title)
    print("TYPE:", kind)
    print("STYLE:", video.get("visual_style"))
    print("SCENES:", len(scenes))
    print("--------------------------------")

    scenes = prepare_scene_images(
        video,
        date,
        number
    )

    with tempfile.TemporaryDirectory() as temporary:
        temp = Path(temporary)

        voice = temp / "voice.mp3"
        captions = temp / "captions.vtt"
        visual = temp / "visual.mp4"

        asyncio.run(
            create_voice(
                script,
                voice,
                captions
            )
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

        # Prepare licensed music and sound effects.
        music, effects, credits = prepare_audio(
            video,
            scenes,
            date,
            number,
            temp,
            duration
        )

        # Calculate exact scene start times.
        offsets = []
        current_time = 0

        for frames in scene_frames:
            offsets.append(current_time)
            current_time += frames / FPS

        mix_final(
            visual,
            voice,
            music,
            effects,
            offsets,
            captions,
            final_path
        )

    print("CREATED:", final_path)
    print(
        "VOICE DURATION:",
        round(duration, 1),
        "seconds"
    )

    return final_path


# --------------------------------------------------
# MAIN PRODUCTION PIPELINE
# --------------------------------------------------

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

    videos = data.get(
        "videos",
        []
    )

    print("Connecting Pixabay stock footage...")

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

    print("================================")
    print("AGENTIC CINEMATIC VIDEO ENGINE")
    print("================================")
    print("Voice:", VOICE)
    print("Backup:", BACKUP_VOICE)
    print("Video source: Pixabay")
    print("Image fallback: Wikimedia Commons")
    print("Audio source: Wikimedia Commons")
    print("Date:", today)

    for index, video in enumerate(
        shorts,
        start=1
    ):
        render_video(
            video,
            today,
            index
        )

    render_video(
        longs[0],
        today,
        1
    )

    print("================================")
    print("ALL VIDEOS RENDERED")
    print("================================")


if __name__ == "__main__":
    main()
