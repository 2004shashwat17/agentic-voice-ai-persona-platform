import React, { useEffect, useRef, useState } from "react";

const SESSION_ID = "frontend-session-001";
const API_BASE_URL = "/api";

async function getResponseError(response) {
  try {
    const body = await response.json();
    return body.detail || `Request failed (${response.status}).`;
  } catch {
    return `Request failed (${response.status}).`;
  }
}

function getConnectionError(error) {
  if (error instanceof TypeError) {
    return "Could not connect to the backend. Make sure it is running at http://127.0.0.1:8000.";
  }

  return error.message || "Something went wrong. Please try again.";
}

function decodeBase64Utf8(value) {
  const binary = window.atob(value);
  const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

function App() {
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessingVoice, setIsProcessingVoice] = useState(false);
  const [audioUrl, setAudioUrl] = useState("");
  const [error, setError] = useState("");

  const recorderRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const audioRef = useRef(null);
  const audioUrlRef = useRef("");

  useEffect(() => {
    return () => {
      if (audioUrlRef.current) {
        URL.revokeObjectURL(audioUrlRef.current);
      }

      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  useEffect(() => {
    if (!audioUrl || !audioRef.current) {
      return;
    }

    audioRef.current.play().catch(() => {
      setError("Your audio response is ready. Press Play to listen.");
    });
  }, [audioUrl]);

  async function sendMessage(event) {
    event.preventDefault();
    const message = draft.trim();

    if (!message || isSending || isRecording || isProcessingVoice) {
      return;
    }

    setError("");
    setDraft("");
    setIsSending(true);
    setMessages((current) => [...current, { role: "user", text: message }]);

    try {
      const response = await fetch(`${API_BASE_URL}/agent/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: SESSION_ID, message }),
      });

      if (!response.ok) {
        throw new Error(await getResponseError(response));
      }

      const result = await response.json();
      setMessages((current) => [
        ...current,
        { role: "assistant", text: result.agent_response },
      ]);
    } catch (requestError) {
      setError(getConnectionError(requestError));
    } finally {
      setIsSending(false);
    }
  }

  async function uploadRecording(blob, mimeType) {
    setIsProcessingVoice(true);
    setError("");

    try {
      const extension = mimeType.includes("mp4")
        ? "mp4"
        : mimeType.includes("ogg")
          ? "ogg"
          : "webm";
      const formData = new FormData();
      formData.append("file", blob, `recording.${extension}`);

      const response = await fetch(`${API_BASE_URL}/voice/conversation`, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        throw new Error(await getResponseError(response));
      }

      const encodedTranscription = response.headers.get("X-Customer-Message-B64");
      const transcription = encodedTranscription
        ? decodeBase64Utf8(encodedTranscription)
        : response.headers.get("X-Customer-Message") ||
          "Audio received, but no transcription was returned.";
      const audioBlob = await response.blob();

      setMessages((current) => [
        ...current,
        { role: "user", text: transcription },
        { role: "assistant", text: "Voice response generated." },
      ]);

      if (audioUrlRef.current) {
        URL.revokeObjectURL(audioUrlRef.current);
      }

      const nextAudioUrl = URL.createObjectURL(audioBlob);
      audioUrlRef.current = nextAudioUrl;
      setAudioUrl(nextAudioUrl);
    } catch (requestError) {
      setError(getConnectionError(requestError));
    } finally {
      setIsProcessingVoice(false);
    }
  }

  async function startRecording() {
    setError("");

    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setError("Audio recording is not supported by this browser.");
      return;
    }

    let stream;

    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      streamRef.current = stream;
      recorderRef.current = recorder;
      chunksRef.current = [];

      recorder.addEventListener("dataavailable", (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      });

      recorder.addEventListener("stop", async () => {
        const mimeType = recorder.mimeType || "audio/webm";
        const recording = new Blob(chunksRef.current, { type: mimeType });
        chunksRef.current = [];
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        recorderRef.current = null;
        setIsRecording(false);

        if (recording.size === 0) {
          setError("No audio was recorded. Please try again.");
          return;
        }

        await uploadRecording(recording, mimeType);
      });

      recorder.start();
      setIsRecording(true);
    } catch (recordingError) {
      stream?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;

      if (
        recordingError.name === "NotAllowedError" ||
        recordingError.name === "PermissionDeniedError"
      ) {
        setError("Microphone permission was denied. Allow microphone access and try again.");
      } else {
        setError("Could not start recording. Check your microphone and try again.");
      }
    }
  }

  function stopRecording() {
    if (recorderRef.current?.state === "recording") {
      recorderRef.current.stop();
    }
  }

  const isBusy = isSending || isProcessingVoice;

  return (
    <main className="page">
      <section className="chat-card" aria-label="BWays AI Voice Agent chat">
        <header className="chat-header">
          <div className="agent-mark" aria-hidden="true">B</div>
          <div>
            <h1>BWays AI Voice Agent</h1>
            <p>Ask a question or speak with our assistant.</p>
          </div>
        </header>

        <div className="messages" aria-live="polite">
          {messages.length === 0 ? (
            <p className="empty-state">Your conversation will appear here.</p>
          ) : (
            messages.map((message, index) => (
              <div className={`message-row ${message.role}`} key={`${index}-${message.role}`}>
                <p className="message-bubble">{message.text}</p>
              </div>
            ))
          )}

          {isBusy && (
            <p className="loading-message">
              {isProcessingVoice ? "Listening and preparing a voice response..." : "The agent is responding..."}
            </p>
          )}
        </div>

        {audioUrl && (
          <div className="audio-player">
            <span>Voice response</span>
            <audio ref={audioRef} src={audioUrl} controls aria-label="Voice response audio" />
          </div>
        )}

        {error && <p className="error-message" role="alert">{error}</p>}

        <form className="message-form" onSubmit={sendMessage}>
          <input
            type="text"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Type your message..."
            aria-label="Type your message"
            disabled={isBusy || isRecording}
          />
          <button className="send-button" type="submit" disabled={!draft.trim() || isBusy || isRecording}>
            {isSending ? "Sending..." : "Send"}
          </button>
          <button
            className={`mic-button${isRecording ? " recording" : ""}`}
            type="button"
            onClick={isRecording ? stopRecording : startRecording}
            disabled={isBusy || isSending}
            aria-label={isRecording ? "Stop recording" : "Start recording"}
            title={isRecording ? "Stop recording" : "Record a voice message"}
          >
            {isRecording ? "Stop" : "Mic"}
          </button>
        </form>
        <p className="recording-hint">
          {isRecording ? "Recording... press Stop when you are done." : "Press Mic to record a voice message."}
        </p>
      </section>
    </main>
  );
}

export default App;
