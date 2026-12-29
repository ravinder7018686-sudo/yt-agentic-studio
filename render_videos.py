
import os
import re
import json
import html
import asyncio
import subprocess
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from datetime import datetime, timezone

import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

ROOT = Path(__file__).parent
OUTPUT = ROOT / "videos"

VOICE = os.getenv("TTS_VOICE", "hi-IN-MadhurNeural")
BACKUP_VOICE = os.getenv("TTS_BACKUP_VOICE", "hi-IN-SwaraNeural")
CHANNEL_LABEL = os.getenv("CHANNEL_LABEL", "AI EXPLAINED | PRACTICAL KNOWLEDGE")

FPS = 25

SHORT_SIZE = (1080, 1920)
LONG_SIZE = (1920, 1080)

OUTPUT.mkdir(exist_ok=True)

PALETTES = [
    ((7, 15, 35), (20, 55, 90), (0, 220, 190)),
    ((25, 10, 40), (75, 25, 85), (255, 180, 75)),
    ((5, 25, 40), (15, 65, 85), (80, 210, 255)),
    ((35, 12, 22), (90, 30, 45), (255, 110, 130)),
    ((12, 18, 45), (45, 35, 95), (175, 145, 255)),
]


def get_font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",

        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]

    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)

    return ImageFont.load_default()


def run(command):
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    if result.returncode != 0:
        print(result.stderr[-5000:])
        raise RuntimeError("Command failed: " + command[0])


def wrap_text(draw, text, font, max_width):
    words = str(text).split()
    lines = []
    current = ""

    for word in words:
        candidate = (current + " " + word).strip()

        if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines


def cover_image(image, width, height):
    image = image.convert("RGB")

    ratio = max(
        width / image.width,
        height / image.height
    )

    new_size = (
        int(image.width * ratio),
        int(image.height * ratio)
    )

    image = image.resize(
        new_size,
        Image.Resampling.LANCZOS
    )

    left = (image.width - width) // 2
    top = (image.height - height) // 2

    return image.crop(
        (left, top, left + width, top + height)
    )


def find_commons_image(query, cache_dir):
    query = re.sub(
        r"[^a-zA-Z0-9\u0900-\u097F ]",
        " ",
        str(query)
    )

    query = " ".join(query.split())[:140]

    if not query:
        return None

    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": "filetype:bitmap " + query,
        "gsrnamespace": 6,
        "gsrlimit": 8,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 1600,
    }

    url = (
        "https://commons.wikimedia.org/w/api.php?"
        + urllib.parse.urlencode(params)
    )

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "YouTubeAgenticStudio/4.0"
        }
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=25
        ) as response:
            data = json.loads(
                response.read().decode("utf-8")
            )

        pages = data.get(
            "query", {}
        ).get("pages", {})

        for page in pages.values():
            info_list = page.get("imageinfo", [])

            if not info_list:
                continue

            info = info_list[0]
            metadata = info.get("extmetadata", {})

            license_name = html.unescape(
                metadata.get(
                    "LicenseShortName", {}
                ).get("value", "")
            )

            license_lower = license_name.lower()

            allowed = (
                "public domain" in license_lower
                or "cc0" in license_lower
                or "cc by" in license_lower
                or "cc-by" in license_lower
                or "cc by-sa" in license_lower
                or "cc-by-sa" in license_lower
                or "gnu" in license_lower
            )

            if not allowed:
                continue

            image_url = (
                info.get("thumburl")
                or info.get("url")
            )

            if not image_url:
                continue

            filename = (
                str(abs(hash(image_url))) + ".jpg"
            )

            image_path = cache_dir / filename

            download_request = urllib.request.Request(
                image_url,
                headers={
                    "User-Agent": "YouTubeAgenticStudio/4.0"
                }
            )

            with urllib.request.urlopen(
                download_request,
                timeout=30
            ) as response:
                image_path.write_bytes(response.read())

            try:
                with Image.open(image_path) as test:
                    test.verify()
            except Exception:
                image_path.unlink(missing_ok=True)
                continue

            artist = html.unescape(
                metadata.get(
                    "Artist", {}
                ).get("value", "Unknown")
            )

            title = html.unescape(
                page.get("title", "Wikimedia image")
            )

            license_url = metadata.get(
                "LicenseUrl", {}
            ).get("value", "")

            return {
                "path": image_path,
                "title": title,
                "artist": re.sub(
                    "<[^>]+>", "", artist
                ),
                "license": license_name,
                "license_url": license_url,
                "source": info.get(
                    "descriptionurl", ""
                ),
            }

    except Exception as error:
        print(
            "Visual search unavailable:",
            str(error)[:250]
        )

    return None


def make_scene(
    output_path,
    title,
    description,
    width,
    height,
    index,
    total,
    image_result=None
):
    top, bottom, accent = PALETTES[
        (index - 1) % len(PALETTES)
    ]

    if image_result:
        try:
            with Image.open(
                image_result["path"]
            ) as source:
                image = cover_image(
                    source,
                    width,
                    height
                )
        except Exception:
            image = Image.new(
                "RGB",
                (width, height),
                top
            )
    else:
        image = Image.new(
            "RGB",
            (width, height),
            top
        )

        pixels = image.load()

        for y in range(height):
            ratio = y / max(1, height - 1)

            color = tuple(
                int(
                    top[c] * (1 - ratio)
                    + bottom[c] * ratio
                )
                for c in range(3)
            )

            for x in range(width):
                pixels[x, y] = color

    image = ImageEnhance.Color(image).enhance(0.8)
    image = ImageEnhance.Contrast(image).enhance(1.12)
    image = image.filter(
        ImageFilter.GaussianBlur(0.3)
    )

    overlay = Image.new(
        "RGBA",
        (width, height),
        (0, 0, 0, 95)
    )

    image = Image.alpha_composite(
        image.convert("RGBA"),
        overlay
    )

    gradient = Image.new("RGBA", (1, height))

    gradient.putdata([
        (
            0,
            0,
            0,
            int(
                35
                + 150 * abs(
                    (y / height) - 0.5
                ) * 1.4
            )
        )
        for y in range(height)
    ])

    gradient = gradient.resize((width, height))

    image = Image.alpha_composite(
        image,
        gradient
    )

    draw = ImageDraw.Draw(image, "RGBA")
    margin = width // 12
    accent_color = (*accent, 255)

    label_font = get_font(
        max(22, width // 48),
        True
    )

    draw.rounded_rectangle(
        (
            margin,
            height // 13,
            width - margin,
            height // 13 + height // 19
        ),
        radius=24,
        fill=(*accent, 55),
        outline=accent_color,
        width=3
    )

    label = CHANNEL_LABEL[:55]

    bbox = draw.textbbox(
        (0, 0),
        label,
        font=label_font
    )

    draw.text(
        (
            (width - (bbox[2] - bbox[0])) // 2,
            height // 13 + 15
        ),
        label,
        font=label_font,
        fill=(255, 255, 255, 255)
    )

    title_font = get_font(
        max(48, width // 18),
        True
    )

    title_lines = wrap_text(
        draw,
        title,
        title_font,
        width - 2 * margin
    )

    y = height // 4

    for line in title_lines[:4]:
        bbox = draw.textbbox(
            (0, 0),
            line,
            font=title_font
        )

        draw.text(
            (
                (width - (bbox[2] - bbox[0])) // 2,
                y
            ),
            line,
            font=title_font,
            fill=(255, 255, 255, 255),
            stroke_width=2,
            stroke_fill=(0, 0, 0, 160)
        )

        y += title_font.size + 20

    line_y = height // 2 - height // 16

    draw.rounded_rectangle(
        (
            width // 3,
            line_y,
            2 * width // 3,
            line_y + max(7, height // 180)
        ),
        radius=20,
        fill=accent_color
    )

    panel_top = height // 2
    panel_bottom = height * 3 // 4

    draw.rounded_rectangle(
        (
            margin,
            panel_top,
            width - margin,
            panel_bottom
        ),
        radius=30,
        fill=(0, 0, 0, 145),
        outline=(*accent, 170),
        width=3
    )

    body_font = get_font(
        max(28, width // 31)
    )

    lines = wrap_text(
        draw,
        description or "Understand the idea step by step",
        body_font,
        width - 2 * margin - 60
    )[:6]

    text_height = len(lines) * (
        body_font.size + 18
    )

    text_y = panel_top + max(
        25,
        (panel_bottom - panel_top - text_height) // 2
    )

    for line in lines:
        bbox = draw.textbbox(
            (0, 0),
            line,
            font=body_font
        )

        draw.text(
            (
                (width - (bbox[2] - bbox[0])) // 2,
                text_y
            ),
            line,
            font=body_font,
            fill=(245, 248, 255, 255)
        )

        text_y += body_font.size + 18

    footer_font = get_font(
        max(22, width // 45),
        True
    )

    footer = f"CHAPTER {index:02d} / {total:02d}"

    bbox = draw.textbbox(
        (0, 0),
        footer,
        font=footer_font
    )

    draw.text(
        (
            (width - (bbox[2] - bbox[0])) // 2,
            height - height // 9
        ),
        footer,
        font=footer_font,
        fill=accent_color
    )

    image.convert("RGB").save(
        output_path,
        quality=94
    )


def make_vtt_time(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    remainder = seconds % 60

    return (
        f"{hours:02d}:{minutes:02d}:"
        f"{remainder:06.3f}"
    )


async def create_voice(script, audio_path, vtt_path):
    voices = list(dict.fromkeys([
        VOICE,
        BACKUP_VOICE
    ]))

    last_error = None

    for voice in voices:
        for attempt in range(1, 4):
            words = []

            audio_path.unlink(missing_ok=True)
            vtt_path.unlink(missing_ok=True)

            try:
                print(
                    f"TTS voice: {voice}, "
                    f"attempt {attempt}/3"
                )

                communicate = edge_tts.Communicate(
                    text=script,
                    voice=voice,
                    rate="+2%"
                )

                with open(
                    audio_path,
                    "wb"
                ) as audio:

                    async for chunk in communicate.stream():

                        if chunk["type"] == "audio":
                            audio.write(chunk["data"])

                        elif chunk["type"] == "WordBoundary":
                            start_time = (
                                chunk["offset"]
                                / 10_000_000
                            )

                            end_time = (
                                chunk["offset"]
                                + chunk["duration"]
                            ) / 10_000_000

                            word = chunk.get(
                                "text", ""
                            ).strip()

                            if word:
                                words.append(
                                    (
                                        start_time,
                                        end_time,
                                        word
                                    )
                                )

                if (
                    not audio_path.exists()
                    or audio_path.stat().st_size < 1000
                ):
                    raise RuntimeError(
                        "TTS returned empty or incomplete audio"
                    )

                with open(
                    vtt_path,
                    "w",
                    encoding="utf-8"
                ) as file:

                    file.write("WEBVTT\n\n")

                    for index in range(
                        0,
                        len(words),
                        4
                    ):
                        group = words[
                            index:index + 4
                        ]

                        if not group:
                            continue

                        start_time = group[0][0]
                        end_time = group[-1][1]

                        caption = html.escape(
                            " ".join(
                                item[2]
                                for item in group
                            )
                        )

                        file.write(
                            f"{make_vtt_time(start_time)} --> "
                            f"{make_vtt_time(end_time)}\n"
                        )

                        file.write(
                            caption + "\n\n"
                        )

                print(
                    "Voice created successfully:",
                    voice
                )

                return

            except Exception as error:
                last_error = error

                audio_path.unlink(missing_ok=True)
                vtt_path.unlink(missing_ok=True)

                print(
                    f"TTS failed: {voice}, "
                    f"attempt {attempt}/3: "
                    f"{str(error)[:300]}"
                )

                if attempt < 3:
                    await asyncio.sleep(
                        2 ** attempt
                    )

    raise RuntimeError(
        "All Hindi TTS attempts failed. Last error: "
        + str(last_error)
    )


def get_duration(path):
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
        check=True
    )

    return float(result.stdout.strip())


def create_music(path, duration):
    expression = (
        "0.035*sin(2*PI*196*t)"
        "+0.026*sin(2*PI*246.94*t)"
        "+0.022*sin(2*PI*293.66*t)"
        "+0.012*sin(2*PI*392*t)"
    )

    run([
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i",
        f"aevalsrc={expression}:s=44100:d={duration}",
        "-af",
        "lowpass=f=1200,"
        "afade=t=in:st=0:d=2,"
        f"afade=t=out:st={max(0, duration - 3)}:d=3",
        "-c:a", "pcm_s16le",
        str(path)
    ])


def create_whoosh(path):
    run([
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i",
        "anoisesrc=color=pink:duration=0.65:sample_rate=44100",
        "-af",
        "highpass=f=500,lowpass=f=5000,"
        "afade=t=in:st=0:d=0.08,"
        "afade=t=out:st=0.18:d=0.47,"
        "volume=0.22",
        "-c:a", "pcm_s16le",
        str(path)
    ])


def render_scene(
    image_path,
    output_path,
    width,
    height,
    duration,
    index
):
    zoom_direction = "1" if index % 2 else "-1"

    zoom_filter = (
        "zoompan="
        "z='min(zoom+0.00055,1.13)':"
        f"x='iw/2-(iw/zoom/2)+{zoom_direction}*on*0.04':"
        "y='ih/2-(ih/zoom/2)':"
        f"d=1:s={width}x{height}:fps={FPS},"
        "format=yuv420p"
    )

    run([
        "ffmpeg", "-y",
        "-loop", "1",
        "-framerate", str(FPS),
        "-i", str(image_path),
        "-t", str(duration),
        "-vf", zoom_filter,
        "-an",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        str(output_path)
    ])


def concatenate_scenes(
    scene_paths,
    concat_file,
    output_path
):
    with open(
        concat_file,
        "w",
        encoding="utf-8"
    ) as file:

        for path in scene_paths:
            safe = str(
                path.resolve()
            ).replace("'", "'\\''")

            file.write(
                f"file '{safe}'\n"
            )

    run([
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-c", "copy",
        str(output_path)
    ])


def add_audio_and_captions(
    visual_video,
    voice_path,
    music_path,
    whoosh_path,
    vtt_path,
    final_path,
    is_short
):
    font_size = 22 if is_short else 27
    margin = 230 if is_short else 85

    style = (
        "FontName=Noto Sans Devanagari,"
        f"FontSize={font_size},"
        "Bold=1,"
        "PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00101010,"
        "BorderStyle=1,"
        "Outline=3,"
        "Shadow=1,"
        "Alignment=2,"
        f"MarginV={margin}"
    )

    subtitle_path = str(
        vtt_path.resolve()
    )

    subtitle_path = (
        subtitle_path
        .replace("\\", "\\\\")
        .replace(":", "\\:")
    )

    subtitle_filter = (
        f"subtitles='{subtitle_path}':"
        f"force_style='{style}'"
    )

    filter_complex = (
        "[2:a]volume=0.12[bg];"
        "[3:a]adelay=350,volume=0.55[sfx];"
        "[1:a][bg][sfx]amix=inputs=3:"
        "duration=first:dropout_transition=2,"
        "alimiter=limit=0.95[a]"
    )

    run([
        "ffmpeg", "-y",
        "-i", str(visual_video),
        "-i", str(voice_path),
        "-i", str(music_path),
        "-i", str(whoosh_path),
        "-filter_complex", filter_complex,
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
        str(final_path)
    ])


def render_video(
    video,
    date,
    number,
    cache_dir,
    credits
):
    is_short = video.get("type") == "short"

    width, height = (
        SHORT_SIZE if is_short else LONG_SIZE
    )

    title = video.get("title", "AI Video")
    script = video.get("script", "").strip()

    if len(script.split()) < 20:
        raise ValueError(
            "Script is too short: " + title
        )

    folder = OUTPUT / date
    folder.mkdir(
        parents=True,
        exist_ok=True
    )

    kind = "short" if is_short else "long"

    final_path = folder / (
        f"{kind}_{number}.mp4"
    )

    suggestions = (
        video.get("visual_suggestions")
        or [
            "Introduction",
            "Main explanation",
            "Key takeaway"
        ]
    )

    scenes = [
        str(item)
        for item in suggestions[:8]
    ]

    if len(scenes) < 3:
        scenes += [
            "The main idea explained",
            "A practical example",
            "The final takeaway"
        ]

    print("Creating voice:", title)

    with tempfile.TemporaryDirectory() as temporary:
        temp = Path(temporary)

        voice_path = temp / "voice.mp3"
        vtt_path = temp / "captions.vtt"
        music_path = temp / "music.wav"
        whoosh_path = temp / "whoosh.wav"
        concat_file = temp / "scenes.txt"
        visual_video = temp / "visual.mp4"

        asyncio.run(
            create_voice(
                script,
                voice_path,
                vtt_path
            )
        )

        duration = get_duration(
            voice_path
        )

        create_music(
            music_path,
            duration
        )

        create_whoosh(
            whoosh_path
        )

        scene_duration = (
            duration / len(scenes)
        )

        scene_paths = []

        for index, description in enumerate(
            scenes,
            start=1
        ):
            print(
                f"Finding visual {index}/{len(scenes)}"
            )

            result = find_commons_image(
                f"{title} {description}",
                cache_dir
            )

            image_path = temp / (
                f"scene_{index}.jpg"
            )

            part_path = temp / (
                f"part_{index}.mp4"
            )

            make_scene(
                image_path,
                title if index == 1 else description,
                description,
                width,
                height,
                index,
                len(scenes),
                result
            )

            if result:
                credits.append(
                    f"Video: {title}\n"
                    f"Image: {result['title']}\n"
                    f"Creator: {result['artist']}\n"
                    f"License: {result['license']}\n"
                    f"License URL: {result['license_url']}\n"
                    f"Source: {result['source']}\n"
                )

            render_scene(
                image_path,
                part_path,
                width,
                height,
                scene_duration,
                index
            )

            scene_paths.append(
                part_path
            )

        concatenate_scenes(
            scene_paths,
            concat_file,
            visual_video
        )

        add_audio_and_captions(
            visual_video,
            voice_path,
            music_path,
            whoosh_path,
            vtt_path,
            final_path,
            is_short
        )

    print(
        "VIDEO CREATED:",
        final_path
    )

    print(
        "Duration:",
        round(duration, 1),
        "seconds"
    )

    print(
        "Narration words:",
        len(script.split())
    )

    return final_path


def main():
    today = datetime.now(
        timezone.utc
    ).strftime("%Y-%m-%d")

    content_file = (
        ROOT
        / "output"
        / f"content_{today}.json"
    )

    if not content_file.exists():
        raise FileNotFoundError(
            f"Content file not found: {content_file}"
        )

    with open(
        content_file,
        "r",
        encoding="utf-8"
    ) as file:
        data = json.load(file)

    videos = data.get("videos", [])

    shorts = [
        v for v in videos
        if v.get("type") == "short"
    ]

    longs = [
        v for v in videos
        if v.get("type") == "long"
    ]

    if len(shorts) != 2 or len(longs) != 1:
        raise ValueError(
            "Expected exactly 2 Shorts and 1 Long video"
        )

    print("====================================")
    print("AI VIDEO PRODUCTION ENGINE V4")
    print("====================================")
    print("Primary voice:", VOICE)
    print("Backup voice:", BACKUP_VOICE)
    print("Visual source: Wikimedia Commons")
    print("Music: Original synthesized background")
    print("Sound effects: Original synthesized effects")

    credits = []

    with tempfile.TemporaryDirectory() as cache:
        cache_dir = Path(cache)

        for index, video in enumerate(
            shorts,
            start=1
        ):
            render_video(
                video,
                today,
                index,
                cache_dir,
                credits
            )

        render_video(
            longs[0],
            today,
            1,
            cache_dir,
            credits
        )

    credits_file = (
        OUTPUT
        / today
        / "visual_credits.txt"
    )

    with open(
        credits_file,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(
            "VISUAL ATTRIBUTION\n"
            "Check each source and license before public use.\n\n"
        )

        file.write(
            "\n".join(credits)
            if credits else
            "No external Wikimedia images were downloaded.\n"
        )

    print("====================================")
    print("ALL THREE VIDEOS CREATED")
    print("====================================")


if __name__ == "__main__":
    main()
