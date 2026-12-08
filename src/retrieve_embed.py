"""Comparison retriever: sentence embeddings + cosine similarity.

A small pretrained model maps each text to a 384-number vector so that texts
with similar *meaning* land close together, even with no words in common
("stay home after giving birth" vs "maternity leave"). That is the weakness
of TF-IDF this comparison is meant to measure, and the price is a model whose
internals we can't inspect.

Needs the optional dependency:  pip install -r requirements-optional.txt
"""

import numpy as np

from src import config
from src.chunk import Chunk


class EmbeddingRetriever:
    name = "embed"

    def __init__(self, chunks: list[Chunk], model_name: str = config.EMBED_MODEL):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise SystemExit("Install the optional dependencies: pip install -r requirements-optional.txt") from exc

        self.chunks = chunks
        self.model = SentenceTransformer(model_name, device="cpu")
        # normalize_embeddings=True makes every vector length 1, so dot product = cosine.
        self.matrix = self.model.encode(
            [c.index_text() for c in chunks], normalize_embeddings=True, show_progress_bar=False
        )

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        q = self.model.encode([query], normalize_embeddings=True, show_progress_bar=False)[0]
        scores = self.matrix @ q
        top = np.argsort(-scores, kind="stable")[:k]
        return [(self.chunks[i], float(scores[i])) for i in top]
