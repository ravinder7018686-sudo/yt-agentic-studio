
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


def find_hindi_font():
    global FONT_PATH

    candidates = [
        Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"),
    ]

    for path in candidates:
        if path.exists():
            FONT_PATH = path
            print("Hindi font:", path)
            return path

    try:
        result = subprocess.run(
            [
                "fc-match",
                "-f",
                "%{file}",
                "Noto Sans Devanagari:style=Bold",
            ],
            capture_output=True,
            text=True,
            check=True,
        )

        path = Path(result.stdout.strip())

        if path.exists() and "DejaVu" not in path.name:
            FONT_PATH = path
            print("Hindi font:", path)
            return path

    except Exception:
        pass

    for path in Path("/usr/share/fonts").rglob(
        "NotoSansDevanagari*.ttf"
    ):
        FONT_PATH = path
        print("Hindi font:", path)
        return path

    raise RuntimeError(
        "Hindi font missing. Install fonts-noto-core."
    )


def get_font(size):
    if FONT_PATH is None:
        find_hindi_font()

    return ImageFont.truetype(
        str(FONT_PATH),
        size=size,
        layout_engine=ImageFont.Layout.RAQM,
    )


def clean(value):
    return re.sub(
        r"\s+",
        " ",
        str(value or "")
    ).strip()


def crop_cover(image, size):
    target_w, target_h = size

    ratio = max(
        target_w / image.width,
        target_h / image.height,
    )

    new_size = (
        int(image.width * ratio),
        int(image.height * ratio),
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


def get_background(video):
    scenes = video.get("scene_plan", [])

    # First preference: actual scene image.
    for scene in scenes:
        image_path = scene.get("image", "")

        if image_path:
            path = PUBLIC / image_path

            if path.exists():
                try:
                    return Image.open(path).convert("RGB")
                except Exception:
                    pass

    # Second preference: extract a frame from stock footage.
    for scene in scenes:
        clip_path = scene.get("video_clip", "")

        if not clip_path:
            continue

        path = PUBLIC / clip_path

        if not path.exists():
            continue

        for seek in ["1", "0.2"]:
            try:
                result = subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-ss", seek,
                        "-i", str(path),
                        "-frames:v", "1",
                        "-f", "image2pipe",
                        "-vcodec", "png",
                        "pipe:1",
                    ],
                    capture_output=True,
                    timeout=30,
                )

                if result.returncode == 0 and result.stdout:
                    return Image.open(
                        BytesIO(result.stdout)
                    ).convert("RGB")

            except Exception as error:
                print("Frame extraction failed:", error)

    # Last fallback.
    return Image.new(
        "RGB",
        (1280, 720),
        (8, 12, 25),
    )


def add_gradient(image):
    width, height = image.size

    overlay = Image.new(
        "RGBA",
        image.size,
        (0, 0, 0, 0),
    )

    pixels = overlay.load()

    for y in range(height):
        vertical = y / max(1, height)

        alpha = int(
            45 + 155 * vertical
        )

        for x in range(width):
            pixels[x, y] = (
                0,
                0,
                0,
                alpha,
            )

    image = image.convert("RGBA")

    return Image.alpha_composite(
        image,
        overlay,
    )


def text_box(draw, text, font):
    return draw.textbbox(
        (0, 0),
        text,
        font=font,
        direction="ltr",
        language="hi",
    )


def wrap_text(draw, text, font, max_width):
    words = clean(text).split()

    lines = []
    current = ""

    for word in words:
        test = (current + " " + word).strip()

        box = text_box(
            draw,
            test,
            font,
        )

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
        font_size = 76
        max_width = width - 110
        x = 55
        y = int(height * 0.53)
        max_lines = 4
    else:
        font_size = 68
        max_width = int(width * 0.75)
        x = 65
        y = int(height * 0.30)
        max_lines = 3

    font = get_font(font_size)

    lines = wrap_text(
        draw,
        title,
        font,
        max_width,
    )

    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" .") + "..."

    line_height = int(font_size * 1.35)

    for line in lines:
        draw.text(
            (x, y),
            line,
            font=font,
            fill="white",
            stroke_width=4,
            stroke_fill=(0, 0, 0),
            direction="ltr",
            language="hi",
        )

        y += line_height


def make_thumbnail(video, date, number):
    is_short = video.get("type") == "short"

    size = (
        (1080, 1920)
        if is_short
        else (1280, 720)
    )

    title = clean(
        video.get("title", "AI VIDEO")
    )

    category = clean(
        video.get("category", "DISCOVER")
    )

    background = get_background(video)

    image = crop_cover(
        background,
        size,
    )

    image = ImageEnhance.Contrast(
        image
    ).enhance(1.22)

    image = ImageEnhance.Color(
        image
    ).enhance(1.18)

    image = image.filter(
        ImageFilter.GaussianBlur(radius=0.4)
    )

    image = add_gradient(image)

    draw = ImageDraw.Draw(image)

    if is_short:
        category_font = get_font(38)
        label_x = 55
        label_y = 210
        padding = 20
    else:
        category_font = get_font(30)
        label_x = 65
        label_y = 55
        padding = 16

    box = text_box(
        draw,
        category,
        category_font,
    )

    label_width = box[2] - box[0] + padding * 2
    label_height = box[3] - box[1] + padding * 2

    label_width = min(
        label_width,
        size[0] - label_x - 40,
    )

    draw.rounded_rectangle(
        (
            label_x,
            label_y,
            label_x + label_width,
            label_y + label_height,
        ),
        radius=16,
        fill=(215, 38, 45, 245),
    )

    draw.text(
        (
            label_x + padding,
            label_y + padding - box[1],
        ),
        category,
        font=category_font,
        fill="white",
        direction="ltr",
        language="hi",
    )

    draw_title(
        draw,
        title,
        size,
        is_short,
    )

    footer = (
        "WATCH NOW"
        if is_short
        else "AI EXPLAINED"
    )

    footer_font = get_font(
        32 if is_short else 25
    )

    footer_y = (
        size[1] - 160
        if is_short
        else size[1] - 60
    )

    draw.text(
        (55, footer_y),
        footer,
        font=footer_font,
        fill=(255, 220, 90),
        stroke_width=2,
        stroke_fill=(0, 0, 0),
        direction="ltr",
        language="hi",
    )

    folder = OUTPUT / date
    folder.mkdir(
        parents=True,
        exist_ok=True,
    )

    kind = (
        "short"
        if is_short
        else "long"
    )

    output_path = (
        folder / f"thumbnail_{kind}_{number}.jpg"
    )

    image.convert("RGB").save(
        output_path,
        "JPEG",
        quality=95,
        optimize=True,
    )

    print("THUMBNAIL CREATED:", output_path)


def main():
    find_hindi_font()

    date = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%Y-%m-%d")

    content_file = (
        ROOT
        / "output"
        / f"content_{date}.json"
    )

    if not content_file.exists():
        raise FileNotFoundError(
            "Content file missing: "
            + str(content_file)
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
            "Expected 2 Shorts and 1 Long video"
        )

    print("GENERATING FIXED HINDI THUMBNAILS")

    for index, video in enumerate(shorts, start=1):
        make_thumbnail(
            video,
            date,
            index,
        )

    make_thumbnail(
        longs[0],
        date,
        1,
    )

    print("ALL THUMBNAILS CREATED")


if __name__ == "__main__":
    main()
