import json
import os
import plistlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import server


class Tests(unittest.TestCase):
    def test_search_inside_files(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"MACLOCAL_ROOT": folder}):
            Path(folder, "report.md").write_text("Apollo is owned by Priya")
            Path(folder, "other.md").write_text("Lunch")
            Path(folder, ".secret.md").write_text("Apollo")
            Path(folder, "photo.png").write_text("Apollo")
            self.assertEqual(server.files_search("Apollo report"), ["report.md"])
            self.assertEqual(server.files_search("other"), ["other.md"])
            self.assertEqual(server.files_search("Saturn"), [])

    def test_stdio(self):
        requests = [{"method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                    {"method": "notifications/initialized"}, {"method": "tools/list"},
                    {"method": "tools/call", "params": {"name": "bad"}}, {"method": "ping"}]
        lines = ["{"]
        for i, req in enumerate(requests):
            if i != 1:
                req["id"] = i
            lines.append(json.dumps(dict(req, jsonrpc="2.0")))
        output = subprocess.check_output([sys.executable, server.__file__],
                                         input="\n".join(lines)+"\n", text=True)
        replies = list(map(json.loads, output.splitlines()))
        self.assertEqual([r["id"] for r in replies], [None,0,2,3,4])
        self.assertEqual(replies[1]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(len(replies[2]["result"]["tools"]), 80)
        self.assertTrue(replies[3]["result"]["isError"])

    @patch.object(server, "approve", lambda *a: None)
    def test_files(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, MACLOCAL_ROOT=folder):
            root = Path(folder)
            (root/"Bill.pdf").touch()
            (root/".bill").touch()
            (root/"bill2").symlink_to(root/"Bill.pdf")
            self.assertEqual(server.invoke("files_search", {"query":"bill"}), ["Bill.pdf"])

    def test_launch(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(server, "run") as run:
            app = Path(folder)/"Demo.app"
            (app/"Contents").mkdir(parents=True)
            (app/"Contents/Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier":"demo.test"}))
            with patch.object(server, "ROOTS", [Path(folder)]):
                with self.assertRaises(ValueError):
                    server.apps_open("Demo; echo hello")
                with patch("os.access",return_value=True):
                    run.side_effect = ["", '{"verified":true}']
                    self.assertTrue(server.apps_open("demo")["verified"])
                    self.assertEqual(run.call_args_list[0].args,("/usr/bin/open",str(app)))
                    self.assertEqual(json.loads(run.call_args.kwargs["data"])["path"],str(app))

    def test_validation(self):
        for args in ({}, {"message": 1}, {"message": "a"*501}, {"message":"ok", "extra":1}):
            with self.assertRaises(ValueError):
                server.invoke("speak", args)


class Integration(unittest.TestCase):
    def test_documents(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, MACLOCAL_ROOT=d):
            (Path(d)/"link").symlink_to(Path(d))
            for path in ("../escape.md", "/tmp/a.txt", "link/a.txt", ".secret.txt", "bad.py"):
                with self.assertRaises(ValueError):
                    server.files_create(path, "hi")
            server.files_create("demo.md", "one")
            with self.assertRaises(FileExistsError):
                server.files_create("demo.md", "two")
            self.assertEqual(server.files_read("demo.md"), "one")

    def test_cancel(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HOME=tmp), patch.object(server, "approve", side_effect=RuntimeError("Denied")), patch.object(server, "ui") as ui:
            with self.assertRaises(PermissionError):
                server.invoke("ui_press", {"app":"Calculator","label":"1"})
            ui.assert_not_called()

    def test_memory(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, HOME=d):
            server.remember("Project Blue")
            self.assertEqual(server.recall("blue"), ["Project Blue"])

    def test_loop(self):
        import assistant
        step = {"tool":"apps_open","arguments":{"app":"Calculator"}}
        with patch.object(server,"invoke",return_value="ok") as call:
            with patch.object(assistant,"model",side_effect=[step,step]):
                with self.assertRaises(ValueError):
                    assistant.plan("open calculator", [])
            call.assert_called_once()
            with patch.object(assistant,"model",side_effect=[step,{"answer":"Done"},{"answer":"Done"}]):
                self.assertEqual(assistant.plan("open calculator", []), "Done")
