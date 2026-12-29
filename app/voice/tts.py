import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np


TTS_PYTHON = Path(__file__).resolve().parents[2] / ".venv-tts" / "bin" / "python"
TTS_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "generate_speech.py"


def synthesize_speech(text: str, voice: str = "af_heart", speed: float = 1.0) -> bytes:
    if not text.strip():
        raise ValueError("Text cannot be empty")

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
        output_path = temp_file.name

    try:
        subprocess.run(
            [
                str(TTS_PYTHON),
                str(TTS_SCRIPT),
                text,
                voice,
                str(speed),
                output_path,
            ],
            check=True,
            capture_output=True,
            text=True,
        )

        with open(output_path, "rb") as audio_file:
            return audio_file.read()

    finally:
        if os.path.exists(output_path):
            os.remove(output_path)