"""Request-local execution evidence independent of model context truncation."""
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import json
import os
import time

CURRENT = ContextVar("easyassistant_request",default=None)
READBACK = {"preferences","window_place","ui_fill","files_create","folder_create","remember"}
TARGETS = {
    "app_control": ("running_apps",("bundle","pid")),
    "audio_route": ("audio_devices",("name","device")),
    "bluetooth_connection": ("bluetooth_devices",("name",)),
    "display_mode": ("displays",("display","name")),
    "window_tile": ("displays",("display",)),
    "volume_unmount": ("volumes",("mount","device","uuid")),
    "chrome_tab": ("chrome_tabs",("window","tab","url")),
}


class Stopped(Exception):
    pass


def checkpoint():
    flag = os.environ.get("MACLOCAL_STOP_FILE")
    if flag and Path(flag).exists():
        raise Stopped("Stopped by user. Check the activity list before retrying.")


def is_read(name, args, reads):
    return (name in reads or (name=="preferences" and args.get("value")=="get")
            or (name=="dock_preference" and args.get("state")=="get"))


def outcome(name, data, read=False):
    if read:
        return "read"
    if isinstance(data,dict):
        flags = [data[k] for k in ("verified","closed","focused") if k in data]
        if flags:
            return "verified" if all(v is True for v in flags) else "unverified"
        for key in ("removed","deleted"):
            if key in data:
                return "verified" if data[key] else "unchanged"
    if name in READBACK:
        return "verified"
    if name == "workflow_run":
        return "finished"
    return "requested"


class Request:
    def __init__(self):
        self.events = []
        self.seen = {}


    def observe(self,name,args,data):
        if name in {v[0] for v in TARGETS.values()} | {"display_modes"}:
            self.seen[name] = (time.monotonic(),args,data)

    def require(self,name,args):
        # Planner output must refer to one actual row, not a mixture of plausible values.
        if name not in TARGETS:
            return
        listing,keys = TARGETS[name]
        def rows(tool):
            record = self.seen.get(tool)
            if not record or time.monotonic()-record[0]>=90 or not isinstance(record[2],list):
                raise ValueError("First call "+tool+" for fresh identifiers.")
            return record[2]
        matches = [row for row in rows(listing) if isinstance(row,dict) and
                   all(row.get(k)==args[k] for k in keys)]
        if len(matches)!=1:
            raise ValueError("No unique observed target. Refresh "+listing+" or ask for clarification.")
        if name=="display_mode":
            modes=rows("display_modes")
            if self.seen["display_modes"][1].get("display")!=args["display"] or not any(
                    m.get("mode")==args["mode"] for m in modes):
                raise ValueError("List the modes of this exact display first.")

    def summary(self):
        return "\n".join(f"{i}. {tool} — {state}" for i,(tool,state) in enumerate(self.events,1))

    def uncertain(self):
        return [n for n,s in self.events if s in ("unverified","requested","interrupted","unchanged")]


@contextmanager
def scope():
    state = Request()
    token = CURRENT.set(state)
    try:
        yield state
    finally:
        CURRENT.reset(token)


def perform(name,args,call,reads):
    state = CURRENT.get()
    checkpoint()
    read = is_read(name,args,reads)
    def execute():
        # Replays already go through this boundary once per contained action.
        if read or name == "workflow_run":
            return call()
        with exclusive_change(name):
            return call()
    if state is None:
        return execute()
    index = len(state.events)
    state.events.append((name,"started"))
    try:
        data = execute()
    except PermissionError:
        state.events[index] = (name,"denied")
        raise
    except BaseException:
        state.events[index] = (name,"read failed" if read else "interrupted")
        raise
    state.events[index] = (name,outcome(name,data,read))
    if read:
        state.observe(name,args,data)
    else:
        state.seen.clear()
    return data


def tool_result(name, args, data, reads):
    """Compact typed observation. Never silently cut JSON in half."""
    limit={"files_read":12600,"screen_read":6000}.get(name,3200)
    encode=lambda obj: json.dumps(obj,ensure_ascii=False,separators=(",",":"))
    read=is_read(name,args,reads)
    payload={"tool":name,"outcome":outcome(name,data,read),"truncated":False,"data":data}
    if len(encode(payload))<=limit:
        return encode(payload)
    payload["truncated"]=True
    if isinstance(data,list):
        payload["data"]=[]
        payload["total"]=len(data)
        for row in data:
            payload["data"].append(row)
            if len(encode(payload))>limit:
                payload["data"].pop()
                break
    elif isinstance(data,str):
        # Keep as much text as fits, allowing for characters that need escaping.
        size=len(data)
        while len(encode(payload))>limit:
            size-=max(1,len(encode(payload))-limit)
            payload["data"]=data[:max(0,size)]
    else:
        payload["data"]=None
        payload["excerpt"]=encode(data)[:1400]
    return encode(payload)


HELD = ContextVar("easyassistant_lock",default=None)


def state_folder():
    folder = Path.home()/".maclocal"
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.is_symlink() or folder.stat().st_uid != os.getuid():
        raise PermissionError("Unsafe state directory")
    return folder


def open_state(name, flags=0):
    return os.open(state_folder()/name,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|flags,0o600)


def mark(fd, text=""):
    """The lock file names the change in progress. Text left behind means its process died."""
    os.ftruncate(fd,0)
    if text:
        os.pwrite(fd,text.encode(),0)
        os.fsync(fd)


def keep_leftover(fd):
    """Move the record of an interrupted change aside. The lock must be held."""
    left = os.pread(fd,300,0).decode(errors="replace").strip()
    if left:
        log = open_state("unfinished",os.O_APPEND)
        try:
            os.write(log,(left+"\n").encode())
            os.fsync(log)
        finally:
            os.close(log)
        mark(fd)


def acquire(fd, seconds=0):
    import fcntl
    until = time.monotonic()+seconds
    while True:
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            if time.monotonic()>=until:
                return False
            time.sleep(.1)


@contextmanager
def exclusive_change(name="change"):
    """Serialize a changing tool across the menu, CLI and MCP clients on this Mac."""
    fd = open_state("action.lock")
    try:
        if not acquire(fd):
            raise RuntimeError("A different EasyAssistant action is in progress. No change started.")
        keep_leftover(fd)
        # Only the tool name and time are stored, never its arguments.
        note = name+" at "+time.strftime("%Y-%m-%d %H:%M")
        mark(fd,note)
        token = HELD.set((fd,note))
        try:
            yield
        finally:
            HELD.reset(token)
            if acquire(fd):
                mark(fd)
    finally:
        os.close(fd)


@contextmanager
def review():
    """Let other changes run while a person is deciding. Nothing has been dispatched yet."""
    held = HELD.get()
    if not held:
        yield
        return
    import fcntl
    fd,note = held
    mark(fd)
    fcntl.flock(fd,fcntl.LOCK_UN)
    yield
    if not acquire(fd,5):
        raise Stopped("Another change is still running. This step was not started.")
    keep_leftover(fd)
    mark(fd,note)


def unfinished():
    """Return changes cut off by a crash, once. They are never repeated automatically."""
    fd = open_state("action.lock")
    try:
        if acquire(fd):
            keep_leftover(fd)
    finally:
        os.close(fd)
    log = open_state("unfinished")
    try:
        lines = os.pread(log,4000,0).decode(errors="replace").split("\n")
        os.ftruncate(log,0)
    finally:
        os.close(log)
    return [line for line in lines if line]
