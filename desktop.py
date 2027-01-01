"""Additional tools registered with the local server. No arbitrary command interface."""
import json
from contextlib import closing
import os
from pathlib import Path
import shutil
import re
from urllib.parse import urlsplit


def register(tool, run, document, memory):
    def chrome(**params):
        script = str(Path(__file__).with_name("chrome.js").resolve())
        return json.loads(run("/usr/bin/osascript", "-l", "JavaScript", script, json.dumps(params)))

    @tool()
    def chrome_tabs():
        """List normal Chrome tabs with window and tab IDs, URLs and titles."""
        return chrome(action="list")

    @tool(url=1000)
    def chrome_open(url):
        """Open an HTTP(S) URL in a new ordinary Chrome tab. Uses network if available."""
        parsed = urlsplit(url)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None
                or re.search(r'[\x00-\x20\\\x7f]', url)):
            raise ValueError("Expected an HTTP(S) URL without credentials")
        _ = parsed.port
        return chrome(action="open", url=url)

    @tool(action=10, window=20, tab=20, url=1000)
    def chrome_tab(action, window, tab, url):
        """Use focus, reload or close with exact window, tab and url strings from chrome_tabs."""
        if action not in ("focus", "reload", "close") or not all(re.fullmatch("-?[0-9]+", s) for s in (window, tab)):
            raise ValueError("Expected focus, reload or close and numeric IDs")
        return chrome(action=action, window=window, tab=tab, url=url)

    def osa(body, *args):
        return run("/usr/bin/osascript", "-e", "on run argv\n"+body+"\nend run", *args)

    @tool(app=150, title=300, action=12)
    def window_control(app, title, action):
        """Focus, minimize or restore one exact named window. Use lowercase action."""
        if action not in ("focus", "minimize", "restore"):
            raise ValueError("Choose focus, minimize or restore")
        try:
            stage = run("/usr/bin/defaults", "read", "com.apple.WindowManager", "GloballyEnabled").strip()
        except Exception:
            # Never changed on this Mac, so Stage Manager is off.
            stage = "0"
        state = osa('''
set op to item 1 of argv
set appName to item 2 of argv
set winTitle to item 3 of argv
set stage to item 4 of argv
tell application "System Events"
    set procs to every application process whose name is appName
    if (count procs) is not 1 then error "Ambiguous or missing app"
    set proc to item 1 of procs
    set wins to every window of proc whose name is winTitle
    if (count wins) is 0 then
        -- The review box can move this app to the side in Stage Manager, which hides its windows.
        set frontmost of proc to true
        repeat 10 times
            delay 0.2
            set wins to every window of proc whose name is winTitle
            if (count wins) is greater than 0 then exit repeat
        end repeat
    end if
    if (count wins) is 0 and winTitle is appName and (count windows of proc) is 1 then
        -- Windows at the side are listed without titles, so only the app name is known.
        set wins to every window of proc
        set winTitle to name of item 1 of wins
    end if
    if (count wins) is not 1 then error "Ambiguous or missing window"
    set win to item 1 of wins
    set dims to size of win
    set value of attribute "AXMinimized" of win to (op is "minimize")
    if op is "focus" or (op is "restore" and stage is "1") then
        set frontmost of proc to true
        perform action "AXRaise" of win
    end if
    delay 0.2
    repeat 8 times
        if (value of attribute "AXMinimized" of win) is (op is "minimize") then exit repeat
        delay 0.15
    end repeat
    set isMinimized to value of attribute "AXMinimized" of win
    if op is "minimize" and not isMinimized and stage is "1" then
        return "side " & (unix id of proc) & " " & (item 1 of dims) & " " & (item 2 of dims)
    end if
    if op is "focus" then
        return (not isMinimized) and (frontmost of proc) and (name of window 1 of proc is winTitle)
    end if
    return isMinimized is (op is "minimize")
end tell''', action, app, title, stage)
        if state.startswith("side "):
            # Stage Manager shrinks the window into its side strip and never reports it as minimized.
            pid, width, height = state.split()[1:]
            shown = json.loads(run("/usr/bin/osascript", "-l", "JavaScript", "-e", '''
function run(argv) {
    ObjC.import("CoreGraphics"); ObjC.import("Foundation");
    const list = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(1, 0)));
    return JSON.stringify(list.filter(w => w.kCGWindowOwnerPID == Number(argv[0]) && w.kCGWindowLayer == 0)
        .map(w => [w.kCGWindowBounds.Width, w.kCGWindowBounds.Height]));
}''', pid))
            full = any(abs(w-float(width)) < 3 and abs(h-float(height)) < 3 for w, h in shown)
            return {"action":action, "verified":not full, "note":"Stage Manager is on, so the window is at the side of the screen, not in the Dock"}
        return {"action":action,"verified":state.lower()=="true"}

    @tool(app=150, menu=100)
    def menu_items(app, menu):
        """List direct commands of a named menu in a running process."""
        return osa('''
set appName to item 1 of argv
set heading to item 2 of argv
tell application "System Events"
    set procs to every application process whose name is appName
    if (count procs) is not 1 then error "Missing or ambiguous process"
    return name of every menu item of menu 1 of menu bar item heading of menu bar 1 of item 1 of procs
end tell''', app, menu)

    @tool(setting=12, value=8)
    def preferences(setting, value):
        """Set volume 0..100, mute on/off or dark on/off. Use get to read."""
        def checked(script):
            observed = osa(script)
            if value != "get":
                expected = {"on": "true", "off": "false"}.get(value, value)
                if observed.strip().lower() != expected:
                    raise RuntimeError(f"{setting} requested {value}, observed {observed!r}. Check the setting before continuing.")
            return observed

        if setting == "volume":
            if value != "get" and not re.fullmatch(r"100|[1-9]?[0-9]", value):
                raise ValueError("Volume range is 0 to 100")
            return checked(("" if value == "get" else "set volume output volume "+value+"\n")+
                       "return output volume of (get volume settings)")
        if value not in ("on", "off", "get"):
            raise ValueError("Use on, off or get")
        if setting == "mute":
            return checked({"on":"set volume with output muted\n", "off":"set volume without output muted\n",
                        "get":""}[value]+"return output muted of (get volume settings)")
        if setting != "dark":
            raise ValueError("Choose dark, mute or volume")
        change = "" if value == "get" else "set dark mode to "+str(value == "on").lower()+"\n"
        return checked('tell application "System Events"\ntell appearance preferences\n'+change+
                   "return dark mode\nend tell\nend tell")

    @tool(panel=24)
    def settings_open(panel):
        """Open a Settings panel: software_update, login_items, network, storage, privacy, accessibility."""
        panels = dict(software_update="com.apple.Software-Update-Settings.extension",
                      login_items="com.apple.LoginItems-Settings.extension",
                      network="com.apple.Network-Settings.extension",
                      storage="com.apple.settings.Storage",
                      privacy="com.apple.settings.PrivacySecurity.extension",
                      accessibility="com.apple.Accessibility-Settings.extension")
        if panel not in panels:
            raise ValueError("Unknown Settings panel")
        run("/usr/bin/open", "x-apple.systempreferences:"+panels[panel])
        return "Requested panel "+panel

    @tool()
    def health():
        """Local storage, battery, uptime and memory pressure indicators."""
        total, _, free = shutil.disk_usage(Path.home())
        return dict(totalGB=round(total/1e9,1), freeGB=round(free/1e9,1),
                    uptime=run("/usr/bin/uptime"), battery=run("/usr/bin/pmset","-g","batt"),
                    memory=run("/usr/bin/vm_stat"))

    @tool()
    def services_list():
        """List loaded user launchd services, PIDs and last exit status."""
        return run("/bin/launchctl","list")[:48000]

    @tool()
    def network_status():
        """Show current macOS network reachability and interfaces without sending probes."""
        return run("/usr/sbin/scutil","--nwi")

    @tool(minutes=3)
    def ac_display_sleep(minutes):
        """Admin operation. Set display sleep on AC power to 5, 10, 15, 30 or 60 minutes."""
        if minutes not in {"5","10","15","30","60"}:
            raise ValueError("Unsupported interval")
        before = run("/usr/bin/pmset","-g","custom")
        osa('do shell script "/usr/bin/pmset -c displaysleep '+minutes+'" with administrator privileges')
        after = run("/usr/bin/pmset","-g","custom")
        # Do not accept the same interval from Battery or UPS.
        in_ac = False
        readings = []
        for line in after.splitlines():
            line = line.strip()
            if line.endswith(":"):
                in_ac = line == "AC Power:"
            elif in_ac and line.split()[:1] == ["displaysleep"]:
                readings.append(line.split()[1:])
        return dict(previous=before, current=after, verified=readings == [[minutes]])

    @tool(path=400)
    def finder_reveal(path):
        """Reveal a supported document in Finder under the configured root."""
        p = document(path)
        if not p.is_file():
            raise ValueError("Missing document")
        run("/usr/bin/open", "-R", str(p))
        return "Reveal requested"

    @tool(source=400, destination=400)
    def files_move(source, destination):
        """Move or rename a document within the root without replacing another. Keep extension."""
        src, dst = document(source), document(destination)
        if not src.is_file() or src.suffix.lower() != dst.suffix.lower():
            raise ValueError("Expected an existing file and same extension")
        # Darwin renamex_np with RENAME_EXCL prevents replacing a concurrent destination.
        import ctypes
        rename = ctypes.CDLL(None, use_errno=True).renamex_np
        rename.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
        if rename(os.fsencode(src), os.fsencode(dst), 4):
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code))
        return {"destination":destination,"verified":dst.is_file() and not src.exists()}

    @tool(note=600)
    def forget(note):
        """Remove one exact saved preference."""
        with closing(memory()) as db, db:
            return {"removed":db.execute("DELETE FROM notes WHERE body=?", (note,)).rowcount}

    @tool(label=180)
    def user_service_start(label):
        """Ask launchd to start an already registered non-Apple service in your GUI session."""
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]+", label) or label.startswith("com.apple."):
            raise ValueError("Expected third-party service label")
        target = f"gui/{os.getuid()}/{label}"
        status = run("/bin/launchctl", "print", target)
        if "state = running" in status:
            return "Already running"
        run("/bin/launchctl", "kickstart", target)
        return run("/bin/launchctl", "print", target).split("environment =")[0][:350]

    @tool()
    def update_history():
        """Show recent software update installation history from this Mac."""
        return run("/usr/sbin/softwareupdate", "--history")[-3500:]

    @tool(package=200)
    def installer_review(package):
        """Check a signed .pkg filename in Downloads and open Installer for manual review."""
        if Path(package).name != package or not package.endswith(".pkg") or package.startswith("."):
            raise ValueError("Expected a .pkg filename only")
        path = Path.home()/"Downloads"/package
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing local package")
        signature = run("/usr/sbin/pkgutil","--check-signature",str(path))
        run("/usr/sbin/spctl","--assess","--type","install",str(path))
        run("/usr/bin/open","-b","com.apple.installer",str(path))
        return {"status":"Installer requested. User must review publisher and complete installation.",
                "signature":signature[:1500]}

    @tool(app=150, title=300, x=6, y=6, width=5, height=5)
    def window_place(app, title, x, y, width, height):
        """Move and resize an exact titled window using integer screen points."""
        if not all(re.fullmatch("-?[0-9]+",v) for v in (x,y,width,height)) or min(int(width),int(height)) < 120:
            raise ValueError("Expected integer coordinates and dimensions at least 120")
        observed = osa('''
set appName to item 1 of argv
set winTitle to item 2 of argv
set coords to {(item 3 of argv) as integer, (item 4 of argv) as integer}
set dims to {(item 5 of argv) as integer, (item 6 of argv) as integer}
tell application "System Events"
    set procs to every application process whose name is appName
    if (count procs) is not 1 then error "Missing or ambiguous app"
    set proc to item 1 of procs
    set wins to every window of proc whose name is winTitle
    if (count wins) is 0 then
        -- The review box can move this app to the side in Stage Manager, which hides its windows.
        set frontmost of proc to true
        repeat 10 times
            delay 0.2
            set wins to every window of proc whose name is winTitle
            if (count wins) is greater than 0 then exit repeat
        end repeat
    end if
    if (count wins) is not 1 then error "Missing or ambiguous window"
    set win to item 1 of wins
    set position of win to coords
    set size of win to dims
    set {actualX, actualY} to position of win
    set {actualWidth, actualHeight} to size of win
    return {actualX, actualY, actualWidth, actualHeight}
end tell''', app, title, x, y, width, height)
        expected = tuple(map(int, (x, y, width, height)))
        fields = [item.strip() for item in observed.split(",")]
        if (len(fields) != 4 or not all(re.fullmatch("-?[0-9]+", item) for item in fields)
                or tuple(map(int, fields)) != expected):
            raise RuntimeError(f"Window requested {expected}, observed {observed!r}. Check the window before continuing.")
        return observed

    @tool(folder=240)
    def folder_create(folder):
        """Make one visible folder below the document root. Parent must exist."""
        if not folder.strip("/") or Path(folder).is_absolute() or folder == ".":
            raise ValueError("Expected a relative folder")
        target = document(folder+"/placeholder.md").parent
        target.mkdir(mode=0o700)
        return {"created":folder,"verified":target.is_dir() and not target.is_symlink()}

    @tool()
    def development_status():
        """Report local developer tool locations without running project code."""
        paths = ["/opt/homebrew/bin","/usr/local/bin","/usr/bin"]
        return {toolname:shutil.which(toolname,path=os.pathsep.join(paths)) for toolname in
                ("git","swift","xcodebuild","brew","node","npm","python3","docker","ollama","go","cargo")}
