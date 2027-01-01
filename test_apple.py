import json
import unittest
from unittest.mock import patch
import apple
import assistant
import server


class Tests(unittest.TestCase):
    def setUp(self):
        self.status = patch.object(apple, "status", lambda: {"ready": True, "context": 4096})
        self.status.start()
        self.addCleanup(self.status.stop)

    def test_step_calls_a_tool_or_answers(self):
        sent = []
        def ask(body, timeout=120):
            sent.append(body)
            return {"content": {"tool": "apps_open", "app": "Calculator"}}
        messages = [{"role": "system", "content": assistant.PROMPT}, {"role": "user", "content": "Open Calculator"}]
        with patch.dict("os.environ", {"MACLOCAL_MODEL": ""}), patch.object(apple, "ask", ask):
            self.assertEqual(assistant.model(messages, assistant.select("Open Calculator")),
                             {"tool": "apps_open", "arguments": {"app": "Calculator"}})
        self.assertIn("apps_open(app)", sent[0]["instructions"])
        self.assertEqual({t["name"] for t in sent[0]["tools"]}, assistant.select("Open Calculator"))
        with patch.object(apple, "ask", lambda *a: {"content": {"tool": "answer", "answer": " Done "}}):
            self.assertEqual(apple.step(messages, []), {"answer": "Done"})

    def test_requests_fit_the_small_context(self):
        messages = [{"role": "system", "content": assistant.PROMPT}, {"role": "user", "content": "Summarize it"}]
        for _ in range(4):
            assistant.record(messages, {"tool": "files_read", "arguments": {"path": "a.md"}}, "word "*4000)
        for offered in (assistant.select("open wifi window"), None):
            tools = [t for t in server.catalog() if offered is None or t["name"] in offered]
            with patch.object(apple, "ask", return_value={"content": {"tool": "answer", "answer": "x"}}) as ask:
                apple.step(messages, tools)
            body = ask.call_args[0][0]
            self.assertLess(len(body["instructions"])+len(body["prompt"]), 4096*3)
            self.assertIn("Summarize it", body["prompt"])

    def test_chosen_model_wins(self):
        with patch.dict("os.environ", {"MACLOCAL_MODEL": "qwen3:4b-instruct"}):
            self.assertFalse(assistant.built_in())


if __name__ == "__main__":
    unittest.main()
