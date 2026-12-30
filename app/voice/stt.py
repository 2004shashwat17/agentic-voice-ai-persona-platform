
from faster_whisper import WhisperModel


MODEL_SIZE = "small"

# Load Whisper locally.
whisper_model = WhisperModel(
    MODEL_SIZE,
    device="cpu",
    compute_type="int8",
)

# Vocabulary hints to improve recognition of product and business terms.
INITIAL_PROMPT = (
    "DropProof, DropProof Labs, logistics, price, pricing, demo, "
    "vehicle, delivery, fleet, truck, software, system, "
    "Bhai, kya, kaise, kitna, chahiye, English, Hindi, Hinglish. "
    "The speaker may switch between Hindi and English naturally."
)


def transcribe_audio(audio_path: str) -> dict:
    segments, info = whisper_model.transcribe(
        audio_path,
        beam_size=5,
        vad_filter=True,
        initial_prompt=INITIAL_PROMPT,
        multilingual=True,
        condition_on_previous_text=False,
    )

    transcription = " ".join(
        segment.text.strip()
        for segment in segments
    ).strip()

    return {
        "text": transcription,
        "language": info.language,
        "language_probability": info.language_probability,
    }
