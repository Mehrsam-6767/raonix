# -*- coding: utf-8 -*-
"""Headless tests for the pieces that do not need a display."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from raonix_agent import AgentTools, ToolCall, parse_tool_calls
from raonix_download import AVAILABLE_MODELS
from raonix_markdown import parse_blocks, parse_inline, wrap_bare_code
from raonix_sessions import SessionStore, clean_title, fallback_title


class MarkdownTests(unittest.TestCase):
    def test_inline_markers_are_removed(self):
        display, spans = parse_inline("Hi **bold** and `code` plus [link](https://x)")
        self.assertEqual(display, "Hi bold and code plus link")
        self.assertEqual(
            {span.tags[0] for span in spans}, {"md_bold", "md_code", "md_link"}
        )

    def test_blocks(self):
        text = "# T\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n```py\nx = 1\n```"
        self.assertEqual([b.kind for b in parse_blocks(text)], ["heading", "table", "code"])

    def test_bare_code_detection(self):
        code = "def f():\n    return 1\n\nfor i in x:\n    print(i)"
        self.assertTrue(wrap_bare_code(code).startswith("```"))


class AgentTests(unittest.TestCase):
    def test_parse_tool_call(self):
        calls = parse_tool_calls('```tool\n{"tool":"read_file","args":{"path":"a"}}\n```')
        self.assertEqual(calls[0].name, "read_file")
        self.assertEqual(calls[0].args["path"], "a")

    def test_paths_stay_inside_workspace(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tools = AgentTools(tmp)
            ok, out = tools.execute(ToolCall("read_file", {"path": "../secret"}))
            self.assertFalse(ok)
            self.assertIn("outside", out)

    def test_destructive_command_blocked(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tools = AgentTools(tmp)
            ok, out = tools.execute(ToolCall("run_command", {"command": "rm -rf ."}))
            self.assertFalse(ok)
            self.assertIn("Blocked", out)


class SessionTests(unittest.TestCase):
    def test_titles(self):
        self.assertEqual(clean_title('Title: "Sky is blue."'), "Sky is blue")
        self.assertTrue(fallback_title("please explain quantum physics in simple words"))
        self.assertNotIn("please", fallback_title("please explain quantum physics"))

    def test_round_trip(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp))
            session = store.create("work")
            session.messages.append({"role": "user", "content": "hello"})
            store.save(session)
            loaded = store.load(session.id)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.messages[0]["content"], "hello")
            self.assertIn(session.id, [s.id for s in store.list()])


class DownloadTests(unittest.TestCase):
    def test_catalogue(self):
        self.assertIn("raon-1-mini-IQ4_XS.gguf", AVAILABLE_MODELS)


if __name__ == "__main__":
    unittest.main()
