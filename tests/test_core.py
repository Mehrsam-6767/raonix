# -*- coding: utf-8 -*-
"""Headless tests for the pieces that do not need a display."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import raonix_download
from raonix import AppConfig, build_onboarding_steps, friendly_error
from raonix_agent import AgentTools, ToolCall, parse_tool_calls
from raonix_download import AVAILABLE_MODELS, DEFAULT_MODEL, download_model, expected_size_bytes
from raonix_markdown import MarkdownView, parse_blocks, parse_inline, wrap_bare_code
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

    def test_create_does_not_file_empty_chat(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp))
            session = store.create("chat")
            self.assertNotIn(session.id, [s.id for s in store.list()])
            session.messages.append({"role": "user", "content": "hello"})
            store.save(session)
            self.assertIn(session.id, [s.id for s in store.list()])

    def test_search_matches_message_content(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp))
            session = store.create("chat")
            session.title = "Trip"
            session.messages.append(
                {"role": "user", "content": "Book the flight to Shiraz on Friday"})
            store.save(session)
            self.assertTrue(store.matches(session, "shiraz"))
            self.assertIn("Shiraz", store.search_snippet(session, "shiraz"))
            self.assertFalse(store.matches(session, "berlin"))


class MarkdownLinkAndTableTests(unittest.TestCase):
    def test_link_span_carries_url(self):
        _display, spans = parse_inline("see [docs](https://example.com/a?b=1)")
        links = [s for s in spans if s.url]
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0].url, "https://example.com/a?b=1")

    def test_table_wraps_instead_of_truncating(self):
        class FakeText:
            def __init__(self):
                self.inserted = []

            def tag_configure(self, *a, **k):
                pass

            def insert(self, _where, text, _tags=()):
                self.inserted.append(text)

            def index(self, _spec):
                return "1.0"

            def tag_add(self, *a):
                pass

        fake = FakeText()
        view = MarkdownView(fake, family="sans", mono="mono", ink="#000",
                            muted="#666", accent="#0f766e", card="#fff", border="#ccc")
        long_tail = "x" * 45 + "TAILWORD"
        view.render(f"| A | B |\n|---|---|\n| {long_tail} | ok |")
        joined = "".join(fake.inserted)
        self.assertIn("TAILWORD", joined)
        self.assertNotIn("┌", joined)
        self.assertNotIn("│", joined)


class AgentApprovalTests(unittest.TestCase):
    def test_write_denied_by_approver_touches_nothing(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tools = AgentTools(tmp, approver=lambda call: False)
            ok, out = tools.execute(ToolCall("write_file", {"path": "a.txt", "content": "hi"}))
            self.assertFalse(ok)
            self.assertIn("declined", out)
            self.assertFalse((Path(tmp) / "a.txt").exists())

    def test_write_allowed_by_approver_runs(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tools = AgentTools(tmp, approver=lambda call: True)
            ok, _out = tools.execute(ToolCall("write_file", {"path": "a.txt", "content": "hi"}))
            self.assertTrue(ok)
            self.assertEqual((Path(tmp) / "a.txt").read_text(), "hi")

    def test_reads_do_not_need_approval(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "a.txt").write_text("hello")
            def boom(call):
                raise AssertionError("approver called for a read")
            tools = AgentTools(tmp, approver=boom)
            ok, out = tools.execute(ToolCall("read_file", {"path": "a.txt"}))
            self.assertTrue(ok)
            self.assertIn("hello", out)


class FriendlyErrorTests(unittest.TestCase):
    def test_checksum_is_plain_language(self):
        title, friendly = friendly_error("ValueError: Checksum mismatch for x. Expected a, got b.")
        self.assertIn("didn't verify", title)
        self.assertIn("kept", friendly)

    def test_unknown_architecture(self):
        title, _friendly = friendly_error("unknown model architecture: raon1")
        self.assertIn("different program", title)

    def test_connection_refused_hides_jargon(self):
        title, friendly = friendly_error("URLError: <urlopen error [Errno 111] Connection refused>")
        self.assertEqual(title, "Couldn't reach the local model")
        self.assertNotIn("urlopen", friendly)


class DownloadTests(unittest.TestCase):
    def test_catalogue(self):
        self.assertIn("raon-1-mini-IQ4_XS.gguf", AVAILABLE_MODELS)

    def test_expected_size_parses(self):
        size = expected_size_bytes(DEFAULT_MODEL)
        self.assertIsNotNone(size)
        self.assertTrue(15e9 < size < 17.5e9)

    def test_checksum_mismatch_keeps_partial(self):
        import tempfile
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        body = b"not the real model"

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        old_base = raonix_download.BASE_URL
        raonix_download.BASE_URL = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(ValueError) as ctx:
                    download_model(Path(tmp), DEFAULT_MODEL)
                self.assertIn("kept", str(ctx.exception))
                self.assertTrue((Path(tmp) / (DEFAULT_MODEL + ".part")).exists())
        finally:
            raonix_download.BASE_URL = old_base
            server.shutdown()
            server.server_close()


class OnboardingTests(unittest.TestCase):
    def test_flag_defaults_off(self):
        self.assertFalse(AppConfig().onboarding_done)

    def test_steps_without_model(self):
        steps = build_onboarding_steps(True, True)
        self.assertEqual(steps[0]["title"], "Welcome to Raonix 2")
        self.assertEqual(steps[1]["title"], "Get the model")
        labels = [label for label, _ in steps[1]["buttons"]]
        self.assertIn("Download model", labels)
        self.assertIn("Skip", labels)
        titles = [s["title"] for s in steps]
        self.assertIn("Chat and Work", titles)
        self.assertIn("Everyday tips", titles)
        self.assertEqual(steps[-1]["buttons"][0][0], "Start")
        for step in steps:
            self.assertTrue(step["title"])
            self.assertTrue(step["lines"])
            for label, action in step["buttons"]:
                self.assertIn(action, {"next", "skip", "finish", "download_model", "open_settings"})

    def test_steps_with_model(self):
        steps = build_onboarding_steps(False, False)
        self.assertEqual(steps[1]["title"], "Model ready")

    def test_steps_with_model_only(self):
        steps = build_onboarding_steps(False, True)
        self.assertEqual(steps[1]["title"], "Get the program")
        labels = [label for label, _ in steps[1]["buttons"]]
        self.assertIn("Open Settings", labels)


if __name__ == "__main__":
    unittest.main()
