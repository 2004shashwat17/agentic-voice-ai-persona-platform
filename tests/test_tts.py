import subprocess
import unittest
from unittest.mock import patch

from app.voice.tts import synthesize_speech


class SynthesizeSpeechTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
