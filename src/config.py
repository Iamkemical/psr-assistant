"""Central settings for the PSR assistant.

Everything you might need to tune or adapt to the real PDF lives here,
so the rest of the code never hard-codes a path, pattern or threshold.
"""

from pathlib import Path

# ---------------------------------------------------------------- paths
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PDF_PATH = DATA_DIR / "psr_2021.pdf"      # put the downloaded Rules here
TEXT_PATH = DATA_DIR / "psr_2021.txt"     # written by src/extract.py
CHUNKS_PATH = DATA_DIR / "chunks.json"    # written by src/chunk.py
EVAL_DIR = ROOT / "eval"
RESULTS_DIR = EVAL_DIR / "results"

# ---------------------------------------------------------------- reproducibility
# The only randomness in the project is the dev/test split of questions.
SEED = 801

# ---------------------------------------------------------------- chunking
# Matched to the 2021 PDF. A rule starts a line with a six-digit number (first two
# digits = chapter), then any mix of ":", ".", "-", "–", e.g. "020301: - Officers ...",
# "020302. – Within ...", "040210 – All ...", '120101: - "Leave" is ...',
# "020401 There ...". Groups: (number)(separator)(text).
# src/chunk.py adds two checks so a cross-reference that happens to start a line
# ("020206(f).", "040206, if the ...", "120212. If he ..." inside Chapter 2) is
# NOT mistaken for a new rule:
#   - the number's first two digits must match the chapter it appears in;
#   - with only a space as separator, the text must start with a capital/quote/"(".
RULE_PATTERN = r"^\s*(\d{6})(\s*[.:;]\s*[-–—]*|\s*[-–—]+|\s+)\s*(.*)$"
# OCR sometimes drops the space ("SECTION3:-"), hence \s* before the number.
CHAPTER_PATTERN = r"^\s*CHAPTER\s*(\d+|[IVXLC]+)\b[\s\-–:.]*(.*)$"
SECTION_PATTERN = r"^\s*SECTION\s*(\d+|[IVXLC]+)\b[\s\-–:.]*(.*)$"

# Two-digit chapter prefixes to keep. In the 2021 edition:
#   02 = Appointments and Leaving the Service, 10 = Discipline, 12 = Leave,
#   13 = Medical and Dental Procedures (holds the sick leave rules).
# (Chapter 3 is Prescribed Examination, NOT discipline as in older editions.)
INCLUDED_CHAPTERS: set[str] | None = {"02", "10", "12", "13"}

# Rules longer than this are split into parts "-a", "-b", ... at sentence ends.
MAX_CHUNK_WORDS = 250

# ---------------------------------------------------------------- retrieval
TOP_K = 5
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

# Used only until eval/run_eval.py has tuned and saved thresholds on the dev set.
#   top score <  t_low                       -> "I do not know"
#   top score >= t_high and gap >= margin    -> answer
#   anything in between                      -> answer + "please confirm"
DEFAULT_THRESHOLDS = {"t_low": 0.10, "t_high": 0.30, "margin": 0.05}

# ---------------------------------------------------------------- evaluation
# Tuning objective on the dev set. A confident wrong answer is the worst outcome
# (someone acts on it), so it is penalised three times as hard as a correct
# answer is rewarded. Changing these weights is a stated design choice.
SCORE_WEIGHTS = {
    "correct": 1.0,
    "unnecessary_idk": 0.0,
    "wrong_flagged": -1.0,
    "confident_wrong": -3.0,
}

# Fraction of all questions that go to the dev (tuning) set; ~15 of 40.
DEV_FRACTION = 15 / 40
