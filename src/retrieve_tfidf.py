"""Core retriever: TF-IDF + cosine similarity.

TF-IDF gives each word in a chunk a weight:
  tf  = how often the word appears in this chunk (dampened with 1 + log(tf),
        so a word repeated ten times doesn't count ten times as much),
  idf = how rare the word is across all chunks (rare words are more telling).
Each chunk becomes a vector of these weights. The question is turned into a
vector the same way, and the score is the cosine of the angle between them:
1.0 = same direction (same words in the same proportions), 0.0 = no shared words.
"""

import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from src.chunk import Chunk


class TfidfRetriever:
    name = "tfidf"

    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        self.vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),     # single words and two-word phrases ("annual leave")
            stop_words="english",   # drop "the", "of", ... NOTE: also drops "not"/"no"
            sublinear_tf=True,      # use 1 + log(tf) instead of raw counts
        )
        self.matrix = self.vectorizer.fit_transform([c.index_text() for c in chunks])

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        """Return the k best chunks with their cosine scores, best first."""
        q = self.vectorizer.transform([query])
        # TfidfVectorizer L2-normalises every row, so a dot product IS the cosine.
        scores = (self.matrix @ q.T).toarray().ravel()
        top = np.argsort(-scores, kind="stable")[:k]
        return [(self.chunks[i], float(scores[i])) for i in top]


# ------------------------------------------------------------------ version 2
# Added AFTER version 1 scored 0/16 on the test set. Both changes were chosen and
# checked on the DEV set only, and target causes seen there:
#   1. Word forms: "leave"/"leaves", "appoint"/"appointment", "probation"/
#      "probationary" counted as different words. A small suffix-stripping
#      stemmer maps them to one form.
#   2. Rule titles ("Maternity Leave Duration") name what a rule is about more
#      precisely than its body, so the title can be counted TITLE_WEIGHT times.
# Dev-set results (9 answerable questions; right rule ranked 1st / in top 3):
#   v1 3/9, 4/9 | stemming, title x1 3/9, 5/9 | title x2 2/9, 5/9 |
#   title x3 2/9, 5/9 | stemming without headings 3/9, 5/9
# Extra title weight HURT, so it is set to 1 (title counted once, as in v1).
# Stemming helps the right rule into the top 3 but rarely into 1st place.
# Version 1 is kept unchanged above so both can be reported side by side.

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS  # noqa: E402

TITLE_WEIGHT = 1
SUFFIXES = ("ments", "ment", "ings", "ing", "ies", "ied", "ary", "als", "al", "ed", "es", "s")


def simple_stem(word: str) -> str:
    """Strip one common suffix, then a trailing 'e', keeping at least 3 letters.
    leaves -> leav, leave -> leav, appointment -> appoint, probationary -> probation.
    Crude on purpose: every step can be explained, and it is applied the same
    way to the rules and to the question, so both end up in the same form."""
    for suffix in SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)]
            break
    if word.endswith("e") and len(word) > 3:
        word = word[:-1]
    return word


def stem_analyzer(text: str) -> list[str]:
    """Lowercase -> split into words -> drop stop words -> stem -> add two-word phrases."""
    words = [simple_stem(w) for w in re.findall(r"[a-z]+", text.lower()) if w not in ENGLISH_STOP_WORDS]
    return words + [f"{a} {b}" for a, b in zip(words, words[1:])]


class TfidfRetrieverV2(TfidfRetriever):
    name = "tfidf2"

    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        self.vectorizer = TfidfVectorizer(analyzer=stem_analyzer, sublinear_tf=True)
        texts = [" ".join([c.title] * TITLE_WEIGHT + [c.chapter, c.section, c.text]) for c in chunks]
        self.matrix = self.vectorizer.fit_transform(texts)
