import json
import re
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

ROOT = Path(__file__).parent
PUBLIC = ROOT / "public"
OUTPUT = ROOT / "videos"

FONT_PATHS = [
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
]


def get_font(size):
    for path in FONT_PATHS:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)

    return ImageFont.load_default()


def clean(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def get_background(video, date):
    scenes = video.get("scene_plan", [])

    for scene in scenes:
        image_path = scene.get("image", "")

        if not image_path:
            continue

        path = PUBLIC / image_path

        if path.exists():
            try:
                return Image.open(path).convert("RGB")
            except Exception:
                pass

    return Image.new("RGB", (1280, 720), (15, 20, 40))


def crop_cover(image, size):
    target_w, target_h = size

    ratio = max(
        target_w / image.width,
        target_h / image.height
    )

    new_size = (
        int(image.width * ratio),
        int(image.height * ratio)
    )

    image = image.resize(new_size, Image.Resampling.LANCZOS)

    left = (image.width - target_w) // 2
    top = (image.height - target_h) // 2

    return image.crop((
        left,
        top,
        left + target_w,
        top + target_h
    ))


def add_gradient(image):
    width, height = image.size

    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    pixels = overlay.load()

    for x in range(width):
        alpha = int(210 * (1 - x / width) + 25)

        for y in range(height):
            pixels[x, y] = (0, 0, 0, alpha)

    image = image.convert("RGBA")
    image = Image.alpha_composite(image, overlay)

    return image


def wrap_text(draw, text, font, max_width):
    words = clean(text).split()
    lines = []
    current = ""

    for word in words:
        test = (current + " " + word).strip()
        box = draw.textbbox((0, 0), test, font=font)

        if box[2] - box[0] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines


def draw_title(draw, title, size, is_short):
    width, height = size

    if is_short:
        font_size = 82
        max_width = width - 100
        x = 55
        y = int(height * 0.55)
        max_lines = 5
    else:
        font_size = 78
        max_width = int(width * 0.72)
        x = 65
        y = int(height * 0.32)
        max_lines = 4

    font = get_font(font_size)

    lines = wrap_text(
        draw,
        title,
        font,
        max_width
    )

    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" .") + "..."

    line_height = int(font_size * 1.25)

    for line in lines:
        draw.text(
            (x, y),
            line,
            font=font,
            fill="white",
            stroke_width=5,
            stroke_fill=(0, 0, 0)
        )

        y += line_height


def make_thumbnail(video, date, number):
    is_short = video.get("type") == "short"

    size = (1080, 1920) if is_short else (1280, 720)

    title = clean(video.get("title", "AI VIDEO"))
    category = clean(video.get("category", "DISCOVER"))
    category = category.upper()[:28]

    background = get_background(video, date)
    image = crop_cover(background, size)

    image = ImageEnhance.Contrast(image).enhance(1.18)
    image = ImageEnhance.Color(image).enhance(1.12)
    image = image.filter(ImageFilter.GaussianBlur(radius=0.5))

    image = add_gradient(image)

    draw = ImageDraw.Draw(image)

    if is_short:
        category_font = get_font(44)
        label_x = 55
        label_y = 220
        label_padding = 22
    else:
        category_font = get_font(28)
        label_x = 65
        label_y = 65
        label_padding = 16

    label_box = draw.textbbox(
        (0, 0),
        category,
        font=category_font
    )

    label_width = label_box[2] + label_padding * 2
    label_height = label_box[3] + label_padding * 2

    draw.rounded_rectangle(
        (
            label_x,
            label_y,
            label_x + label_width,
            label_y + label_height,
        ),
        radius=16,
        fill=(220, 45, 45, 245)
    )

    draw.text(
        (
            label_x + label_padding,
            label_y + label_padding - 3
        ),
        category,
        font=category_font,
        fill="white"
    )

    draw_title(
        draw,
        title,
        size,
        is_short
    )

    if is_short:
        footer = "WATCH NOW"
        footer_font = get_font(38)
        footer_y = size[1] - 180
    else:
        footer = "AI EXPLAINED"
        footer_font = get_font(24)
        footer_y = size[1] - 65

    draw.text(
        (65, footer_y),
        footer,
        font=footer_font,
        fill=(255, 220, 80),
        stroke_width=2,
        stroke_fill=(0, 0, 0)
    )

    folder = OUTPUT / date
    folder.mkdir(parents=True, exist_ok=True)

    kind = "short" if is_short else "long"

    output_path = folder / f"thumbnail_{kind}_{number}.jpg"

    image.convert("RGB").save(
        output_path,
        "JPEG",
        quality=94,
        optimize=True
    )

    print("THUMBNAIL CREATED:", output_path)


def main():
    date = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    content_file = ROOT / "output" / f"content_{date}.json"

    if not content_file.exists():
        raise FileNotFoundError(
            "Content file missing: " + str(content_file)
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
        raise ValueError("Expected 2 Shorts and 1 Long video")

    print("GENERATING YOUTUBE THUMBNAILS")

    for index, video in enumerate(shorts, start=1):
        make_thumbnail(video, date, index)

    make_thumbnail(longs[0], date, 1)

    print("ALL THUMBNAILS CREATED")


if __name__ == "__main__":
    main()
