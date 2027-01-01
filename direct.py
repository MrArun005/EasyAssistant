"""Deterministic, local command routing. Keep all review and readback checks."""
import json
import re
import shlex

QUERIES = {
    "read my screen":"screen_read", "read the screen":"screen_read",
    "running apps": "running_apps", "audio devices": "audio_devices",
    "displays": "displays", "wi-fi status": "wifi_status", "wifi status": "wifi_status",
    "bluetooth devices": "bluetooth_devices", "power status": "power_status",
    "printers":"printers", "local snapshots":"local_snapshots", "storage usage":"storage_usage", "volumes": "volumes", "permissions": "permissions_status",
    "backup status": "backup_status", "start backup": "backup_start",
    "print jobs": "print_jobs", "health": "health", "network status": "network_status",
    "windows": "windows_list", "chrome tabs": "chrome_tabs",
}


def check(result):
    if isinstance(result,dict) and any(result.get(k) is False for k in ("verified","focused","closed")):
        raise RuntimeError("Could not verify change. Check the device. "+json.dumps(result,ensure_ascii=False)[:600])
    return result


def unique(rows, name, *fields):
    matches = [r for r in rows if any(r.get(f,"").casefold()==name.casefold() for f in fields)]
    if len(matches)!=1:
        raise ValueError("Need exactly one matching name. List the available devices or applications first.")
    return matches[0]


def route(command, invoke, tools):
    """Return None for a general planner request."""
    phrase = command.strip()
    normalized = phrase.casefold()
    def run(tool, **kwargs):
        return check(invoke(tool,kwargs))
    if normalized in QUERIES:
        return run(QUERIES[normalized])
    if normalized.startswith("/"):
        parts = shlex.split(phrase[1:])
        if not parts or parts[0]=="help":
            return [" /"+n+" "+" ".join(f) for n,(_,f) in sorted(tools.items())]
        name = parts[0]
        if name not in tools:
            raise ValueError("Unknown tool. Use /help")
        fields = tools[name][1]
        if len(parts)-1 != len(fields):
            raise ValueError("Expected /"+name+" "+" ".join(fields))
        return run(name,**dict(zip(fields,parts[1:])))
    if normalized in ("mute","unmute"):
        return run("preferences",setting="mute",value="on" if normalized=="mute" else "off")
    match = re.fullmatch(r"(?:open|launch|start) ([^,|]{1,60})",phrase,re.I)
    if match:
        # Only a whole app name counts. "Open Notes and ..." still goes to the planner.
        apps = [a for a in run("apps_list",query=match[1]) if a["name"].casefold()==match[1].casefold()]
        if len(apps)==1:
            return run("apps_open",app=apps[0]["id"])
    # Accept "turn off wifi" as well as "turn wifi off".
    normalized = re.sub(r"^turn (on|off) (.+)$",r"turn \2 \1",normalized)
    match = re.fullmatch(r"(?:turn )?(wi[ -]?fi|dark mode|mute) (on|off)",normalized)
    if match:
        setting, value = match.groups()
        if setting.startswith("wi"):
            return run("wifi_power",state=value)
        return run("preferences",setting=setting.split()[0],value=value)
    match = re.fullmatch(r"(?:set )?(?:the )?volume (?:to )?([0-9]{1,3})%?",normalized)
    if match:
        return run("preferences",setting="volume",value=match[1])
    match = re.fullmatch(r"dock (autohide|magnification) (on|off|get)",normalized)
    if match:
        return run("dock_preference",setting=match[1],state=match[2])
    match = re.fullmatch(r"top (cpu|memory)",normalized)
    if match:
        return run("process_usage",sort=match[1])
    match = re.fullmatch(r"(activate|hide|show|quit) app (.+)",phrase,re.I)
    if match:
        app = unique(run("running_apps"),match[2],"name","bundle")
        return run("app_control",pid=app["pid"],bundle=app["bundle"],action=match[1].lower())
    match = re.fullmatch(r"(?:set )?audio (input|output) to (.+)",phrase,re.I)
    if match:
        direction = match[1].lower()
        item = unique([d for d in run("audio_devices") if d[direction]],match[2],"name")
        return run("audio_route",name=item["name"],device=item["device"],direction=direction)
    match = re.fullmatch(r"(connect|disconnect) bluetooth (.+)",phrase,re.I)
    if match:
        device = unique(run("bluetooth_devices"),match[2],"name")
        return run("bluetooth_connection",name=device["name"],action=match[1].lower())
    match = re.fullmatch(r"(ac|battery) (display sleep|disk sleep|sleep) ([0-9]{1,3}) minutes?",normalized)
    if match:
        return run("power_change",source=match[1],setting=match[2].replace(" ",""),minutes=match[3])
    return None
