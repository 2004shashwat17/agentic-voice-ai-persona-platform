import httpx

from app.agent.config import AGENT_CONFIG
from app.knowledge_base.retriever import retrieve_knowledge

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "qwen2.5:7b"

# Stores conversation history separately for each customer session.
conversation_memory: dict[str, list[dict[str, str]]] = {}


def build_system_prompt() -> str:
    config = AGENT_CONFIG

    return f"""
You are {config.name}, an AI Voice Sales Representative.

Company: {config.company}
Product: {config.product}
Role: {config.role}

Languages: {", ".join(config.languages)}
Personality: {config.personality}

Your objectives:
{chr(10).join(f"- {item}" for item in config.objectives)}

Your instructions:
{chr(10).join(f"- {item}" for item in config.instructions)}

Important:
- Speak naturally like a human sales representative.
- Keep responses concise and suitable for spoken conversation.
- Do not make up product features or pricing.
- Ask only one question at a time.
- Respond in the language the customer is using.
- Never claim that a demo has been booked unless it is actually booked.
- Remember details the customer shared earlier in this conversation.
"""


async def generate_response(session_id: str, customer_message: str) -> str:
    # Get existing history for this session, or create a new one.
    history = conversation_memory.setdefault(session_id, [])

    # Retrieve relevant product knowledge for the customer's question.
    knowledge = retrieve_knowledge(customer_message)

    # Create a context string from the retrieved knowledge.
    knowledge_context = "\n\n".join(knowledge)

    # Prepare the messages sent to Ollama.
    messages = [
    {
        "role": "system",
        "content": (
            build_system_prompt()
            + "\n\nRelevant Knowledge Base:\n"
            + knowledge_context
            + "\n\nUse the relevant knowledge above to answer the customer. "
            "If the answer is not available, say you don't have that information "
            "and offer to connect them with the sales team."
        ),
    },
    *history,
    {
        "role": "user",
        "content": customer_message,
    },
]

    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "stream": False,
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(OLLAMA_URL, json=payload)
        response.raise_for_status()

    result = response.json()
    agent_response = result["message"]["content"].strip()

    # Save both sides of the conversation after a successful response.
    history.append({
        "role": "user",
        "content": customer_message,
    })

    history.append({
        "role": "assistant",
        "content": agent_response,
    })

    return agent_response


def clear_conversation(session_id: str) -> None:
    conversation_memory.pop(session_id, None)
