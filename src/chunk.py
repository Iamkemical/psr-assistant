"""Step 2: plain text -> one chunk per numbered rule.

Usage:  python -m src.chunk

Each chunk keeps its rule number (so every answer can cite "Rule X") and the
chapter and section headings it sits under. The headings are added to the text
that gets indexed, because a rule often doesn't repeat its topic word: a rule
saying "sixteen weeks with full pay" may only say "maternity" in its heading.
"""

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from src import config
from src.extract import PAGE_MARKER, TITLE_MARKER, match_rule


@dataclass
class Chunk:
    chunk_id: str   # "120101", or "120101-a" for part of a long rule
    rule_no: str    # always the plain six-digit rule number
    chapter: str    # e.g. "Chapter 12: LEAVE"
    section: str    # e.g. "Section 2: MATERNITY LEAVE"
    text: str       # the rule's own words, quoted back to the user
    title: str = "" # margin title, e.g. "Period of Probation"

    def index_text(self) -> str:
        """What the retrievers search over: headings + margin title + rule text."""
        return f"{self.chapter}. {self.section}. {self.title}. {self.text}"


def parse_rules(
    text: str,
    included_chapters: set[str] | None = config.INCLUDED_CHAPTERS,
    max_words: int = config.MAX_CHUNK_WORDS,
) -> list[Chunk]:
    """Walk the text line by line, tracking the current chapter and section,
    and start a new chunk every time a line begins with a rule number."""
    chapter_re = re.compile(config.CHAPTER_PATTERN, re.IGNORECASE)
    section_re = re.compile(config.SECTION_PATTERN, re.IGNORECASE)

    chunks: list[Chunk] = []
    chapter, section = "", ""
    chapter_no = ""                  # number of the chapter we are in
    awaiting_chapter_title = False   # chapter titles often sit on the next line
    skip_caps_line = False           # a running header may carry a capitals subtitle
    rule_no: str | None = None
    rule_lines: list[str] = []
    title_parts: list[str] = []

    def flush() -> None:
        nonlocal rule_no, rule_lines, title_parts
        body = " ".join(" ".join(rule_lines).split())   # collapse whitespace
        if rule_no and body:
            chunks.append(Chunk(rule_no, rule_no, chapter, section, body, " ".join(title_parts)))
        rule_no, rule_lines, title_parts = None, [], []

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(PAGE_MARKER):
            continue

        if line.startswith(TITLE_MARKER):              # margin title from OCR
            if rule_no:
                title_parts.append(line[len(TITLE_MARKER):].strip())
            continue

        if skip_caps_line:
            skip_caps_line = False
            if line.isupper() and not match_rule(line) and not section_re.match(line):
                continue

        if m := chapter_re.match(line):
            if m.group(1) == chapter_no:
                # Running page header ("Chapter 12" on every page of chapter 12).
                # It can fall in the middle of a rule that continues across the
                # page, so it must not end the rule or reset the section.
                skip_caps_line = True
                continue
            flush()
            chapter_no = m.group(1)
            chapter = f"Chapter {m.group(1)}"
            if m.group(2):
                chapter += f": {m.group(2).strip()}"
                awaiting_chapter_title = False
            else:
                awaiting_chapter_title = True
            section = ""
            continue

        if m := section_re.match(line):
            flush()
            awaiting_chapter_title = False
            section = f"Section {m.group(1)}" + (f": {m.group(2).strip()}" if m.group(2) else "")
            continue

        if rule := match_rule(line, chapter_no):
            flush()
            awaiting_chapter_title = False
            rule_no, rule_lines = rule[0], [rule[1]]
            continue

        if awaiting_chapter_title:
            chapter += f": {line}"
            awaiting_chapter_title = False
            continue

        if rule_no:                 # continuation line of the current rule
            rule_lines.append(line)
        # else: preamble / table of contents text before the first rule -> ignored

    flush()

    if included_chapters is not None:
        chunks = [c for c in chunks if c.rule_no[:2] in included_chapters]

    return [part for c in chunks for part in split_long(c, max_words)]


def split_long(chunk: Chunk, max_words: int) -> list[Chunk]:
    """Split a rule longer than max_words at sentence ends into parts a, b, c...
    Every part keeps the same rule number, so citations stay correct."""
    if len(chunk.text.split()) <= max_words:
        return [chunk]

    sentences = re.split(r"(?<=[.;:])\s+", chunk.text)
    parts: list[str] = []
    current: list[str] = []
    for sentence in sentences:
        if current and len(" ".join(current + [sentence]).split()) > max_words:
            parts.append(" ".join(current))
            current = []
        current.append(sentence)
    if current:
        parts.append(" ".join(current))

    if len(parts) == 1:
        return [chunk]
    return [
        Chunk(f"{chunk.rule_no}-{chr(ord('a') + i)}", chunk.rule_no, chunk.chapter, chunk.section, part, chunk.title)
        for i, part in enumerate(parts)
    ]


def save_chunks(chunks: list[Chunk], path: Path = config.CHUNKS_PATH) -> None:
    path.write_text(json.dumps([asdict(c) for c in chunks], indent=2, ensure_ascii=False), encoding="utf-8")


def load_chunks(path: Path = config.CHUNKS_PATH) -> list[Chunk]:
    if not path.exists():
        raise SystemExit(f"{path} not found. Run: python -m src.extract  then  python -m src.chunk")
    return [Chunk(**d) for d in json.loads(path.read_text(encoding="utf-8"))]


def main() -> None:
    if not config.TEXT_PATH.exists():
        raise SystemExit(f"{config.TEXT_PATH} not found. Run: python -m src.extract")
    chunks = parse_rules(config.TEXT_PATH.read_text(encoding="utf-8"))
    if not chunks:
        raise SystemExit("No rules found. Check RULE_PATTERN in src/config.py against the text file.")
    save_chunks(chunks)

    by_chapter: dict[str, int] = {}
    for c in chunks:
        by_chapter[c.chapter] = by_chapter.get(c.chapter, 0) + 1
    words = sum(len(c.text.split()) for c in chunks)
    print(f"Wrote {len(chunks)} chunks ({words:,} words) to {config.CHUNKS_PATH}")
    for chapter, n in by_chapter.items():
        print(f"  {n:4d}  {chapter}")


if __name__ == "__main__":
    main()
