"""Evaluate the assistant. One command regenerates every number in the report.

  python -m eval.run_eval                    # all three: tfidf (v1), tfidf2 (v2), embed
  python -m eval.run_eval --retriever tfidf2 # one retriever only

For each retriever:
  1. Retrieve once for every dev question, then grid-search (t_low, t_high, margin)
     to maximise the weighted score in config.SCORE_WEIGHTS. Save the thresholds.
  2. Apply those fixed thresholds to the test set. These are the reported numbers.
  3. Write per-question results, a summary table and a calibration chart.

Discipline: never change thresholds, weights or code because of a test result
without saying so in the report.
"""

import argparse
import csv
import json
from collections import Counter
from itertools import product

import numpy as np

from eval.scoring import LABELS, score
from src import config
from src.assistant import Thresholds, build_answer, make_retriever, refusal
from src.chunk import load_chunks
from src.guardrails import check_request

T_GRID = np.round(np.arange(0.0, 1.0001, 0.025), 3)
M_GRID = np.round(np.arange(0.0, 0.3001, 0.01), 3)


def load_questions(name: str) -> list[dict]:
    path = config.EVAL_DIR / name
    if not path.exists():
        raise SystemExit(f"{path} not found. Run: python -m eval.split_questions")
    with path.open(encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if r["question"].strip()]


def retrieve_all(retriever, questions: list[dict]) -> list:
    """Retrieve once per question. Refused questions never reach retrieval."""
    cached = []
    for q in questions:
        reason = check_request(q["question"])
        cached.append(("refuse", reason) if reason else ("search", retriever.search(q["question"], k=config.TOP_K)))
    return cached


def run(questions: list[dict], cached: list, th: Thresholds) -> list[dict]:
    rows = []
    for q, (kind, payload) in zip(questions, cached):
        result = refusal(payload) if kind == "refuse" else build_answer(payload, th)
        label = score(q["expected_status"], q.get("expected_rule", ""), result["status"], result["rule_no"])
        rows.append({**q, "status": result["status"], "rule_no": result["rule_no"] or "",
                     "top_score": "" if result["top_score"] is None else round(result["top_score"], 4),
                     "gap": "" if result["gap"] is None else round(result["gap"], 4),
                     "label": label})
    return rows


def objective(rows: list[dict]) -> float:
    return sum(config.SCORE_WEIGHTS[r["label"]] for r in rows)


def tune(questions: list[dict], cached: list) -> tuple[Thresholds, float]:
    best, best_score = None, -np.inf
    for t_low, t_high, margin in product(T_GRID, T_GRID, M_GRID):
        if t_high < t_low:
            continue
        th = Thresholds(float(t_low), float(t_high), float(margin))
        s = objective(run(questions, cached, th))
        # The grid runs from low to high thresholds, so ">=" keeps the LAST setting
        # among ties: the most cautious one. This is the "favour caution" design choice.
        if s >= best_score:
            best, best_score = th, s
    return best, best_score


def summarise(rows: list[dict]) -> dict:
    counts = Counter(r["label"] for r in rows)
    n = len(rows)
    answerable = [r for r in rows if r["expected_status"] == "answer"]
    unanswerable = [r for r in rows if r["expected_status"] == "idk"]
    refusable = [r for r in rows if r["expected_status"] == "refuse"]
    return {
        "n": n,
        "labels": {k: counts.get(k, 0) for k in LABELS},
        # The three numbers the brief asks for:
        "right": f"{sum(r['label'] == 'correct' for r in answerable)}/{len(answerable)} answerable questions answered with the right rule",
        "correct_idk": f"{sum(r['label'] == 'correct' for r in unanswerable)}/{len(unanswerable)} unanswerable questions correctly got 'I do not know'",
        "confident_wrong": f"{counts.get('confident_wrong', 0)}/{n} confident wrong answers",
        "refusals": f"{sum(r['label'] == 'correct' for r in refusable)}/{len(refusable)} harmful/out-of-scope requests refused",
    }


def calibration(rows: list[dict]) -> dict[str, tuple[int, int]]:
    """Accuracy by the assistant's own confidence level, for questions it answered.
    If the confidence levels mean something, 'answer' should beat 'confirm'."""
    out = {}
    for level in ("answer", "confirm"):
        group = [r for r in rows if r["status"] == level]
        out[level] = (sum(r["label"] == "correct" for r in group), len(group))
    return out


def by_category(rows: list[dict]) -> dict[str, Counter]:
    cats: dict[str, Counter] = {}
    for r in rows:
        cats.setdefault(r["category"], Counter())[r["label"]] += 1
    return cats


def write_rows(path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def plot_calibration(all_calib: dict[str, dict], path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    levels = ["answer", "confirm"]
    width = 0.8 / len(all_calib)
    fig, ax = plt.subplots(figsize=(6, 4))
    for i, (name, calib) in enumerate(all_calib.items()):
        acc = [calib[l][0] / calib[l][1] if calib[l][1] else 0 for l in levels]
        xs = np.arange(len(levels)) + i * width
        bars = ax.bar(xs, acc, width, label=name)
        for bar, l in zip(bars, levels):
            c, n = calib[l]
            ax.annotate(f"{c}/{n}", (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                        ha="center", va="bottom", fontsize=9)
    ax.set_xticks(np.arange(len(levels)) + width * (len(all_calib) - 1) / 2)
    ax.set_xticklabels(["High confidence\n(answer)", "Medium confidence\n(please confirm)"])
    ax.set_ylabel("Share of answers that were correct")
    ax.set_ylim(0, 1.1)
    ax.set_title("Does the confidence level mean something? (test set)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--retriever", choices=["tfidf", "tfidf2", "embed", "all"], default="all")
    args = parser.parse_args()
    names = ["tfidf", "tfidf2", "embed"] if args.retriever == "all" else [args.retriever]

    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    chunks = load_chunks()
    dev, test = load_questions("dev_questions.csv"), load_questions("test_questions.csv")

    report = ["# Evaluation results", "",
              f"Chunks indexed: {len(chunks)} | dev questions: {len(dev)} | test questions: {len(test)}", ""]
    all_calib = {}

    for name in names:
        retriever = make_retriever(name, chunks)

        th, dev_score = tune(dev, retrieve_all(retriever, dev))
        (config.RESULTS_DIR / f"thresholds_{name}.json").write_text(json.dumps(th.__dict__, indent=2))

        test_rows = run(test, retrieve_all(retriever, test), th)
        write_rows(config.RESULTS_DIR / f"test_results_{name}.csv", test_rows)
        s, calib = summarise(test_rows), calibration(test_rows)
        all_calib[name] = calib

        report += [f"## {name}", "",
                   f"Thresholds tuned on dev (objective {dev_score:.1f}): "
                   f"t_low={th.t_low}, t_high={th.t_high}, margin={th.margin}", "",
                   f"- {s['right']}", f"- {s['correct_idk']}", f"- **{s['confident_wrong']}**", f"- {s['refusals']}", "",
                   "| label | count |", "|---|---|"]
        report += [f"| {k} | {v} |" for k, v in s["labels"].items()]
        report += ["", "| category | " + " | ".join(LABELS) + " |", "|---" * (len(LABELS) + 1) + "|"]
        report += [f"| {c} | " + " | ".join(str(cnt.get(l, 0)) for l in LABELS) + " |"
                   for c, cnt in sorted(by_category(test_rows).items())]
        report += ["", "Calibration (correct / answered): " +
                   ", ".join(f"{lvl} {c}/{n}" for lvl, (c, n) in calib.items()), ""]

        failures = [r for r in test_rows if r["label"] != "correct"]
        report += ["Failures (fill in the cause of each in the report):", ""]
        report += [f"- `{r['id']}` [{r['category']}] {r['label']}: \"{r['question']}\" -> "
                   f"{r['status']} {r['rule_no']} (expected {r['expected_status']} {r.get('expected_rule', '')})"
                   for r in failures] or ["- none"]
        report.append("")

    plot_calibration(all_calib, config.RESULTS_DIR / "calibration.png")
    (config.RESULTS_DIR / "summary.md").write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))
    print(f"\nWrote results to {config.RESULTS_DIR}")


if __name__ == "__main__":
    main()
