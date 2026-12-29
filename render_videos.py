
import os
import re
import json
import html
import math
import asyncio
import subprocess
import tempfile
import urllib.request
import urllib.parse
import wave
from pathlib import Path
from datetime import datetime, timezone

import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).parent
OUTPUT = ROOT / "videos"

VOICE = os.getenv("TTS_VOICE", "hi-IN-MadhurNeural")
BACKUP_VOICE = os.getenv("TTS_BACKUP_VOICE", "hi-IN-SwaraNeural")
CHANNEL_LABEL = os.getenv("CHANNEL_LABEL", "AI EXPLAINED")

FPS = 25
ANIMATION_FPS = 8

SHORT_SIZE = (720, 1280)
LONG_SIZE = (1280, 720)

PALETTES = [
    ((8, 15, 38), (24, 55, 90), (0, 220, 190)),
    ((30, 8, 35), (90, 25, 65), (255, 160, 75)),
    ((5, 25, 45), (15, 65, 95), (80, 210, 255)),
    ((35, 8, 18), (100, 25, 40), (255, 100, 125)),
    ((12, 15, 48), (45, 35, 105), (180, 145, 255)),
]

OUTPUT.mkdir(exist_ok=True)


def run(command):
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    if result.returncode:
        print(result.stderr[-4000:])
        raise RuntimeError("FFmpeg command failed")


def font(size, bold=False):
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


def wrap(draw, text, selected_font, max_width):
    lines = []
    current = ""

    for word in str(text).split():
        candidate = (current + " " + word).strip()

        if draw.textbbox(
            (0, 0), candidate, font=selected_font
        )[2] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines


def safe_text(value, limit=220):
    return re.sub(
        r"\s+",
        " ",
        str(value or "")
    ).strip()[:limit]


def category_type(video):
    category = (
        video.get("category", "")
        + " "
        + video.get("topic", "")
        + " "
        + video.get("visual_style", "")
    ).lower()

    if any(x in category for x in (
        "horror", "ghost", "scary", "haunted", "mystery"
    )):
        return "horror"

    if any(x in category for x in (
        "funny", "comedy", "cartoon", "humour", "humor"
    )):
        return "funny"

    if any(x in category for x in (
        "science", "space", "planet", "universe"
    )):
        return "science"

    if any(x in category for x in (
        "education", "explain", "psychology", "technology",
        "educational", "ai"
    )):
        return "education"

    if any(x in category for x in (
        "documentary", "history", "story"
    )):
        return "documentary"

    return "general"


def create_background(width, height, style, scene_index):
    top, bottom, accent = PALETTES[
        scene_index % len(PALETTES)
    ]

    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)

    for y in range(height):
        ratio = y / max(1, height - 1)

        color = tuple(
            int(
                top[i] * (1 - ratio)
                + bottom[i] * ratio
            )
            for i in range(3)
        )

        draw.line(
            (0, y, width, y),
            fill=color
        )

    return image, accent


def draw_particles(draw, width, height, frame, accent):
    for i in range(18):
        x = int(
            (i * 137 + frame * (1 + i % 3) * 2)
            % width
        )

        y = int(
            (i * 211 + frame * (1 + i % 2))
            % height
        )

        radius = 3 + (i % 4)

        draw.ellipse(
            (
                x - radius,
                y - radius,
                x + radius,
                y + radius
            ),
            fill=(*accent, 100)
        )


def draw_cartoon_person(draw, cx, cy, scale, frame, accent):
    bob = math.sin(frame * 0.22) * 12 * scale

    cx = int(cx)
    cy = int(cy + bob)

    head = int(65 * scale)
    body = int(110 * scale)

    # Soft shadow
    draw.ellipse(
        (
            cx - body,
            cy + head + body - 10,
            cx + body,
            cy + head + body + 30
        ),
        fill=(0, 0, 0, 75)
    )

    # Body
    draw.rounded_rectangle(
        (
            cx - body // 2,
            cy + head,
            cx + body // 2,
            cy + head + body
        ),
        radius=int(35 * scale),
        fill=accent,
        outline=(255, 255, 255),
        width=max(2, int(4 * scale))
    )

    # Head
    draw.ellipse(
        (
            cx - head,
            cy - head,
            cx + head,
            cy + head
        ),
        fill=(255, 205, 155),
        outline=(255, 255, 255),
        width=max(2, int(4 * scale))
    )

    # Eyes
    eye_y = cy - 5 * scale
    eye_offset = 22 * scale

    draw.ellipse(
        (
            cx - eye_offset - 5 * scale,
            eye_y - 5 * scale,
            cx - eye_offset + 5 * scale,
            eye_y + 5 * scale
        ),
        fill=(15, 20, 35)
    )

    draw.ellipse(
        (
            cx + eye_offset - 5 * scale,
            eye_y - 5 * scale,
            cx + eye_offset + 5 * scale,
            eye_y + 5 * scale
        ),
        fill=(15, 20, 35)
    )

    # Mouth animation
    mouth_open = abs(math.sin(frame * 0.35))

    draw.arc(
        (
            cx - 20 * scale,
            cy + 8 * scale,
            cx + 20 * scale,
            cy + (22 + 18 * mouth_open) * scale
        ),
        0,
        180,
        fill=(100, 20, 25),
        width=max(2, int(4 * scale))
    )

    # Moving arms
    arm_angle = math.sin(frame * 0.18) * 25

    draw.line(
        (
            cx - body // 2,
            cy + head + 20 * scale,
            cx - body - 30 * scale,
            cy + head + 70 * scale + arm_angle
        ),
        fill=(255, 205, 155),
        width=max(7, int(17 * scale))
    )

    draw.line(
        (
            cx + body // 2,
            cy + head + 20 * scale,
            cx + body + 30 * scale,
            cy + head + 70 * scale - arm_angle
        ),
        fill=(255, 205, 155),
        width=max(7, int(17 * scale))
    )


def draw_ghost(draw, cx, cy, scale, frame):
    bob = math.sin(frame * 0.15) * 15 * scale

    cx = int(cx)
    cy = int(cy + bob)

    radius = int(105 * scale)

    draw.ellipse(
        (
            cx - radius,
            cy - radius,
            cx + radius,
            cy + radius
        ),
        fill=(225, 240, 255, 245),
        outline=(120, 190, 255, 255),
        width=max(3, int(5 * scale))
    )

    draw.rectangle(
        (
            cx - radius,
            cy,
            cx + radius,
            cy + radius
        ),
        fill=(225, 240, 255, 245)
    )

    for i in range(5):
        x = cx - radius + i * radius // 2

        wave = math.sin(
            frame * 0.2 + i
        ) * 12 * scale

        draw.ellipse(
            (
                x - 18 * scale,
                cy + radius - 15 * scale + wave,
                x + 18 * scale,
                cy + radius + 25 * scale + wave
            ),
            fill=(225, 240, 255, 245)
        )

    eye = int(17 * scale)

    draw.ellipse(
        (
            cx - 45 * scale - eye,
            cy - 15 * scale - eye,
            cx - 45 * scale + eye,
            cy - 15 * scale + eye
        ),
        fill=(15, 20, 40)
    )

    draw.ellipse(
        (
            cx + 45 * scale - eye,
            cy - 15 * scale - eye,
            cx + 45 * scale + eye,
            cy - 15 * scale + eye
        ),
        fill=(15, 20, 40)
    )

    draw.ellipse(
        (
            cx - 20 * scale,
            cy + 30 * scale,
            cx + 20 * scale,
            cy + 70 * scale
        ),
        fill=(35, 20, 45)
    )


def draw_robot(draw, cx, cy, scale, frame, accent):
    bob = math.sin(frame * 0.2) * 10 * scale

    cx = int(cx)
    cy = int(cy + bob)

    size = int(110 * scale)

    # Shadow
    draw.ellipse(
        (
            cx - size,
            cy + size * 2,
            cx + size,
            cy + size * 2 + 25 * scale
        ),
        fill=(0, 0, 0, 80)
    )

    # Body
    draw.rounded_rectangle(
        (
            cx - size,
            cy,
            cx + size,
            cy + size * 2,
        ),
        radius=int(35 * scale),
        fill=(205, 220, 240),
        outline=accent,
        width=max(3, int(7 * scale))
    )

    # Head
    draw.rounded_rectangle(
        (
            cx - size * 0.85,
            cy - size * 1.4,
            cx + size * 0.85,
            cy + size * 0.2
        ),
        radius=int(35 * scale),
        fill=(235, 245, 255),
        outline=accent,
        width=max(3, int(7 * scale))
    )

    # Eyes
    eye = int(18 * scale)

    for offset in (-40, 40):
        draw.ellipse(
            (
                cx + offset * scale - eye,
                cy - 55 * scale - eye,
                cx + offset * scale + eye,
                cy - 55 * scale + eye
            ),
            fill=(20, 35, 60)
        )

    # Chest light
    pulse = int(
        150 + 100 * abs(math.sin(frame * 0.2))
    )

    draw.ellipse(
        (
            cx - 25 * scale,
            cy + 75 * scale,
            cx + 25 * scale,
            cy + 125 * scale
        ),
        fill=(*accent, pulse)
    )


def draw_planet(draw, cx, cy, scale, frame, accent):
    radius = int(120 * scale)

    draw.ellipse(
        (
            cx - radius,
            cy - radius,
            cx + radius,
            cy + radius
        ),
        fill=(55, 110, 210),
        outline=(190, 220, 255),
        width=5
    )

    draw.arc(
        (
            cx - radius * 1.7,
            cy - radius * 0.55,
            cx + radius * 1.7,
            cy + radius * 0.55
        ),
        0,
        360,
        fill=accent,
        width=max(5, int(15 * scale))
    )

    orbit = frame * 0.09

    px = cx + math.cos(orbit) * radius * 1.6
    py = cy + math.sin(orbit) * radius * 0.55

    draw.ellipse(
        (
            px - 15 * scale,
            py - 15 * scale,
            px + 15 * scale,
            py + 15 * scale
        ),
        fill=(255, 220, 130)
    )


def draw_visual_character(
    draw,
    width,
    height,
    style,
    frame,
    accent
):
    cx = width // 2
    cy = height // 2 + height // 10

    scale = min(width, height) / 700

    if style == "horror":
        draw_ghost(
            draw,
            cx,
            cy,
            scale,
            frame
        )

    elif style == "science":
        draw_planet(
            draw,
            cx,
            cy,
            scale,
            frame,
            accent
        )

    elif style == "education":
        draw_robot(
            draw,
            cx,
            cy,
            scale,
            frame,
            accent
        )

    elif style == "funny":
        draw_cartoon_person(
            draw,
            cx,
            cy,
            scale,
            frame,
            accent
        )

    elif style == "documentary":
        draw_cartoon_person(
            draw,
            cx,
            cy,
            scale * 0.8,
            frame,
            accent
        )

    else:
        draw_cartoon_person(
            draw,
            cx,
            cy,
            scale,
            frame,
            accent
        )


def render_frame(
    output_path,
    video,
    scene,
    index,
    total,
    frame,
    width,
    height
):
    style = category_type(video)

    image, accent = create_background(
        width,
        height,
        style,
        index
    )

    image = image.convert("RGBA")
    draw = ImageDraw.Draw(image, "RGBA")

    draw_particles(
        draw,
        width,
        height,
        frame,
        accent
    )

    # Animated background rings for depth
    pulse = 1 + 0.08 * math.sin(frame * 0.12)

    radius = int(min(width, height) * 0.30 * pulse)

    cx = width // 2
    cy = height // 2 + height // 10

    draw.ellipse(
        (
            cx - radius,
            cy - radius,
            cx + radius,
            cy + radius
        ),
        outline=(*accent, 100),
        width=5
    )

    draw.ellipse(
        (
            cx - radius * 0.78,
            cy - radius * 0.78,
            cx + radius * 0.78,
            cy + radius * 0.78
        ),
        outline=(*accent, 55),
        width=3
    )

    draw_visual_character(
        draw,
        width,
        height,
        style,
        frame,
        accent
    )

    margin = int(width * 0.075)

    # Top category label
    label_font = font(
        max(18, width // 34),
        True
    )

    label = safe_text(
        video.get("category", "ANIMATION").upper(),
        30
    )

    draw.rounded_rectangle(
        (
            margin,
            int(height * 0.055),
            width - margin,
            int(height * 0.055) + height // 15
        ),
        radius=20,
        fill=(*accent, 65),
        outline=(*accent, 230),
        width=3
    )

    draw.text(
        (
            margin + 18,
            int(height * 0.055) + 12
        ),
        label,
        font=label_font,
        fill=(255, 255, 255)
    )

    # Scene title
    title = safe_text(
        scene.get("on_screen_text")
        or scene.get("visual")
        or video.get("title"),
        100
    )

    title_font = font(
        max(25, width // 25),
        True
    )

    lines = wrap(
        draw,
        title,
        title_font,
        width - margin * 2
    )[:3]

    y = int(height * 0.17)

    for line in lines:
        box = draw.textbbox(
            (0, 0),
            line,
            font=title_font
        )

        text_width = box[2] - box[0]

        draw.text(
            (
                (width - text_width) // 2,
                y
            ),
            line,
            font=title_font,
            fill=(255, 255, 255),
            stroke_width=3,
            stroke_fill=(0, 0, 0)
        )

        y += title_font.size + 12

    # Animated bottom scene panel
    panel_top = int(height * 0.78)

    draw.rounded_rectangle(
        (
            margin,
            panel_top,
            width - margin,
            height - int(height * 0.06)
        ),
        radius=25,
        fill=(0, 0, 0, 170),
        outline=(*accent, 180),
        width=3
    )

    description = safe_text(
        scene.get("visual", ""),
        180
    )

    body_font = font(
        max(18, width // 39)
    )

    body_lines = wrap(
        draw,
        description,
        body_font,
        width - margin * 2 - 35
    )[:4]

    text_y = panel_top + 20

    for line in body_lines:
        draw.text(
            (margin + 18, text_y),
            line,
            font=body_font,
            fill=(245, 248, 255)
        )

        text_y += body_font.size + 8

    # Progress line
    progress = (
        (index + (frame / max(1, ANIMATION_FPS * 5)))
        / total
    )

    draw.rounded_rectangle(
        (
            margin,
            height - 18,
            width - margin,
            height - 10
        ),
        radius=5,
        fill=(80, 80, 90)
    )

    draw.rounded_rectangle(
        (
            margin,
            height - 18,
            margin + int(
                (width - 2 * margin)
                * min(1, progress)
            ),
            height - 10
        ),
        radius=5,
        fill=(*accent, 255)
    )

    image.convert("RGB").save(
        output_path,
        quality=88
    )


def make_vtt_time(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    rest = seconds % 60

    return (
        f"{hours:02d}:{minutes:02d}:"
        f"{rest:06.3f}"
    )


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
                    "Voice:",
                    voice,
                    "attempt:",
                    attempt
                )

                communicate = edge_tts.Communicate(
                    text=script,
                    voice=voice,
                    rate="+2%"
                )

                with open(audio_path, "wb") as audio:

                    async for chunk in communicate.stream():

                        if chunk["type"] == "audio":
                            audio.write(chunk["data"])

                        elif chunk["type"] == "WordBoundary":

                            start = (
                                chunk["offset"]
                                / 10_000_000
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
                        "Empty voice file"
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
                                x[2] for x in group
                            )
                        )

                        file.write(
                            f"{make_vtt_time(group[0][0])} --> "
                            f"{make_vtt_time(group[-1][1])}\n"
                        )

                        file.write(
                            caption + "\n\n"
                        )

                return

            except Exception as error:

                last_error = error

                audio_path.unlink(missing_ok=True)
                vtt_path.unlink(missing_ok=True)

                print("Voice error:", str(error)[:250])

                await asyncio.sleep(
                    2 ** attempt
                )

    raise RuntimeError(
        "All TTS attempts failed: " + str(last_error)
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


def create_music(path, duration, style):
    if style == "horror":
        expression = (
            "0.045*sin(2*PI*55*t)"
            "+0.025*sin(2*PI*82*t)"
            "+0.012*sin(2*PI*110*t)"
        )

    elif style == "funny":
        expression = (
            "0.025*sin(2*PI*330*t)"
            "+0.018*sin(2*PI*440*t)"
            "+0.012*sin(2*PI*550*t)"
        )

    elif style == "science":
        expression = (
            "0.025*sin(2*PI*196*t)"
            "+0.018*sin(2*PI*293.66*t)"
            "+0.015*sin(2*PI*392*t)"
        )

    else:
        expression = (
            "0.025*sin(2*PI*196*t)"
            "+0.018*sin(2*PI*246.94*t)"
            "+0.014*sin(2*PI*293.66*t)"
        )

    run([
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i",
        f"aevalsrc={expression}:s=44100:d={duration}",
        "-af",
        "lowpass=f=1500,"
        "afade=t=in:st=0:d=2,"
        f"afade=t=out:st={max(0, duration - 3)}:d=3",
        "-c:a", "pcm_s16le",
        str(path)
    ])


def create_effect(path, cue):
    cue = str(cue).lower()

    if any(x in cue for x in (
        "horror", "scary", "suspense", "ghost", "wind"
    )):
        source = (
            "anoisesrc=color=pink:duration=0.65:sample_rate=44100"
        )

        filters = (
            "highpass=f=80,lowpass=f=900,"
            "afade=t=in:st=0:d=0.05,"
            "afade=t=out:st=0.15:d=0.5,volume=0.8"
        )

    elif any(x in cue for x in (
        "funny", "comic", "pop", "boing"
    )):
        source = (
            "sine=frequency=620:duration=0.45:sample_rate=44100"
        )

        filters = (
            "afade=t=in:st=0:d=0.02,"
            "afade=t=out:st=0.15:d=0.3,volume=0.7"
        )

    elif any(x in cue for x in (
        "impact", "hit", "boom", "explosion"
    )):
        source = (
            "anoisesrc=color=white:duration=0.45:sample_rate=44100"
        )

        filters = (
            "lowpass=f=1800,"
            "afade=t=out:st=0.04:d=0.4,volume=0.8"
        )

    else:
        source = (
            "anoisesrc=color=pink:duration=0.5:sample_rate=44100"
        )

        filters = (
            "highpass=f=500,lowpass=f=5000,"
            "afade=t=in:st=0:d=0.04,"
            "afade=t=out:st=0.12:d=0.38,volume=0.55"
        )

    run([
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", source,
        "-af", filters,
        "-c:a", "pcm_s16le",
        str(path)
    ])


def make_scene_clip(
    video,
    scene,
    index,
    total,
    duration,
    width,
    height,
    temp
):
    frames_dir = temp / f"frames_{index}"
    frames_dir.mkdir()

    frame_count = max(
        8,
        int(math.ceil(duration * ANIMATION_FPS))
    )

    for frame in range(frame_count):

        path = frames_dir / (
            f"frame_{frame:05d}.jpg"
        )

        render_frame(
            path,
            video,
            scene,
            index,
            total,
            frame,
            width,
            height
        )

    clip_path = temp / f"scene_{index}.mp4"

    run([
        "ffmpeg", "-y",
        "-framerate", str(ANIMATION_FPS),
        "-i", str(frames_dir / "frame_%05d.jpg"),
        "-vf", f"fps={FPS},format=yuv420p",
        "-t", str(duration),
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "22",
        "-pix_fmt", "yuv420p",
        str(clip_path)
    ])

    return clip_path


def concatenate(clips, concat_file, output):
    with open(
        concat_file,
        "w",
        encoding="utf-8"
    ) as file:

        for clip in clips:
            safe = str(
                clip.resolve()
            ).replace("'", "'\\''")

            file.write(
                f"file '{safe}'\n"
            )

    run([
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "21",
        "-pix_fmt", "yuv420p",
        str(output)
    ])


def mix_final(
    visual,
    voice,
    music,
    effects,
    offsets,
    vtt,
    output,
    is_short
):
    inputs = [
        "-i", str(visual),
        "-i", str(voice),
        "-i", str(music)
    ]

    for effect in effects:
        inputs += ["-i", str(effect)]

    filters = [
        "[1:a]volume=1.0[voice]",
        "[2:a]volume=0.13[music]"
    ]

    audio_labels = [
        "[voice]",
        "[music]"
    ]

    for i, offset in enumerate(offsets):
        input_index = i + 3

        filters.append(
            f"[{input_index}:a]"
            f"adelay={int(offset * 1000)}|"
            f"{int(offset * 1000)},"
            "volume=0.65[sfx"
            + str(i)
            + "]"
        )

        audio_labels.append(
            "[sfx" + str(i) + "]"
        )

    filters.append(
        "".join(audio_labels)
        + f"amix=inputs={len(audio_labels)}:"
        "duration=first:dropout_transition=2,"
        "alimiter=limit=0.95[a]"
    )

    subtitle_path = str(
        vtt.resolve()
    ).replace("\\", "\\\\").replace(":", "\\:")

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
        "MarginV=100'"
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
        "-crf", "21",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(output)
    ])


def render_video(video, date, number):
    is_short = video.get("type") == "short"

    width, height = (
        SHORT_SIZE if is_short else LONG_SIZE
    )

    title = video.get("title", "AI Video")
    script = video.get("script", "").strip()

    scenes = video.get("scene_plan", [])

    if not scenes:
        raise ValueError(
            "Missing scene_plan. Run the updated agent.py first."
        )

    if len(script.split()) < 20:
        raise ValueError("Script is too short")

    if len(scenes) < 4:
        raise ValueError("At least 4 scenes are required")

    folder = OUTPUT / date
    folder.mkdir(parents=True, exist_ok=True)

    kind = "short" if is_short else "long"

    final_path = folder / f"{kind}_{number}.mp4"

    print("--------------------------------")
    print("VIDEO:", title)
    print("STYLE:", video.get("visual_style"))
    print("CATEGORY:", video.get("category"))
    print("SCENES:", len(scenes))
    print("--------------------------------")

    with tempfile.TemporaryDirectory() as temporary:
        temp = Path(temporary)

        voice = temp / "voice.mp3"
        captions = temp / "captions.vtt"
        music = temp / "music.wav"
        concat_file = temp / "scenes.txt"
        visual = temp / "visual.mp4"

        asyncio.run(
            create_voice(
                script,
                voice,
                captions
            )
        )

        duration = get_duration(voice)

        # Allocate scene durations by narration word count.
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

        durations = [
            duration * weight / total_weight
            for weight in weights
        ]

        style = category_type(video)

        create_music(
            music,
            duration,
            style
        )

        clips = []
        effects = []
        offsets = []

        current_time = 0.0

        for index, scene in enumerate(
            scenes,
            start=1
        ):
            scene_duration = durations[index - 1]

            print(
                f"Rendering animated scene {index}/{len(scenes)}"
            )

            clip = make_scene_clip(
                video,
                scene,
                index,
                len(scenes),
                scene_duration,
                width,
                height,
                temp
            )

            clips.append(clip)

            effect = temp / f"effect_{index}.wav"

            create_effect(
                effect,
                scene.get("sound_effect", "whoosh")
            )

            effects.append(effect)
            offsets.append(current_time)

            current_time += scene_duration

        concatenate(
            clips,
            concat_file,
            visual
        )

        mix_final(
            visual,
            voice,
            music,
            effects,
            offsets,
            captions,
            final_path,
            is_short
        )

    print("CREATED:", final_path)
    print("DURATION:", round(duration, 1), "seconds")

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
            "Missing today's AI content: "
            + str(content_file)
        )

    with open(
        content_file,
        "r",
        encoding="utf-8"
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
            "Expected exactly two Shorts and one Long"
        )

    print("================================")
    print("UNIVERSAL ANIMATION ENGINE")
    print("================================")

    print("Primary voice:", VOICE)
    print("Backup voice:", BACKUP_VOICE)

    for index, video in enumerate(shorts, start=1):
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
