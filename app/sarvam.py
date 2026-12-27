"""Thin REST client for the Sarvam endpoints this app uses.

Three calls, all on api.sarvam.ai with the api-subscription-key header:
  speech-to-text  (Saaras v4)  - Tanglish audio to text, several output modes
  chat            (Sarvam 105B) - transcript to structured tasks
  text-to-speech  (Bulbul)      - the plan read back in Tamil

No SDK, no framework: requests only, so the whole surface is visible in one file.
"""

from __future__ import annotations

import base64
import json
import os
from typing import Any

import requests

BASE_URL = "https://api.sarvam.ai"
STT_MODEL = "saaras:v4"
CHAT_MODEL = os.environ.get("SARVAM_CHAT_MODEL", "sarvam-105b-conversations")
TTS_MODEL = os.environ.get("SARVAM_TTS_MODEL", "bulbul:v3")
TTS_SPEAKER = os.environ.get("SARVAM_TTS_SPEAKER", "ishita")
DEFAULT_TIMEOUT = 60


class SarvamError(RuntimeError):
    """A Sarvam call failed in a way the caller should show the user."""

    def __init__(self, message: str, status: int | None = None, body: str | None = None):
        super().__init__(message)
        self.status = status
        self.body = body


def api_key() -> str:
    key = os.environ.get("SARVAM_API_KEY", "").strip()
    if not key:
        raise SarvamError("SARVAM_API_KEY is not set. Add it to .env and restart.")
    return key


def has_key() -> bool:
    return bool(os.environ.get("SARVAM_API_KEY", "").strip())


def _headers() -> dict[str, str]:
    return {"api-subscription-key": api_key()}


def _check(response: requests.Response, what: str) -> None:
    if response.ok:
        return
    # 403 = bad or missing key, 402 = out of credits on the speech/text APIs.
    # Both need a different action from the user, so say which it is.
    detail = response.text[:400]
    if response.status_code == 402:
        raise SarvamError("Out of Sarvam credits. Top up on Indus and try again.", 402, detail)
    if response.status_code in (401, 403):
        raise SarvamError("Sarvam rejected the API key. Check SARVAM_API_KEY on Indus.", response.status_code, detail)
    raise SarvamError(f"{what} failed with HTTP {response.status_code}.", response.status_code, detail)


def transcribe(
    audio: bytes,
    filename: str = "clip.webm",
    mode: str = "codemix",
    language_code: str = "ta-IN",
    keyterms: list[str] | None = None,
    model: str = STT_MODEL,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """One clip through Saaras. mode is transcribe, translate, verbatim, translit or codemix."""
    data: dict[str, str] = {"model": model, "mode": mode, "language_code": language_code}
    if keyterms:
        # Keyterms go in as one JSON-encoded array field, up to 50 terms.
        data["keyterms"] = json.dumps(keyterms[:50], ensure_ascii=False)
    response = requests.post(
        f"{BASE_URL}/speech-to-text",
        headers=_headers(),
        files={"file": (filename, audio, "application/octet-stream")},
        data=data,
        timeout=timeout,
    )
    _check(response, "Speech to text")
    return response.json()


def chat_json(
    messages: list[dict[str, str]],
    model: str = CHAT_MODEL,
    temperature: float = 0.1,
    max_tokens: int = 2500,
    reasoning_effort: str | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> str:
    """One non-streaming chat completion, returned as raw text for the caller to parse.

    The default model is sarvam-105b-conversations: same 105B weights, tuned for
    short turns, and it does not spend tokens thinking before it answers, which
    is why a task list comes back in about a second. Point SARVAM_CHAT_MODEL at
    sarvam-105b if you want the reasoning variant; then leave max_tokens roomy,
    because its thinking is billed inside the same budget and an exhausted
    budget returns finish_reason=length with no text.
    """
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if reasoning_effort:
        body["reasoning_effort"] = reasoning_effort
    response = requests.post(
        f"{BASE_URL}/v2/chat/completions",
        headers={**_headers(), "Content-Type": "application/json"},
        json=body,
        timeout=timeout,
    )
    _check(response, "Chat completion")
    payload = response.json()
    try:
        choice = payload["choices"][0]
        content = choice["message"].get("content")
    except (KeyError, IndexError, TypeError) as exc:
        raise SarvamError("Chat completion returned an unexpected shape.", body=str(payload)[:400]) from exc
    if not content:
        reason = choice.get("finish_reason")
        raise SarvamError(
            f"The model returned no text (finish_reason={reason}). Raise max_tokens or lower reasoning_effort.",
            body=str(payload)[:400],
        )
    return content


def speak(
    text: str,
    language_code: str = "ta-IN",
    speaker: str = TTS_SPEAKER,
    model: str = TTS_MODEL,
    sample_rate: int = 22050,
    timeout: int = DEFAULT_TIMEOUT,
) -> bytes:
    """Text to WAV bytes. The API returns base64 in a JSON array."""
    response = requests.post(
        f"{BASE_URL}/text-to-speech",
        headers={**_headers(), "Content-Type": "application/json"},
        json={
            "text": text[:2500],
            "language_code": language_code,
            "speaker": speaker,
            "model": model,
            "speech_sample_rate": sample_rate,
        },
        timeout=timeout,
    )
    _check(response, "Text to speech")
    audios = response.json().get("audios") or []
    if not audios:
        raise SarvamError("Text to speech returned no audio.")
    return base64.b64decode(audios[0])
