import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np


TTS_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "generate_speech.py"


def synthesize_speech(text: str, voice: str = "af_heart", speed: float = 1.0) -> bytes:
    if not text.strip():
        raise ValueError("Text cannot be empty")

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
        output_path = temp_file.name

    try:
        try:
            subprocess.run(
                [
                    sys.executable,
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