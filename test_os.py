import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch, Mock
import access
import assistant
import controls
import server


class OSControls(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = patch.dict("os.environ",HOME=tmp.name)
        home.start()
        self.addCleanup(home.stop)
        review = patch.object(server, "approve")
        self.review = review.start()
        self.addCleanup(review.stop)
        native = patch.object(server, "run")
        self.native = native.start()
        self.addCleanup(native.stop)

    def invoke(self,tool,**args):
        return server.invoke(tool,args)

    def test_all_new_tools_reviewed(self):
        self.assertTrue(controls.READS <= server.READ_ONLY)
        self.assertIn("app_control",server.REVIEW)
        self.assertIn("wifi_power",server.REVIEW)
        self.assertIn("power_change",server.REVIEW)
        self.assertIn("volume_unmount",server.REVIEW)

    def test_no_action_after_cancel(self):
        self.review.side_effect = RuntimeError("declined")
        with self.assertRaises(PermissionError):
            assistant.ask("Wi-Fi off")
        self.native.assert_not_called()

    def test_invalid_native(self):
        for name,args in [
            ("app_control",dict(bundle="example",pid="-1",action="hide")),
            ("app_control",dict(bundle="example",pid="23",action="kill")),
            ("display_mode",dict(display="1",name="Mac",mode="max")),
            ("audio_route",dict(device="12",name="Microphone",direction="other")),
            ("bluetooth_connection",dict(name="Mouse",action="forget")),
            ("wifi_power",dict(state="toggle")),
            ("power_change",dict(source="all",setting="sleep",minutes="5")),
            ("power_change",dict(source="ac",setting="sleep",minutes="1; open")),
            ("power_change",dict(source="battery",setting="sleep",minutes="181")),
            ("volume_unmount",dict(device="disk0",mount="/",uuid="host")),
            ("service_status",dict(label="../test"))]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.invoke(name,**args)
        self.native.assert_not_called()

    def test_adapter(self):
        self.native.return_value = '{"verified":true}'
        self.invoke("display_mode",display="5",name='Desk "A"',mode="114")
        payload = json.loads(self.native.call_args.kwargs["data"])
        self.assertEqual(payload,dict(operation="display_mode",display="5",name='Desk "A"',mode="114"))

    def test_non_model_control(self):
        self.native.side_effect = ['[{"name":"Notes","pid":"201","bundle":"com.apple.Notes"}]',
                                   '{"verified":true}']
        with patch.object(assistant,"model") as model:
            self.assertTrue(json.loads(assistant.ask("Hide app Notes."))["verified"])
            model.assert_not_called()
        self.assertEqual(self.review.call_args.args,("app_control",dict(pid="201",bundle="com.apple.Notes",action="hide")))

    def test_device_collision(self):
        self.native.return_value = json.dumps([dict(name="USB",output=True,device=str(i)) for i in (2,3)])
        with self.assertRaises(ValueError):
            assistant.ask("Audio output to usb")
        self.native.assert_called_once()

    def test_route_readback_mismatch(self):
        self.native.side_effect = ['[{"name":"USB","device":"2","output":true}]','{"verified":false}']
        with self.assertRaises(RuntimeError):
            assistant.ask("audio output to USB")

    def test_tiling(self):
        self.assertEqual(controls.tile([-1919,-100,1919,1080],"right"),("-960","-100","960","1080"))
        self.native.return_value='[{"display":"1","visible":[0,25,1200,900]}]'
        place = Mock()
        with patch.dict(server.TOOLS,window_place=(place,{})):
            result=self.invoke("window_tile",app="Test",title="Window",display="1",layout="left")
            place.assert_called_once_with("Test","Window","0","25","600","900")
            self.assertTrue(result["verified"])

    def test_verified_power(self):
        self.native.side_effect = ["Battery Power:\n sleep 5\nAC Power:\n sleep 10","",
                                   "Battery Power:\n sleep 12\nAC Power:\n sleep 10"]
        result=self.invoke("power_change",source="battery",setting="sleep",minutes="12")
        self.assertEqual(result,dict(previous="5",current="12",verified=True))
        self.assertIn("/usr/bin/pmset -b sleep 12",self.native.call_args_list[1].args[2])

    def test_missing_profile(self):
        self.native.return_value="AC Power:\n sleep 10"
        with self.assertRaises(ValueError):
            self.invoke("power_change",source="battery",setting="sleep",minutes="10")
        self.native.assert_called_once()

    def test_ignore_internal_and_stale_volume(self):
        with patch.object(Path,"is_mount",return_value=True),patch.object(Path,"is_symlink",return_value=False):
            for internal,uuid in [(True,"same"),(None,"same"),(False,"changed")]:
                with patch.object(controls,"disk_info",return_value=dict(internal=internal,uuid=uuid,device="disk4s2")):
                    with self.assertRaises(ValueError):
                        self.invoke("volume_unmount",mount="/Volumes/Sample",device="disk4s2",uuid="same")
        self.native.assert_not_called()

    def test_usage(self):
        self.native.return_value="5 2.5 1024 /usr/bin/example\n7 3.2 512 /Applications/Example App"
        self.assertEqual(self.invoke("process_usage",sort="cpu")[0]["name"],"Example App")
        self.assertEqual(self.invoke("process_usage",sort="memory")[0]["pid"],"5")

    def test_slash(self):
        self.native.return_value = '{"verified":true}'
        assistant.ask('/bluetooth_connection "Desk Speaker" connect')
        self.assertEqual(json.loads(self.native.call_args.kwargs["data"])["name"],"Desk Speaker")
        with self.assertRaises(ValueError):
            assistant.ask("/wifi_power on extra")

    def test_access_actions(self):
        for tool,op,args in [("ax_adjust","increment",{"direction":"increment"}),
                             ("ax_toggle","toggle",{"state":"on"}),("ax_menu","menu",{}),("ax_select","select",{})]:
            t = dict(bundle="com.example",pid=44,window="test",page="",role="AXCheckBox",name="item",
                     link="",path=[3],supported=[op],state=0)
            with patch.dict(access.CACHE,{"123":(float("inf"),t)}),patch("subprocess.run") as native,patch("sys.platform","darwin"):
                native.return_value.returncode=0
                native.return_value.stdout='{"verified":true}'
                self.invoke(tool,ref="123",**args)
                self.assertEqual(json.loads(native.call_args.kwargs["input"])["action"],op)
                self.assertNotIn("123",access.CACHE)

    def test_disabled_action(self):
        with patch.dict(access.CACHE,{"123":(float("inf"),dict(role="AXCheckBox",supported=[]))}):
            with self.assertRaises(ValueError):
                self.invoke("ax_toggle",ref="123",state="on")
            self.review.assert_not_called()

    def test_dock(self):
        self.native.return_value="true"
        self.assertTrue(json.loads(assistant.ask("Dock autohide on"))["verified"])
        with self.assertRaises(RuntimeError):
            assistant.ask("Dock magnification off")

    def test_printers(self):
        self.native.side_effect = ["Desk accepting requests", "", "system default destination: Desk"]
        self.assertTrue(self.invoke("printer_default",queue="Desk")["verified"])
        with self.assertRaises(ValueError):
            self.invoke("printer_default",queue="-d")

    def test_dictionary(self):
        app = {"id":"com.example.demo","path":"/Applications/Demo.app"}
        with patch.dict(server.TOOLS,apps_list=(lambda:[app],{})):
            self.native.return_value='<dictionary><suite name="Demo"><command name="print"/></suite></dictionary>'
            self.assertEqual(self.invoke("app_commands",bundle=app["id"])[0]["commands"],["print"])
            self.native.return_value='<!ENTITY demo "unused">'
            with self.assertRaises(ValueError):
                self.invoke("app_commands",bundle=app["id"])

    def test_storage(self):
        with patch.dict("os.environ",MACLOCAL_ROOT="/tmp"):
            root=Path("/tmp").resolve()
            self.native.return_value=f"4\\t{root}/A\\n32\\t{root}/B\\n36\\t{root}".replace("\\t","\t").replace("\\n","\n")
            self.assertEqual(self.invoke("storage_usage")[0]["name"],"B")
