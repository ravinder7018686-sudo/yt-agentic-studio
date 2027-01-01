"""Build the review package: records, SEO, credits and a measured quality report.

Nothing here uploads or publishes. Every video is left PENDING_APPROVAL.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image

from common import run_date, video_names

ROOT = Path(__file__).resolve().parent


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def ffmpeg_log(path, *args):
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), *args, "-f", "null", "-"],
        capture_output=True, text=True, timeout=1800,
    )
    return result.returncode, result.stderr


def check_video(path, is_short):
    problems, warnings, facts = [], [], {}
    if not path.is_file():
        return {"passed": False, "problems": ["file missing"]}

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    info = json.loads(probe.stdout or "{}")
    streams = {s.get("codec_type"): s for s in info.get("streams", [])}
    video, audio = streams.get("video"), streams.get("audio")

    if not video or not audio:
        return {"passed": False, "problems": ["video or audio stream missing"]}

    expected = (1080, 1920) if is_short else (1920, 1080)
    facts.update(
        width=video.get("width"), height=video.get("height"),
        duration_seconds=round(float(info["format"].get("duration", 0)), 2),
        audio_sample_rate=audio.get("sample_rate"),
    )
    if (facts["width"], facts["height"]) != expected:
        problems.append(f"resolution is not {expected[0]}x{expected[1]}")

    if is_short and not 15 <= facts["duration_seconds"] <= 180:
        problems.append("Short must be 15-180 seconds")
    if not is_short and facts["duration_seconds"] < 120:
        problems.append("Long video is shorter than 120 seconds")

    code, log = ffmpeg_log(
        path,
        "-vf", "blackdetect=d=1:pix_th=0.05,freezedetect=n=0.001:d=5",
        "-af", "ebur128=peak=true",
    )
    if code != 0:
        problems.append("file does not decode completely")
    if "black_start" in log:
        warnings.append("black section longer than 1 second")
    if "freeze_start" in log:
        warnings.append("frozen picture longer than 5 seconds")

    summary = log[log.rfind("Summary:"):]
    loudness = re.search(r"I:\s*(-?[\d.]+) LUFS", summary)
    peak = re.search(r"Peak:\s*(-?[\d.]+|-inf) dBFS", summary)
    if loudness:
        facts["integrated_lufs"] = float(loudness.group(1))
        if not -22 <= facts["integrated_lufs"] <= -10:
            problems.append("loudness outside -22 to -10 LUFS")
    else:
        problems.append("loudness could not be measured")
    if peak and peak.group(1) != "-inf":
        facts["true_peak_dbfs"] = float(peak.group(1))
        if facts["true_peak_dbfs"] > 0:
            problems.append("audio clips (true peak above 0 dBFS)")

    return {"passed": not problems, "problems": problems, "warnings": warnings, **facts}


def check_thumbnail(path, is_short):
    expected = (1080, 1920) if is_short else (1280, 720)
    try:
        with Image.open(path) as image:
            size = image.size
            image.verify()
    except Exception as error:
        return {"passed": False, "problems": [str(error)[:200]]}
    problems = [] if size == expected else [f"size {size} is not {expected}"]
    return {"passed": not problems, "problems": problems, "size": list(size)}


def timestamp(seconds):
    return f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"


def chapters(video):
    """YouTube needs 00:00 first, at least 3 chapters, each 10 s or longer."""
    titles = video.get("chapter_titles") or []
    lengths = video.get("scene_seconds") or []
    if video.get("type") != "long" or len(titles) != len(lengths):
        return []
    marks, start = [], 0.0
    for title, length in zip(titles, lengths):
        if not marks or start - marks[-1][0] >= 10:
            marks.append((start, str(title)))
        start += length
    if len(marks) > 1 and start - marks[-1][0] < 10:
        marks.pop()
    return [f"{timestamp(t)} {name}" for t, name in marks] if len(marks) >= 3 else []


def attribution_lines(credits):
    lines = []
    for item in credits:
        if str(item.get("license", "")).lower().startswith(("cc by", "cc-by")):
            line = (f"{item.get('title')} by {item.get('creator')} "
                    f"({item.get('license')}: {item.get('license_url')}) {item.get('source')}")
            if line not in lines:
                lines.append(line)
    return lines


def collect_credits(records, names_by_number):
    credits = list(read_json(records / "audio_credits.json", []))
    for item in read_json(records / "stock_credits.json", []):
        credits.append(dict(
            item, kind="stock_video",
            video=names_by_number.get(item.get("video_number")),
            source=item.get("source_page"),
        ))
    return credits


def build(date):
    records = ROOT / "output" / date
    media = ROOT / "videos" / date
    records.mkdir(parents=True, exist_ok=True)
    media.mkdir(parents=True, exist_ok=True)

    content = read_json(ROOT / "output" / f"content_{date}.json", None)
    if not content:
        raise FileNotFoundError(f"No content file for {date}")

    videos = content["videos"]
    ordered = dict(video_names(videos))
    # stock_footage numbers videos by their position in the content file
    names_by_number = {
        videos.index(video) + 1: name for name, video in ordered.items()
    }
    credits = collect_credits(records, names_by_number)

    seo, quality = {}, {}
    for name, video in ordered.items():
        is_short = name.startswith("short")
        own = [c for c in credits if c.get("video") == name]
        credit_lines = attribution_lines(own)
        marks = chapters(video)
        hashtags = ["#" + str(t).lstrip("#") for t in video.get("hashtags", [])]
        description = "\n\n".join(filter(None, [
            video.get("description", ""),
            "\n".join(marks),
            "Credits:\n" + "\n".join(credit_lines) if credit_lines else "",
            " ".join(hashtags),
        ]))
        seo[name] = {
            "title": video.get("title"),
            "title_options": video.get("title_options", []),
            "description": description,
            "keywords": video.get("keywords", []),
            "tags": video.get("tags", []),
            "hashtags": hashtags,
            "search_intent": video.get("search_intent"),
            "target_audience": video.get("target_audience"),
            "category": video.get("youtube_category"),
            "language": video.get("language"),
            "chapters": marks,
            "pinned_comment": video.get("pinned_comment"),
            "thumbnail_text": video.get("thumbnail_text"),
            "disclosure": video.get("disclosure"),
        }

        result = {
            "video": check_video(media / f"{name}.mp4", is_short),
            "thumbnail": check_thumbnail(media / f"thumbnail_{name}.jpg", is_short),
        }
        missing = [
            c.get("source") for c in own
            if not c.get("license")
            or (str(c.get("license", "")).lower().startswith(("cc by", "cc-by"))
                and not (c.get("creator") and c.get("license_url")))
        ]
        result["licensing"] = {
            "passed": bool(own) and not missing,
            "assets_recorded": len(own),
            "incomplete": missing,
        }
        result["claims_to_verify"] = video.get("claims_to_verify", [])
        result["passed"] = all(
            result[k]["passed"] for k in ("video", "thumbnail", "licensing")
        )
        quality[name] = result

    report = {
        "date": date,
        "passed": bool(quality) and all(item["passed"] for item in quality.values()),
        "needs_human_review": [
            "facts listed in claims_to_verify (not checked automatically)",
            "visuals match the narration",
            "no unwanted text or watermarks in footage",
            "thumbnail text is readable",
            "altered/synthetic content disclosure in YouTube Studio",
        ],
        "videos": quality,
    }

    write_json(records / "research.json",
               read_json(ROOT / "output" / f"trend_research_{date}.json", {}))
    write_json(records / "scripts.json", content)
    write_json(records / "seo.json", seo)
    write_json(records / "credits.json", credits)
    write_json(records / "quality_report.json", report)
    write_json(media / "metadata.json",
               {"date": date, "status": "PENDING_APPROVAL", "videos": seo})
    return report


if __name__ == "__main__":
    outcome = build(run_date())
    for video_name, item in outcome["videos"].items():
        problems = sum((item[k].get("problems", []) for k in ("video", "thumbnail")), [])
        if not item["licensing"]["passed"]:
            problems.append("licensing records incomplete")
        print(video_name, "PASS" if item["passed"] else "FAIL", "; ".join(problems))
        for warning in item["video"].get("warnings", []):
            print("  WARNING, check by eye:", warning)
    sys.exit(0 if outcome["passed"] else 1)
