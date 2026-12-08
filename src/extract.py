"""Step 1: PDF -> plain text.

Usage:
  python -m src.extract                 # text-based PDF (fast)
  python -m src.extract --ocr           # scanned PDF: OCR every page (slow, ~1-3 s/page)
  python -m src.extract --ocr --first 10 --last 12   # try a few pages first

Writes data/psr_2021.txt.

The 2021 Rules are a scanned PDF with a two-column layout: the rule text on the
left and a short rule title in the right-hand margin ("Period of Probation").
The gap between the columns is narrow and moves from page to page, so each
page's gap is found from the image and the two columns are OCR'd separately. Each margin title is written as
a "[[TITLE]] ..." line placed just after the body line it sits beside, and
src/chunk.py attaches it to that rule.
"""

import argparse
import re
from pathlib import Path

from src import config

_RULE_RE = re.compile(config.RULE_PATTERN)
TITLE_MARKER = "[[TITLE]]"
PAGE_MARKER = "=== page"

# Layout of the scanned pages, as fractions of the page size (measured on the 2021 PDF).
# The body/margin split is NOT fixed: it is measured on every page (find_margin_split).
HEADER_Y = 0.075      # boxes above this are the running header
FOOTER_Y = 0.96       # boxes below this are page furniture


def extract_text(pdf_path: Path, first: int | None = None, last: int | None = None) -> str:
    """Text-layer extraction for PDFs that are not scanned."""
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    pages = reader.pages[(first - 1 if first else 0):(last if last else None)]
    return clean_text("\n".join(page.extract_text() or "" for page in pages))


def match_rule(line: str, chapter_no: str | None = None) -> tuple[str, str] | None:
    """If `line` starts a new rule, return (rule_number, text); otherwise None.

    A line that merely starts with a rule number may be a cross-reference
    ("020206(f).", "040206, if the ..."), so two extra checks apply:
      - if chapter_no is known, the number's first two digits must match it;
      - if the only separator is a space, the text must start like a sentence
        (capital letter, opening quote or "(").
    """
    m = _RULE_RE.match(line)
    if not m:
        return None
    number, separator, text = m.group(1), m.group(2), m.group(3)
    if chapter_no and chapter_no.isdigit() and int(number[:2]) != int(chapter_no):
        return None
    if not separator.strip() and not (text[:1].isupper() or text[:1] in "(\"'‘“"):
        return None
    return number, text


def find_margin_split(gray, header_y: int, footer_y: int) -> int | None:
    """Find the x position of the blank vertical strip between body and margin.

    Counts dark pixels in every column of the text area, then looks for the
    emptiest column between 60% and 92% of the page width. If even that column
    contains text, the page has no margin column and None is returned.
    The gap is narrow and moves from page to page, so it is measured per page.
    """
    import numpy as np

    area = gray[header_y:footer_y] < 128                 # True where ink is
    width = gray.shape[1]
    # Drop horizontal ruled lines (rows that are mostly ink): they cross the gap.
    area = area[area.sum(axis=1) < 0.5 * width]
    ink_per_column = area.sum(axis=0)
    window = np.convolve(ink_per_column, np.ones(9), mode="same")   # need ~9 px of blank
    ink_right = np.cumsum(ink_per_column[::-1])[::-1]    # ink from column x to the edge

    lo, hi = int(0.60 * width), int(0.92 * width)
    # A real gap is blank AND has a margin column (some ink) to its right.
    candidates = [x for x in range(lo, hi) if window[x] <= 9 * 2 and ink_right[x] > 200]
    if not candidates:
        return None
    return min(candidates, key=lambda x: (window[x], x))


def ocr_pdf(pdf_path: Path, first: int | None = None, last: int | None = None, scale: float = 2.0) -> str:
    """OCR each page image: body column and margin column separately, then
    rebuild reading order (body lines, each margin title after its rule line)."""
    import numpy as np
    import pypdfium2 as pdfium
    from rapidocr import RapidOCR

    engine = RapidOCR()
    pdf = pdfium.PdfDocument(str(pdf_path))
    start, end = (first or 1) - 1, (last or len(pdf))
    out: list[str] = []

    def ocr_region(image, x_offset: int, is_margin: bool, height: int) -> list[tuple]:
        result = engine(np.array(image))
        items = []
        # RapidOCR returns None (not an empty list) when a region has no text.
        if result.boxes is None or result.txts is None:
            return []
        for box, text in zip(result.boxes, result.txts):
            xs, ys = [p[0] for p in box], [p[1] for p in box]
            y0, y1 = min(ys), max(ys)
            if y0 < HEADER_Y * height or y1 > FOOTER_Y * height or not text.strip():
                continue
            items.append((y0, min(xs) + x_offset, y1 - y0, text.strip(), is_margin))
        return items

    for i in range(start, end):
        image = pdf[i].render(scale=scale).to_pil()
        width, height = image.size
        gray = np.array(image.convert("L"))
        split = find_margin_split(gray, int(HEADER_Y * height), int(FOOTER_Y * height))

        if split is None:
            items = ocr_region(image, 0, False, height)
        else:
            items = (ocr_region(image.crop((0, 0, split, height)), 0, False, height)
                     + ocr_region(image.crop((split, 0, width, height)), split, True, height))

        out.append(f"{PAGE_MARKER} {i + 1} ===")
        out.extend(page_lines(items))
        print(f"  OCR page {i + 1}/{end}", end="\r", flush=True)

    print()
    return clean_text("\n".join(out))


def page_lines(items: list[tuple]) -> list[str]:
    """Rebuild one page: body boxes grouped into lines, and every margin line
    attached to the rule it sits beside."""
    body = sorted((it for it in items if not it[4]), key=lambda it: (it[0], it[1]))
    margin = sorted((it for it in items if it[4]), key=lambda it: it[0])

    grouped: list[list] = []                        # [y, [(x, text), ...]]
    for y, x, h, text, _ in body:
        if grouped and abs(y - grouped[-1][0]) < 0.5 * h:
            grouped[-1][1].append((x, text))
        else:
            grouped.append([y, [(x, text)]])
    # Within one line, pieces are joined left to right.
    lines = [(y, " ".join(t for _, t in sorted(parts))) for y, parts in grouped]
    if not lines:
        return []

    # A margin title starts level with its rule's first line (sometimes a few
    # pixels above it) and can run over several lines. So each margin line goes
    # to the LAST rule that starts at or above it; margin text above the page's
    # first rule belongs to a rule continued from the previous page.
    rule_starts = [k for k, (_, text) in enumerate(lines) if match_rule(text)]
    titles: dict[int, list[str]] = {}
    for y, x, h, text, _ in margin:
        above = [k for k in rule_starts if lines[k][0] <= y + 0.6 * h]
        anchor = above[-1] if above else 0
        titles.setdefault(anchor, []).append(text)

    out = []
    for k, (_, text) in enumerate(lines):
        out.append(text)
        if k in titles:
            out.append(f"{TITLE_MARKER} {' '.join(titles[k])}")
    return out


def clean_text(text: str) -> str:
    """Undo common PDF/OCR artefacts without changing the wording."""
    # Re-join words hyphenated across a line break: "entitle-\nment" -> "entitlement".
    # Known risk: a real hyphen at a line end is also joined. Check a few samples.
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = text.replace(" ", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pdf", type=Path, default=config.PDF_PATH)
    parser.add_argument("--ocr", action="store_true", help="OCR page images (for scanned PDFs)")
    parser.add_argument("--first", type=int, help="first page to read (1-based)")
    parser.add_argument("--last", type=int, help="last page to read (inclusive)")
    parser.add_argument("--out", type=Path, default=config.TEXT_PATH)
    args = parser.parse_args()

    if not args.pdf.exists():
        raise SystemExit(f"PDF not found: {args.pdf}\nDownload the Rules into data/ first.")

    text = ocr_pdf(args.pdf, args.first, args.last) if args.ocr else extract_text(args.pdf, args.first, args.last)
    words = len(text.split())
    if not args.ocr and words < 500:
        raise SystemExit(f"Only {words} words extracted: the PDF is scanned. Re-run with --ocr.")

    args.out.write_text(text, encoding="utf-8")
    print(f"Wrote {args.out} ({words:,} words)")


if __name__ == "__main__":
    main()
