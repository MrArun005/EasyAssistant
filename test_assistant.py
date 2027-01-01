import json
import os
import tempfile
from unittest import TestCase
from unittest.mock import patch
import assistant
import direct
import server

MOVE = {"tool":"files_move","arguments":{"source":"a.md","destination":"Old/a.md"}}
FOLDER = {"tool":"folder_create","arguments":{"folder":"Old"}}
READ = {"tool":"files_read","arguments":{"path":"a.md"}}
DONE = {"answer":"Done"}


class PlannerTests(TestCase):
    def ask(self, steps, results, done=None, question="go and finish"):
        """Run scripted steps and keep a copy of what the model saw each turn."""
        self.seen, script = [], iter(steps)
        def model(messages, offered=None):
            self.offered = offered
            self.seen.append(json.loads(json.dumps(messages)))
            return next(script)
        with patch.object(assistant, "model", model), patch.object(server, "invoke", side_effect=results) as self.call:
            return assistant.plan(question, [] if done is None else done)

    def test_finishes_second_half(self):
        log = []
        self.assertEqual(self.ask([FOLDER, DONE, MOVE, DONE], [{"created":"Old"}, {"verified":True}], log), "Done")
        self.assertEqual(assistant.changed(log), ["folder_create", "files_move"])

    def test_false_claim_is_not_logged(self):
        log = []
        self.ask([DONE, DONE], [], log)
        self.assertEqual(assistant.changed(log), [])
        self.assertIn("Changes made so far: none", self.seen[1][-1]["content"])

    def test_rejected_change_can_be_corrected(self):
        self.ask([MOVE, FOLDER, MOVE, DONE, DONE], [ValueError("No folder"), {"created":"Old"}, {"verified":True}])
        self.assertEqual(self.call.call_count, 3)

    def test_uncertain_change_stops(self):
        # JSONDecodeError is a ValueError, but it arrives after the action may have run.
        with self.assertRaises(json.JSONDecodeError):
            self.ask([MOVE, DONE], [json.JSONDecodeError("bad", "", 0)])

    def test_power_change_is_never_retried(self):
        step = {"tool":"power_change","arguments":{"source":"ac","setting":"sleep","minutes":"5"}}
        with self.assertRaises(ValueError):
            self.ask([step, step, DONE, DONE], [ValueError("Power profile or setting unavailable")]*2)
        self.call.assert_called_once()

    def test_repeated_read_runs_once(self):
        self.ask([READ, READ, DONE, DONE], ["text"])
        self.call.assert_called_once()

    def test_skipped_lookup(self):
        guess = {"tool":"chrome_tab","arguments":{"action":"close","tab":"News"}}
        exact = {"tool":"chrome_tab","arguments":{"action":"close","window":"1","tab":"2","url":"https://n.test"}}
        self.ask([guess, exact, DONE, DONE], [[{"tab":"2"}], {"closed":True}], question="Open Notes and close the N tab at n.test")
        self.assertEqual([c.args[0] for c in self.call.call_args_list], ["chrome_tabs", "chrome_tab"])

    def test_long_file_reaches_model(self):
        self.ask([READ, DONE, DONE], ["x"*11000+"END"])
        self.assertIn("END", self.seen[1][-1]["content"])

    def test_history_is_bounded(self):
        reads = [{"tool":"files_read","arguments":{"path":f"{i}.md"}} for i in range(6)]
        self.ask(reads+[DONE, DONE], ["x"*12000]*6)
        self.assertLess(sum(len(m["content"]) for m in self.seen[-1]), 30000)

    def test_hidden_tools_stop(self):
        with self.assertRaises(ValueError):
            self.ask([{"tool":"ui_press","arguments":{"app":"A","label":"B"}}], [])
        self.call.assert_not_called()


    def test_press_then_long_page_continues(self):
        find = {"tool":"ax_find","arguments":{"bundle":"b","query":"*"}}
        press = {"tool":"ax_press","arguments":{"ref":"0123456789"}}
        full = {"matches":[{"name":"x"}]*32,"limited":True}
        self.assertEqual(self.ask([find,press,find,FOLDER,DONE,DONE], [full,{"status":"ok"},full,{"created":"Old"}]),
                         "Outcome unverified for ax_press. Check it before repeating. The assistant reported: Done")
        self.assertEqual(self.call.call_count, 4)

    def test_answer_survives_a_press(self):
        find = {"tool":"ax_find","arguments":{"bundle":"b","query":"*"}}
        press = {"tool":"ax_press","arguments":{"ref":"0123456789"}}
        hit = {"matches":[{"name":"Ready"}],"limited":False}
        says = {"answer":"It says Ready"}
        self.assertIn("It says Ready", self.ask([find,press,find,says,says], [hit,{"status":"requested"},hit]))

    def test_all_tools_offered_when_none_fit(self):
        stuck = {"answer":"I don't have a tool for that."}
        # The first time it is told to look with the tools it has. Only then does it get all of them.
        self.ask([stuck, DONE, DONE], [])
        self.assertIsNotNone(self.offered)
        self.ask([stuck, stuck, DONE], [])
        self.assertIsNone(self.offered)
        self.ask([DONE, DONE], [])
        self.assertIsNotNone(self.offered)

    def test_admitting_unfinished_work_gets_one_more_turn(self):
        still, log = {"answer":"a.md is still in the old place."}, []
        self.assertEqual(self.ask([FOLDER, still, still, MOVE, DONE], [{"created":"Old"}, {"verified":True}], log), "Done")
        self.assertEqual(assistant.changed(log), ["folder_create", "files_move"])
        # It is asked only once more, so it cannot loop.
        self.assertEqual(self.ask([FOLDER, still, still, still], [{"created":"Old"}]), still["answer"])

    def test_question_never_changes_anything(self):
        for text in ("What is the bundle ID of Zoom?", "Which websites do I have open in Chrome?", "Is my Wi-Fi turned on?"):
            self.assertTrue(assistant.only_asks(text))
            self.assertFalse({"apps_open", "chrome_tab", "wifi_power"} & assistant.select(text))
        for text in ("Can you open Notes?", "What is my battery and turn off wifi", "Mute the sound", "Do a backup"):
            self.assertFalse(assistant.only_asks(text))
        script = iter([{"tool":"preferences","arguments":{"setting":"dark","value":"on"}}, DONE, DONE])
        with patch.object(assistant, "model", lambda *a: next(script)), patch.object(server, "invoke", return_value="false") as call:
            assistant.plan("Is dark mode on?", [])
        call.assert_called_once_with("preferences", {"setting":"dark","value":"get"})

    def test_same_button_is_pressed_once(self):
        find = {"tool":"ax_find","arguments":{"bundle":"b.c","query":"Show"}}
        page = lambda ref: {"matches":[{"ref":ref,"role":"AXButton","name":"Show"}]}
        press = lambda ref: {"tool":"ax_press","arguments":{"ref":ref}}
        self.ask([find, press("r1"), find, press("r2"), DONE, DONE], [page("r1"), {"status":"requested"}, page("r2")])
        self.assertEqual([c[0][0] for c in self.call.call_args_list], ["ax_find", "ax_press", "ax_find"])

    def test_app_nobody_mentioned_is_not_closed(self):
        known = {"running_apps":[{"name":"Google Chrome","bundle":"com.google.Chrome","pid":"5"}]}
        chrome = {"bundle":"com.google.Chrome","pid":"5","action":"quit"}
        self.assertTrue(assistant.unnamed("app_control", chrome, "Quit Spotify", known))
        for text in ("Quit Chrome", "Close all apps", "Quit the browser"):
            self.assertFalse(assistant.unnamed("app_control", chrome, text, known))
        # A right process number must not turn Spotify into Chrome.
        args = {"bundle":"com.spotify.client","pid":"5","action":"quit"}
        self.assertEqual(assistant.repair("app_control", args, known), args)
        tab = {"action":"close","window":"1","tab":"2","url":"https://mail.test/"}
        self.assertTrue(assistant.unnamed("chrome_tab", tab, "Close the News tab", {}))
        self.assertFalse(assistant.unnamed("chrome_tab", tab, "Close the mail tab", {}))

    def test_mute_the_sound_means_mute_on(self):
        wrong = {"tool":"preferences","arguments":{"setting":"mute","value":"off"}}
        for text, value in (("Turn on dark mode and mute the sound", "on"), ("Open Notes and unmute the sound", "off")):
            script = iter([dict(wrong, arguments=dict(wrong["arguments"])), DONE, DONE, DONE])
            with patch.object(assistant, "model", lambda *a: next(script)), patch.object(server, "invoke", return_value="true") as call:
                assistant.plan(text, [])
            self.assertEqual(call.call_args_list[0][0][1]["value"], value)

    def test_final_check_is_not_shown(self):
        echo = "Your request was: Move it. Changes made so far: x. Only these happened. Compare them with every part of my request.\n\nMoved."
        self.assertEqual(assistant.conclude(echo, [1], None, False), "Moved.")

    def test_endless_lookups_end_with_an_answer(self):
        looks = [{"tool":"files_search","arguments":{"query":str(i)}} for i in range(6)]
        answer = self.ask([*looks, {"answer":"Not found"}], [[]]*6)
        self.assertEqual(answer, "I may not have finished everything. Not found")
        self.assertEqual(self.call.call_count, 4)

    def test_repair_needs_one_clear_match(self):
        rows = [{"name":"Zoom","bundle":"us.zoom.xos","pid":"9"}, {"name":"Notes","bundle":"com.apple.Notes","pid":"8"}]
        fix = lambda **args: assistant.repair("app_control", dict(args, action="quit"), {"running_apps":rows})
        self.assertEqual(fix(bundle="zoom", pid="1"), {"bundle":"us.zoom.xos","pid":"9","action":"quit"})
        # The app's own name decides, never the process number.
        self.assertEqual(fix(bundle="us.zoom.xos", pid="8")["pid"], "9")
        self.assertEqual(fix(bundle="Slack", pid="8")["bundle"], "Slack")
        self.assertEqual(fix(bundle="Slack", pid="1")["bundle"], "Slack")
        known = {"windows_list":"TextEdit\n  Draft\nSafari\n  One\n  Two\n"}
        self.assertEqual(assistant.repair("window_control", {"app":"textedit","title":"TextEdit"}, known), {"app":"TextEdit","title":"Draft"})
        self.assertEqual(assistant.repair("window_control", {"app":"Safari","title":"x"}, known)["title"], "x")

    def test_named_things_are_searched_when_it_gives_up(self):
        script, seen = iter([{"answer":"I do not have access to that."}, READ, DONE, DONE]), []
        def model(messages, offered=None):
            seen.append(json.dumps(messages))
            return next(script)
        with patch.object(assistant, "model", model), \
             patch.object(server, "invoke", side_effect=lambda name, args: ["a.md"] if name == "files_search" else "Priya") as call:
            self.assertEqual(assistant.plan("Who owns the Apollo report?", []), "Done")
        self.assertEqual(call.call_args_list[0][0], ("files_search", {"query":"Apollo"}))
        self.assertIn("Files that mention it", seen[1])

    def test_phrases_for_giving_up_and_unfinished(self):
        self.assertTrue(assistant.STUCK.search("I do not have access to any reports"))
        self.assertFalse(assistant.UNDONE.search("The volume is 25 and dark mode is on."))


class DirectTests(TestCase):
    APPS = [{"name":"Notes","id":"com.apple.Notes"}]

    def route(self, command):
        calls = []
        def invoke(name, args):
            calls.append((name, args))
            return self.APPS if name == "apps_list" else {}
        routed = direct.route(command, invoke, server.TOOLS)
        return None if routed is None else calls[-1]

    def test_natural_phrases(self):
        for text in ("turn off Wi-Fi", "turn wifi off"):
            self.assertEqual(self.route(text), ("wifi_power", {"state":"off"}))
        self.assertEqual(self.route("Set the volume to 25"), ("preferences", {"setting":"volume","value":"25"}))
        self.assertEqual(self.route("mute"), ("preferences", {"setting":"mute","value":"on"}))
        self.assertEqual(self.route("Open Notes"), ("apps_open", {"app":"com.apple.Notes"}))

    def test_longer_requests_reach_planner(self):
        for text in ("open Notes and mute", "open my report", "turn off the lights"):
            self.assertIsNone(self.route(text))


class ToolTests(TestCase):
    def test_every_tool_can_be_offered(self):
        known = set(assistant.CORE).union(*(t.split() for t in assistant.TOPICS.values()))
        self.assertEqual(known, set(server.TOOLS)-assistant.HIDDEN)

    def test_check_only_when_useful(self):
        used = [("health", {})]
        self.assertTrue(assistant.needs_check("open Notes", []))
        self.assertTrue(assistant.needs_check("mute and open Notes", used))
        # Looking something up is not the same as doing what was asked.
        self.assertTrue(assistant.needs_check("Play sound through the Desk Speaker", [("audio_devices", {})]))
        self.assertFalse(assistant.needs_check("how much battery is left?", used))

    def test_everyday_tools_keep_their_place(self):
        with patch.object(assistant, "built_in", lambda: False), patch.object(assistant, "chat", return_value={"content":"ok"}) as chat:
            for text in ("open Notes", "turn off wifi"):
                assistant.model([], assistant.select(text))
        first, second = [[t["function"]["name"] for t in c.kwargs["tools"]] for c in chat.call_args_list]
        self.assertEqual(first, second[:len(first)])

    def test_selection(self):
        self.assertIn("wifi_power", assistant.select("turn off Wi-Fi"))
        self.assertNotIn("wifi_power", assistant.select("open Calculator"))

    def test_help_matches_tools(self):
        for name, fields in server.HELP.items():
            self.assertLessEqual(fields.keys(), server.TOOLS[name][1].keys())

    def test_full_path_inside_root(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, MACLOCAL_ROOT=d):
            server.files_create("a.md", "hi")
            self.assertEqual(server.files_read(d+"/a.md"), "hi")
            for bad in (d+"/../a.md", d+"/.a.md", d, "~/a.md"):
                with self.assertRaises(ValueError):
                    server.files_read(bad)

    def test_app_query(self):
        apps = [{"name":"Zoom","id":"us.zoom.xos","path":"/z"}, {"name":"Mail","id":"com.apple.mail","path":"/m"}]
        with patch.object(server, "ROOTS", ["x"]), patch.object(server, "bundles", lambda r: iter(apps)):
            self.assertEqual(server.apps_list("ZOOM"), apps[:1])
            self.assertEqual(server.apps_list(), apps)
