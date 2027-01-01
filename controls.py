"""Local macOS controls. All changes go through the caller's review boundary."""
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

READS = {"permissions_status", "running_apps", "audio_devices", "wifi_status",
         "bluetooth_devices", "displays", "display_modes", "process_usage", "power_status",
         "volumes", "backup_status", "print_jobs", "service_status", "app_capabilities","app_commands","printers","local_snapshots","storage_usage"}

WARNINGS = {
    "wifi_power": "Turning Wi-Fi off disconnects network sessions.",
    "bluetooth_connection": "Disconnecting a keyboard or pointing device may interrupt control.",
    "display_mode": "The screen may go blank. Use Keep within 12 seconds to accept the change.",
    "volume_unmount": "Unmount the selected external volume. No force or erase.",
    "app_control": "Quit may open a save prompt. No forced termination.",
    "power_change": "Requires a macOS administrator prompt and changes the selected power profile.",
    "audio_route": "Changes the default device for applications using system audio.",
    "backup_start": "Start Time Machine. A configured backup destination may use the network.",
}


def positive(value):
    if not re.fullmatch(r"[1-9][0-9]{0,9}", value) or int(value)>4294967295:
        raise ValueError("Expected a positive numeric identifier")
    return value


def choice(value, options):
    if value not in options:
        raise ValueError("Choose one of " + ", ".join(options))
    return value


def profile_value(report, profile, key):
    section, hits = "", []
    for line in report.splitlines():
        line = line.strip()
        if line.endswith(":"):
            section = line[:-1]
        elif section == profile and line.split()[:1] == [key]:
            hits.append(line.split()[1:])
    if len(hits) != 1 or len(hits[0]) != 1 or not hits[0][0].isascii() or not hits[0][0].isdigit():
        raise ValueError("Power profile or setting unavailable")
    return hits[0][0]


def disk_info(mount):
    if sys.platform != "darwin":
        raise RuntimeError("Requires macOS")
    data = subprocess.run(["/usr/sbin/diskutil","info","-plist",str(mount)],
                          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          timeout=10,check=True)
    info = plistlib.loads(data.stdout)
    if info.get("MountPoint") != str(mount):
        raise ValueError("Mount changed")
    return {"mount":str(mount),"device":info.get("DeviceIdentifier",""),
            "uuid":info.get("VolumeUUID",""),"internal":info.get("Internal"),
            # diskutil reports 0 free on APFS volumes, so ask the file system.
            "freeBytes":shutil.disk_usage(mount).free,"sizeBytes":info.get("TotalSize")}


def tile(visible, side):
    x, y, width, height = map(round, visible)
    half, mid = width//2, height//2
    layouts = {"left":(x,y,half,height),"right":(x+half,y,width-half,height),
               "top":(x,y,width,mid),"bottom":(x,y+mid,width,height-mid),
               "maximize":(x,y,width,height),
               "center":(x+width//8,y+height//8,width*3//4,height*3//4)}
    return tuple(map(str,layouts[choice(side,layouts)]))


def register(tool, run, tools):
    def native(operation, **args):
        helper = Path(__file__).resolve().with_name("mac-control")
        raw = run(str(helper),data=json.dumps(dict(operation=operation,**args)))
        return json.loads(raw)

    @tool()
    def permissions_status():
        """Check this helper's Accessibility and screen capture access without prompting."""
        return native("permissions_status")

    @tool()
    def running_apps():
        """List every app that is running now, with bundle ID, pid, whether it is hidden and whether it is in front."""
        rows = native("running_apps")
        for row in rows:
            # Models read "active": false as "not running".
            row["running"] = True
            row["inFront"] = bool(row.pop("active", False))
        return rows

    @tool(bundle=180,pid=10,action=10)
    def app_control(bundle,pid,action):
        """Activate, hide, show or quit a running app using exact bundle and pid. Lowercase action."""
        choice(action,("activate","hide","show","quit"))
        if int(positive(pid))>2147483647:
            raise ValueError("Invalid pid")
        return native("app_control",bundle=bundle,pid=pid,action=action)

    @tool(bundle=180)
    def app_capabilities(bundle):
        """Inspect supported window operations and control counts without reading labels."""
        return run(str(Path(__file__).resolve().with_name("check-controls")),bundle)

    @tool(sort=6)
    def process_usage(sort):
        """Top 20 processes for this user by cpu or memory, excluding command arguments."""
        choice(sort,("cpu","memory"))
        report = run("/bin/ps","-U",str(os.getuid()),"-o","pid=,pcpu=,rss=,comm=")
        rows = []
        for line in report.splitlines():
            fields = line.split(None,3)
            if len(fields)!=4:
                continue
            pid,cpu,rss,name = fields
            rows.append(dict(pid=pid, cpu=float(cpu.replace(",",".")), memoryMiB=round(int(rss)/1024,1),
                             name=Path(name).name))
        return sorted(rows,key=lambda r:r["cpu" if sort=="cpu" else "memoryMiB"],reverse=True)[:20]

    @tool()
    def audio_devices():
        """List Core Audio input and output devices and defaults."""
        return native("audio_devices")

    @tool(direction=6,device=10,name=200)
    def audio_route(direction,device,name):
        """Choose which speaker plays sound or which microphone is used. Needs device and name from audio_devices."""
        choice(direction,("input","output"))
        return native("audio_route",direction=direction,device=positive(device),name=name)

    @tool()
    def wifi_status():
        """Read default Wi-Fi power, channel and transmit rate."""
        return native("wifi_status")

    @tool(state=3)
    def wifi_power(state):
        """Set local Wi-Fi power on or off. Off interrupts network sessions."""
        return native("wifi_power",state=choice(state,("on","off")))

    @tool()
    def bluetooth_devices():
        """List paired Bluetooth Classic devices and their connection status."""
        return native("bluetooth_devices")

    @tool(name=160,action=10)
    def bluetooth_connection(name,action):
        """Connect or disconnect one uniquely named paired Bluetooth Classic device."""
        choice(action,("connect","disconnect"))
        return native("bluetooth_connection",name=name,action=action)

    @tool()
    def displays():
        """List display identifiers, usable window bounds and current modes."""
        return native("displays")

    @tool(display=10)
    def display_modes(display):
        """Available resolution and refresh mode IDs for a display from displays."""
        return native("display_modes",display=positive(display))

    @tool(display=10,name=180,mode=11)
    def display_mode(display,name,mode):
        """Try a listed mode on a named display. Confirm Keep locally or revert."""
        if not re.fullmatch("-?[0-9]{1,10}",mode):
            raise ValueError("Expected mode ID")
        return native("display_mode",display=positive(display),name=name,mode=mode)

    @tool(app=150,title=300,display=10,layout=8)
    def window_tile(app,title,display,layout):
        """Move a named window to left, right, top, bottom, center or maximize on a display."""
        positive(display)
        matches = [d for d in displays() if d["display"]==display]
        if len(matches)!=1:
            raise ValueError("Display changed. Refresh displays.")
        coords = tile(matches[0]["visible"],layout)
        # Same review covers this single operation. The placement tool checks actual bounds.
        tools["window_place"][0](app,title,*coords)
        return {"verified":True,"bounds":coords}

    @tool()
    def power_status():
        """Show sleep timers for all profiles plus battery state and sleep blockers."""
        return {k:run("/usr/bin/pmset","-g",k)[:3000] for k in ("custom","batt","assertions")}

    @tool(source=7,setting=12,minutes=3)
    def power_change(source,setting,minutes):
        """Set ac or battery displaysleep, disksleep or sleep to 1..180 whole minutes as admin."""
        section, flag = {"ac":("AC Power","-c"),"battery":("Battery Power","-b")}[
            choice(source,("ac","battery"))]
        choice(setting,("displaysleep","disksleep","sleep"))
        if int(positive(minutes))>180:
            raise ValueError("Expected 1 to 180 minutes")
        def read():
            return profile_value(run("/usr/bin/pmset","-g","custom"),section,setting)
        old = read()
        if old!=minutes:
            # All three tokens are independently checked against finite sets or ASCII digits.
            script = f'do shell script "/usr/bin/pmset {flag} {setting} {minutes}" with administrator privileges'
            run("/usr/bin/osascript","-e",script)
        current = read()
        return dict(previous=old,current=current,verified=current==minutes)

    @tool()
    def volumes():
        """List local mounted volumes, available space and identity for safe unmount."""
        items = []
        for path in [Path("/"),*sorted(Path("/Volumes").iterdir())]:
            if path.is_symlink() or not path.is_mount():
                continue
            try:
                items.append(disk_info(path))
            except (ValueError,subprocess.SubprocessError):
                continue
        return items

    @tool(mount=240,device=50,uuid=80)
    def volume_unmount(mount,device,uuid):
        """Unmount one external volume matching mount, device and uuid from volumes. Never force."""
        path = Path(mount)
        if (path.parent!=Path("/Volumes") or path.name.startswith(".") or path.is_symlink()
                or not path.is_mount() or str(path)!=mount or not re.fullmatch(r"disk[0-9]+(?:s[0-9]+)*",device)):
            raise ValueError("Choose one mounted volume under /Volumes")
        info = disk_info(path)
        if info["internal"] is not False or info["device"]!=device or info["uuid"]!=uuid:
            raise ValueError("Volume changed or is not known to be external")
        run("/usr/sbin/diskutil","unmount","/dev/"+device)
        return {"mount":mount,"verified":not path.is_mount()}

    @tool()
    def backup_status():
        """Read current Time Machine backup status."""
        return run("/usr/bin/tmutil","status")

    @tool()
    def backup_start():
        """Start a backup using existing Time Machine configuration and check for activity."""
        if not re.search(r"\bRunning\s*=\s*1\b", backup_status()):
            run("/usr/bin/tmutil","startbackup","--auto")
        for _ in range(8):
            status = backup_status()
            if re.search(r"\bRunning\s*=\s*1\b",status):
                return {"verified":True,"running":True}
            time.sleep(0.5)
        return {"verified":False,"status":"No active backup observed. Check Time Machine."}

    @tool()
    def print_jobs():
        """List current user's pending print jobs."""
        return run("/usr/bin/lpstat","-o","-u",run("/usr/bin/id","-un"))[:3500]

    @tool(label=180)
    def service_status(label):
        """Read state, pid and exit code for a named service in the GUI session."""
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]+",label):
            raise ValueError("Expected service label")
        raw = run("/bin/launchctl","print",f"gui/{os.getuid()}/{label}")
        return dict(re.findall(r"(?m)^\t(state|pid|last exit code|runs) = ([^\n]+)$",raw))

    @tool(bundle=180)
    def app_commands(bundle):
        """Inspect local AppleScript command names from an installed app's scripting dictionary."""
        from xml.etree import ElementTree as ET
        matches = [item for item in tools["apps_list"][0]() if item["id"]==bundle]
        if len(matches)!=1:
            raise ValueError("Expected a single installed bundle ID")
        xml = run("/usr/bin/sdef",matches[0]["path"])
        if len(xml)>4000000 or "<!ENTITY" in xml.upper():
            raise ValueError("Unexpected scripting dictionary")
        suites = []
        for suite in ET.fromstring(xml).iter("suite"):
            names = [cmd.get("name","") for cmd in suite.findall("command")]
            if names:
                suites.append({"suite":suite.get("name",""),"commands":names[:100]})
        return suites[:20]

    @tool(setting=14,state=3)
    def dock_preference(setting,state):
        """Read or set Dock autohide or magnification. Use get, on or off."""
        choice(setting,("autohide","magnification"))
        choice(state,("get","on","off"))
        observed = run("/usr/bin/osascript","-e",'''
on run argv
    set whichPref to item 1 of argv
    set desiredState to item 2 of argv
    tell application "System Events"
        tell dock preferences
            if whichPref is "autohide" then
                if desiredState is not "get" then set autohide to (desiredState is "on")
                return autohide
            else
                if desiredState is not "get" then set magnification to (desiredState is "on")
                return magnification
            end if
        end tell
    end tell
end run''',setting,state).lower()
        if observed not in ("true","false"):
            raise RuntimeError("Dock preference unavailable")
        actual = "on" if observed=="true" else "off"
        return {"state":actual,"verified":state=="get" or state==actual}

    @tool()
    def printers():
        """Show configured printer queues and current default."""
        try:
            return run("/usr/bin/lpstat","-p","-d")[:4000]
        except RuntimeError as error:
            if "No destinations" in str(error):
                return "No printers are set up on this Mac."
            raise

    @tool(queue=120)
    def printer_default(queue):
        """Choose an existing CUPS queue as this user's default printer."""
        if not re.fullmatch("[a-zA-Z0-9_][a-zA-Z0-9_.-]*",queue):
            raise ValueError("Expected a local queue name")
        listed = run("/usr/bin/lpstat","-a").splitlines()
        if queue not in [line.split()[0] for line in listed if line.strip()]:
            raise ValueError("Unknown print queue")
        run("/usr/bin/lpoptions","-d",queue)
        actual = run("/usr/bin/lpstat","-d").strip().split()
        return {"queue":queue,"verified":bool(actual and actual[-1]==queue)}

    @tool()
    def local_snapshots():
        """List local Time Machine snapshots for the startup disk."""
        return run("/usr/bin/tmutil","listlocalsnapshots","/")[-3500:]

    @tool()
    def storage_usage():
        """Rank immediate visible folders by disk use in the configured document root."""
        root = Path(os.environ.get("MACLOCAL_ROOT","~/Documents")).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Expected a folder")
        rows = []
        for line in run("/usr/bin/du","-k","-x","-d","1",str(root)).splitlines():
            size, sep, name = line.partition("\t")
            if not sep or not size.isdigit():
                continue
            child = Path(name)
            if child.parent==root and not child.name.startswith(".") and not child.is_symlink():
                rows.append({"name":child.name,"KiB":int(size)})
        return sorted(rows,key=lambda r:r["KiB"],reverse=True)[:25]
