import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch, Mock
import assistant
import execution
import server
import workflows


class ExecutionTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, HOME=tmp.name, MACLOCAL_ROOT=tmp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_preview_never_executes(self):
        with patch.object(assistant,"propose",return_value={"steps":["apps_list","apps_open"]}), patch.object(server,"invoke") as invoke:
            self.assertIn("apps_open",assistant.ask("preview arrange my workspace"))
            self.assertIn("wifi_power",assistant.ask("preview /wifi_power off"))
            invoke.assert_not_called()

    def test_stale_or_mismatched_device(self):
        args = dict(device="2",name="USB",direction="output")
        state = execution.Request()
        with self.assertRaises(ValueError):
            state.require("audio_route",args)
        state.observe("audio_devices",{},[dict(device="2",name="Headphones"),dict(device="3",name="USB")])
        with self.assertRaises(ValueError):
            state.require("audio_route",args)
        with patch.object(execution.time,"monotonic",side_effect=[0,89,90]):
            state.observe("audio_devices",{},[args])
            state.require("audio_route",args)
            with self.assertRaises(ValueError):
                state.require("audio_route",args)

    def test_guess_not_dispatched(self):
        step = {"tool":"app_control","arguments":dict(pid="564",bundle="com.demo",action="quit")}
        with patch.object(assistant,"model",return_value=step),patch.object(server,"invoke",return_value=[]) as invoke:
            with self.assertRaises(ValueError):
                assistant.ask("Close the other app")
            # The planner may look up real apps, but the guessed target never runs.
            self.assertEqual({c.args[0] for c in invoke.call_args_list},{"running_apps"})

    def test_conflicting_model_output(self):
        with patch.object(assistant,"model",return_value={"tool":"health","answer":"ok"}),patch.object(server,"invoke") as invoke:
            with self.assertRaises(ValueError):
                assistant.ask("check battery")
            invoke.assert_not_called()

    def test_concurrent_change_refused(self):
        with execution.exclusive_change(), patch.object(server,"approve") as approve:
            with self.assertRaises(RuntimeError):
                server.invoke("remember",{"note":"never saved"})
            approve.assert_not_called()

    def test_review_lets_other_changes_run(self):
        def decide(*args):
            # Another client saves a note while this dialog is open.
            with execution.exclusive_change("other"):
                pass
            return "button returned:Allow once"
        with patch.object(server,"run",side_effect=decide):
            self.assertEqual(server.invoke("files_create",{"path":"a.md","text":"x"}),"Created a.md")
        self.assertEqual(execution.unfinished(),[])

    def test_crash_is_reported_once_and_never_repeated(self):
        code = "import os,execution\nwith execution.exclusive_change('files_move'): os._exit(9)"
        subprocess.run([sys.executable,"-B","-c",code],cwd=Path(server.__file__).parent)
        with execution.exclusive_change("remember"):
            pass
        found = execution.unfinished()
        self.assertEqual(len(found),1)
        self.assertTrue(found[0].startswith("files_move at "))
        self.assertEqual(execution.unfinished(),[])

    def test_crash_while_deciding_is_not_unfinished(self):
        code = "import os,execution\nwith execution.exclusive_change('files_move'):\n  with execution.review(): os._exit(9)"
        subprocess.run([sys.executable,"-B","-c",code],cwd=Path(server.__file__).parent)
        self.assertEqual(execution.unfinished(),[])

    def test_interrupted_after_approval(self):
        stop = self.home/"stop"
        with patch.dict(os.environ,MACLOCAL_STOP_FILE=str(stop)),patch.object(server,"approve",side_effect=lambda *a:stop.touch()):
            with self.assertRaises(execution.Stopped):
                server.invoke("files_create",{"path":"draft.md","text":"private"})
        self.assertFalse((self.home/"draft.md").exists())

    def test_partial_completion_report(self):
        calls = [{"tool":"files_create","arguments":{"path":"draft.md","text":"body"}},
                 {"tool":"remember","arguments":{"note":"preference"}}]
        with patch.object(assistant,"model",side_effect=calls),patch.object(server,"approve",side_effect=[None,PermissionError()]),patch("builtins.input",return_value="draft and learn"),patch("sys.stdout",new_callable=io.StringIO) as stdout:
            self.assertEqual(assistant.main(),1)
            self.assertIn("files_create — verified",stdout.getvalue())
            self.assertIn("remember — denied",stdout.getvalue())
            self.assertNotIn("body",stdout.getvalue())
        self.assertEqual((self.home/"draft.md").read_text(),"body")
        self.assertIsNone(execution.CURRENT.get())

    def test_protocol_reports_only_operations(self):
        with patch.object(server,"approve"):
            result=server.reply({"id":1,"jsonrpc":"2.0","method":"tools/call","params":
                                 {"name":"remember","arguments":{"note":"do not leak"}}})["result"]
        self.assertEqual(result["_meta"]["easyassistant/activity"],[("remember","verified")])
        self.assertNotIn("do not leak",json.dumps(result))

    def test_bad_late_workflow_argument(self):
        with workflows.table(server.memory) as db:
            db.execute("INSERT INTO recipes VALUES (?,?)",("demo",json.dumps([["health",{}],["preferences",{}]])))
        db.close()
        with patch.object(server,"approve"),patch.object(server,"invoke") as invoke:
            with self.assertRaises(ValueError):
                server.TOOLS["workflow_run"][0]("demo")
            invoke.assert_not_called()

    def test_result_truncation(self):
        payload=json.loads(execution.tool_result("apps_list",{},[{"description":"long"*50}]*100,server.READ_ONLY))
        self.assertTrue(payload["truncated"])
        self.assertEqual(payload["total"],100)

    def test_unscripted_sequence(self):
        plan=[{"tool":"audio_devices"},
              {"tool":"audio_route","arguments":{"name":"USB","direction":"output","device":"22"}},
              {"tool":"preferences","arguments":{"setting":"volume","value":"42"}},{"answer":"Ready"},{"answer":"Ready"}]
        with patch.object(server,"run",side_effect=['[{"name":"USB","device":"22"}]','{"verified":true}']),patch.object(server,"approve"),patch.dict(server.TOOLS,preferences=(lambda **kw:"42",{"setting":12,"value":8})),patch.object(assistant,"model",side_effect=plan),execution.scope() as state:
            self.assertEqual(assistant.ask("get my USB speakers ready at forty two percent"),"Ready")
            self.assertEqual(state.events,[("audio_devices","read"),("audio_route","verified"),("preferences","verified")])
            self.assertFalse(state.seen)

    def test_opt_in_screen_follows_action(self):
        captured=[]
        answers=iter([{"tool":"preferences","arguments":{"setting":"volume","value":"55"}},{"answer":"checked"},{"answer":"checked"}])
        def model(messages, offered=None):
            captured.append(json.dumps(messages))
            return next(answers)
        with patch.dict(os.environ,MACLOCAL_RUN_SCREEN="text"),patch.object(server,"screen_read",side_effect=["before view","after view"]) as read,patch.object(assistant,"model",model),patch.object(server,"invoke",return_value="55"),patch("observation.time.sleep"):
            assistant.ask("make this setting comfortable")
            self.assertEqual(read.call_count,2)
            self.assertIn("before view",captured[0])
            self.assertNotIn("before view",captured[1])
            self.assertIn("after view",captured[1])

    def test_vision_does_not_persist(self):
        with patch.dict(os.environ,MACLOCAL_RUN_SCREEN="vision"),patch.object(server,"screen_analyze",return_value="visible desktop") as analyze,patch.object(assistant,"model",return_value={"answer":"ok"}):
            assistant.ask("Describe this")
            os.environ["MACLOCAL_RUN_SCREEN"]="off"
            assistant.ask("A second request")
            analyze.assert_called_once()

    def test_no_capture_for_preview_or_fixed_read(self):
        with patch.dict(os.environ,MACLOCAL_RUN_SCREEN="text"),patch.object(server,"screen_read") as read,patch.object(server,"invoke",return_value=[]):
            assistant.ask("preview running apps")
            assistant.ask("running apps")
            read.assert_not_called()

    def test_capture_failure_stops_planner(self):
        with patch.dict(os.environ,MACLOCAL_RUN_SCREEN="text"),patch.object(server,"screen_read",return_value=""),patch.object(assistant,"model") as model:
            with self.assertRaises(execution.Stopped):
                assistant.ask("Look at this")
            model.assert_not_called()

    def test_screen_budget(self):
        import observation
        reader=Mock(return_value="test")
        screen=observation.Screen("text",reader,None)
        for _ in range(5):
            screen.update("check")
        with self.assertRaises(execution.Stopped):
            screen.update("check")
        self.assertEqual(reader.call_count,5)
