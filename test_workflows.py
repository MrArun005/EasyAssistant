import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import assistant
import server
import workflows
import invoices

SAMPLE = """Vendor: North & West
Invoice No: 00071
Invoice Date: 2026-04-18
Total: USD 1,245.50
"""


class InvoiceWorkflow(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.downloads = self.root/"Downloads"
        self.downloads.mkdir()
        self.docs = self.root/"Documents"
        self.docs.mkdir()
        self.src = self.downloads/"Invoice.txt"
        self.src.write_text(SAMPLE)
        env = patch.dict(os.environ, HOME=tmp.name, MACLOCAL_ROOT=str(self.docs))
        env.start()
        self.addCleanup(env.stop)
        review = patch.object(server,"approve")
        self.review = review.start()
        self.addCleanup(review.stop)

    def test_replay(self):
        with patch.dict(server.TOOLS,apps_open=(lambda app:{"verified":True},{"app":200})):
            # Exercise the normal planner, not a literal match for the example sentence.
            plan = [{"tool":"apps_open","arguments":{"app":"Google Chrome"}},
                    {"tool":"invoice_export","arguments":{"filename":"latest"}},
                    {"answer":"Invoice verified"}, {"answer":"Invoice verified"}]
            with patch.object(assistant,"model",side_effect=plan) as local:
                result = assistant.ask("Open Chrome, find my latest downloaded invoice, extract the information, organize it into a spreadsheet, and remember this workflow as invoices.")
                self.assertEqual(local.call_count,4)
            self.assertIn("verified",result)
            self.assertIn("invoices",assistant.ask("list workflows"))
            self.assertIn("already exported",assistant.ask("run workflow invoices"))
            second = self.downloads/"Invoice2.txt"
            second.write_text(SAMPLE.replace("00071","00072"))
            self.src.unlink()
            self.assertIn("created",assistant.ask("run workflow invoices"))
            self.assertEqual(len(list(self.docs.glob("*.xlsx"))),2)
            self.assertEqual(server.invoke("workflow_delete",{"name":"invoices"}),{"deleted":1})

    def test_ambiguous(self):
        for suffix in ("\nTotal: EUR 10","\nVendor: Someone","\nInvoice # 88"):
            with self.assertRaises(ValueError):
                invoices.extract(SAMPLE+suffix)

    def test_modified_output(self):
        assistant.ask("invoice")
        path = next(self.docs.iterdir())
        path.write_bytes(b"user edits")
        with self.assertRaises(Exception):
            assistant.ask("invoice")
        self.assertEqual(path.read_bytes(),b"user edits")

    def test_cancel(self):
        self.review.side_effect = [None,None,PermissionError("declined")]
        with self.assertRaises(PermissionError):
            assistant.ask("invoice")
        self.assertFalse(list(self.docs.iterdir()))

    def test_no_external_path(self):
        link = self.downloads/"bill.txt"
        link.symlink_to(self.src)
        for p in ["bill.txt","../Invoice.txt",str(self.src)]:
            with self.assertRaises(ValueError):
                server.invoke("invoice_export",{"filename":p})

    def test_no_admin_replay(self):
        with self.assertRaises(ValueError):
            workflows.save(server.memory,server.approve,"oops",[("ac_display_sleep",{"minutes":"15"})])

    def test_learning(self):
        with patch.object(assistant,"model",side_effect=[{"tool":"health"},{"answer":"Done"},{"answer":"Done"}]),patch.dict(server.TOOLS,health=(lambda:"healthy",{})):
            assistant.ask("learn check | check battery health")
            self.assertIn("healthy",assistant.ask("run workflow check"))

    def test_image_reader(self):
        with patch.object(server,"run",return_value=SAMPLE) as reader:
            (self.downloads/"scan.pdf").write_bytes(b"example")
            self.assertTrue(server.invoke("invoice_export",{"filename":"scan.pdf"})["verified"])
            self.assertEqual(reader.call_count,1)

    def test_vision(self):
        def capture(*args):
            Path(args[-1]).write_bytes(b"image")
        with patch.dict(os.environ, MACLOCAL_VISION="test"),patch.object(server,"run",side_effect=capture),patch("http.client.HTTPConnection") as http:
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"response":"a green icon"}'
            self.assertIn("green",server.invoke("screen_analyze",{"question":"What icon?"}))
            http.assert_called_once_with("127.0.0.1",11434,timeout=180)

    def test_manual_recovery(self):
        self.src.write_text("invoice layout not recognized")
        with patch.object(server,"run",return_value="Acme | 0007 | 2026-05-20 | USD 42.50"):
            self.assertIn("verified",assistant.ask("invoice"))
        self.assertEqual(self.review.call_args.args[1]["Invoice"],"0007")
