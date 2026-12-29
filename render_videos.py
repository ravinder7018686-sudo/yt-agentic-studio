import os
import json
import asyncio
import subprocess
import textwrap
from pathlib import Path
from datetime import datetime, timezone

import edge_tts
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
OUTPUT = ROOT / "videos"
OUTPUT.mkdir(exist_ok=True)

VOICE = os.getenv("TTS_VOICE", "hi-IN-MadhurNeural")
WIDTH_SHORT, HEIGHT_SHORT = 1080, 1920
WIDTH_LONG, HEIGHT_LONG = 1920, 1080


def get_font(size, bold=False):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"
    ]
    for path in paths:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def make_card(path, title, visual, width, height, index, total):
    image = Image.new("RGB", (width, height), (13, 25, 48))
    draw = ImageDraw.Draw(image)

    # Decorative background
    draw.rounded_rectangle(
        (35, 35, width - 35, height - 35),
        radius=35,
        outline=(65, 115, 180),
        width=5
    )

    title_font = get_font(max(34, width // 22), True)
    body_font = get_font(max(25, width // 34))
    small_font = get_font(max(20, width // 48))

    margin = width // 12
    y = height // 4

    draw.text(
        (margin, y),
        "AI VIDEO STUDIO",
        font=small_font,
        fill=(100, 190, 255)
    )
    y += height // 14

    for line in textwrap.wrap(title, width=24 if width < 1200 else 38):
        draw.text((margin, y), line, font=title_font, fill="white")
        y += title_font.size + 18

    y += height // 14
    draw.rounded_rectangle(
        (margin, y, width - margin, y + height // 3),
        radius=28,
        fill=(25, 48, 82)
    )

    text_y = y + 35
    for line in textwrap.wrap(
        visual or "Watch and learn",
        width=30 if width < 1200 else 55
    ):
        draw.text(
            (margin + 30, text_y),
            line,
            font=body_font,
            fill=(225, 235, 250)
        )
        text_y += body_font.size + 15

    footer = f"ORIGINAL EDUCATIONAL CONTENT  |  {index}/{total}"
    draw.text(
        (margin, height - height // 10),
        footer,
        font=small_font,
        fill=(150, 175, 205)
    )

    image.save(path, quality=92)


async def create_voice(script, audio_path):
    communicate = edge_tts.Communicate(
        text=script,
        voice=VOICE
    )
    await communicate.save(str(audio_path))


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


def render_video(video, date, number):
    kind = video.get("type", "short")
    is_short = kind == "short"

    width, height = (
        (WIDTH_SHORT, HEIGHT_SHORT)
        if is_short else
        (WIDTH_LONG, HEIGHT_LONG)
    )

    title = video.get("title", "AI Generated Video")
    script = video.get("script", "").strip()

    if len(script.split()) < 20:
        raise ValueError(f"Script is too short: {title}")

    folder = OUTPUT / date
    folder.mkdir(parents=True, exist_ok=True)

    safe_kind = "short" if is_short else "long"
    base = f"{safe_kind}_{number}"
    audio_path = folder / f"{base}.mp3"
    concat_path = folder / f"{base}_slides.txt"
    video_path = folder / f"{base}.mp4"

    print("Creating voice:", title)
    asyncio.run(create_voice(script, audio_path))

    duration = audio_duration(audio_path)
    suggestions = video.get("visual_suggestions") or [
        "Introduction",
        "Main explanation",
        "Key takeaway"
    ]

    cards = [title] + [str(x) for x in suggestions]
    card_paths = []

    for i, visual in enumerate(cards, start=1):
        card_path = folder / f"{base}_card_{i}.jpg"
        make_card(
            card_path,
            title,
            visual,
            width,
            height,
            i,
            len(cards)
        )
        card_paths.append(card_path)

    seconds_per_card = duration / len(card_paths)

    with open(concat_path, "w", encoding="utf-8") as file:
        for card in card_paths:
            safe_path = str(card.resolve()).replace("'", "'\\''")
            file.write(f"file '{safe_path}'\n")
            file.write(f"duration {seconds_per_card:.3f}\n")

        last = str(card_paths[-1].resolve()).replace("'", "'\\''")
        file.write(f"file '{last}'\n")

    command = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_path),
        "-i", str(audio_path),
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-r", "25",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        str(video_path)
    ]

    subprocess.run(command, check=True)

    print("VIDEO CREATED:", video_path)
    print("Voice duration:", round(duration, 1), "seconds")
    print("Script words:", len(script.split()))

    return video_path


def main():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    content_file = ROOT / "output" / f"content_{today}.json"

    if not content_file.exists():
        raise FileNotFoundError(
            f"Content file not found: {content_file}"
        )

    with open(content_file, "r", encoding="utf-8") as file:
        data = json.load(file)

    videos = data.get("videos", [])
    shorts = [v for v in videos if v.get("type") == "short"]
    longs = [v for v in videos if v.get("type") == "long"]

    if len(shorts) != 2 or len(longs) != 1:
        raise ValueError("Expected exactly 2 Shorts and 1 Long video")

    print("Starting video production...")
    print("Selected voice:", VOICE)

    for i, video in enumerate(shorts, start=1):
        render_video(video, today, i)

    render_video(longs[0], today, 1)

    print("ALL THREE VIDEOS CREATED SUCCESSFULLY")


if __name__ == "__main__":
    main()
    
