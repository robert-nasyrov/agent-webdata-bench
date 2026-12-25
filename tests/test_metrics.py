from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from awb.metrics import (  # noqa: E402
    anchors_found,
    block_hits,
    content_recall,
    effective_cost_per_1k_success,
    is_truncated,
    judge,
    normalize,
    token_overhead,
)


class TestMetrics(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("  Hello\t World "), "hello world")

    def test_normalize_strips_inline_markdown(self):
        self.assertEqual(
            normalize("asyncio is a library to write **concurrent** code"),
            "asyncio is a library to write concurrent code",
        )
        self.assertEqual(normalize("made out of _components_ here"), "made out of components here")
        self.assertEqual(normalize("[docs](https://example.com) here"), "docs here")

    def test_recall(self):
        text = "Hello world. Here is an anchor."
        self.assertEqual(content_recall(text, ["hello world", "missing"]), 0.5)
        self.assertIsNone(content_recall(text, []))

    def test_anchors_found(self):
        self.assertEqual(anchors_found("Hello WORLD", ["hello world", "nope"]), ["hello world"])

    def test_block_hits(self):
        self.assertTrue(block_hits("Just a moment... checking your browser"))
        self.assertEqual(block_hits("All good content"), [])

    def test_token_overhead(self):
        self.assertEqual(token_overhead(120, 100), 1.2)
        self.assertIsNone(token_overhead(5, 0))
        self.assertIsNone(token_overhead(5, None))

    def test_is_truncated(self):
        self.assertTrue(is_truncated(0.49))
        self.assertFalse(is_truncated(0.5))
        self.assertIsNone(is_truncated(None))

    def test_judge_success(self):
        result = judge(http_status=200, text="Hello world", anchors=["hello world"])
        self.assertTrue(result["success"])
        self.assertEqual(result["recall"], 1.0)
        self.assertTrue(result["blocked"] is False)

    def test_judge_blocked(self):
        result = judge(http_status=200, text="Just a moment... checking your browser", anchors=["hello world"])
        self.assertFalse(result["success"])
        self.assertTrue(result["blocked"])

    def test_judge_marker_word_in_article_not_blocked(self):
        result = judge(
            http_status=200,
            text="A long article about captcha challenge and bot protection. hello world",
            anchors=["hello world"],
        )
        self.assertTrue(result["success"])
        self.assertFalse(result["blocked"])

    def test_judge_http_error(self):
        result = judge(http_status=403, text="hello world", anchors=["hello world"])
        self.assertFalse(result["success"])

    def test_effective_cost_per_1k_success(self):
        self.assertEqual(effective_cost_per_1k_success(1.0, 0.8), 1.25)
        self.assertEqual(effective_cost_per_1k_success(1.27, 1.0), 1.27)
        self.assertEqual(effective_cost_per_1k_success(1.27, 0.8, billing_on_failed_attempts=False), 1.27)
        self.assertEqual(
            effective_cost_per_1k_success(
                None,
                0.8,
                cost_per_1m_tokens=0.05,
                median_tokens_success=7019,
            ),
            0.439,
        )
        self.assertIsNone(effective_cost_per_1k_success(1.0, 0.0))
        self.assertIsNone(effective_cost_per_1k_success(1.0, None))
        self.assertIsNone(effective_cost_per_1k_success(None, 0.8))
        self.assertIsNone(
            effective_cost_per_1k_success(
                None,
                0.8,
                cost_per_1m_tokens=0.05,
                median_tokens_success=0,
            )
        )


if __name__ == "__main__":
    unittest.main()
