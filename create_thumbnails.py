
import json
import re
import subprocess
from io import BytesIO
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import (
    Image,
    ImageDraw,
    ImageFont,
    ImageFilter,
    ImageEnhance,
)

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
OUTPUT = ROOT / "videos"

LANDSCAPE_SIZE = (1280, 720)
SHORT_SIZE = (1080, 1920)

FONT_PATH = None


# --------------------------------------------------
# FONT SUPPORT
# --------------------------------------------------

def find_font():
    global FONT_PATH

    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]

    for candidate in candidates:
        path = Path(candidate)

        if path.exists():
            FONT_PATH = path
            print("Font:", path)
            return path

    try:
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

    except Exception as error:
        print("Font lookup:", str(error)[:150])

    raise RuntimeError("No usable thumbnail font found.")


def get_font(size):
    if FONT_PATH is None:
        find_font()

    return ImageFont.truetype(
        str(FONT_PATH),
        size=size,
        layout_engine=ImageFont.Layout.RAQM,
    )


# --------------------------------------------------
# TEXT CLEANING
# --------------------------------------------------

def clean(value):
    value = str(value or "")

    value = re.sub(r"<[^>]*>", " ", value)
    value = re.sub(r"https?://\S+", "", value)
    value = re.sub(r"[\[\]{}<>|*_`~]", " ", value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()


def text_language(text):
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"

    return "en"


def text_width(draw, text, font):
    box = draw.textbbox(
        (0, 0),
        text,
        font=font,
        direction="ltr",
    )

    return box[2] - box[0]


def wrap_text(draw, text, font, max_width):
    words = clean(text).split()

    lines = []
    current = ""

    for word in words:
        candidate = (current + " " + word).strip()

        if text_width(draw, candidate, font) <= max_width:
            current = candidate
            continue

        if current:
            lines.append(current)

        # Handle unusually long individual words.
        if text_width(draw, word, font) > max_width:
            part = ""

            for character in word:
                test = part + character

                if text_width(draw, test, font) <= max_width:
                    part = test
                else:
                    if part:
                        lines.append(part)
                    part = character

            current = part
        else:
            current = word

    if current:
        lines.append(current)

    return lines


# --------------------------------------------------
# SAFE MEDIA PATHS
# --------------------------------------------------

def public_file(relative_path):
    if not relative_path:
        return None

    candidate = (PUBLIC / str(relative_path)).resolve()

    try:
        candidate.relative_to(PUBLIC.resolve())
    except ValueError:
        return None

    if candidate.is_file():
        return candidate

    return None


# --------------------------------------------------
# BACKGROUND IMAGE
# --------------------------------------------------

def extract_video_frame(path):
    for seek in ("1", "0.5", "0"):
        try:
            result = subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel", "error",
                    "-y",
                    "-ss", seek,
                    "-i", str(path),
                    "-frames:v", "1",
                    "-vf", "scale=1600:-1",
                    "-f", "image2pipe",
                    "-vcodec", "mjpeg",
                    "pipe:1",
                ],
                capture_output=True,
                timeout=25,
            )

            if result.returncode != 0 or not result.stdout:
                continue

            image = Image.open(
                BytesIO(result.stdout)
            ).convert("RGB")

            if image.width >= 500 and image.height >= 300:
                return image

        except Exception as error:
            print("Frame extraction:", str(error)[:120])

    return None


def get_background(video):
    scenes = video.get("scene_plan", [])

    if not isinstance(scenes, list):
        scenes = []

    # First preference: actual video footage.
    for scene in scenes:
        if not isinstance(scene, dict):
            continue

        path = public_file(scene.get("video_clip"))

        if path:
            image = extract_video_frame(path)

            if image is not None:
                print("Thumbnail background: video footage")
                return image

    # Second preference: actual scene image.
    for scene in scenes:
        if not isinstance(scene, dict):
            continue

        path = public_file(scene.get("image"))

        if not path:
            continue

        try:
            image = Image.open(path).convert("RGB")

            if image.width >= 500 and image.height >= 300:
                print("Thumbnail background: scene image")
                return image

        except Exception as error:
            print("Image loading:", str(error)[:120])

    # Final fallback.
    print("WARNING: No usable scene image; using fallback background.")

    return Image.new(
        "RGB",
        LANDSCAPE_SIZE,
        (18, 23, 38),
    )


def crop_cover(image, size):
    target_w, target_h = size

    scale = max(
        target_w / image.width,
        target_h / image.height,
    )

    new_w = max(target_w, int(image.width * scale))
    new_h = max(target_h, int(image.height * scale))

    image = image.resize(
        (new_w, new_h),
        Image.Resampling.LANCZOS,
    )

    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2

    return image.crop((
        left,
        top,
        left + target_w,
        top + target_h,
    ))


# --------------------------------------------------
# CINEMATIC COLOR TREATMENT
# --------------------------------------------------

def prepare_background(image, size):
    image = crop_cover(image, size)

    image = ImageEnhance.Contrast(image).enhance(1.16)
    image = ImageEnhance.Color(image).enhance(1.10)
    image = ImageEnhance.Brightness(image).enhance(0.90)

    return image.convert("RGBA")


def add_text_gradient(image, is_short):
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
                max(0, min(210, (position - 0.34) * 350))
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


# --------------------------------------------------
# TITLE LAYOUT
# --------------------------------------------------

def calculate_title_layout(draw, title, size, is_short):
    width, height = size

    if is_short:
        max_width = width - 120
        max_lines = 5
        starting_size = 88
        minimum_size = 46
    else:
        max_width = int(width * 0.66)
        max_lines = 4
        starting_size = 78
        minimum_size = 40

    for font_size in range(
        starting_size,
        minimum_size - 1,
        -2,
    ):
        font = get_font(font_size)

        lines = wrap_text(
            draw,
            title,
            font,
            max_width,
        )

        if 1 <= len(lines) <= max_lines:
            return font, lines, font_size

    font = get_font(minimum_size)

    lines = wrap_text(
        draw,
        title,
        font,
        max_width,
    )

    if len(lines) > max_lines:
        lines = lines[:max_lines]

        last = lines[-1]

        while last and text_width(
            draw, last + "...", font
        ) > max_width:
            last = last[:-1].rstrip()

        lines[-1] = last + "..."

    return font, lines, minimum_size


def draw_title(image, title, is_short):
    draw = ImageDraw.Draw(image)

    width, height = image.size

    font, lines, font_size = calculate_title_layout(
        draw,
        title,
        image.size,
        is_short,
    )

    line_height = int(font_size * 1.28)
    total_height = line_height * len(lines)

    if is_short:
        x = 60

        # Keep title away from the very bottom edge.
        y = int(height * 0.57)

        if y + total_height > height - 180:
            y = height - total_height - 190

        y = max(180, y)

    else:
        x = 65
        y = max(
            70,
            (height - total_height) // 2,
        )

    language = text_language(title)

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


# --------------------------------------------------
# THUMBNAIL GENERATION
# --------------------------------------------------

def make_thumbnail(video, date, number):
    is_short = video.get("type") == "short"

    size = SHORT_SIZE if is_short else LANDSCAPE_SIZE

    title = clean(
        video.get("thumbnail_text")
        or video.get("title")
        or "DISCOVER THE STORY"
    )

    if not title:
        title = "DISCOVER THE STORY"

    if len(title) > 110:
        title = title[:107].rsplit(" ", 1)[0] + "..."

    print("--------------------------------")
    print("Creating:", title)
    print("Format:", "Short" if is_short else "Long")
    print("--------------------------------")

    background = get_background(video)

    image = prepare_background(
        background,
        size,
    )

    image = add_text_gradient(
        image,
        is_short,
    )

    draw_title(
        image,
        title,
        is_short,
    )

    folder = OUTPUT / date
    folder.mkdir(
        parents=True,
        exist_ok=True,
    )

    kind = "short" if is_short else "long"

    output_path = folder / f"thumbnail_{kind}_{number}.jpg"

    image.convert("RGB").save(
        output_path,
        "JPEG",
        quality=94,
        optimize=True,
        progressive=True,
    )

    # Verify saved image.
    with Image.open(output_path) as check:
        check.verify()

    with Image.open(output_path) as check:
        if check.size != size:
            raise RuntimeError(
                f"Incorrect thumbnail dimensions: {check.size}"
            )

        if check.format != "JPEG":
            raise RuntimeError("Thumbnail is not JPEG.")

    print("THUMBNAIL VERIFIED:", output_path)

    return output_path


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():
    find_font()

    date = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    content_file = ROOT / "output" / f"content_{date}.json"

    if not content_file.is_file():
        raise FileNotFoundError(
            "Content file missing: " + str(content_file)
        )

    with open(
        content_file,
        "r",
        encoding="utf-8",
    ) as file:
        data = json.load(file)

    videos = data.get("videos", [])

    if not isinstance(videos, list):
        raise ValueError("Invalid videos data.")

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
            "Expected exactly 2 Shorts and 1 Long video."
        )

    print("CINEMATIC THUMBNAIL ENGINE")
    print("Title only: enabled")
    print("Decorative boxes: disabled")
    print("Category labels: disabled")
    print("Footer labels: disabled")

    created = []

    for index, video in enumerate(shorts, start=1):
        created.append(
            make_thumbnail(video, date, index)
        )

    created.append(
        make_thumbnail(longs[0], date, 1)
    )

    if len(created) != 3:
        raise RuntimeError("Thumbnail count validation failed.")

    print("--------------------------------")
    print("ALL THREE THUMBNAILS CREATED AND VERIFIED")
    print("--------------------------------")


if __name__ == "__main__":
    main()
