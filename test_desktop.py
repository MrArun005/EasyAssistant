from unittest import TestCase
from unittest.mock import Mock, patch
import tempfile
import os
from pathlib import Path
import desktop
import server
import assistant
import json


class DesktopTests(TestCase):
    def setUp(self):
        self.run = Mock()
        self.tools = {}
        def register(**fields):
            def add(f):
                self.tools[f.__name__] = f
                return f
            return add
        desktop.register(register, self.run, server.document, server.memory)

    def test_approvals(self):
        self.assertTrue(set(self.tools)-{"health","development_status"} <= server.REVIEW)
        for name in self.tools:
            self.assertTrue(server.TOOLS[name][0].__doc__)

    def test_urls(self):
        for url in ["javascript:alert(1)", "file:///tmp", "https://a:b@host", "https://a b","https://a:bad"]:
            with self.assertRaises(ValueError):
                self.tools["chrome_open"](url)
        self.run.assert_not_called()
        self.run.return_value = "{}"
        self.tools["chrome_open"]("https://example.org/?q=test")
        self.assertEqual(json.loads(self.run.call_args.args[-1])["action"], "open")

    def test_no_arbitrary_admin(self):
        for value in ["0","-1","10; echo hello","5.0","999"]:
            with self.assertRaises(ValueError):
                self.tools["ac_display_sleep"](value)
        self.run.assert_not_called()
        self.run.side_effect = ["old", "", "AC Power:\n displaysleep 15\n"]
        self.assertTrue(self.tools["ac_display_sleep"]("15")["verified"])
        self.assertIn("with administrator privileges", self.run.call_args_list[1].args[2])

    def test_limits(self):
        for name,args in [("preferences",("volume","101")), ("installer_review",("../x.pkg",)),
                          ("user_service_start",("com.apple.demo",)),("settings_open",("unknown",)),
                          ("chrome_tab",("close","x","1","https://x"))]:
            with self.assertRaises(ValueError):
                self.tools[name](*args)
        self.run.assert_not_called()

    def test_folder(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, MACLOCAL_ROOT=d):
            self.tools["folder_create"]("Reports")
            self.assertTrue((Path(d)/"Reports").is_dir())
            with self.assertRaises(ValueError):
                self.tools["folder_create"]("../Reports")

    def test_recovery(self):
        steps = [{"tool":"unknown"}, {"tool":"health"}, {"tool":"system_info"}, {"answer":"ok"}, {"answer":"ok"}]
        with patch.object(assistant,"model",side_effect=steps), patch.object(server,"invoke",side_effect=[RuntimeError("missing"),{}]):
            self.assertEqual(assistant.ask("check"), "ok")

    def test_no_retry(self):
        for error in [PermissionError("no"), RuntimeError("failed")]:
            with patch.object(assistant,"model",return_value={"tool":"chrome_open","arguments":{"url":"https://example.org"}}), patch.object(server,"invoke",side_effect=error) as call:
                with self.assertRaises(type(error)):
                    assistant.ask("open")
                call.assert_called_once()
