"""Document loaders: raw files -> list[DocumentSection] with metadata."""
import json
import logging
import re
from pathlib import Path
from typing import Callable, Optional

from bs4 import BeautifulSoup, Tag

from app.config import get_settings
from app.ingestion.cleaning import clean_line, is_stop_heading, normalize_text
from app.schemas import DocumentMetadata, DocumentSection, SourceEntry

logger = logging.getLogger(__name__)

MIN_SECTION_CHARS = 40  # drop heading-only or near-empty sections


class SectionBuilder:
    """Accumulates lines under a heading path and emits DocumentSections.

    Headings carry a numeric level; starting a section at level L closes every
    open heading of level >= L, so the stack always holds the current path.
    """

    def __init__(self, entry: SourceEntry) -> None:
        self._entry = entry
        self._stack: list[tuple[int, str]] = []  # (level, title)
        self._lines: list[str] = []
        self._page: Optional[int] = None
        self._sections: list[DocumentSection] = []

    def start_section(self, level: int, title: str) -> None:
        self._flush()
        while self._stack and self._stack[-1][0] >= level:
            self._stack.pop()
        self._stack.append((level, normalize_text(title)))

    def set_page(self, page: int) -> None:  # used by the PDF loader
        self._flush()
        self._page = page

    def add_line(self, line: str) -> None:
        cleaned = clean_line(line)
        if cleaned:
            self._lines.append(cleaned)

    def _flush(self) -> None:
        text = "\n".join(self._lines).strip()
        self._lines = []
        if len(text) < MIN_SECTION_CHARS:
            return
        metadata = DocumentMetadata(
            doc_name=self._entry.title,
            doc_type=self._entry.doc_type,
            source_url=self._entry.url,
            section=" > ".join(title for _, title in self._stack) or None,
            page=self._page,
        )
        self._sections.append(DocumentSection(text=text, metadata=metadata))

    def build(self) -> list[DocumentSection]:
        self._flush()
        return self._sections


# ---------------------------------------------------------------- HTML

_NOISE_TAGS = ["script", "style", "nav", "header", "footer", "aside", "noscript",
               "form", "svg", "img", "button", "iframe"]
_MAIN_SELECTORS = ["main", "article", "#hcfe-content", "[role=main]"]
_HEADING_LEVELS = {"h1": 1, "h2": 2, "h3": 3}
_ZIPPY_LEVEL = 4  # Google Help error entries (a.zippy) sit below h3
_BLOCKS = "h1, h2, h3, a.zippy, p, li, pre, tr, dt, dd, blockquote"
_NESTED = "h1, h2, h3, a.zippy, p, li, pre, tr, dt, dd, blockquote"
_TEXT_BLOCKS = {"p", "li", "dt", "dd", "blockquote"}


def _find_main(soup: BeautifulSoup) -> Tag:
    for selector in _MAIN_SELECTORS:
        node = soup.select_one(selector)
        if node is not None and len(node.get_text(strip=True)) > 500:
            return node
    return soup.body or soup


def _block_text(el: Tag) -> str:
    if el.name == "tr":
        cells = [normalize_text(c.get_text(" ", strip=True)) for c in el.find_all(["th", "td"])]
        cells = [c for c in cells if c]
        return (": " if len(cells) == 2 else " | ").join(cells)
    return el.get_text(" ", strip=True)

def _is_link_only(el: Tag) -> bool:
    """True for list items that are nothing but link text (menus, TOCs, 'related reading')."""
    links = el.find_all("a")
    if not links:
        return False
    link_text = normalize_text(" ".join(a.get_text(" ", strip=True) for a in links))
    return link_text == normalize_text(el.get_text(" ", strip=True))

def load_html(path: Path, entry: SourceEntry) -> list[DocumentSection]:
    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "lxml")
    for tag in soup(_NOISE_TAGS):
        tag.decompose()

    builder = SectionBuilder(entry)
    for el in _find_main(soup).select(_BLOCKS):
        # Table rows and code blocks are captured whole; skip what is inside them.
        if el.name not in {"tr", "pre"} and el.find_parent(["tr", "pre"]):
            continue
        if el.name == "a" or el.name in _HEADING_LEVELS:
            title = el.get_text(" ", strip=True)
            if is_stop_heading(title):
                break
            if title:
                builder.start_section(_ZIPPY_LEVEL if el.name == "a" else _HEADING_LEVELS[el.name], title)
            continue
        # A wrapper block: its nested blocks are visited on their own.
        if el.name in _TEXT_BLOCKS and el.select_one(_NESTED):
            continue
        if el.name == "li" and _is_link_only(el):      
            continue
        builder.add_line(_block_text(el))
    return builder.build()


# ---------------------------------------------------------------- Text / Markdown

_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


def load_text(path: Path, entry: SourceEntry) -> list[DocumentSection]:
    builder = SectionBuilder(entry)
    in_fence = False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        match = None if in_fence else _MD_HEADING.match(line)
        if match:
            builder.start_section(len(match.group(1)), match.group(2))
        else:
            builder.add_line(line)
    return builder.build()


def load_pdf(path: Path, entry: SourceEntry) -> list[DocumentSection]:
    from collections import Counter
    from pypdf import PdfReader

    pages = [[normalize_text(line) for line in page.extract_text().splitlines()
              if line.strip()] for page in PdfReader(path).pages]
    margins = Counter(line for lines in pages for line in set(lines[:2] + lines[-2:]))
    builder = SectionBuilder(entry)
    for number, lines in enumerate(pages, 1):
        if sum(bool(re.search(r"\.{4,}\s*\d+$", line)) for line in lines) >= 3:
            continue
        builder.set_page(number)
        for i, line in enumerate(lines):
            if i < 2 or i >= len(lines) - 2:
                if re.search(r"2019 IAB Technology Laboratory|VAST_v4\.2", line) or margins[line] >= max(3, len(pages) // 4) or line.isdigit():
                    continue
            heading = re.fullmatch(r"([1-9](?:\.\d+)*)\.?\s+[A-Z][^.]{1,80}", line)
            if heading:
                builder.start_section(1 + heading[1].count("."), line)
            else:
                builder.add_line(line)
    return builder.build()


# ---------------------------------------------------------------- Dispatch

LOADERS: dict[str, Callable[[Path, SourceEntry], list[DocumentSection]]] = {
    "pdf": load_pdf,
    "html": load_html,
    "txt": load_text,
}


def load_manifest(path: Optional[Path] = None) -> list[SourceEntry]:
    path = path or get_settings().raw_data_dir.parent / "manifest.json"
    return [SourceEntry(**row) for row in json.loads(path.read_text(encoding="utf-8"))]


def load_source(entry: SourceEntry) -> list[DocumentSection]:
    path = get_settings().raw_data_dir / entry.file_name
    if not path.exists():
        raise FileNotFoundError(f"{entry.file_name} not found in {path.parent}")
    loader = LOADERS.get(entry.doc_type)
    if loader is None:
        raise ValueError(f"no loader for doc_type '{entry.doc_type}' yet")
    sections = loader(path, entry)
    logger.debug("Loaded %s: %d sections", entry.file_name, len(sections))
    return sections
