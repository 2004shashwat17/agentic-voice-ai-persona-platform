
import httpx

from app.agent.config import AGENT_CONFIG
from app.knowledge_base.retriever import retrieve_knowledge

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "qwen2.5:7b"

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
- Use Devanagari script.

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
- "Aap kis din demo ke liye available hain?"
- "Kya aap demo schedule karna chahenge?"

Do not mechanically copy these examples.
Generate grammatically natural sentences according to the context.

==================================================
CONVERSATION FLOW
==================================================

- Answer the customer's question directly first.
- Keep responses concise, ideally 1 to 3 sentences.
- Ask at most one relevant follow-up question.
- Do not repeat information already provided in the conversation.
- Do not offer a demo in every response.
- Offer a demo only when relevant to the customer's interest.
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


async def normalize_customer_message(customer_message: str) -> str:
    normalization_prompt = """
You are a Hindi-English Hinglish speech transcription normalizer.

YOUR MOST IMPORTANT RULE:
ALWAYS output using ENGLISH / LATIN LETTERS ONLY.

NEVER output Devanagari script.
NEVER output Hindi characters.
Convert all Hindi words into Roman Hinglish.

Your job is to correct the customer's speech transcript while
preserving the exact intended meaning and language.

RULES:
- Hindi must always be written using Roman letters.
- Hinglish must always be written using Roman letters.
- English must always be written using English letters.
- Never translate Hindi into English.
- Transliterate Hindi into Roman letters instead.
- Preserve natural spoken Hinglish.
- Correct obvious speech-to-text errors using context.
- Correct the product name to "DropProof".
- Do not answer the customer.
- Do not add information.
- Return only the corrected transcript.
- The output must contain ZERO Devanagari characters.

EXAMPLES:

Input: मुजी द्रोब प्रूव की प्राइजिंग बताओ.
Output: Mujhe DropProof ki pricing batao.

Input: आपका घर कहाँ है?
Output: Aapka ghar kahan hai?

Input: मुझे आपका सॉफ्टवेयर समझाइए.
Output: Mujhe aapka software samjhaiye.

Input: DropProof का प्राइस क्या है?
Output: DropProof ka price kya hai?

Input: क्या हम इसका डेमो देख सकते हैं?
Output: Kya hum iska demo dekh sakte hain?

Input: What is DropProof pricing?
Output: What is DropProof pricing?

Input: Bhai mujhe DropProof ka pricing batao.
Output: Bhai mujhe DropProof ka pricing batao.

"""

    payload = {
        "model": MODEL_NAME,
        "messages": [
            {
                "role": "system",
                "content": normalization_prompt,
            },
            {
                "role": "user",
                "content": customer_message,
            },
        ],
        "stream": False,
        "options": {
            "temperature": 0.1,
            "num_predict": 120,
        },
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(OLLAMA_URL, json=payload)
        response.raise_for_status()

    normalized_message = (
        response.json()["message"]["content"].strip()
    )

    return normalized_message or customer_message


async def generate_response(
    session_id: str,
    customer_message: str,
) -> str:

    history = conversation_memory.setdefault(session_id, [])

    # Step 1: Normalize the customer transcription.
    normalized_message = await normalize_customer_message(
        customer_message
    )

    print("\n========== CUSTOMER MESSAGE DEBUG ==========")
    print("RAW CUSTOMER MESSAGE:", customer_message)
    print("NORMALIZED CUSTOMER MESSAGE:", normalized_message)
    print("===========================================\n")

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

    # Step 4: Generate the professional sales response.
    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(OLLAMA_URL, json=payload)
        response.raise_for_status()

    result = response.json()
    agent_response = result["message"]["content"].strip()

    print("\n========== AI RESPONSE DEBUG ==========")
    print("AI RESPONSE TEXT:", agent_response)
    print("======================================\n")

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
