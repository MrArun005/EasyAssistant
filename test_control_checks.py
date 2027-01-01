import unittest
from unittest.mock import Mock, patch

import assistant
import desktop
import server


class ControlChecks(unittest.TestCase):
    def setUp(self):
        self.run = Mock()
        self.ops = {}

        def register(**fields):
            def add(fn):
                self.ops[fn.__name__] = fn
                return fn
            return add
        desktop.register(register, self.run, None, None)

    def test_ac_must_match_only_its_section(self):
        for ac, ups, ok in [("10","15",False),("15","10",True),("150","15",False)]:
            output = f"Battery Power:\n displaysleep 15\nAC Power:\n displaysleep {ac}\nUPS Power:\n displaysleep {ups}"
            self.run.side_effect = [output, "", output]
            self.assertEqual(self.ops["ac_display_sleep"]("15")["verified"], ok)

    def test_preferences_read_and_write(self):
        self.run.side_effect = ["35", "35", "true", "false", "70"]
        pref = self.ops["preferences"]
        self.assertEqual(pref("volume", "get"), "35")
        with self.assertRaises(RuntimeError):
            pref("volume", "70")
        self.assertEqual(pref("mute","on"), "true")
        with self.assertRaises(RuntimeError):
            pref("dark","on")
        self.assertEqual(pref("volume","70"), "70")

    def test_resize_readback(self):
        self.run.side_effect = ["-10, 0, 900, 700", "-10, 0, 950, 710", "missing value"]
        args = ("Example", "Sample", "-10", "0", "900", "700")
        self.assertEqual(self.ops["window_place"](*args), "-10, 0, 900, 700")
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                self.ops["window_place"](*args)

    def test_inconclusive_scan(self):
        find = {"tool":"ax_find","arguments":{"bundle":"example","query":"Apply"}}
        press = {"tool":"ax_press","arguments":{"ref":"0123456789"}}
        for result, again in [({"matches":[]}, [find]), ({"matches":[{"name":"Apply"}],"limited":True}, [])]:
            with patch.object(server,"invoke",side_effect=[{"matches":[{"ref":"0123456789"}]}, {}, result, result]), \
                    patch.object(assistant,"model",side_effect=[find, press, *again, {"answer":"Done"}, {"answer":"Done"}]):
                self.assertIn("unverified", assistant.ask("test"))

    def test_failure_reaches_mcp(self):
        request = {"id":1, "jsonrpc":"2.0","method":"tools/call","params":{"name":"ac_display_sleep"}}
        with patch.object(server,"invoke",return_value={"verified":False}):
            self.assertTrue(server.reply(request)["result"]["isError"])
