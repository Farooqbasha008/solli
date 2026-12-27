"""The measured claim: which Saaras output mode gives better task extraction.

For every clip in bench/audio it runs the same pipeline the app runs, twice:
once on the codemix transcript, once on the English translation. Then it scores
the structured tasks against hand-written gold.

    python bench/synthesize.py      # once, to create the audio from Bulbul
    python bench/run_bench.py       # the numbers

Writes bench/results.md and bench/results.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import sarvam  # noqa: E402
from app.extract import extract_tasks  # noqa: E402
from app.timeparse import resolve_relative, today_ist  # noqa: E402
from bench.wer import wer  # noqa: E402

BENCH = Path(__file__).resolve().parent
AUDIO_EXTS = (".wav", ".webm", ".mp3", ".m4a", ".ogg", ".flac")


def resolve_offset(offset: str | None, today: date) -> str | None:
    """Turn a gold offset such as '+1' or 'next_friday' into a real date."""
    if not offset:
        return None
    if offset.startswith("+"):
        return (today + timedelta(days=int(offset[1:]))).isoformat()
    if offset.startswith("next_"):
        return resolve_relative(offset[5:], today)
    return offset


def audio_for(utterance_id: str, audio_dir: Path) -> Path | None:
    for ext in AUDIO_EXTS:
        candidate = audio_dir / f"{utterance_id}{ext}"
        if candidate.exists():
            return candidate
    return None


def score(gold_tasks: list[dict], predicted: list[dict], today: date) -> dict:
    """Greedy match on keyword hits, then score each field on the matched pairs."""
    used: set[int] = set()
    rows = []
    for gold in gold_tasks:
        keywords = [k.lower() for k in gold.get("keywords", [])]
        best_index, best_hits = None, 0
        for index, task in enumerate(predicted):
            if index in used:
                continue
            text = f"{task.get('title', '')} {task.get('title_ta', '')}".lower()
            hits = sum(1 for keyword in keywords if keyword in text)
            if hits > best_hits:
                best_index, best_hits = index, hits
        if best_index is None:
            rows.append({"matched": False, "keyword_ok": False, "date_ok": False, "time_ok": False, "person_ok": False, "priority_ok": False})
            continue
        used.add(best_index)
        task = predicted[best_index]
        expected_date = resolve_offset(gold.get("date"), today)
        expected_person = (gold.get("person") or "").lower().strip()
        actual_person = (task.get("person") or "").lower().strip()
        rows.append(
            {
                "matched": True,
                "keyword_ok": best_hits == len(keywords) and len(keywords) > 0,
                "date_ok": (task.get("when_date") or None) == (expected_date or None),
                "time_ok": (task.get("when_time") or None) == (gold.get("time") or None),
                "person_ok": (actual_person or None) == (expected_person or None),
                "priority_ok": task.get("priority") == gold.get("priority", "normal"),
                "predicted": task,
            }
        )
    extras = len(predicted) - len(used)
    return {"rows": rows, "extras": max(0, extras)}


def summarise(results: list[dict], key: str) -> dict:
    rows = [row for item in results for row in item["modes"][key]["scoring"]["rows"]]
    total = len(rows) or 1
    return {
        "gold_tasks": len(rows),
        "matched": sum(1 for r in rows if r["matched"]) / total,
        "keyword": sum(1 for r in rows if r["keyword_ok"]) / total,
        "date": sum(1 for r in rows if r["date_ok"]) / total,
        "time": sum(1 for r in rows if r["time_ok"]) / total,
        "person": sum(1 for r in rows if r["person_ok"]) / total,
        "priority": sum(1 for r in rows if r["priority_ok"]) / total,
        "clean": sum(1 for r in rows if r["keyword_ok"] and r["date_ok"] and r["time_ok"] and r["person_ok"]) / total,
    }


def write_reports(results: list[dict], modes: list[str], today: date) -> None:
    """Write bench/results.md and bench/results.json from the collected results."""
    summary = {mode: summarise(results, mode) for mode in modes}
    payload = {"ran_at": today.isoformat(), "clips": len(results), "summary": summary, "results": results}
    (BENCH / "results.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# Solli benchmark", "", f"{len(results)} clips, run {today.isoformat()}.", ""]
    lines.append("| Mode | Tasks matched | All keywords | Date | Time | Person | Priority | Fully clean |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for mode in modes:
        s = summary[mode]
        lines.append(
            f"| {mode} | {s['matched']:.0%} | {s['keyword']:.0%} | {s['date']:.0%} | {s['time']:.0%} | "
            f"{s['person']:.0%} | {s['priority']:.0%} | {s['clean']:.0%} |"
        )
    if "codemix" in summary:
        average = sum(r["modes"]["codemix"]["wer"] for r in results) / len(results)
        lines += ["", f"Word error rate on the codemix transcript: {average:.1%}"]
    lines += ["", "| Clip | Register | WER | " + " | ".join(f"{m} tasks" for m in modes) + " |"]
    lines.append("| --- | --- | --- | " + " | ".join("---" for _ in modes) + " |")
    for entry in results:
        cells = [str(len(entry["modes"][m]["tasks"])) for m in modes]
        lines.append(f"| {entry['id']} | {entry['register']} | {entry['modes'][modes[0]]['wer']:.2f} | " + " | ".join(cells) + " |")
    (BENCH / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio-dir", default=str(BENCH / "audio"))
    parser.add_argument("--modes", default="codemix,translate")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    if not sarvam.has_key():
        print("SARVAM_API_KEY is not set. Export it (or add it to .env) and run again.")
        return 2

    data = json.loads((BENCH / "utterances.json").read_text(encoding="utf-8"))
    utterances = data["utterances"][: args.limit or None]
    audio_dir = Path(args.audio_dir)
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    today = today_ist()

    results = []
    for utterance in utterances:
        path = audio_for(utterance["id"], audio_dir)
        if path is None:
            print(f"skip {utterance['id']}: no audio in {audio_dir}")
            continue
        blob = path.read_bytes()
        entry = {"id": utterance["id"], "register": utterance.get("register", ""), "modes": {}}
        transcripts = {}
        for mode in modes:
            response = sarvam.transcribe(blob, filename=path.name, mode=mode)
            transcripts[mode] = (response.get("transcript") or "").strip()
        for mode in modes:
            transcript = transcripts[mode]
            try:
                extracted = extract_tasks(transcript, mode=mode, today=today)
                predicted = extracted["tasks"]
                confidence = extracted["confidence"]
            except Exception as exc:  # a failed call is a result too, not a crash
                predicted, confidence = [], f"error: {exc}"
            entry["modes"][mode] = {
                "transcript": transcript,
                "wer": wer(utterance["gold"]["codemix"], transcript),
                "tasks": predicted,
                "confidence": confidence,
                "scoring": score(utterance["gold"]["tasks"], predicted, today),
            }
        results.append(entry)
        first = results[-1]["modes"][modes[0]]
        print(f"{utterance['id']}: WER {first['wer']:.2f} · {len(first['tasks'])} tasks")

    if not results:
        print("No audio found. Run `python bench/synthesize.py` first.")
        return 1

    write_reports(results, modes, today)
    lines = (BENCH / "results.md").read_text(encoding="utf-8").splitlines()
    print()
    print("\n".join(lines[: 6 + len(modes)]))
    print("\nWrote bench/results.md and bench/results.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
