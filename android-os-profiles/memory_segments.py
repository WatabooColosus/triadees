"""Deterministic, lossless UTF-8 segmentation for future Bodega indexing.

The returned spans refer to original bytes, not normalized or generated text.
No persistence, embedding or autonomous learning is performed by this module.
"""

import hashlib
from dataclasses import dataclass

MAX_INPUT_BYTES = 65536
MAX_SEGMENT_BYTES = 512


@dataclass(frozen=True)
class Segment:
    ordinal: int
    start: int
    end: int
    text: str
    sha256: str


def segment_text(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("nonempty text required")
    raw = text.encode("utf-8")
    if len(raw) > MAX_INPUT_BYTES or "\x00" in text or "<|" in text:
        raise ValueError("source exceeds bounded or safe input policy")
    result = []
    start = 0
    while start < len(raw):
        end = min(start + MAX_SEGMENT_BYTES, len(raw))
        # Never split a multibyte code point.
        while end < len(raw) and raw[end] & 0xC0 == 0x80:
            end -= 1
        # Prefer a whitespace boundary in the latter half of the span.
        if end < len(raw):
            lower = start + MAX_SEGMENT_BYTES // 2
            for pos in range(end - 1, lower - 1, -1):
                if raw[pos] in b" \n\t\r":
                    end = pos + 1
                    break
        chunk = raw[start:end]
        result.append(
            Segment(
                ordinal=len(result),
                start=start,
                end=end,
                text=chunk.decode("utf-8"),
                sha256=hashlib.sha256(chunk).hexdigest(),
            )
        )
        start = end
    return tuple(result)


def validate_segments(text, segments):
    """Reject missing, reordered, altered or noncanonical source spans."""
    try:
        return tuple(segments) == segment_text(text)
    except (TypeError, ValueError):
        return False
