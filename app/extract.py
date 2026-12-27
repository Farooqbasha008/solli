"""Transcript to structured tasks.

One prompt, one model (Sarvam 105B), and then a validation pass that refuses to
show a date or time the model invented. Everything here is stdlib only, so the
tests run without an API key.
"""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

from . import sarvam
from .timeparse import clean_date, clean_time, today_ist

PROMPT_VERSION = "extract-v1"

SYSTEM_PROMPT = """You turn code-mixed Tamil-English (Tanglish) speech transcripts into a short, honest task list.

The transcript comes from Sarvam Saaras in codemix mode: Tamil words appear in Tamil script, English words in Latin script, numbers as digits. It is speech, so expect fillers, false starts and no punctuation. Structure what the speaker said. Never add a task they did not say.

Return exactly one JSON object, no prose and no markdown fences:
{"tasks": [{"title": "Call Amma", "title_ta": "அம்மாவை கூப்பிடணும்", "when_date": "2026-12-28" | null, "when_time": "09:00" | null, "person": "Amma" | null, "place": null, "priority": "low" | "normal" | "high"}], "confidence": "high" | "medium" | "low"}

Rules:
- One task per distinct thing the speaker says they will do. Something they already did is not a task.
- title: short English imperative, at most 60 characters, no trailing full stop.
- title_ta: the same task in natural spoken Tamil (Tamil script), at most 60 characters.
- Dates: today is {today}, which is a {weekday}, timezone Asia/Kolkata. Resolve relative words against that date: indhaiku or இன்று is today, naalaikku or நாளை is tomorrow, நாளை மறுநாள் is the day after, next week is the coming Monday, a bare weekday is its next occurrence and today does not count. If no date is said, use null. Never guess a date.
- Times: காலையில் or kaalaila is 09:00, மதியம் is 14:00, சாயங்காலம் is 18:00, இரவு is 20:00. A clock time like 9 mani or 9 o'clock is 09:00, unless they say evening or night, which makes it 21:00. If no time is said, use null. Never guess a time.
- person: who the task is with or about, named as spoken (Amma, Dr Ravi, Suresh), else null.
- place: only when a place is named, else null.
- priority: high only when the speaker calls it urgent or the deadline is within 24 hours, low when they say it can wait, otherwise normal.
- Keep names and numbers exactly as spoken. Do not translate a person's name.
- If the transcript holds no actionable task, return {"tasks": [], "confidence": "low"}."""

USER_TEMPLATE = "Transcript ({mode} mode):\n{transcript}"


class ExtractionError(RuntimeError):
    """The model answered, but not with usable JSON."""

    def __init__(self, message: str, raw: str = ""):
        super().__init__(message)
        self.raw = raw


def build_messages(transcript: str, mode: str = "codemix", today: date | None = None) -> list[dict[str, str]]:
    day = today or today_ist()
    # The prompt holds JSON braces, so it is filled by replacement, not str.format.
    system = SYSTEM_PROMPT.replace("{today}", day.isoformat()).replace("{weekday}", day.strftime("%A"))
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": USER_TEMPLATE.format(mode=mode, transcript=transcript.strip())},
    ]


def _strip_fences(raw: str) -> str:
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ExtractionError("The model did not return JSON.", raw)
    return text[start : end + 1]


def normalise_task(task: dict[str, Any], today: date | None = None) -> dict[str, Any] | None:
    """Keep a task only if it has a usable title. Drop invented dates and times."""
    if not isinstance(task, dict):
        return None
    title = str(task.get("title") or "").strip().rstrip(".")
    if not title:
        return None
    title = title[:120]
    title_ta = str(task.get("title_ta") or "").strip()
    priority = str(task.get("priority") or "normal").strip().lower()
    if priority not in {"low", "normal", "high"}:
        priority = "normal"

    def _text(key: str) -> str | None:
        value = task.get(key)
        if value is None:
            return None
        value = str(value).strip()
        if value.lower() in {"", "null", "none", "n/a"}:
            return None
        return value[:80]

    return {
        "title": title,
        "title_ta": title_ta[:120] or None,
        "when_date": clean_date(task.get("when_date"), today),
        "when_time": clean_time(task.get("when_time")),
        "person": _text("person"),
        "place": _text("place"),
        "priority": priority,
    }


def parse_response(raw: str, today: date | None = None) -> dict[str, Any]:
    payload = json.loads(_strip_fences(raw))
    if not isinstance(payload, dict):
        raise ExtractionError("The model returned JSON that is not an object.", raw)
    tasks = payload.get("tasks")
    if tasks is None:
        tasks = []
    if not isinstance(tasks, list):
        raise ExtractionError("The model's tasks field is not a list.", raw)
    clean = [t for t in (normalise_task(item, today) for item in tasks) if t]
    confidence = str(payload.get("confidence") or "medium").strip().lower()
    if confidence not in {"high", "medium", "low"}:
        confidence = "medium"
    return {"tasks": clean, "confidence": confidence}


def extract_tasks(transcript: str, mode: str = "codemix", today: date | None = None) -> dict[str, Any]:
    raw = sarvam.chat_json(build_messages(transcript, mode=mode, today=today))
    return parse_response(raw, today)
