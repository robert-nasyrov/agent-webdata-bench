"""Deterministic metrics for the web-data benchmark pilot."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

BLOCK_MARKERS = (
    "just a moment",
    "enable javascript and cookies to continue",
    "checking your browser",
    "security check",
    "attention required",
    "access denied",
    "verify you are human",
    "please complete the captcha",
    "complete the captcha",
    "captcha challenge",
    "requiring captcha",
    "target url returned error",
    "incompatible browser extension",
    "security verification process",
    "challenges.cloudflare.com",
    "cf-chl",
)

_SPACE_RE = re.compile(r"\s+")
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def normalize(text: str) -> str:
    """NFKC + casefold + strip inline Markdown + collapse whitespace.

    Markdown emphasis inside an anchor phrase (e.g. ``**concurrent**``) must not
    turn a correct extraction into a miss. Applied to both anchors and text.
    """
    text = unicodedata.normalize("NFKC", text or "").casefold()
    text = _MD_LINK_RE.sub(r"\1", text)
    for mark in ("**", "__", "*", "_", "`"):
        text = text.replace(mark, "")
    text = text.replace("#", " ")
    return _SPACE_RE.sub(" ", text).strip()


def anchors_found(text: str, anchors: list[str]) -> list[str]:
    haystack = normalize(text)
    return [anchor for anchor in anchors if normalize(anchor) in haystack]


def content_recall(text: str, anchors: list[str]) -> float | None:
    """Share of pre-registered anchor phrases found in the returned text (0..1)."""
    if not anchors:
        return None
    return len(anchors_found(text, anchors)) / len(anchors)


def block_hits(text: str) -> list[str]:
    haystack = normalize(text)
    return [marker for marker in BLOCK_MARKERS if normalize(marker) in haystack]


@lru_cache(maxsize=1)
def _encoder():
    import tiktoken

    return tiktoken.get_encoding("o200k_base")


def token_count(text: str) -> int:
    """Deterministic token count: tiktoken o200k_base."""
    if not text:
        return 0
    return len(_encoder().encode(text, disallowed_special=()))


def token_overhead(returned_tokens: int | None, baseline_tokens: int | None) -> float | None:
    """returned_tokens / baseline_tokens, or None when the baseline is missing."""
    if returned_tokens is None or not baseline_tokens:
        return None
    return returned_tokens / baseline_tokens


def is_truncated(overhead: float | None, threshold: float = 0.5) -> bool | None:
    """Flag content that is suspiciously short relative to its baseline."""
    if overhead is None:
        return None
    return overhead < threshold


def effective_cost_per_1k_success(
    nominal_cost_per_1k: float | None,
    success_rate: float | None,
    *,
    cost_per_1m_tokens: float | None = None,
    median_tokens_success: float | None = None,
    billing_on_failed_attempts: bool | None = None,
) -> float | None:
    """Effective USD cost per 1,000 successful pages.

    Divide by success_rate only when failed attempts are billed. If the vendor
    states failures are not billed (billing_on_failed_attempts=False), the
    nominal price is already the price per successful page. None = unknown:
    keep the conservative upper bound (nominal / success_rate).
    """
    if success_rate is None or success_rate <= 0:
        return None
    nominal = nominal_cost_per_1k
    if nominal is None:
        if cost_per_1m_tokens is not None and median_tokens_success is not None and median_tokens_success > 0:
            nominal = (median_tokens_success / 1_000_000.0) * cost_per_1m_tokens * 1000.0
        else:
            return None
    if billing_on_failed_attempts is False:
        return round(nominal, 3)
    return round(nominal / success_rate, 3)


def judge(
    *,
    http_status: int | None,
    text: str,
    anchors: list[str],
    min_recall: float = 1.0,
) -> dict:
    """Success = 2xx, no block marker, and recall >= threshold (when anchors exist)."""
    recall = content_recall(text, anchors)
    hits = block_hits(text)
    status_ok = http_status is not None and 200 <= http_status < 300
    recall_ok = True if recall is None else recall >= min_recall
    # Marker phrases can appear inside genuine content (e.g. an article about
    # CAPTCHA). If the pre-registered anchors were found, the page is not a
    # block page.
    blocked = bool(hits) and not recall_ok
    return {
        "http_status": http_status,
        "recall": recall,
        "anchors_found": anchors_found(text, anchors),
        "blocked": bool(blocked),
        "block_hits": hits,
        "success": bool(status_ok and not blocked and recall_ok),
    }
