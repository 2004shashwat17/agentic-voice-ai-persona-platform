from kokoro import KPipeline
import soundfile as sf
import numpy as np

pipeline = KPipeline(lang_code="a")

text = "Hello! This is a test of my local AI voice assistant."

generator = pipeline(
    text,
    voice="af_heart",
    speed=1.0
)

audio_chunks = []

for _, _, audio in generator:
    audio_chunks.append(audio)

if audio_chunks:
    audio = np.concatenate(audio_chunks)
    sf.write("test_output.wav", audio, 24000)
    print("Speech generated successfully: test_output.wav")
else:
    print("No audio generated.")