import json
from unittest import TestCase
from unittest.mock import Mock, patch
import access
import assistant
import server


class AccessTests(TestCase):
    def setUp(self):
        self.tools = {}
        self.target = dict(bundle="com.google.Chrome",pid=12,window="Demo",page="https://example.org",
                           role="AXLink",name="Details",link="https://example.org/details",path=[1,3])
        self.run = Mock(return_value=json.dumps(dict(controls=[self.target],limited=False)))
        self.approve = Mock()
        def register(**fields):
            def add(f):
                self.tools[f.__name__] = f
                return f
            return add
        access.register(register,self.run,self.approve)
        self.find = lambda q:self.tools["ax_find"](self.target["bundle"],q)["matches"]
        self.press = self.tools["ax_press"]

    def test_target_review(self):
        ref = self.find("detail")[0]["ref"]
        self.run.return_value = '{"status":"requested"}'
        self.press(ref)
        self.assertEqual(self.approve.call_args.args[1]["link"],self.target["link"])
        self.assertEqual(json.loads(self.run.call_args.kwargs["data"])["target"],self.target)
        with self.assertRaises(ValueError):
            self.press(ref)

    def test_expired(self):
        with patch.object(access.time,"monotonic",side_effect=[0,121]):
            with self.assertRaises(ValueError):
                self.press(self.find("AXLink")[0]["ref"])
        self.approve.assert_not_called()

    def test_rescan(self):
        ref = self.find("*")[0]["ref"]
        self.assertEqual(self.find("missing"),[])
        with self.assertRaises(ValueError):
            self.press(ref)

    def test_deny(self):
        self.approve.side_effect = RuntimeError("denied")
        with self.assertRaises(PermissionError):
            self.press(self.find("*")[0]["ref"])
        self.run.assert_called_once()

    def test_wrong_role(self):
        with self.assertRaises(ValueError):
            self.tools["ax_fill"](self.find("*")[0]["ref"],"text")
        self.approve.assert_not_called()

    def test_unverified(self):
        steps = [{"tool":"ax_find","arguments":{"bundle":"com.google.Chrome","query":"details"}},
                 {"tool":"ax_press","arguments":{"ref":"0123456789"}},{"answer":"Success"}]
        with patch.object(assistant,"model",side_effect=steps), patch.object(server,"invoke",side_effect=[{"matches":[]},{}]):
            self.assertIn("unverified",assistant.ask("press details"))
