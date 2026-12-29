
import os
import json
import asyncio
import subprocess
import textwrap
import random
import html
from pathlib import Path
from datetime import datetime, timezone

import edge_tts
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
OUTPUT = ROOT / "videos"

VOICE = os.getenv("TTS_VOICE", "hi-IN-MadhurNeural")
FPS = 25

SHORT_SIZE = (1080, 1920)
LONG_SIZE = (1920, 1080)

OUTPUT.mkdir(exist_ok=True)

PALETTES = [
    ((10, 15, 38), (25, 55, 95), (0, 210, 190)),
    ((28, 12, 48), (80, 28, 100), (255, 175, 70)),
    ((8, 30, 42), (20, 75, 90), (80, 220, 255)),
    ((35, 15, 20), (100, 35, 45), (255, 100, 120)),
    ((15, 20, 48), (45, 40, 105), (170, 145, 255)),
]


def get_font(size, bold=False):
    paths = []

    if bold:
        paths += [
            "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        ]
    else:
        paths += [
            "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        ]

    for path in paths:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)

    return ImageFont.load_default()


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


def draw_centered(draw, text, y, font, color, width):
    bbox = draw.textbbox((0, 0), text, font=font)
    text_width = bbox[2] - bbox[0]

    draw.text(
        ((width - text_width) // 2, y),
        text,
        font=font,
        fill=color
    )


def make_scene(path, title, description, width, height, index, total):
    palette = PALETTES[(index - 1) % len(PALETTES)]
    top, bottom, accent = palette

    image = Image.new("RGB", (width, height))
    pixels = image.load()

    # Smooth vertical gradient
    for y in range(height):
        ratio = y / max(1, height - 1)

        color = tuple(
            int(top[c] * (1 - ratio) + bottom[c] * ratio)
            for c in range(3)
        )

        for x in range(width):
            pixels[x, y] = color

    draw = ImageDraw.Draw(image, "RGBA")

    # Decorative motion-graphic shapes
    random.seed(index * 41)

    for i in range(12):
        x = random.randint(-100, width)
        y = random.randint(-100, height)
        radius = random.randint(width // 18, width // 7)

        draw.ellipse(
            (x-radius, y-radius, x+radius, y+radius),
            outline=(*accent, 65),
            width=max(2, width // 400)
        )

    margin = width // 12

    # Top label
    small = get_font(max(22, width // 45), True)
    draw.rounded_rectangle(
        (margin, height // 13, width - margin, height // 13 + height // 22),
        radius=20,
        fill=(*accent, 35),
        outline=(*accent, 180),
        width=2
    )

    draw_centered(
        draw,
        "AI EXPLAINER  /  ORIGINAL CONTENT",
        height // 13 + height // 130,
        small,
        (255, 255, 255),
        width
    )

    # Main title
    title_font = get_font(max(42, width // 17), True)
    title_lines = wrap_text(
        draw, title, title_font, width - 2 * margin
    )

    y = height // 4

    for line in title_lines[:5]:
        draw_centered(
            draw, line, y, title_font,
            (255, 255, 255), width
        )
        y += title_font.size + 18

    # Accent divider
    divider_y = height // 2 - height // 14

    draw.rounded_rectangle(
        (
            width // 3,
            divider_y,
            2 * width // 3,
            divider_y + max(7, height // 180)
        ),
        radius=20,
        fill=(*accent, 255)
    )

    # Scene description panel
    panel_top = height // 2
    panel_bottom = height * 3 // 4

    draw.rounded_rectangle(
        (
            margin,
            panel_top,
            width - margin,
            panel_bottom
        ),
        radius=width // 30,
        fill=(5, 10, 25, 175),
        outline=(*accent, 180),
        width=3
    )

    body_font = get_font(max(28, width // 29))
    lines = wrap_text(
        draw,
        description or "Watch and discover",
        body_font,
        width - 2 * margin - 55
    )

    text_height = len(lines[:7]) * (body_font.size + 15)
    text_y = panel_top + max(
        25, (panel_bottom - panel_top - text_height) // 2
    )

    for line in lines[:7]:
        draw_centered(
            draw, line, text_y, body_font,
            (240, 245, 255), width
        )
        text_y += body_font.size + 15

    # Scene number
    footer_font = get_font(max(22, width // 42), True)

    draw_centered(
        draw,
        f"SCENE {index:02d}  /  {total:02d}",
        height - height // 9,
        footer_font,
        (*accent, 255),
        width
    )

    image.save(path, quality=94)


def make_vtt_time(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    seconds_left = seconds % 60

    return (
        f"{hours:02d}:{minutes:02d}:"
        f"{seconds_left:06.3f}"
    )


async def create_voice(script, audio_path, vtt_path):
    communicate = edge_tts.Communicate(
        text=script,
        voice=VOICE,
        rate="+3%"
    )

    words = []

    with open(audio_path, "wb") as audio:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio.write(chunk["data"])

            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 10_000_000
                end = (
                    chunk["offset"] + chunk["duration"]
                ) / 10_000_000

                word = chunk.get("text", "").strip()

                if word:
                    words.append((start, end, word))

    # Group words into readable animated caption blocks
    with open(vtt_path, "w", encoding="utf-8") as file:
        file.write("WEBVTT\n\n")

        for index in range(0, len(words), 4):
            group = words[index:index + 4]

            if not group:
                continue

            start = group[0][0]
            end = group[-1][1]

            caption = " ".join(item[2] for item in group)
            caption = html.escape(caption)

            file.write(
                f"{make_vtt_time(start)} --> "
                f"{make_vtt_time(end)}\n"
            )
            file.write(caption + "\n\n")


def run(command):
    subprocess.run(
        command,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE
    )


def audio_duration(audio_path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path)
        ],
        capture_output=True,
        text=True,
        check=True
    )

    return float(result.stdout.strip())


def render_scene(image_path, output_path, width, height, duration):
    zoom = (
        "zoompan="
        "z='min(zoom+0.0007,1.12)':"
        "x='iw/2-(iw/zoom/2)':"
        "y='ih/2-(ih/zoom/2)':"
        f"d=1:s={width}x{height}:fps={FPS},"
        "format=yuv420p"
    )

    command = [
        "ffmpeg", "-y",
        "-loop", "1",
        "-framerate", str(FPS),
        "-i", str(image_path),
        "-t", str(duration),
        "-vf", zoom,
        "-an",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        str(output_path)
    ]

    run(command)


def concatenate_scenes(scene_paths, concat_file, output_path):
    with open(concat_file, "w", encoding="utf-8") as file:
        for path in scene_paths:
            safe = str(path.resolve()).replace("'", "'\\''")
            file.write(f"file '{safe}'\n")

    run([
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-c", "copy",
        str(output_path)
    ])


def add_captions_and_voice(
    visual_video,
    audio_path,
    vtt_path,
    final_path,
    width,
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

    subtitle_filter = (
        "subtitles="
        + str(vtt_path.resolve())
        + ":force_style='"
        + style
        + "'"
    )

    command = [
        "ffmpeg", "-y",
        "-i", str(visual_video),
        "-i", str(audio_path),
        "-vf", subtitle_filter,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "21",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "160k",
        "-shortest",
        "-movflags", "+faststart",
        str(final_path)
    ]

    run(command)


def render_video(video, date, number):
    is_short = video.get("type") == "short"

    width, height = SHORT_SIZE if is_short else LONG_SIZE

    title = video.get("title", "AI Video")
    script = video.get("script", "").strip()

    if len(script.split()) < 20:
        raise ValueError("Script is too short: " + title)

    folder = OUTPUT / date
    folder.mkdir(parents=True, exist_ok=True)

    kind = "short" if is_short else "long"
    base = f"{kind}_{number}"

    audio_path = folder / f"{base}.mp3"
    vtt_path = folder / f"{base}.vtt"
    concat_file = folder / f"{base}_scenes.txt"
    visual_video = folder / f"{base}_visual.mp4"
    final_path = folder / f"{base}.mp4"

    print("Creating voice and timed captions:", title)

    asyncio.run(
        create_voice(script, audio_path, vtt_path)
    )

    duration = audio_duration(audio_path)

    suggestions = video.get("visual_suggestions") or [
        "Introduction",
        "Main explanation",
        "Key takeaway"
    ]

    scenes = [title] + [
        str(item) for item in suggestions
    ]

    # Avoid excessive scene rendering
    scenes = scenes[:9]

    scene_duration = duration / len(scenes)
    scene_paths = []

    for index, description in enumerate(scenes, start=1):
        image_path = folder / f"{base}_scene_{index}.jpg"
        scene_path = folder / f"{base}_part_{index}.mp4"

        print(
            f"Rendering animated scene {index}/{len(scenes)}"
        )

        make_scene(
            image_path,
            title,
            description,
            width,
            height,
            index,
            len(scenes)
        )

        render_scene(
            image_path,
            scene_path,
            width,
            height,
            scene_duration
        )

        scene_paths.append(scene_path)

    concatenate_scenes(
        scene_paths,
        concat_file,
        visual_video
    )

    print("Adding synchronized captions and voice...")

    add_captions_and_voice(
        visual_video,
        audio_path,
        vtt_path,
        final_path,
        width,
        is_short
    )

    print("VIDEO CREATED:", final_path)
    print("Duration:", round(duration, 1), "seconds")
    print("Script words:", len(script.split()))

    return final_path


def main():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    content_file = (
        ROOT / "output" / f"content_{today}.json"
    )

    if not content_file.exists():
        raise FileNotFoundError(
            f"Content file not found: {content_file}"
        )

    with open(content_file, "r", encoding="utf-8") as file:
        data = json.load(file)

    videos = data.get("videos", [])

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
    print("ANIMATED VIDEO PRODUCTION V2")
    print("================================")
    print("Voice:", VOICE)

    for index, video in enumerate(shorts, start=1):
        render_video(video, today, index)

    render_video(longs[0], today, 1)

    print("ALL THREE ANIMATED VIDEOS CREATED")


if __name__ == "__main__":
    main()
    
