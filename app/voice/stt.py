from faster_whisper import WhisperModel


MODEL_SIZE = "small"

# Load Whisper locally.
whisper_model = WhisperModel(
    MODEL_SIZE,
    device="cpu",
    compute_type="int8",
)


def transcribe_audio(audio_path: str) -> dict:
    segments, info = whisper_model.transcribe(
        audio_path,
        beam_size=5,
        vad_filter=True,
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
