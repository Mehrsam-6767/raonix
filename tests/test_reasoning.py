# -*- coding: utf-8 -*-
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from raonix_reasoning import infer_reasoning_effort


class ReasoningInferTests(unittest.TestCase):
    def test_short_greeting_is_fast(self):
        self.assertEqual(infer_reasoning_effort("hi"), "none")

    def test_long_technical_is_deep(self):
        self.assertIn(
            infer_reasoning_effort("debug this step-by-step " + ("x" * 300)),
            ("max", "xhigh"),
        )


if __name__ == "__main__":
    unittest.main()