
import json
import subprocess
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont, ImageStat, ImageFilter, ImageEnhance


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "videos"

LANDSCAPE_SIZE = (1280, 720)
SHORT_SIZE = (1080, 1920)

FONT_PATH = None


def find_font():
    global FONT_PATH

    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]

    for candidate in candidates:
        path = Path(candidate)
        if path.is_file():
            FONT_PATH = path
            return path

    result = subprocess.run(
        ["fc-match", "-f", "%{file}", "sans-serif:style=Bold"],
        capture_output=True,
        text=True,
        timeout=15,
    )

    path = Path(result.stdout.strip())

    if path.is_file():
        FONT_PATH = path
        return path

    raise RuntimeError("No usable font found.")


def get_font(size):
    if FONT_PATH is None:
        find_font()

    return ImageFont.truetype(
        str(FONT_PATH),
        size=size,
        layout_engine=ImageFont.Layout.RAQM,
    )


def clean_text(value):
    import re

    value = str(value or "")
    value = re.sub(r"<[^>]*>", " ", value)
    value = re.sub(r"https?://\S+", "", value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()


def extract_frame(video_path, seconds, destination):
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-ss", str(seconds),
        "-i", str(video_path),
        "-frames:v", "1",
        "-vf", "scale=1000:-2",
        "-q:v", "2",
        str(destination),
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=45,
    )

    if result.returncode != 0 or not destination.is_file():
        return None

    try:
        image = Image.open(destination).convert("RGB")

        if image.width < 300 or image.height < 200:
            return None

        return image

    except Exception:
        return None


def get_duration(video_path):
    result = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"Could not read video duration: {video_path.name}"
        )

    duration = float(result.stdout.strip())

    if duration <= 0:
        raise RuntimeError("Invalid video duration.")

    return duration


def score_frame(image):
    small = image.resize((240, 240)).convert("L")

    stat = ImageStat.Stat(small)
    brightness = stat.mean[0]
    contrast = stat.stddev[0]

    edges = small.filter(
        ImageFilter.FIND_EDGES
    )

    edge_strength = ImageStat.Stat(edges).mean[0]

    # Reject very dark and nearly blank frames.
    if brightness < 22 or brightness > 238:
        return -1000

    if contrast < 12:
        return -1000

    score = (
        contrast * 1.4
        + edge_strength * 0.8
        - abs(brightness - 120) * 0.15
    )

    return score


def get_best_frame(video_path, temporary_folder):
    duration = get_duration(video_path)

    # Avoid the first and final moments, where transitions
    # or fade-outs are more likely.
    percentages = [0.12, 0.24, 0.36, 0.48, 0.60, 0.72, 0.84]

    candidates = []

    for index, percentage in enumerate(percentages):
        seconds = max(
            0.2,
            min(duration - 0.2, duration * percentage)
        )

        frame_path = temporary_folder / f"frame_{index}.jpg"

        image = extract_frame(
            video_path,
            seconds,
            frame_path,
        )

        if image is None:
            continue

        score = score_frame(image)

        if score > -1000:
            candidates.append((score, image.copy()))

    if not candidates:
        raise RuntimeError(
            f"No usable thumbnail frame found in {video_path.name}"
        )

    candidates.sort(
        key=lambda item: item[0],
        reverse=True,
    )

    print(
        "Selected frame score:",
        round(candidates[0][0], 2)
    )

    return candidates[0][1]


def crop_cover(image, size):
    target_w, target_h = size

    scale = max(
        target_w / image.width,
        target_h / image.height,
    )

    new_size = (
        int(image.width * scale),
        int(image.height * scale),
    )

    image = image.resize(
        new_size,
        Image.Resampling.LANCZOS,
    )

    left = (image.width - target_w) // 2
    top = (image.height - target_h) // 2

    return image.crop((
        left,
        top,
        left + target_w,
        top + target_h,
    ))


def prepare_background(image, size):
    image = crop_cover(image, size)

    image = ImageEnhance.Contrast(image).enhance(1.15)
    image = ImageEnhance.Color(image).enhance(1.12)
    image = ImageEnhance.Sharpness(image).enhance(1.12)
    image = ImageEnhance.Brightness(image).enhance(0.90)

    return image.convert("RGBA")


def add_gradient(image, is_short):
    width, height = image.size

    overlay = Image.new(
        "RGBA",
        image.size,
        (0, 0, 0, 0),
    )

    pixels = overlay.load()

    if is_short:
        for y in range(height):
            position = y / height

            alpha = int(
                max(0, min(210, (position - 0.35) * 350))
            )

            for x in range(width):
                pixels[x, y] = (0, 0, 0, alpha)

    else:
        for x in range(width):
            position = x / width

            alpha = int(
                max(0, min(225, 220 * (1 - position) ** 1.7))
            )

            for y in range(height):
                pixels[x, y] = (0, 0, 0, alpha)

    return Image.alpha_composite(image, overlay)


def text_width(draw, text, font):
    box = draw.textbbox(
        (0, 0),
        text,
        font=font,
        direction="ltr",
    )

    return box[2] - box[0]


def wrap_text(draw, text, font, max_width):
    words = clean_text(text).split()

    lines = []
    current = ""

    for word in words:
        candidate = (current + " " + word).strip()

        if text_width(draw, candidate, font) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)

            current = word

    if current:
        lines.append(current)

    return lines


def make_title(image, title, is_short):
    draw = ImageDraw.Draw(image)

    width, height = image.size

    max_width = width - 120 if is_short else int(width * 0.66)

    max_lines = 5 if is_short else 4

    start_size = 88 if is_short else 78
    min_size = 46 if is_short else 40

    chosen = None

    for size in range(start_size, min_size - 1, -2):
        font = get_font(size)

        lines = wrap_text(
            draw,
            title,
            font,
            max_width,
        )

        if 1 <= len(lines) <= max_lines:
            chosen = (font, lines, size)
            break

    if chosen is None:
        font = get_font(min_size)
        lines = wrap_text(draw, title, font, max_width)
        lines = lines[:max_lines]

        if lines:
            last = lines[-1]

            while last and text_width(
                draw, last + "...", font
            ) > max_width:
                last = last[:-1]

            lines[-1] = last.rstrip() + "..."

        chosen = (font, lines, min_size)

    font, lines, font_size = chosen

    line_height = int(font_size * 1.28)
    total_height = line_height * len(lines)

    if is_short:
        x = 60
        y = max(180, int(height * 0.57))

        if y + total_height > height - 180:
            y = height - total_height - 190
    else:
        x = 65
        y = max(70, (height - total_height) // 2)

    import re
    language = "hi" if re.search(r"[\u0900-\u097F]", title) else "en"

    for line in lines:
        draw.text(
            (x + 4, y + 5),
            line,
            font=font,
            fill=(0, 0, 0, 230),
            stroke_width=5,
            stroke_fill=(0, 0, 0, 230),
            direction="ltr",
            language=language,
        )

        draw.text(
            (x, y),
            line,
            font=font,
            fill=(255, 255, 255),
            stroke_width=1,
            stroke_fill=(20, 20, 20),
            direction="ltr",
            language=language,
        )

        y += line_height


def create_thumbnail(video, video_path, output_path, is_short):
    if not video_path.is_file():
        raise FileNotFoundError(
            f"Rendered video missing: {video_path}"
        )

    title = clean_text(
        video.get("thumbnail_text")
        or video.get("title")
        or "DISCOVER THE STORY"
    )

    if len(title) > 110:
        title = title[:107].rsplit(" ", 1)[0] + "..."

    size = SHORT_SIZE if is_short else LANDSCAPE_SIZE

    print("Creating thumbnail:", title)
    print("Using final video:", video_path.name)

    temporary_folder = output_path.parent / "_thumbnail_frames"
    temporary_folder.mkdir(parents=True, exist_ok=True)

    try:
        background = get_best_frame(
            video_path,
            temporary_folder,
        )
    finally:
        for item in temporary_folder.glob("*"):
            if item.is_file():
                item.unlink()

        try:
            temporary_folder.rmdir()
        except OSError:
            pass

    image = prepare_background(background, size)
    image = add_gradient(image, is_short)

    make_title(
        image,
        title,
        is_short,
    )

    image.convert("RGB").save(
        output_path,
        "JPEG",
        quality=95,
        optimize=True,
        progressive=True,
    )

    with Image.open(output_path) as check:
        check.verify()

    with Image.open(output_path) as check:
        expected = size

        if check.size != expected:
            raise RuntimeError(
                f"Wrong thumbnail dimensions: {check.size}"
            )

        if check.format != "JPEG":
            raise RuntimeError("Thumbnail must be JPEG.")

    if output_path.stat().st_size < 10000:
        raise RuntimeError("Thumbnail file is too small.")

    print("THUMBNAIL VERIFIED:", output_path)


def main():
    find_font()

    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    folder = OUTPUT / today

    content_file = (
        ROOT / "output" / f"content_{today}.json"
    )

    if not content_file.is_file():
        raise FileNotFoundError(
            f"Content JSON missing: {content_file}"
        )

    with content_file.open(
        "r",
        encoding="utf-8",
    ) as file:
        data = json.load(file)

    videos = data.get("videos", [])

    if not isinstance(videos, list):
        raise ValueError("Invalid videos list.")

    shorts = [
        item for item in videos
        if isinstance(item, dict)
        and item.get("type") == "short"
    ]

    longs = [
        item for item in videos
        if isinstance(item, dict)
        and item.get("type") == "long"
    ]

    if len(shorts) != 2 or len(longs) != 1:
        raise ValueError(
            "Expected exactly 2 Shorts and 1 Long."
        )

    if not folder.is_dir():
        raise FileNotFoundError(
            f"Rendered video folder missing: {folder}"
        )

    jobs = [
        (
            shorts[0],
            folder / "short_1.mp4",
            folder / "thumbnail_short_1.jpg",
            True,
        ),
        (
            shorts[1],
            folder / "short_2.mp4",
            folder / "thumbnail_short_2.jpg",
            True,
        ),
        (
            longs[0],
            folder / "long_1.mp4",
            folder / "thumbnail_long_1.jpg",
            False,
        ),
    ]

    created = []

    for video, source, destination, is_short in jobs:
        create_thumbnail(
            video,
            source,
            destination,
            is_short,
        )

        created.append(destination)

    if len(created) != 3:
        raise RuntimeError("Thumbnail count validation failed.")

    print("--------------------------------")
    print("ALL THREE VIDEO-MATCHED THUMBNAILS CREATED")
    print("--------------------------------")

    for path in created:
        print(path)


if __name__ == "__main__":
    main()
