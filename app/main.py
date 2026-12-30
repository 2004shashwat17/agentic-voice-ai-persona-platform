import base64
import logging
import os
import tempfile

import httpx
from fastapi import FastAPI, HTTPException, File, UploadFile, Response
from pydantic import BaseModel

from app.agent.config import AGENT_CONFIG
from app.agent.engine import (
    clear_conversation,
    ensure_roman_script,
    generate_response,
    normalize_customer_message,
)
from app.agent.language import classify_language
from app.voice.stt import transcribe_audio
from app.voice.tts import (
    language_code_for_voice,
    select_tts_voice,
    synthesize_speech,
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="BWays AI Voice Agent",
    description="AI voice sales and customer support service",
    version="0.1.0",
)


class SpeechRequest(BaseModel):
    text: str
    voice: str | None = None
    speed: float = 1.0


class ChatRequest(BaseModel):
    session_id: str
    message: str


class ChatResponse(BaseModel):
    session_id: str
    customer_message: str
    agent_response: str


@app.get("/")
async def root():
    return {
        "service": "BWays AI Voice Agent",
        "status": "running",
        "version": "0.1.0",
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy"}


@app.get("/api/agent/config")
async def get_agent_config():
    return AGENT_CONFIG.model_dump()


@app.post("/api/agent/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    try:
        response = await generate_response(
            session_id=request.session_id,
            customer_message=request.message,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail="AI model is unavailable. Check whether Ollama is running.",
        ) from exc

    return ChatResponse(
        session_id=request.session_id,
        customer_message=request.message,
        agent_response=response,
    )


@app.delete("/api/agent/chat/{session_id}")
async def delete_chat(session_id: str):
    clear_conversation(session_id)

    return {
        "session_id": session_id,
        "message": "Conversation memory cleared.",
    }


@app.post("/api/voice/transcribe")
async def transcribe_voice(file: UploadFile = File(...)):
    temporary_path = None

    try:
        suffix = os.path.splitext(file.filename or "")[1] or ".wav"

        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=suffix,
        ) as temporary_file:
            temporary_file.write(await file.read())
            temporary_path = temporary_file.name

        result = transcribe_audio(temporary_path)

        return {
            "filename": file.filename,
            "transcription": result["text"],
            "language": result["language"],
            "language_probability": result["language_probability"],
        }

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Audio transcription failed: {str(exc)}",
        ) from exc

    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.remove(temporary_path)

        await file.close()


@app.post("/api/voice/synthesize")
async def synthesize_voice(request: SpeechRequest):
    try:
        language = classify_language(request.text)
        speech_text = await ensure_roman_script(request.text, language)
        if request.voice is None:
            voice, language_code = select_tts_voice(language)
        else:
            voice = request.voice
            language_code = language_code_for_voice(voice)

        audio_bytes = synthesize_speech(
            text=speech_text,
            voice=voice,
            speed=request.speed,
            language_code=language_code,
            language=language,
        )

        encoded_customer_message = base64.b64encode(
            speech_text.encode("utf-8")
        ).decode("ascii")

        return Response(
            content=audio_bytes,
            media_type="audio/wav",
            headers={
                "Content-Disposition": "attachment; filename=voice_response.wav",
                "X-Customer-Message-B64": encoded_customer_message,
            },
        )


    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Speech generation failed: {str(exc)}",
        ) from exc

@app.post("/api/agent/chat/voice")
async def chat_with_voice(request: ChatRequest):
    try:
        language = classify_language(request.message)
        agent_response = await generate_response(
            session_id=request.session_id,
            customer_message=request.message,
        )
        voice, language_code = select_tts_voice(language)

        audio_bytes = synthesize_speech(
            text=agent_response,
            voice=voice,
            speed=1.0,
            language_code=language_code,
            language=language,
        )

        return Response(
            content=audio_bytes,
            media_type="audio/wav",
            headers={
                "Content-Disposition": "attachment; filename=agent_response.wav"
            },
        )

    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail="AI model is unavailable. Check whether Ollama is running.",
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Chat voice generation failed: {str(exc)}",
        ) from exc    

@app.post("/api/voice/conversation")
async def voice_conversation(file: UploadFile = File(...)):
    temporary_path = None

    try:
        suffix = os.path.splitext(file.filename or "")[1] or ".wav"

        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=suffix,
        ) as temporary_file:
            temporary_file.write(await file.read())
            temporary_path = temporary_file.name

        transcription = transcribe_audio(temporary_path)
        customer_message = transcription["text"]
        detected_language = classify_language(customer_message)

        logger.info(
            "Whisper raw_transcript=%r whisper_language=%s "
            "language_probability=%.3f detected_language=%s",
            customer_message,
            transcription["language"],
            transcription["language_probability"],
            detected_language,
        )

        session_id = "voice-session-001"
        normalized_message = await normalize_customer_message(
            customer_message,
            detected_language,
        )

        agent_response = await generate_response(
            session_id=session_id,
            customer_message=customer_message,
            normalized_message=normalized_message,
        )

        logger.info(
            "Voice conversation response raw_transcript=%r "
            "normalized_transcript=%r ai_response=%r detected_language=%s",
            transcription["text"],
            normalized_message,
            agent_response,
            detected_language,
        )
        voice, language_code = select_tts_voice(detected_language)

        audio_bytes = synthesize_speech(
            text=agent_response,
            voice=voice,
            speed=1.0,
            language_code=language_code,
            language=detected_language,
        )

        return Response(
            content=audio_bytes,
            media_type="audio/wav",
            headers={
                "Content-Disposition": "attachment; filename=voice_response.wav",
                "X-Customer-Message-B64": base64.b64encode(
                    normalized_message.encode("utf-8")
                ).decode("ascii"),
            },
        )

    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail="AI model is unavailable. Check whether Ollama is running.",
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Voice conversation failed: {str(exc)}",
        ) from exc

    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.remove(temporary_path)

        await file.close()    