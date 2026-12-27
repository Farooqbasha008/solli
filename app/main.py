"""Solli: Tanglish speech in, a plan out.

Two endpoints do the work:
  POST /api/process  audio clip -> codemix transcript, English transcript, tasks
  POST /api/speak    text -> Tamil audio (the plan read back to you)

Everything runs on Sarvam: Saaras v4 for speech, Sarvam 105B for structure,
Bulbul for the voice.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import sarvam
from .extract import ExtractionError, extract_tasks

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("solli")

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
MAX_UPLOAD_BYTES = 12 * 1024 * 1024

# Kept as a hint for the model: names and clinics this speaker keeps saying.
# Nothing here is required, and an empty list is fine.
KEYTERMS = ["Amma", "Appa", "Anna", "Akka", "Solli", "Chennai", "Tambaram", "Anna Nagar"]

app = FastAPI(title="Solli", docs_url="/api/docs", redoc_url=None)


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1200)
    language_code: str = "ta-IN"


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "key_configured": sarvam.has_key(),
        "stt_model": sarvam.STT_MODEL,
        "chat_model": sarvam.CHAT_MODEL,
        "tts_model": sarvam.TTS_MODEL,
        "tts_speaker": sarvam.TTS_SPEAKER,
    }


@app.post("/api/process")
async def process(request: Request, audio: UploadFile = File(...)) -> JSONResponse:
    if not sarvam.has_key():
        raise HTTPException(status_code=503, detail="SARVAM_API_KEY is not set on the server.")

    blob = await audio.read()
    if not blob:
        raise HTTPException(status_code=400, detail="The recording was empty.")
    if len(blob) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Recording is over 12 MB. Keep it under 30 seconds.")

    filename = audio.filename or "clip.webm"
    timings: dict[str, int] = {}

    started = time.perf_counter()
    try:
        codemix = sarvam.transcribe(blob, filename=filename, mode="codemix", keyterms=KEYTERMS)
        timings["codemix_ms"] = int((time.perf_counter() - started) * 1000)
    except sarvam.SarvamError as exc:
        log.warning("codemix transcribe failed: %s %s", exc, exc.body)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    codemix_text = (codemix.get("transcript") or "").strip()
    if not codemix_text:
        raise HTTPException(status_code=422, detail="Sarvam heard nothing in that clip. Try again, closer to the mic.")

    # The English pass is not used for the task extraction. It is what makes the
    # Tanglish visible in the UI: the same audio, two output modes, side by side.
    english_text = ""
    started = time.perf_counter()
    try:
        english = sarvam.transcribe(blob, filename=filename, mode="translate", keyterms=KEYTERMS)
        english_text = (english.get("transcript") or "").strip()
        timings["translate_ms"] = int((time.perf_counter() - started) * 1000)
    except sarvam.SarvamError as exc:
        log.info("translate pass failed, carrying on: %s", exc)

    started = time.perf_counter()
    try:
        extracted = extract_tasks(codemix_text, mode="codemix")
        timings["extract_ms"] = int((time.perf_counter() - started) * 1000)
    except sarvam.SarvamError as exc:
        log.warning("extraction failed: %s %s", exc, exc.body)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ExtractionError as exc:
        return JSONResponse(
            status_code=200,
            content={
                "codemix": codemix_text,
                "english": english_text,
                "tasks": [],
                "confidence": "low",
                "warning": "Heard you, but could not turn it into tasks. Here is the transcript.",
                "timings": timings,
            },
        )

    return JSONResponse(
        content={
            "codemix": codemix_text,
            "english": english_text,
            "tasks": extracted["tasks"],
            "confidence": extracted["confidence"],
            "timings": timings,
        }
    )


class StructureRequest(BaseModel):
    transcript: str = Field(min_length=1, max_length=4000)


@app.post("/api/structure")
def structure(body: StructureRequest) -> JSONResponse:
    """Structure an existing transcript. Used by the paste path and by the benchmark."""
    if not sarvam.has_key():
        raise HTTPException(status_code=503, detail="SARVAM_API_KEY is not set on the server.")
    try:
        extracted = extract_tasks(body.transcript, mode="codemix")
    except sarvam.SarvamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ExtractionError as exc:
        raise HTTPException(status_code=422, detail="Could not turn that text into tasks.") from exc
    return JSONResponse(content=extracted)


@app.post("/api/speak")
def speak(body: SpeakRequest) -> Response:
    if not sarvam.has_key():
        raise HTTPException(status_code=503, detail="SARVAM_API_KEY is not set on the server.")
    try:
        wav = sarvam.speak(body.text, language_code=body.language_code)
    except sarvam.SarvamError as exc:
        log.warning("tts failed: %s %s", exc, exc.body)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return Response(content=wav, media_type="audio/wav")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
