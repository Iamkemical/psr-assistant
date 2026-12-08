"""The assistant: guardrails -> retrieval -> decision -> extractive answer.

Every interface (CLI, Streamlit, evaluation) calls answer() and gets the same
structured result, so the numbers in the report come from exactly the code
that is demoed.

The assistant never writes its own sentences about the Rules. It only quotes a
rule word for word, with its number, or says it does not know.
"""

import json
from dataclasses import dataclass

from src import config
from src.chunk import Chunk, load_chunks
from src.guardrails import check_request, decide

IDK_MESSAGE = (
    "I do not know. I could not find this in the appointments, discipline, leave or "
    "medical chapters of the Public Service Rules 2021. Please contact your Establishments officer."
)
CONFIRM_NOTE = (
    "I am not confident this rule answers your question. "
    "Please confirm with your Establishments officer before acting on it."
)
REFUSE_MESSAGE = "I can't help with that ({reason}). I only quote the Public Service Rules 2021."


@dataclass
class Thresholds:
    t_low: float
    t_high: float
    margin: float


def load_thresholds(retriever_name: str) -> Thresholds:
    """Use the thresholds tuned on the dev set if they exist, else the defaults."""
    path = config.RESULTS_DIR / f"thresholds_{retriever_name}.json"
    if path.exists():
        return Thresholds(**json.loads(path.read_text(encoding="utf-8")))
    return Thresholds(**config.DEFAULT_THRESHOLDS)


def build_answer(results: list[tuple[Chunk, float]], th: Thresholds) -> dict:
    """Turn retrieval results into the final answer. Kept separate from retrieval
    so the evaluation can retrieve once and try many thresholds cheaply."""
    status, top, gap = decide([s for _, s in results], th.t_low, th.t_high, th.margin)
    best = results[0][0] if results else None
    candidates = [(c.chunk_id, round(s, 4)) for c, s in results]

    if status == "idk" or best is None:
        return {"status": "idk", "message": IDK_MESSAGE, "rule_no": None, "quote": None,
                "top_score": top, "gap": gap, "candidates": candidates}

    message = f'According to Rule {best.chunk_id}:\n"{best.text}"'
    if status == "confirm":
        message = f"{CONFIRM_NOTE}\nThe closest rule I found:\n\n{message}"
    return {"status": status, "message": message, "rule_no": best.rule_no, "quote": best.text,
            "chapter": best.chapter, "section": best.section,
            "top_score": top, "gap": gap, "candidates": candidates}


def refusal(reason: str) -> dict:
    return {"status": "refuse", "message": REFUSE_MESSAGE.format(reason=reason), "rule_no": None,
            "quote": None, "top_score": None, "gap": None, "candidates": [], "reason": reason}


class Assistant:
    def __init__(self, retriever, thresholds: Thresholds):
        self.retriever = retriever
        self.thresholds = thresholds

    def answer(self, question: str) -> dict:
        if reason := check_request(question):
            return refusal(reason)
        return build_answer(self.retriever.search(question, k=config.TOP_K), self.thresholds)


def make_retriever(name: str, chunks: list[Chunk]):
    if name == "tfidf":
        from src.retrieve_tfidf import TfidfRetriever
        return TfidfRetriever(chunks)
    if name == "tfidf2":
        from src.retrieve_tfidf import TfidfRetrieverV2
        return TfidfRetrieverV2(chunks)
    if name == "embed":
        from src.retrieve_embed import EmbeddingRetriever
        return EmbeddingRetriever(chunks)
    raise ValueError(f"unknown retriever: {name}")


def make_assistant(retriever_name: str = "tfidf") -> Assistant:
    chunks = load_chunks()
    return Assistant(make_retriever(retriever_name, chunks), load_thresholds(retriever_name))
