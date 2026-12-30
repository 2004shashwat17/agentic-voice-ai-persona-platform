
import sys

import numpy as np
import soundfile as sf
from kokoro import KPipeline


def main():
    if len(sys.argv) != 5:
        raise ValueError(
            "Usage: generate_speech.py <text> <voice> <speed> <output_path>"
        )

    text = sys.argv[1]
    voice = sys.argv[2]
    speed = float(sys.argv[3])
    output_path = sys.argv[4]

    # Automatically select language based on voice prefix.
    language_code = voice[0]

    pipeline = KPipeline(lang_code=language_code)

    generator = pipeline(
        text,
        voice=voice,
        speed=speed,
    )

    audio_chunks = []

    for _, _, audio in generator:
        audio_chunks.append(audio)

    if not audio_chunks:
        raise RuntimeError("Kokoro did not generate any audio")

    audio = np.concatenate(audio_chunks)

    sf.write(output_path, audio, 24000)


if __name__ == "__main__":
    main()
