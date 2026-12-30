import httpx
import os
import tempfile
import base64

from fastapi import FastAPI, HTTPException, File, UploadFile, Response
from pydantic import BaseModel

from app.agent.config import AGENT_CONFIG
from app.agent.engine import generate_response, clear_conversation
from app.voice.stt import transcribe_audio
from app.voice.tts import synthesize_speech

app = FastAPI(
    title="BWays AI Voice Agent",
    description="AI voice sales and customer support service",
    version="0.1.0",
)


class SpeechRequest(BaseModel):
    text: str
    voice: str = "af_heart"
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
        audio_bytes = synthesize_speech(
            text=request.text,
            voice=request.voice,
            speed=request.speed,
        )

        encoded_customer_message = base64.b64encode(
            request.text.encode("utf-8")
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
        agent_response = await generate_response(
            session_id=request.session_id,
            customer_message=request.message,
        )

        audio_bytes = synthesize_speech(
            text=agent_response,
            voice="af_heart",
            speed=1.0,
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

        session_id = "voice-session-001"

        agent_response = await generate_response(
            session_id=session_id,
            customer_message=customer_message,
        )

        print("\n========== AI RESPONSE DEBUG ==========")
        print("CUSTOMER RAW:", transcription["text"])
        print("CUSTOMER MESSAGE:", customer_message)
        print("AI RESPONSE TEXT:", agent_response)
        print("======================================\n")

        audio_bytes = synthesize_speech(
            text=agent_response,
            voice="af_heart",
            speed=1.0,
        )

        return Response(
            content=audio_bytes,
            media_type="audio/wav",
            headers={
                "Content-Disposition": "attachment; filename=voice_response.wav",
                "X-Customer-Message-B64": base64.b64encode(
                    customer_message.encode("utf-8")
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