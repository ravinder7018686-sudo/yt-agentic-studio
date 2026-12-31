import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "output"

REQUIRED_FILES = [
    "agent.py",
    "render_videos.py",
    "trend_research.py",
    "stock_footage.py",
    "audio_assets.py",
    "create_thumbnails.py",
    "package.json",
    "package-lock.json",
    "requirements.txt",
    "src/index.jsx",
]


def check_project_files():
    missing = [
        name for name in REQUIRED_FILES
        if not (ROOT / name).is_file()
    ]

    if missing:
        raise AssertionError(
            "Missing project files: " + ", ".join(missing)
        )


def check_requirements():
    requirements = ROOT / "requirements.txt"
    lines = [
        line.strip()
        for line in requirements.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip() and not line.startswith("#")
    ]

    if not lines:
        raise AssertionError("requirements.txt is empty")

    for line in lines:
        if "==" not in line:
            raise AssertionError(
                f"Dependency is not pinned exactly: {line}"
            )


def check_package_lock():
    package = json.loads(
        (ROOT / "package.json").read_text(encoding="utf-8")
    )

    lock = json.loads(
        (ROOT / "package-lock.json").read_text(encoding="utf-8")
    )

    if lock.get("name") != package.get("name"):
        raise AssertionError("package-lock name mismatch")

    if lock.get("packages", {}).get("", {}).get("dependencies") != package.get("dependencies"):
        raise AssertionError("package-lock dependencies mismatch")


def check_content_files():
    if not OUTPUT.exists():
        print("SKIP: output folder does not exist yet")
        return

    files = sorted(OUTPUT.glob("content_*.json"))

    if not files:
        print("SKIP: no generated content JSON yet")
        return

    for path in files:
        try:
            data = json.loads(
                path.read_text(encoding="utf-8")
            )
        except Exception as error:
            raise AssertionError(
                f"Invalid JSON in {path.name}: {error}"
            )

        if not isinstance(data, (dict, list)):
            raise AssertionError(
                f"Unexpected content format: {path.name}"
            )

        print(f"PASS: Valid JSON: {path.name}")


def main():
    checks = [
        check_project_files,
        check_requirements,
        check_package_lock,
        check_content_files,
    ]

    for check in checks:
        check()
        print(f"PASS: {check.__name__}")

    print("ALL PIPELINE TESTS PASSED")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"TEST FAILED: {error}", file=sys.stderr)
        sys.exit(1)
