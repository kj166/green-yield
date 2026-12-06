"""Page-indexed PDF ingestion and keyword-guided page selection using PyMuPDF."""

import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf

DEFAULT_SLB_KEYWORDS: tuple[str, ...] = (
    "sustainability performance target",
    "spt",
    "step-up",
    "step up",
    "basis points",
    "bps",
    "observation date",
    "kpi",
    "key performance indicator",
    "scope 1",
    "scope 2",
    "ghg",
    "emissions",
    "baseline",
    "redemption premium",
    "optional redemption",
    "first call",
    "par call",
    "capex",
    "transition",
)

_CHAR_TRANSLATIONS = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u00a0": " ",
    }
)


@dataclass(frozen=True)
class PDFPage:
    """Single 1-indexed PDF page holding raw and whitespace-normalized text."""

    page_number: int
    text: str
    normalized_text: str


@dataclass(frozen=True)
class ParsedDocument:
    """Complete page-indexed PDF document representation."""

    document_title: str
    source_path: str
    total_pages: int
    pages: list[PDFPage]


def normalize_text(text: str) -> str:
    """Normalize smart quotes, dashes, non-breaking spaces, and whitespace runs."""
    translated = text.translate(_CHAR_TRANSLATIONS)
    return re.sub(r"\s+", " ", translated).strip()


def _extract_pages(doc: pymupdf.Document, title: str, source_path: str) -> ParsedDocument:
    pages: list[PDFPage] = []
    for idx in range(len(doc)):
        raw_text = doc.load_page(idx).get_text("text")
        pages.append(
            PDFPage(
                page_number=idx + 1,
                text=raw_text,
                normalized_text=normalize_text(raw_text),
            )
        )
    return ParsedDocument(
        document_title=title,
        source_path=source_path,
        total_pages=len(pages),
        pages=pages,
    )


def parse_pdf(pdf_path: Path | str, document_title: str | None = None) -> ParsedDocument:
    """Parse a PDF file on disk into a page-indexed ``ParsedDocument``."""
    path = Path(pdf_path)
    title = document_title or path.stem
    with pymupdf.open(path) as doc:
        return _extract_pages(doc, title=title, source_path=str(path))


def parse_pdf_bytes(
    pdf_bytes: bytes,
    document_title: str,
    source_path: str = "<memory>",
) -> ParsedDocument:
    """Parse in-memory PDF bytes into a page-indexed ``ParsedDocument``."""
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        return _extract_pages(doc, title=document_title, source_path=source_path)


def select_relevant_pages(
    doc: ParsedDocument,
    keywords: tuple[str, ...] = DEFAULT_SLB_KEYWORDS,
    max_pages: int = 10,
) -> list[PDFPage]:
    """Select the highest-signal pages for SLB/IFRS S2 extraction in ascending page order."""
    if not doc.pages or max_pages <= 0:
        return []

    scored: list[tuple[int, int, PDFPage]] = []
    lowered_keywords = [kw.lower() for kw in keywords]

    for page in doc.pages:
        haystack = page.normalized_text.lower()
        distinct_hits = 0
        total_hits = 0
        for kw in lowered_keywords:
            count = haystack.count(kw)
            if count > 0:
                distinct_hits += 1
                total_hits += count
        if distinct_hits > 0:
            # Weight distinct concept coverage heavily over repeated boilerplate words
            score = distinct_hits * 10 + total_hits
            scored.append((score, -page.page_number, page))

    if not scored:
        return doc.pages[:max_pages]

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    top_pages = [item[2] for item in scored[:max_pages]]
    top_pages.sort(key=lambda p: p.page_number)
    return top_pages
