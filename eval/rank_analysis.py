"""Failure analysis: was the right rule FOUND, and did the threshold stop it?

  python -m eval.rank_analysis

For every answerable question, prints where the expected rule ranked in the
top 5 and the top score, next to the tuned t_low. This separates two causes:
  - retrieval failure:  the right rule is not ranked 1st
  - threshold failure:  it IS ranked 1st, but its score is below t_low,
                        so the assistant said "I do not know"
Analysis only: nothing here feeds back into tuning (that would leak the test set).
"""

import csv
import json

from eval.scoring import rule_matches
from src import config
from src.assistant import make_retriever
from src.chunk import load_chunks


def main() -> None:
    chunks = load_chunks()
    rows = []
    for split in ("dev", "test"):
        questions = [q for q in csv.DictReader(open(config.EVAL_DIR / f"{split}_questions.csv", encoding="utf-8"))
                     if q["expected_status"] == "answer"]
        for name in ("tfidf", "tfidf2", "embed"):
            path = config.RESULTS_DIR / f"thresholds_{name}.json"
            if not path.exists():
                continue
            t_low = json.loads(path.read_text())["t_low"]
            retriever = make_retriever(name, chunks)
            first = below = 0
            for q in questions:
                res = retriever.search(q["question"], k=5)
                rank = next((i + 1 for i, (c, _) in enumerate(res) if rule_matches(c.rule_no, q["expected_rule"])), None)
                first += rank == 1
                below += rank == 1 and res[0][1] < t_low
                rows.append({"split": split, "retriever": name, "id": q["id"], "rank": rank or "",
                             "top_score": round(res[0][1], 4), "t_low": t_low})
            print(f"{split:4} {name:6}  right rule ranked 1st: {first}/{len(questions)}   "
                  f"of which below t_low (said 'I do not know'): {below}")

    out = config.RESULTS_DIR / "rank_analysis.csv"
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nPer-question ranks written to {out}")


if __name__ == "__main__":
    main()
