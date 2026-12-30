import os
import re
import json
import time
import base64
import wave
import urllib.request
import urllib.error
from pathlib import Path

MODEL = os.getenv(
    "GEMINI_TTS_MODEL",
    "gemini-2.5-flash-preview-tts"
)

VOICE = os.getenv(
    "GEMINI_TTS_VOICE",
    "Kore"
)

SAMPLE_RATE = 24000
MAX_CHARS = 2800


def split_text(text):
    text = re.sub(r"\s+", " ", str(text)).strip()

    sentences = re.split(
        r"(?<=[.!?।])\s+",
        text
    )

    chunks = []
    current = ""

    for sentence in sentences:
        sentence = sentence.strip()

        if not sentence:
            continue

        if len(sentence) > MAX_CHARS:
            words = sentence.split()

            for word in words:
                if len(current) + len(word) + 1 > MAX_CHARS:
                    if current:
                        chunks.append(current)
                    current = word
                else:
                    current = (
                        current + " " + word
                    ).strip()

            continue

        candidate = (
            current + " " + sentence
        ).strip()

        if len(candidate) > MAX_CHARS:
            if current:
                chunks.append(current)
            current = sentence
        else:
            current = candidate

    if current:
        chunks.append(current)

    return chunks


def synthesize_chunk(text, api_key):
    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{MODEL}:generateContent"
    )

    instruction = (
        "Speak the following exactly as written. "
        "Use a natural, warm, confident Indian Hindi "
        "narrator voice. Sound like a real documentary "
        "presenter, not a robot. Use natural pauses, "
        "human rhythm, expressive emphasis and clear "
        "Hindi pronunciation. Keep the delivery smooth "
        "and conversational. Do not add or omit words. "
        "Transcript: "
        + text
    )

    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": instruction
                    }
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": VOICE
                    }
                }
            }
        }
    }

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key
        },
        method="POST"
    )

    last_error = None

    for attempt in range(3):
        try:
            with urllib.request.urlopen(
                request,
                timeout=240
            ) as response:
                result = json.loads(
                    response.read().decode("utf-8")
                )

            parts = (
                result.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [])
            )

            for part in parts:
                audio = part.get("inlineData") or {}

                if audio.get("data"):
                    pcm = base64.b64decode(
                        audio["data"]
                    )

                    if not pcm:
                        raise RuntimeError(
                            "Gemini returned empty audio"
                        )

                    if pcm.startswith(b"RIFF"):
                        raise RuntimeError(
                            "Unexpected WAV response; "
                            "expected raw PCM"
                        )

                    return pcm

            raise RuntimeError(
                "Gemini TTS response contained no audio"
            )

        except urllib.error.HTTPError as error:
            detail = error.read().decode(
                "utf-8",
                errors="replace"
            )

            last_error = RuntimeError(
                f"Gemini TTS HTTP {error.code}: "
                + detail[:1000]
            )

            if error.code not in (429, 500, 502, 503, 504):
                raise last_error

        except Exception as error:
            last_error = error

        if attempt < 2:
            time.sleep(2 ** (attempt + 1))

    raise RuntimeError(
        "Gemini TTS failed after retries: "
        + str(last_error)
    )


async def create_voice(script, audio_path, vtt_path):
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY secret is missing"
        )

    chunks = split_text(script)

    if not chunks:
        raise ValueError(
            "Narration script is empty"
        )

    print("Gemini TTS model:", MODEL)
    print("Gemini TTS voice:", VOICE)
    print("Narration chunks:", len(chunks))

    audio_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    all_pcm = bytearray()

    for index, chunk in enumerate(chunks, start=1):
        print(
            f"Generating Gemini voice "
            f"{index}/{len(chunks)}"
        )

        pcm = synthesize_chunk(
            chunk,
            api_key
        )

        all_pcm.extend(pcm)

    if len(all_pcm) < 10000:
        raise RuntimeError(
            "Gemini voice output is too small"
        )

    with wave.open(str(audio_path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(bytes(all_pcm))

    # Keep an empty VTT file for compatibility.
    # Subtitles will not be burned into the final video.
    Path(vtt_path).write_text(
        "WEBVTT\n",
        encoding="utf-8"
    )

    print(
        "Gemini voice created successfully:",
        audio_path
    )
