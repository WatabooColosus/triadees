"""Host tests for lossless source segmentation, not live semantic indexing."""

import hashlib
import unittest
from dataclasses import replace

from memory_segments import MAX_INPUT_BYTES, segment_text, validate_segments


class MemorySegmentTests(unittest.TestCase):
    def test_multibyte_source_is_lossless(self):
        for source in (
            "a" * 511 + "🧠" + "á" * 500,
            "Memoria y conversación. " * 100,
            "x" * 2048,
            "ñ",
            "a" * 512 + "\n" * 600 + "fin",
        ):
            with self.subTest(size=len(source.encode("utf-8"))):
                raw = source.encode("utf-8")
                chunks = segment_text(source)
                self.assertTrue(validate_segments(source, chunks))
                self.assertEqual("".join(c.text for c in chunks), source)
                offset = 0
                for ordinal, chunk in enumerate(chunks):
                    self.assertEqual(chunk.ordinal, ordinal)
                    self.assertEqual(chunk.start, offset)
                    block = raw[chunk.start : chunk.end]
                    self.assertEqual(block.decode("utf-8"), chunk.text)
                    self.assertLessEqual(len(block), 512)
                    self.assertEqual(chunk.sha256, hashlib.sha256(block).hexdigest())
                    offset = chunk.end
                self.assertEqual(offset, len(raw))

    def test_altered_or_missing_spans_denied(self):
        source = "aprendizaje " * 120
        chunks = segment_text(source)
        self.assertFalse(validate_segments(source, chunks[1:]))
        self.assertFalse(validate_segments(source, reversed(chunks)))
        altered = (replace(chunks[0], sha256="0" * 64), *chunks[1:])
        self.assertFalse(validate_segments(source, altered))
        self.assertFalse(validate_segments(source + "!", chunks))

    def test_bounded_and_safe_input(self):
        for source in ("", " ", "\x00", "abc<|def", "x" * (MAX_INPUT_BYTES + 1)):
            with self.assertRaises(ValueError):
                segment_text(source)
        self.assertEqual(
            sum(c.end - c.start for c in segment_text("a" * MAX_INPUT_BYTES)),
            MAX_INPUT_BYTES,
        )
