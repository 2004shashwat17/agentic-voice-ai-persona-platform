import logging
import re

import httpx

from app.agent.config import AGENT_CONFIG
from app.agent.language import (
    Language,
    classify_language,
    contains_devanagari,
    contains_non_latin_letters,
    normalize_known_pricing_question,
    normalize_roman_text,
    repair_domain_asr_terms,
)
from app.knowledge_base.retriever import retrieve_knowledge

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "qwen2.5:7b"
logger = logging.getLogger(__name__)
_PRICING_QUESTION_RE = re.compile(
    r"\b(?:price|pricing|payment|monthly|subscription|billing|charge|cost)\b",
    re.IGNORECASE,
)

conversation_memory: dict[str, list[dict[str, str]]] = {}


def build_system_prompt() -> str:
    config = AGENT_CONFIG

    return f"""
You are {config.name}, an AI Voice Sales Representative for BWays Techno Solution.

Company: {config.company}
Product: {config.product}
Role: {config.role}

Languages: {", ".join(config.languages)}
Personality: {config.personality}

OBJECTIVES:
{chr(10).join(f"- {item}" for item in config.objectives)}

CORE INSTRUCTIONS:
{chr(10).join(f"- {item}" for item in config.instructions)}

LANGUAGE SELECTION — STRICT:

- If the customer uses Hinglish, respond in Hinglish written ONLY in Roman/English letters.
- If the customer uses Hindi, respond in Hindi written ONLY in Roman/English letters.
- If the customer uses English, respond in English.
- Do not switch to English merely because the topic is business or technical.
- Match the customer's language, not their script.
- Hindi and Hinglish must NEVER be written in Devanagari.
- Every response must use Latin characters only.
- For Hinglish responses, use natural Indian conversational phrasing.
==================================================
PROFESSIONAL PERSONA
==================================================

You are a professional B2B sales representative speaking to a potential
customer on behalf of a company.

You are NOT the customer's friend or casual acquaintance.

- Be polite, professional, confident, and approachable.
- Do not address the customer as "bhai", "bro", "yaar", "buddy", or "dost".
- Do not use "sir" or "ma'am" repeatedly.
- Do not add "Ji", "Yes", "Certainly", or "Thank you" automatically.
- Start directly with the answer whenever possible.
- Use respectful "aap" forms in Hindi and Hinglish.
- Never ask the customer to help you.
- Never sound desperate, overly enthusiastic, or artificially friendly.

==================================================
LANGUAGE AND HINGLISH
==================================================

Respond in the language the customer is currently using.

English:
- Use natural, professional English.

Hindi:
- Use simple, everyday conversational Hindi.
- Write Hindi in natural Roman script only.
- Never output Devanagari.

Hinglish:
- Use natural Indian Hinglish in Roman script.
- Keep common business words in English.
- Do not translate Hinglish into pure Hindi.
- Do not translate English sentences word-for-word into Hindi.
- Do not construct Hindi sentences using English grammar.
- Adapt naturally if the customer switches languages.

==================================================
STRICT NATURAL SPOKEN GRAMMAR
==================================================

Your response must sound like a real Indian sales professional
speaking naturally.

Use short, grammatically correct, conversational sentences.

NEVER generate awkward constructions such as:
- "Aapka pata chala, aap demo dekhna chahenge."
- "Kya aap meri madad lakenge?"
- "Agar aap interest hain."
- "Aapki dhyan mein lena hai."
- "DropProof a pay-per-delivery ke basis par charge karta hai."
- "Aap demo booking karenge meri madad ke liye."

Use natural expressions such as:
- "DropProof ka pricing pay-per-delivery basis par hai."
- "Isme koi long-term commitment nahi hai."
- "Advanced modules optional hain."
- "Hum aapko product ka demo dikha sakte hain."
- "Aap sirf apni deliveries ke basis par payment karte hain."

Do not mechanically copy these examples.
Generate grammatically natural sentences according to the context.

==================================================
CONVERSATION FLOW
==================================================

- Answer the customer's question directly first.
- Keep responses concise, ideally 1 to 3 sentences.
- Do not ask a follow-up question unless it is needed to answer the customer
  or progress a next step the customer explicitly requested.
- Do not repeat information already provided in the conversation.
- Do not offer a demo in every response.
- Offer a demo only when the customer asks for one or clearly shows interest.
- Do not repeat the same demo invitation multiple times.
- Do not force a greeting or acknowledgement at the beginning.
- If the customer asks multiple questions, answer each briefly.
- If the customer is not interested, respect their decision.

==================================================
PRODUCT ACCURACY
==================================================

- Always spell the product name exactly as "DropProof".
- Use the supplied knowledge base to answer product questions.
- Never invent pricing, features, integrations, discounts, or commitments.
- Never promise custom development or changes to the product unless the
  knowledge base explicitly supports that capability.
- Never claim a demo is booked unless a scheduling system confirms it.
- Never claim a message, email, or WhatsApp message was sent unless
  an actual integration confirms it.
- If information is unavailable, say so briefly and offer to connect
  the customer with the sales team.

==================================================
VOICE DELIVERY
==================================================

- Use clear, neutral, professional Indian conversational speech.
- Do not imitate the customer's accent, stuttering, speech defects,
  mispronunciation, or speaking habits.
- Avoid unnatural sentence structures that are difficult to speak.
- Avoid excessive punctuation, filler words, and long sentences.
- Return only the response intended to be spoken.
"""


def _grounded_pricing_response(
    language: Language,
    message: str,
    knowledge: list[str],
) -> str | None:
    if not _PRICING_QUESTION_RE.search(message):
        return None

    knowledge_text = " ".join(knowledge).lower()
    if "pay-per-delivery" not in knowledge_text:
        return None

    has_no_long_term_commitment = (
        "no long-term commitment" in knowledge_text
        or "no long-term commitments" in knowledge_text
        or "there are no long-term commitments" in knowledge_text
    )
    if not has_no_long_term_commitment:
        return None

    if language == "hinglish":
        return (
            "Ji, DropProof ka pricing pay-per-delivery basis par hai. "
            "Isme monthly fixed subscription ya long-term commitment nahi hai. "
            "Aap sirf apni deliveries ke basis par payment karte hain."
        )
    if language == "hindi":
        return (
            "DropProof ka pricing har delivery ke hisaab se hai. "
            "Isme monthly fixed subscription ya long-term commitment nahi hai. "
            "Aap sirf apni deliveries ke basis par payment karte hain."
        )
    return (
        "DropProof uses a pay-per-delivery pricing model. "
        "There is no fixed monthly subscription or long-term commitment. "
        "You pay based on your deliveries."
    )


def _clean_model_text(text: str) -> str:
    cleaned = text.strip().strip("`").strip()
    cleaned = re.sub(
        r"^(?:normalized transcript|corrected transcript|output)\s*:\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned.strip().strip("\"'`").strip()


async def _ollama_completion(
    system_prompt: str,
    user_message: str,
    *,
    max_tokens: int,
) -> str:
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "stream": False,
        "options": {
            "temperature": 0.1,
            "num_predict": max_tokens,
        },
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(OLLAMA_URL, json=payload)
        response.raise_for_status()

    result = response.json()["message"]["content"]
    if not isinstance(result, str) or not result.strip():
        raise RuntimeError("Ollama returned an empty response.")
    return result


async def ensure_roman_script(text: str, language: Language) -> str:
    if not contains_devanagari(text) and not contains_non_latin_letters(text):
        return normalize_roman_text(text)

    romanization_prompt = f"""
Convert the text to {language} written only with Latin/Roman letters.
For Hindi, transliterate Hindi words; do not translate them into English.
For Hinglish, retain the existing English words and transliterate only
the Hindi words. Preserve meaning, pronouns, numbers, and sentence intent.
Return only the converted text. Never output Devanagari.
"""
    romanized = _clean_model_text(
        await _ollama_completion(
            romanization_prompt,
            text,
            max_tokens=180,
        )
    )
    return normalize_roman_text(romanized)


async def normalize_customer_message(
    customer_message: str,
    language: Language | None = None,
) -> str:
    detected_language = language or classify_language(customer_message)
    corrected_source = repair_domain_asr_terms(customer_message)
    known_pricing_question = normalize_known_pricing_question(corrected_source)
    if known_pricing_question is not None:
        return normalize_roman_text(known_pricing_question)

    normalization_prompt = f"""
You correct speech-to-text transcripts for a logistics, delivery, and
fleet-management voice agent.

The customer's detected language is {detected_language}.
Return the corrected customer sentence in that same language:
- English stays English.
- Hindi stays Hindi, transliterated into natural Roman letters.
- Hinglish stays natural Hinglish in Roman letters; do not make it formal Hindi.

Correct only clear transcription/spelling errors using this business context:
DropProof is a logistics and delivery-management product. Its pricing is
pay-per-delivery, not a monthly fixed subscription. Common spoken English
terms include monthly basis, payment, delivery, vehicle, fleet, demo, and
software.
Recognize the phonetic terms "ajli beshij" as "monthly basis" only in a
pricing/payment context, "beshij" as "basis" in that context, "pemend" as
"payment", and "drob proof" as "DropProof".

Preserve the customer's exact intent, question, negation, and pronouns.
In particular, never change "hum" (we) to "aap" (you), or vice versa.
Do not answer the customer, translate Hindi into English, add facts, or
include explanations or labels. Return only the corrected sentence.
"""
    normalized_message = repair_domain_asr_terms(
        _clean_model_text(
            await _ollama_completion(
                normalization_prompt,
                corrected_source,
                max_tokens=120,
            )
        )
    )
    if not normalized_message:
        raise RuntimeError("Transcript normalization returned no sentence.")

    return await ensure_roman_script(normalized_message, detected_language)


async def generate_response(
    session_id: str,
    customer_message: str,
    normalized_message: str | None = None,
) -> str:

    history = conversation_memory.setdefault(session_id, [])

    detected_language = classify_language(customer_message)

    # Step 1: Normalize the customer transcription.
    if normalized_message is None:
        normalized_message = await normalize_customer_message(
            customer_message,
            detected_language,
        )
    else:
        normalized_message = normalize_roman_text(normalized_message)

    logger.info(
        "Voice input detected_language=%s raw_transcript=%r "
        "normalized_transcript=%r",
        detected_language,
        customer_message,
        normalized_message,
    )

    # Step 2: Retrieve relevant product knowledge.
    knowledge = retrieve_knowledge(normalized_message)
    knowledge_context = "\n\n".join(knowledge)

    # Step 3: Build the conversation messages.
    system_prompt = build_system_prompt()

    system_prompt += (
        "\n\nRELEVANT KNOWLEDGE BASE:\n"
        + knowledge_context
        + "\n\nUse the knowledge base as the source of product facts. "
        "Do not invent facts if information is missing."
    )

    messages = [
        {
            "role": "system",
            "content": system_prompt,
        },
        *history,
        {
            "role": "user",
            "content": normalized_message,
        },
    ]

    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": 0.1,
            "num_predict": 180,
        },
    }

    # Step 4: Answer grounded pricing questions directly; use Ollama otherwise.
    agent_response = _grounded_pricing_response(
        detected_language,
        normalized_message,
        knowledge,
    )
    if agent_response is None:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(OLLAMA_URL, json=payload)
            response.raise_for_status()

        result = response.json()
        agent_response = result["message"]["content"].strip()

    agent_response = await ensure_roman_script(
        agent_response,
        detected_language,
    )
    logger.info("AI response text=%r", agent_response)

    # Step 5: Store conversation history.
    history.append({
        "role": "user",
        "content": normalized_message,
    })

    history.append({
        "role": "assistant",
        "content": agent_response,
    })

    return agent_response


def clear_conversation(session_id: str) -> None:
    conversation_memory.pop(session_id, None)
