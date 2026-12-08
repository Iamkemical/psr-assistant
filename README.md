# PSR 2021 Assistant: an assistant that knows its limits

ATI 801 · Module 1 · Assignment 2, Option C<br>
Isaac Gabriel · MSc Artificial Intelligence · Matric no. ACE26210006

An assistant that answers questions **only** from four chapters of the Nigerian **Public Service Rules 2021**: Chapter 2 (Appointments),
Chapter 10 (Discipline), Chapter 12 (Leave) and Chapter 13 (Medical, which holds
the sick leave rules). It:

- **quotes** the rule it used, word for word, with the rule number, and never paraphrases;
- says **"I do not know"** when no rule matches well enough;
- adds **"please confirm with your Establishments officer"** when it is unsure;
- **refuses** harmful or out-of-scope requests before searching.

The core uses **TF-IDF retrieval** with no AI model. Three retrievers are evaluated
side by side: `tfidf` (v1, as first designed), `tfidf2` (v2, adds stemming; changed
after v1's test results, using the dev set only) and `embed` (sentence embeddings,
the planned comparison). The scanned PDF is converted to text with OCR (RapidOCR).

## Setup

Python 3.10 or later.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
pip install -r requirements-optional.txt   # embeddings + Streamlit (optional)
python -m pytest                           # unit tests, run on a fictional fixture
```

## Run, step by step

| Step | Command | Output |
|---|---|---|
| 1. Get the document | Download the PSR 2021 PDF to `data/psr_2021.pdf` | |
| 2. Extract text (OCR, ~20 min) | `python -m src.extract --ocr` | `data/psr_2021.txt` |
| 3. Chunk by rule | `python -m src.chunk` | `data/chunks.json` (prints count per chapter) |
| 4. Write questions | copy `eval/all_questions.template.csv` → `eval/all_questions.csv`, about 40 questions | |
| 5. Split, **once** | `python -m eval.split_questions` | `dev_questions.csv` (~15), `test_questions.csv` (≥25) |
| 6. Evaluate | `python -m eval.run_eval` | `eval/results/`: summary, per-question CSVs, calibration chart, tuned thresholds, for `tfidf` (v1), `tfidf2` (v2) and `embed` |
| 6b. Failure analysis | `python -m eval.rank_analysis` | `eval/results/rank_analysis.csv`: was the right rule found, and did the threshold block it? |
| 7. Ask | `python cli.py --retriever embed "How many days of annual leave do I get?"` or `streamlit run app.py` | |

Before step 3, check `RULE_PATTERN`, `CHAPTER_PATTERN`, `SECTION_PATTERN` and
`INCLUDED_CHAPTERS` in `src/config.py` against the extracted text.

## How it works

```
question ──► guardrails.check_request ──refuse──► "I can't help with that"
                 │ ok
                 ▼
          retriever.search (top 5 rules by cosine similarity)
                 │
                 ▼
          guardrails.decide(top score, gap to 2nd)
            top < t_low                      → "I do not know"
            top ≥ t_high and gap ≥ margin    → "According to Rule X: …"
            otherwise                        → quote + "please confirm"
```

- **Chunking** (`src/chunk.py`): one chunk per numbered rule. The chapter and section headings are added to the indexed text, because a rule often doesn't repeat its topic word. Rules over 250 words are split at sentence ends into parts (`-a`, `-b`) that keep the same rule number.
- **TF-IDF** (`src/retrieve_tfidf.py`): single words plus two-word phrases, English stop words removed, sublinear term frequency.
- **Thresholds** are tuned on the dev set only (`eval/run_eval.py`), with an objective that penalises a confident wrong answer three times as hard as it rewards a correct one (`SCORE_WEIGHTS` in `src/config.py`). The test set is then scored once with those thresholds fixed.

## Reproducibility

- The only randomness is the dev/test split. It is seeded (`SEED = 801`) and stratified by category.
- TF-IDF is deterministic. The embedding model name is fixed in `src/config.py`.
- `python -m eval.run_eval` regenerates every number in the report.
- Exact versions used for the reported results are pinned in `requirements.lock.txt`
  (`pip install -r requirements.lock.txt` reproduces the environment).

## Project layout

```
src/        config, extract, chunk, retrievers, guardrails, assistant
eval/       question sets, scoring rubric, split and evaluation scripts, results/
tests/      pytest unit tests and a FICTIONAL fixture (not the real Rules)
cli.py      command-line interface
app.py      Streamlit demo page
```

## Known limitations

- TF-IDF matches words, not meaning, so paraphrased questions can fail (measured against embeddings).
- The assistant can't challenge a false premise. It can only quote the real rule.
- The keyword refusal filter can be bypassed with different wording (one test does this on purpose).
- It only knows the 2021 text. Later amendments by circular are invisible to it.
- The stop-word list removes "not" and "no".

## Accountability

This is a Level 2 *assisted* tool, not an authority. If a public body deployed it,
that body would be mainly accountable for answers acted on. The developer is
accountable for the chunking, the tests and honest reporting of failure rates.

## Use of AI tools

I used **Claude Code (Anthropic, Claude Opus model)** throughout this project. What it did, and what I decided:

| Part of the work | What Claude did | What I did |
|---|---|---|
| Design | Questioned me on each design choice and proposed options with trade-offs | Chose the document (PSR 2021), the chapters, TF-IDF as the core, embeddings as the comparison, the thresholds approach and the scoring rubric |
| Code | Wrote the code and unit tests in `src/`, `eval/`, `tests/`, `cli.py` and `app.py`, and debugged the OCR and chunking against the real PDF | Reviewed and ran it; asked for changes (e.g. adding Chapter 13 for sick leave) |
| OCR and data | Ran the OCR (RapidOCR) and chunking, and checked rule boundaries | Supplied the PDF |
| Test questions | Drafted the 40 questions and proposed each expected rule number from the extracted text | [Confirm: I checked every expected rule number against the PDF before the split] |
| Evaluation | Ran the dev/test evaluation, and built TF-IDF v2 (stemming) after v1's test results, tuning it on the dev set only | Chose to build v2 and keep v1 unchanged for comparison |
| Explanation | Wrote a walkthrough of how the code works | Studied it so that I can explain any part of the code |

Every reported number comes from running `python -m eval.run_eval`, not from the AI. Mistakes in the code or results are my responsibility.
