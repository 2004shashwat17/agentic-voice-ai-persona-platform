import subprocess
import unittest
from unittest.mock import patch

from app.voice.tts import select_tts_voice, synthesize_speech
from scripts.generate_speech import split_hindi_english_runs


class SynthesizeSpeechTests(unittest.TestCase):
    def test_selects_language_matched_kokoro_voices(self):
        self.assertEqual(select_tts_voice("english"), ("af_heart", "a"))
        self.assertEqual(select_tts_voice("hindi"), ("hf_alpha", "h"))
        self.assertEqual(select_tts_voice("hinglish"), ("hf_alpha", "h"))

    def test_splits_hinglish_for_hindi_and_english_pronunciation(self):
        self.assertEqual(
            split_hindi_english_runs(
                "Ji, DropProof ka pricing pay-per-delivery basis par hai."
            ),
            [
                ("hindi", "Ji, "),
                ("english", "DropProof "),
                ("hindi", "ka "),
                ("english", "pricing pay-per-delivery basis "),
                ("hindi", "par hai."),
            ],
        )

    def test_reports_child_process_error_details(self):
        error = subprocess.CalledProcessError(
            returncode=1,
            cmd=["python", "generate_speech.py"],
            stderr="Traceback (most recent call last):\nAttributeError: missing dependency",
        )

        with patch("app.voice.tts.subprocess.run", side_effect=error):
            with self.assertRaisesRegex(
                RuntimeError, "Speech generation failed: AttributeError: missing dependency"
            ):
                synthesize_speech("hello")

    def test_rejects_devanagari_before_starting_tts(self):
        with patch("app.voice.tts.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "Roman script"):
                synthesize_speech("नमस्ते")

        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
