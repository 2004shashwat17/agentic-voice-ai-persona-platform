import re
import unicodedata
from typing import Literal


Language = Literal["english", "hindi", "hinglish"]

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")
_LATIN_WORD_RE = re.compile(r"[a-z]+(?:[-'][a-z]+)*", re.IGNORECASE)

_HINDI_MARKERS = {
    "aap",
    "aapka",
    "aapki",
    "aapke",
    "batao",
    "hai",
    "hain",
    "ham",
    "hum",
    "ka",
    "kar",
    "karenge",
    "kaise",
    "ke",
    "ki",
    "kya",
    "mein",
    "mera",
    "meri",
    "mujhe",
    "nahi",
    "par",
    "sakte",
    "chahiye",
    "ye",
    "yeh",
}

_ENGLISH_BUSINESS_TERMS = {
    "analytics",
    "basis",
    "delivery",
    "demo",
    "fleet",
    "monthly",
    "office",
    "pay",
    "payment",
    "pricing",
    "price",
    "route",
    "software",
    "subscription",
    "tracking",
    "vehicle",
}

_DEVANAGARI_BUSINESS_TERMS_RE = re.compile(
    r"अज्ली|अजली|बेशिज|पेमेंड|पेमेंट|प्राइस|प्राइजिंग|"
    r"डेमो|सॉफ्टवेयर|डिलीवरी|फ्लीट|व्हीकल|द्रोब|ड्रॉप"
)

_BUSINESS_CONTEXT_RE = re.compile(
    r"payment|pemend|pement|paymend|पेमेंड|पेमेंट|pricing|price|"
    r"subscription|billing|monthly|मंथली|मासिक",
    re.IGNORECASE,
)

_DROPPROOF_ASR_RE = re.compile(
    r"द्रब\s*प्रू[फव]|द्रोब\s*प्रू[फव]|द्रोप\s*प्रू[फव]|"
    r"द्रॉप\s*प्रूफ|"
    r"\bdrob\s*proof\b|\bdrop\s*proof\b|\bdropproof\b",
    re.IGNORECASE,
)
_MONTHLY_BASIS_ASR_RE = re.compile(
    r"(?:अज्ली|अजली|ajli|ajlee)\s+"
    r"(?:बेशिज|बेसिस|beshij|besis)",
    re.IGNORECASE,
)
_BASIS_ASR_RE = re.compile(r"बेशिज|\bbeshij\b", re.IGNORECASE)
_PAYMENT_ASR_RE = re.compile(
    r"पेमेंड|पेमेंट|\b(?:pemend|pement|paymend)\b",
    re.IGNORECASE,
)
_MONTHLY_PAYMENT_QUESTION_RE = re.compile(
    r"^\s*(?:क्या|kya)\s+(?P<subject>हम|hum|आप|aap)\s+"
    r"monthly\s+basis\s+(?:पर|par)\s+payment\s+"
    r"(?:कर|kar)\s+(?:सकते|sakte)\s+(?:है|हैं|hai|hain)"
    r"\s*[?।.!]?\s*$",
    re.IGNORECASE,
)


def contains_devanagari(text: str) -> bool:
    return bool(_DEVANAGARI_RE.search(text))


def contains_non_latin_letters(text: str) -> bool:
    return any(
        character.isalpha()
        and not unicodedata.name(character, "").startswith("LATIN ")
        for character in text
    )


def validate_roman_script(text: str) -> str:
    cleaned = unicodedata.normalize("NFKD", text.strip())
    cleaned = "".join(
        character
        for character in cleaned
        if not unicodedata.combining(character)
    )
    if contains_devanagari(cleaned):
        raise ValueError("Text passed to TTS must use Roman script, not Devanagari.")
    if contains_non_latin_letters(cleaned):
        raise ValueError("Text passed to TTS must contain only Latin-script letters.")
    if not cleaned:
        raise ValueError("Text passed to TTS cannot be empty.")
    return cleaned


def normalize_roman_text(text: str) -> str:
    text = re.sub(r"\bhu[ṃṁ]\b", "hoon", text, flags=re.IGNORECASE)
    normalized = validate_roman_script(repair_domain_asr_terms(text))

    first_letter = re.search(r"[a-z]", normalized, re.IGNORECASE)
    if first_letter:
        index = first_letter.start()
        normalized = (
            normalized[:index]
            + normalized[index].upper()
            + normalized[index + 1 :]
        )
    return normalized


def classify_language(text: str) -> Language:
    words = {word.lower() for word in _LATIN_WORD_RE.findall(text)}
    has_hindi_grammar = bool(words & _HINDI_MARKERS)
    has_english_business_terms = bool(words & _ENGLISH_BUSINESS_TERMS)
    has_devanagari = contains_devanagari(text)
    has_devanagari_business_terms = bool(_DEVANAGARI_BUSINESS_TERMS_RE.search(text))

    if has_devanagari:
        if has_english_business_terms or has_devanagari_business_terms:
            return "hinglish"
        return "hindi"

    if has_hindi_grammar:
        if has_english_business_terms:
            return "hinglish"
        return "hindi"

    return "english"


def repair_domain_asr_terms(text: str) -> str:
    corrected = _DROPPROOF_ASR_RE.sub("DropProof", text)

    if not _BUSINESS_CONTEXT_RE.search(corrected):
        return corrected

    corrected = _MONTHLY_BASIS_ASR_RE.sub("monthly basis", corrected)
    corrected = _BASIS_ASR_RE.sub("basis", corrected)
    return _PAYMENT_ASR_RE.sub("payment", corrected)


def normalize_known_pricing_question(text: str) -> str | None:
    match = _MONTHLY_PAYMENT_QUESTION_RE.fullmatch(text)
    if not match:
        return None

    subject = match.group("subject").lower()
    roman_subject = "hum" if subject in {"हम", "hum"} else "aap"
    return f"Kya {roman_subject} monthly basis par payment kar sakte hain?"
