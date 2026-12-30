import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from app.agent.language import Language, validate_roman_script


TTS_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "generate_speech.py"
logger = logging.getLogger(__name__)

KOKORO_LANGUAGE_NAMES = {
    "a": "American English",
    "b": "British English",
    "e": "Spanish",
    "f": "French",
    "h": "Hindi",
    "i": "Italian",
    "j": "Japanese",
    "p": "Brazilian Portuguese",
    "z": "Mandarin Chinese",
}

TTS_VOICES: dict[Language, tuple[str, str]] = {
    "english": ("af_heart", "a"),
    "hindi": ("hf_alpha", "h"),
    "hinglish": ("hf_alpha", "h"),
}


def select_tts_voice(language: Language) -> tuple[str, str]:
    return TTS_VOICES[language]


def language_code_for_voice(voice: str) -> str:
    language_code = voice[:1]
    if language_code not in KOKORO_LANGUAGE_NAMES:
        raise ValueError(f"Unsupported Kokoro voice language prefix: {voice!r}")
    return language_code


def synthesize_speech(
    text: str,
    voice: str = "af_heart",
    speed: float = 1.0,
    language_code: str | None = None,
    language: Language | None = None,
) -> bytes:
    text = validate_roman_script(text)
    selected_language_code = language_code or language_code_for_voice(voice)
    if selected_language_code not in KOKORO_LANGUAGE_NAMES:
        raise ValueError(
            f"Unsupported Kokoro language code: {selected_language_code!r}"
        )
    if language_code_for_voice(voice) != selected_language_code:
        raise ValueError(
            f"Kokoro voice {voice!r} does not match language "
            f"{selected_language_code!r}."
        )

    logger.info(
        "TTS selected voice_id=%s language_code=%s language=%s content_language=%s",
        voice,
        selected_language_code,
        KOKORO_LANGUAGE_NAMES[selected_language_code],
        language,
    )

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
        output_path = temp_file.name

    try:
        try:
            command = [
                sys.executable,
                str(TTS_SCRIPT),
                text,
                voice,
            ]
            if language is not None:
                command.append(language)
            command.extend([str(speed), output_path])

            subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as exc:
            output = exc.stderr or exc.stdout or ""
            details = next(
                (line.strip() for line in reversed(output.splitlines()) if line.strip()),
                f"Speech generator exited with status {exc.returncode}",
            )
            raise RuntimeError(f"Speech generation failed: {details}") from exc

        with open(output_path, "rb") as audio_file:
            return audio_file.read()

    finally:
        if os.path.exists(output_path):
            os.remove(output_path)