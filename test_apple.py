import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import apple
import assistant
import server

# Stands in for the Swift helper and follows the same line protocol.
FAKE = '''#!/usr/bin/env python3
import json, sys
def hear(): return json.loads(sys.stdin.readline() or "null")
def say(x): print(json.dumps(x), flush=True)
start = hear()
assert all(t["name"] and t["description"] for t in start["tools"]) and len(start["tools"]) <= 14
ask = hear()["prompt"]
if "slow" in ask:
    import time; time.sleep(30)
say({"call":{"name":"preferences","arguments":{"setting":"mute","value":"on"}}})
got = hear()["result"]
say({"call":{"name":"preferences","arguments":{"setting":"mute","value":"on"}}})
again = hear()["result"]
say({"answer":"repeat refused" if "already did" in again else "repeated"})
while True:
    more = hear()
    if not more: break
    say({"answer":"Muted"})
'''


class Tests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        helper = Path(folder.name, "brain")
        helper.write_text(FAKE)
        helper.chmod(0o755)
        for change in (patch.object(apple, "HELPER", helper), patch.dict(os.environ, {"MACLOCAL_MODEL": "apple"})):
            change.start()
            self.addCleanup(change.stop)
        self.addCleanup(lambda: [t[1].job.communicate() for t in [apple.TALK.pop("now", None)] if t])

    def test_whole_conversation(self):
        with patch.object(server, "invoke", return_value={"verified": True}) as invoke:
            self.assertEqual(assistant.plan("Mute the sound and then stop", []), "Muted")
        invoke.assert_called_once_with("preferences", {"setting": "mute", "value": "on"})

    def test_slow_model_is_stopped(self):
        messages = [{"role": "system", "content": "x"}, {"role": "user", "content": "slow mute"}]
        talk = apple.Talk("x", [])
        with self.assertRaisesRegex(RuntimeError, "did not answer"):
            talk.next(messages, timeout=.3)
        talk.job.communicate()

    def test_few_tools_for_each_request(self):
        names = {t["name"] for t in server.catalog()}
        for question, needed in {"Please quit Zoom for me": "app_control", "Minimize the TextEdit window": "window_control",
                                 "Close the News tab in Chrome": "chrome_tab", "What file format do I prefer?": "recall",
                                 "Who owns the Apollo report?": "files_search", "Play sound through the Desk Speaker": "audio_route",
                                 "Is my Wi-Fi turned on?": "wifi_status", "Rename report.md to apollo.md": "files_move"}.items():
            chosen = apple.relevant(question, assistant.TOPICS)
            self.assertIn(needed, chosen, question)
            self.assertLessEqual(len(chosen), 14)
            self.assertLessEqual(set(chosen), names)

    def test_tools_that_do_not_fit_are_left_out(self):
        pick = lambda text: apple.relevant(text, assistant.TOPICS, assistant.select(text))
        self.assertEqual(pick("What is 12 times 12?"), [])
        self.assertNotIn("files_move", pick("Permanently delete report.md"))
        self.assertNotIn("recall", pick("How many gigabytes do I have free?"))
        self.assertNotIn("files_create", pick("Create a folder called Reports and move report.md into it"))
        self.assertEqual(apple.relevant("Open Notes", assistant.TOPICS, set()), [])

    def test_chosen_model_wins(self):
        with patch.dict(os.environ, {"MACLOCAL_MODEL": "qwen3:4b-instruct"}):
            self.assertFalse(assistant.built_in())


if __name__ == "__main__":
    unittest.main()
