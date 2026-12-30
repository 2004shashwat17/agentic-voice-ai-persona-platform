import unittest
from unittest.mock import AsyncMock, patch

from app.agent.engine import (
    _grounded_pricing_response,
    ensure_roman_script,
    normalize_customer_message,
)
from app.agent.language import (
    classify_language,
    normalize_roman_text,
    repair_domain_asr_terms,
)


class LanguageClassificationTests(unittest.TestCase):
    def test_classifies_hindi_hinglish_and_english(self):
        self.assertEqual(
            classify_language("मेरा घर नोएडा में है।"),
            "hindi",
        )
        self.assertEqual(
            classify_language("DropProof ka pricing kya hai?"),
            "hinglish",
        )
        self.assertEqual(
            classify_language("What is DropProof pricing?"),
            "english",
        )

    def test_repairs_phonetic_terms_only_in_business_context(self):
        raw = "क्या हम अज्ली बेशिज पर पेमेंड कर सकते है?"
        self.assertEqual(
            repair_domain_asr_terms(raw),
            "क्या हम monthly basis पर payment कर सकते है?",
        )
        self.assertEqual(
            repair_domain_asr_terms("द्रोब प्रूफ का pricing क्या है?"),
            "DropProof का pricing क्या है?",
        )
        self.assertEqual(
            repair_domain_asr_terms("द्रब प्रूव का demo चाहिए"),
            "DropProof का demo चाहिए",
        )
        self.assertEqual(
            repair_domain_asr_terms("dropproof pricing"),
            "DropProof pricing",
        )
        unclear = "The phrase ajli beshij was unclear."
        self.assertEqual(repair_domain_asr_terms(unclear), unclear)
        self.assertEqual(
            normalize_roman_text("Main DropProof ki aur se baat huṁ."),
            "Main DropProof ki aur se baat hoon.",
        )


class TranscriptNormalizationTests(unittest.IsolatedAsyncioTestCase):
    async def test_normalizes_hindi_hinglish_and_english_without_changing_language(self):
        examples = (
            (
                "मेरा घर नोएडा में है।",
                "Mera ghar Noida mein hai.",
                "hindi",
            ),
            (
                "What is DropProof pricing?",
                "What is DropProof pricing?",
                "english",
            ),
        )

        for raw, expected, language in examples:
            with self.subTest(language=language):
                with patch(
                    "app.agent.engine._ollama_completion",
                    new=AsyncMock(
                        return_value=(
                            "kya ham ajli beshij par pemend kar sakte hain?"
                            if language == "hinglish"
                            else expected
                        )
                    ),
                ) as completion:
                    normalized = await normalize_customer_message(raw)

                self.assertEqual(normalized, expected)
                prompt, corrected_source = completion.await_args.args
                self.assertIn(f"language is {language}", prompt)
                self.assertTrue(corrected_source)

    async def test_normalizes_known_monthly_payment_question_without_rewriting_intent(self):
        with patch("app.agent.engine._ollama_completion", new=AsyncMock()) as completion:
            normalized = await normalize_customer_message(
                "क्या हम अज्ली बेशिज पर पेमेंड कर सकते है?"
            )

        self.assertEqual(
            normalized,
            "Kya hum monthly basis par payment kar sakte hain?",
        )
        completion.assert_not_awaited()

    async def test_romanizes_model_output_before_returning(self):
        with patch(
            "app.agent.engine._ollama_completion",
            new=AsyncMock(return_value="Mera office Noida mein hai."),
        ) as completion:
            result = await ensure_roman_script(
                "मेरा office नोएडा में है।",
                "hinglish",
            )

        self.assertEqual(result, "Mera office Noida mein hai.")
        completion.assert_awaited_once()
        self.assertIn("transliterate only", completion.await_args.args[0])


class GroundedPricingResponseTests(unittest.TestCase):
    def test_answers_hinglish_pricing_from_knowledge_without_follow_up(self):
        response = _grounded_pricing_response(
            "hinglish",
            "Kya hum monthly basis par payment kar sakte hain?",
            [
                "DropProof offers a pay-per-delivery pricing model. "
                "There are no long-term commitments."
            ],
        )
        self.assertEqual(
            response,
            "Ji, DropProof ka pricing pay-per-delivery basis par hai. "
            "Isme monthly fixed subscription ya long-term commitment nahi hai. "
            "Aap sirf apni deliveries ke basis par payment karte hain.",
        )

    def test_does_not_answer_without_retrieved_pricing_facts(self):
        self.assertIsNone(
            _grounded_pricing_response(
                "hinglish",
                "Kya hum monthly basis par payment kar sakte hain?",
                ["DropProof provides real-time vehicle tracking."],
            )
        )


if __name__ == "__main__":
    unittest.main()
