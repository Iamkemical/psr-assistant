"""Split eval/all_questions.csv into dev (tuning) and test (reporting) sets.

  python -m eval.split_questions

Run this ONCE, before any evaluation. The split is stratified by category
(every category appears in both sets) and seeded, so it is reproducible.
It refuses to overwrite an existing test set: re-splitting after seeing
results would quietly let the test set leak into tuning.
"""

import argparse
import csv
import random

from src import config

ALL_PATH = config.EVAL_DIR / "all_questions.csv"
DEV_PATH = config.EVAL_DIR / "dev_questions.csv"
TEST_PATH = config.EVAL_DIR / "test_questions.csv"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="overwrite an existing split")
    args = parser.parse_args()

    if TEST_PATH.exists() and not args.force:
        raise SystemExit(f"{TEST_PATH} already exists. The split should be done once; use --force only if you must.")
    if not ALL_PATH.exists():
        raise SystemExit(f"{ALL_PATH} not found. Copy all_questions.template.csv and write your questions.")

    with ALL_PATH.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = [r for r in reader if r["question"].strip() and not r["id"].startswith("#")]

    # Every answerable question needs a verified rule number BEFORE the split,
    # otherwise the expected outcome would be filled in after seeing results.
    missing = [r["id"] for r in rows if r["expected_status"] == "answer"
               and r.get("expected_rule", "").strip() in ("", "TODO")]
    if missing:
        raise SystemExit(f"Fill in expected_rule (checked against the PDF) for: {', '.join(missing)}")

    rng = random.Random(config.SEED)
    by_category: dict[str, list[dict]] = {}
    for r in rows:
        by_category.setdefault(r["category"], []).append(r)

    dev, test = [], []
    for category in sorted(by_category):
        group = by_category[category]
        rng.shuffle(group)
        n_dev = round(len(group) * config.DEV_FRACTION)
        if len(group) >= 2:
            n_dev = min(max(n_dev, 1), len(group) - 1)   # at least one in each set
        dev += group[:n_dev]
        test += group[n_dev:]

    for path, subset in ((DEV_PATH, dev), (TEST_PATH, test)):
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(sorted(subset, key=lambda r: r["id"]))

    print(f"dev: {len(dev)} questions -> {DEV_PATH.name}")
    print(f"test: {len(test)} questions -> {TEST_PATH.name}")
    if len(test) < 25:
        print("WARNING: the brief requires at least 25 test questions. Write more and re-split with --force.")


if __name__ == "__main__":
    main()
