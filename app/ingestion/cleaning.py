"""Text cleaning helpers shared by all loaders."""
import re
import unicodedata
from typing import Optional

_ZERO_WIDTH = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]")
_WHITESPACE = re.compile(r"\s+")
_TABLE_RULE = re.compile(r"[|:\-\s]+")  # markdown table separators like |---|---|

BOILERPLATE_LINES = {
    "was this helpful?", "how can we improve it?", "send feedback", "submit", "yes", "no",
    "need more help?", "try these next steps:", "expand all", "collapse all",
    "skip to main content",
}
BOILERPLATE_PREFIXES = (
    "except as otherwise noted, the content of this page is licensed",
    "last updated",
    "post to the help community",
    "contact us tell us more",
)
# Headings after which a page contains only footer/navigation.
STOP_HEADINGS = {"was this helpful?", "need more help?"}


def normalize_text(text: str) -> str:
    """Unicode-normalise and collapse all whitespace (incl. non-breaking spaces)."""
    text = unicodedata.normalize("NFKC", text)
    text = _ZERO_WIDTH.sub("", text)
    return _WHITESPACE.sub(" ", text).strip()


def clean_line(line: str) -> Optional[str]:
    """Return the normalised line, or None if it is empty or UI boilerplate."""
    line = normalize_text(line)
    if not line or _TABLE_RULE.fullmatch(line):
        return None
    lowered = line.lower()
    if lowered in BOILERPLATE_LINES or lowered.startswith(BOILERPLATE_PREFIXES):
        return None
    return line


def is_stop_heading(title: str) -> bool:
    return normalize_text(title).lower() in STOP_HEADINGS