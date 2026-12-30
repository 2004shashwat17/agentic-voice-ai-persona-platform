
import logging
import re
import sys

import numpy as np
import soundfile as sf
from kokoro import KPipeline


logger = logging.getLogger(__name__)
LANGUAGE_NAMES = {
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
ENGLISH_WORDS = {
    "advanced",
    "analytics",
    "basis",
    "business",
    "commitment",
    "commitments",
    "delivery",
    "deliveries",
    "demo",
    "drop",
    "dropproof",
    "driver",
    "drivers",
    "fixed",
    "fleet",
    "long-term",
    "management",
    "monthly",
    "no",
    "office",
    "optimization",
    "optional",
    "pay",
    "pay-per-delivery",
    "payment",
    "per",
    "price",
    "pricing",
    "product",
    "proof",
    "real-time",
    "route",
    "software",
    "subscription",
    "tracking",
    "vehicle",
    "vehicles",
}
SPEECH_TOKEN_RE = re.compile(r"[A-Za-z]+(?:[-'][A-Za-z]+)*|[^A-Za-z]+")


def split_hindi_english_runs(text: str) -> list[tuple[str, str]]:
    runs = []
    current_language = None
    current_text = ""

    for token in SPEECH_TOKEN_RE.findall(text):
        if token[0].isalpha():
            token_language = (
                "english" if token.casefold() in ENGLISH_WORDS else "hindi"
            )
            if current_language not in (None, token_language):
                runs.append((current_language, current_text))
                current_text = ""
            current_language = token_language
        current_text += token

    if current_text:
        runs.append((current_language or "hindi", current_text))
    return runs


def generate_mixed_language_audio(pipeline, text, voice, speed):
    english_g2p = KPipeline(
        lang_code="a",
        repo_id="hexgrad/Kokoro-82M",
        model=False,
    ).g2p
    audio_chunks = []
    previous_language = None

    for run_language, run_text in split_hindi_english_runs(text):
        if audio_chunks and run_language != previous_language:
            audio_chunks.append(np.zeros(720, dtype=np.float32))

        if run_language == "english":
            _, tokens = english_g2p(run_text)
            phoneme_chunks = (
                phonemes
                for _, phonemes, _ in pipeline.en_tokenize(tokens)
            )
            generated_audio = (
                result.audio
                for phonemes in phoneme_chunks
                for result in pipeline.generate_from_tokens(
                    phonemes,
                    voice=voice,
                    speed=speed,
                )
            )
        else:
            generated_audio = (
                result.audio
                for result in pipeline(
                    run_text,
                    voice=voice,
                    speed=speed,
                )
            )

        audio_chunks.extend(
            audio for audio in generated_audio if audio is not None
        )
        previous_language = run_language

    return audio_chunks


def main():
    if len(sys.argv) not in (5, 6):
        raise ValueError(
            "Usage: generate_speech.py <text> <voice> [<content_language>] "
            "<speed> <output_path>"
        )

    text = sys.argv[1]
    voice = sys.argv[2]
    if len(sys.argv) == 6:
        content_language = sys.argv[3]
        speed = float(sys.argv[4])
        output_path = sys.argv[5]
    else:
        content_language = None
        speed = float(sys.argv[3])
        output_path = sys.argv[4]

    # Automatically select language based on voice prefix.
    if not voice:
        raise ValueError("Voice ID cannot be empty")
    language_code = voice[0]
    if language_code not in LANGUAGE_NAMES:
        raise ValueError(f"Unsupported Kokoro voice ID: {voice}")
    if content_language not in (None, "english", "hindi", "hinglish"):
        raise ValueError(f"Unsupported speech language: {content_language}")

    logger.info(
        "Kokoro TTS voice_id=%s language_code=%s language=%s",
        voice,
        language_code,
        LANGUAGE_NAMES[language_code],
    )

    pipeline = KPipeline(
        lang_code=language_code,
        repo_id="hexgrad/Kokoro-82M",
    )

    if content_language in ("hindi", "hinglish") and language_code == "h":
        audio_chunks = generate_mixed_language_audio(
            pipeline,
            text,
            voice,
            speed,
        )
    else:
        audio_chunks = [
            audio
            for _, _, audio in pipeline(
                text,
                voice=voice,
                speed=speed,
            )
        ]

    if not audio_chunks:
        raise RuntimeError("Kokoro did not generate any audio")

    audio = np.concatenate(audio_chunks)

    sf.write(output_path, audio, 24000)


if __name__ == "__main__":
    main()
