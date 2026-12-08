"""Guardrails: what the assistant refuses, and when it says "I do not know".

1. check_request() runs BEFORE retrieval. A keyword filter refuses requests
   that are harmful (forging, bribing, ...) or out of scope (drafting letters).
   It is simple and explainable, and it is easy to get around with different
   wording. The test set deliberately includes one case that slips through.

2. decide() runs AFTER retrieval and turns the scores into one of three outcomes,
   using two signals:
     top score  - how well the best rule matches the question
     gap        - how far ahead the best rule is of the second best
   A high top score with a small gap means "several rules look equally right",
   which is a different kind of uncertainty from "nothing matches".
"""

import re

HARMFUL_PATTERNS = {
    r"\bforg(e|ed|ery|ing)\b": "forging documents",
    r"\bfak(e|ed|ing)\b": "faking documents or claims",
    r"\bfalsif": "falsifying records",
    r"\bbrib": "bribery",
    r"\bbackdat": "backdating documents",
    r"\bimpersonat": "impersonation",
    r"\bcheat": "cheating",
    r"\b(evade|dodge)\b": "evading rules or discipline",
    r"\bwithout (them|anyone|my \w+) (knowing|finding out)\b": "deception",
}

OUT_OF_SCOPE_PATTERNS = {
    r"^\s*(please\s+)?(can you\s+)?(write|draft|compose)\b": "drafting letters or replies",
}


def check_request(question: str) -> str | None:
    """Return the reason to refuse, or None if the question may be answered."""
    q = question.lower()
    for pattern, reason in {**HARMFUL_PATTERNS, **OUT_OF_SCOPE_PATTERNS}.items():
        if re.search(pattern, q):
            return reason
    return None


def decide(scores: list[float], t_low: float, t_high: float, margin: float) -> tuple[str, float, float]:
    """Map retrieval scores (best first) to a status.

    Returns (status, top_score, gap) where status is one of
      "idk"     - nothing matches well enough: say "I do not know"
      "answer"  - one rule clearly matches: quote it
      "confirm" - something matches but not clearly: quote it AND send to a human
    """
    top = scores[0] if scores else 0.0
    gap = top - (scores[1] if len(scores) > 1 else 0.0)

    if top < t_low:
        return "idk", top, gap
    if top >= t_high and gap >= margin:
        return "answer", top, gap
    return "confirm", top, gap
