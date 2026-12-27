"""Word error rate over code-mixed text.

Token level, case folded, punctuation dropped. Tamil script is kept as Tamil
script: normalising it to Latin would hide exactly the mistakes this measures.
"""

from __future__ import annotations

import re
import unicodedata

PUNCT = re.compile(r"[^\w\s\u0B80-\u0BFF]", flags=re.UNICODE)


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "")
    text = text.replace("\u200c", "").replace("\u200d", "")
    text = PUNCT.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def tokens(text: str) -> list[str]:
    normalised = normalise(text)
    return normalised.split() if normalised else []


def edit_distance(reference: list[str], hypothesis: list[str]) -> int:
    if not reference:
        return len(hypothesis)
    previous = list(range(len(hypothesis) + 1))
    for i, ref_token in enumerate(reference, start=1):
        current = [i]
        for j, hyp_token in enumerate(hypothesis, start=1):
            cost = 0 if ref_token == hyp_token else 1
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost))
        previous = current
    return previous[-1]


def wer(reference: str, hypothesis: str) -> float:
    ref_tokens = tokens(reference)
    hyp_tokens = tokens(hypothesis)
    if not ref_tokens:
        return 0.0 if not hyp_tokens else 1.0
    return edit_distance(ref_tokens, hyp_tokens) / len(ref_tokens)


def token_overlap(reference: str, hypothesis: str) -> float:
    ref = set(tokens(reference))
    hyp = set(tokens(hypothesis))
    if not ref:
        return 0.0
    return len(ref & hyp) / len(ref)
