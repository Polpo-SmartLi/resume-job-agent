"""Format-aware strict verbatim grounding helpers."""

from dataclasses import dataclass
import re
import unicodedata

_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_MD_HEADING_RE = re.compile(r"(?m)^[ \t]*#{1,6}[ \t]+")
_MD_BULLET_RE = re.compile(r"(?m)^[ \t]*[-*•·▪]+[ \t]+")
_MD_INLINE_RE = re.compile(r"(\*\*|__|~~|`)")
_PUNCT_TO_SPACE_RE = re.compile(r"[，,。.;；:：!！?？()（）【】\[\]{}「」『』《》\"'‘’“”·•\-–—_/|\\]+")
_CJK_LEFT_SPACE_RE = re.compile(r"(?<=[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af])\s+")
_CJK_RIGHT_SPACE_RE = re.compile(r"\s+(?=[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af])")


def normalize_evidence(text: str) -> str:
    """Normalize text with NFKC, case-folding, and collapsed whitespace."""
    return " ".join(unicodedata.normalize("NFKC", text or "").casefold().split())


def strip_markdown_noise(text: str) -> str:
    """Remove common Markdown formatting tokens while preserving visible text."""
    cleaned = _MD_LINK_RE.sub(r"\1", text or "")
    cleaned = _MD_HEADING_RE.sub("", cleaned)
    cleaned = _MD_BULLET_RE.sub("", cleaned)
    cleaned = _MD_INLINE_RE.sub("", cleaned)
    return cleaned


def compact_for_matching(text: str) -> str:
    """Normalize punctuation, Markdown, and CJK/ASCII spacing for verbatim matching."""
    cleaned = strip_markdown_noise(text)
    normalized = unicodedata.normalize("NFKC", cleaned).casefold()
    without_punct = _PUNCT_TO_SPACE_RE.sub(" ", normalized)
    collapsed = " ".join(without_punct.split())
    collapsed = _CJK_LEFT_SPACE_RE.sub("", collapsed)
    collapsed = _CJK_RIGHT_SPACE_RE.sub("", collapsed)
    return " ".join(collapsed.split())


@dataclass(frozen=True)
class PreparedText:
    """Precomputed normalized representations of a source document."""

    normalized: str
    compact: str

    @classmethod
    def from_source(cls, source: str) -> "PreparedText":
        return cls(
            normalized=normalize_evidence(source),
            compact=compact_for_matching(source),
        )


def is_grounded(snippet: str, source: str | PreparedText, *, min_chars: int = 2) -> bool:
    """Return True if snippet appears verbatim in source modulo whitespace/Markdown/punctuation formatting."""
    if not isinstance(snippet, str) or not snippet.strip():
        return False

    compact_snippet = compact_for_matching(snippet)
    if len(compact_snippet.replace(" ", "")) < min_chars:
        return False

    prepared = source if isinstance(source, PreparedText) else PreparedText.from_source(source)
    norm_snippet = normalize_evidence(snippet)
    if len(norm_snippet) >= min_chars and norm_snippet in prepared.normalized:
        return True

    return bool(compact_snippet and compact_snippet in prepared.compact)
