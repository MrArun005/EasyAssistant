"""Really control a throwaway Mac and read the result back. For CI machines, not your own.

It opens apps, moves windows and changes volume and appearance without asking.
Review dialogs are skipped because nobody is there to answer them.
"""
import os
import sys
import tempfile
import time

if sys.platform != "darwin" or os.environ.get("GITHUB_ACTIONS") != "true" and "--i-understand" not in sys.argv:
    sys.exit("This changes settings without asking. It only runs on a GitHub Mac, or with --i-understand.")
root = tempfile.mkdtemp()
os.environ["MACLOCAL_ROOT"] = root
import server

server.approve = lambda name, args: None
failed = 0


def call(name, **args):
    return server.invoke(name, args)


def check(label, action):
    global failed
    began = time.monotonic()
    try:
        ok, seen = action()
    except Exception as error:
        ok, seen = False, f"{type(error).__name__}: {error}"
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'} {label:18}{time.monotonic()-began:5.1f}s {str(seen)[:260]!r}", flush=True)


def verified(name, **args):
    result = call(name, **args)
    return result.get("verified") is True, result


def setting(name, value):
    before = call("preferences", setting=name, value="get")
    seen = call("preferences", setting=name, value=value)
    return True, f"{before} -> {seen}"


def quit_app(name):
    row = next(a for a in call("running_apps") if a["name"] == name)
    return verified("app_control", bundle=row["bundle"], pid=row["pid"], action="quit")


def title():
    lines = call("windows_list").splitlines()
    return next(x.strip() for x in lines[lines.index("TextEdit")+1:] if x.startswith("  ") and x.strip())


def press_seven():
    found = call("ax_find", bundle="com.apple.calculator", query="AXButton")["matches"]
    seven = next(m for m in found if m["name"].casefold() in ("7", "seven"))
    return True, call("ax_press", ref=seven["ref"])


def files():
    call("folder_create", folder="Trip")
    call("files_create", path="hello.md", text="hi there")
    moved = call("files_move", source="hello.md", destination="Trip/hello.md")
    return moved["verified"] and call("files_read", path="Trip/hello.md") == "hi there", moved


check("permissions", lambda: (True, call("permissions_status")))
check("open Calculator", lambda: verified("apps_open", app="Calculator"))
check("open TextEdit", lambda: verified("apps_open", app="TextEdit"))
check("files", files)
server.run("/usr/bin/open", "-a", "TextEdit", root+"/Trip/hello.md")
time.sleep(3)
check("windows", lambda: ("TextEdit" in call("windows_list"), call("windows_list")))
check("move window", lambda: (True, call("window_place", app="TextEdit", title=title(), x="60", y="80", width="500", height="400")))
check("minimize", lambda: verified("window_control", app="TextEdit", title=title(), action="minimize"))
check("restore", lambda: verified("window_control", app="TextEdit", title=title(), action="restore"))
check("menus", lambda: ("TextEdit" in str(call("menu_items", app="TextEdit", menu="TextEdit")), call("menu_items", app="TextEdit", menu="TextEdit")))
check("read controls", lambda: (bool(call("ax_find", bundle="com.apple.calculator", query="*")["matches"]), "listed"))
check("press a button", press_seven)
check("volume", lambda: setting("volume", "25"))
check("odd volume", lambda: setting("volume", "37"))
check("mute", lambda: setting("mute", "on"))
check("dark mode", lambda: setting("dark", "on"))
check("light mode", lambda: setting("dark", "off"))
check("dock", lambda: verified("dock_preference", setting="autohide", state="on"))
check("screen text", lambda: (bool(call("screen_read").strip()), call("screen_read")[:200]))
for name in ("health", "displays", "volumes", "power_status", "network_status", "audio_devices", "storage_usage", "printers", "shortcuts_list"):
    check(name, lambda: (True, call(name)))
check("top cpu", lambda: (bool(call("process_usage", sort="cpu")), "listed"))
check("quit Calculator", lambda: quit_app("Calculator"))


def brain():
    """Give everyday requests to the real model and check the real Mac."""
    import assistant
    import execution
    def task(label, request, test):
        def action():
            with execution.scope() as state:
                answer = assistant.ask(request)
            return test(answer), [answer[:150], [name for name, _ in state.events]]
        check(label, action)
    pref = lambda name: call("preferences", setting=name, value="get").lower()
    running = lambda: [a["name"] for a in call("running_apps")]
    here = lambda path: os.path.exists(os.path.join(root, path))
    server.run("/usr/bin/open", "-a", "Calculator")
    time.sleep(3)
    task("AI: two settings", "Set volume to 30 and turn on dark mode", lambda a: pref("volume") == "30" and pref("dark") == "true")
    task("AI: read a note", "What does the note hello.md inside Trip say?", lambda a: "hi there" in a.lower())
    task("AI: folder + note", "Create a folder called Test and make a note in it called plan.md saying buy milk", lambda a: here("Test/plan.md"))
    task("AI: minimize", "Minimize the TextEdit window", lambda a: "true" in server.run("/usr/bin/osascript", "-e",
         'tell application "System Events" to get value of attribute "AXMinimized" of window 1 of process "TextEdit"'))
    task("AI: press button", "Press the 7 button in the Calculator app", lambda a: "ax_press" in a or "unverified" in a.lower())
    task("AI: free space", "How many gigabytes do I have free?", lambda a: any(c.isdigit() for c in a) and "No Mac tools" not in a)
    task("AI: quit", "Please quit Calculator for me", lambda a: "Calculator" not in running())


if "--brain" in sys.argv:
    brain()
print(f"{failed} failed")
sys.exit(bool(failed))
