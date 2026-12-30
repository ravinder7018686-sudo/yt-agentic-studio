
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

ROOT = Path(__file__).parent
PUBLIC = ROOT / "public"
OUTPUT = ROOT / "videos"

FONT_PATH = None

LANDSCAPE_SIZE = (1280, 720)
SHORT_SIZE = (1080, 1920)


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
            print("Thumbnail font:", path)
            return path

    try:
        result = subprocess.run(
            ["fc-match", "-f", "%{file}", "sans-serif:style=Bold"],
            capture_output=True,
            text=True,
            timeout=15,
        )

        path = Path(result.stdout.strip())

        if path.exists():
            FONT_PATH = path
            return path

    except Exception:
        pass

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

    # Remove common formatting artifacts.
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
        else:
            if current:
                lines.append(current)

            current = word

    if current:
        lines.append(current)

    return lines


# --------------------------------------------------
# BACKGROUND IMAGE
# --------------------------------------------------

def get_background(video):
    scenes = video.get("scene_plan", [])

    # Prefer actual video footage.
    for scene in scenes:
        clip = scene.get("video_clip", "")

        if not clip:
            continue

        path = PUBLIC / clip

        if not path.exists():
            continue

        for seek in ["1", "0.5", "0"]:
            try:
                result = subprocess.run(
                    [
                        "ffmpeg",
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

                if result.returncode == 0 and result.stdout:
                    image = Image.open(
                        BytesIO(result.stdout)
                    ).convert("RGB")

                    if image.width >= 500:
                        return image

            except Exception as error:
                print("Video frame extraction:", str(error)[:120])

    # Next preference: scene image.
    for scene in scenes:
        image_path = scene.get("image", "")

        if not image_path:
            continue

        path = PUBLIC / image_path

        if path.exists():
            try:
                image = Image.open(path).convert("RGB")

                if image.width >= 500:
                    return image

            except Exception:
                pass

    return Image.new(
        "RGB",
        LANDSCAPE_SIZE,
        (15, 20, 35),
    )


def crop_cover(image, size):
    target_w, target_h = size

    scale = max(
        target_w / image.width,
        target_h / image.height,
    )

    new_w = int(image.width * scale)
    new_h = int(image.height * scale)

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

    image = ImageEnhance.Contrast(image).enhance(1.18)
    image = ImageEnhance.Color(image).enhance(1.12)
    image = ImageEnhance.Brightness(image).enhance(0.88)

    # Very subtle background softening.
    image = image.filter(
        ImageFilter.GaussianBlur(radius=0.35)
    )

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
        # Gradient from bottom upward.
        for y in range(height):
            position = y / height

            alpha = int(
                max(0, min(205, (position - 0.35) * 360))
            )

            for x in range(width):
                pixels[x, y] = (0, 0, 0, alpha)

    else:
        # Dark left side; preserve subject visibility on right.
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
        max_width = width - 100
        max_lines = 5
        starting_size = 88
        minimum_size = 48
    else:
        max_width = int(width * 0.67)
        max_lines = 4
        starting_size = 78
        minimum_size = 42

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

        if len(lines) <= max_lines:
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

    line_height = int(font_size * 1.30)
    total_height = line_height * len(lines)

    if is_short:
        x = 55
        y = int(height * 0.58)

        if y + total_height > height - 100:
            y = height - total_height - 180

    else:
        x = 65
        y = max(
            90,
            (height - total_height) // 2,
        )

    language = text_language(title)

    for line in lines:
        # Strong but clean shadow.
        draw.text(
            (x + 4, y + 5),
            line,
            font=font,
            fill=(0, 0, 0, 220),
            stroke_width=5,
            stroke_fill=(0, 0, 0, 220),
            direction="ltr",
            language=language,
        )

        # Main title.
        draw.text(
            (x, y),
            line,
            font=font,
            fill=(255, 255, 255),
            stroke_width=1,
            stroke_fill=(30, 30, 30),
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

    # Keep titles usable on small screens.
    if len(title) > 110:
        title = title[:107].rsplit(" ", 1)[0] + "..."

    print("--------------------------------")
    print("Creating thumbnail:", title)
    print("Format:", "Vertical" if is_short else "Landscape")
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

    output_path = (
        folder / f"thumbnail_{kind}_{number}.jpg"
    )

    image.convert("RGB").save(
        output_path,
        "JPEG",
        quality=94,
        optimize=True,
        progressive=True,
    )

    print("THUMBNAIL CREATED:", output_path)

    return output_path


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():
    find_font()

    date = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    content_file = (
        ROOT / "output" / f"content_{date}.json"
    )

    if not content_file.exists():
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

    print("CINEMATIC THUMBNAIL ENGINE")
    print("Text overlays: title only")
    print("Decorative boxes: disabled")
    print("Category labels: disabled")
    print("Footer labels: disabled")

    for index, video in enumerate(shorts, start=1):
        make_thumbnail(video, date, index)

    make_thumbnail(longs[0], date, 1)

    print("ALL THREE THUMBNAILS CREATED")


if __name__ == "__main__":
    main()
