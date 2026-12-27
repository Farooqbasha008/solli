"""Create the benchmark audio from Bulbul, so the eval runs without a recording session.

Synthetic speech is cleaner than a real person on a phone mic, so treat these
numbers as an upper bound. Record the same 16 lines yourself and drop the files
into bench/audio/ with the same names to measure the real thing; run_bench.py
prefers whatever is there.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import sarvam  # noqa: E402

BENCH = Path(__file__).resolve().parent


def main() -> int:
    if not sarvam.has_key():
        print("SARVAM_API_KEY is not set. Export it and run again.")
        return 2
    data = json.loads((BENCH / "utterances.json").read_text(encoding="utf-8"))
    audio_dir = BENCH / "audio"
    audio_dir.mkdir(exist_ok=True)
    for utterance in data["utterances"]:
        target = audio_dir / f"{utterance['id']}.wav"
        if target.exists():
            print(f"have {target.name}")
            continue
        audio = sarvam.speak(utterance["say"], language_code="ta-IN")
        target.write_bytes(audio)
        print(f"wrote {target.name} ({len(audio) // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
