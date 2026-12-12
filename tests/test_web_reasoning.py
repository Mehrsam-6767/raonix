# -*- coding: utf-8 -*-
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from raonix_reasoning import infer_reasoning_effort
from raonix_web import needs_web_search, parse_lite_results


class ReasoningInferTests(unittest.TestCase):
    def test_short_greeting_is_fast(self):
        self.assertEqual(infer_reasoning_effort("hi"), "none")

    def test_long_technical_is_deep(self):
        self.assertIn(
            infer_reasoning_effort("debug this step-by-step " + ("x" * 300)),
            ("max", "xhigh"),
        )


class WebNeedTests(unittest.TestCase):
    def test_detects_freshness(self):
        self.assertTrue(needs_web_search("What is the latest news about space today?"))

    def test_skips_timeless(self):
        self.assertFalse(needs_web_search("Explain photosynthesis simply."))

    def test_explicit_search(self):
        self.assertTrue(needs_web_search("Please search the web for the python release."))


class LiteParseTests(unittest.TestCase):
    def test_pairs_title_url_and_snippet(self):
        html = """
        <a rel="nofollow" href="https://example.com/a" class='result-link'>Weather &amp; today</a>
        <td class='result-snippet'>Hourly <b>forecast</b> for Tehran.</td>
        <a rel="nofollow" href="https://duckduckgo.com/settings" class='result-link'>Skip me</a>
        <td class='result-snippet'>not a result</td>
        """
        results = parse_lite_results(html, max_results=5)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["url"], "https://example.com/a")
        self.assertEqual(results[0]["title"], "Weather & today")
        self.assertIn("forecast", results[0]["snippet"])
        self.assertIn("Tehran", results[0]["snippet"])


if __name__ == "__main__":
    unittest.main()