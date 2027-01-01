"""Use the language model built into macOS 26 and later. No Ollama or download needed."""
import atexit
import functools
import json
from pathlib import Path
import re
import subprocess
import threading

HELPER = Path(__file__).resolve().with_name("brain")
# This model works best with a handful of tools, so each request gets only the ones for its subject.
GROUPS = {
    r"open|launch|start|app\b|apps\b|installed|bundle": "apps_open apps_list",
    r"quit|close|running|hide|kill": "running_apps app_control",
    r"window|minimi[sz]e|restore|maximi[sz]e|tile|move|left|right|resize": "windows_list window_control window_place",
    r"volume|mute|unmute|silen|sound|loud|quiet|dark|light": "preferences",
    r"file|folder|note\b|\.md|\.txt|document|report|create|rename|move|read|say|summar": "files_search files_read files_create files_move folder_create",
    r"tab|chrome|website|web|browser|url|http": "chrome_tabs chrome_tab chrome_open",
    r"battery|disk|space|free|storage|health|uptime": "health",
    r"remember|save|forget": "remember recall forget",
    r"prefer|favou?rite|\bmy\b|\bi\b": "recall",
    r"button|field|press|click|fill|type|checkbox": "ax_find ax_press ax_fill",
    r"shortcut": "shortcuts_list shortcut_run",
    r"who|when|what|which|owner|project": "files_search files_read",
}


def ask(body, timeout=120):
    try:
        job = subprocess.run([str(HELPER)], input=json.dumps(body)+"\n", capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"Apple's model did not answer within {timeout} seconds.") from error
    return parse(job.stdout, job.stderr)


def parse(line, problem=""):
    try:
        reply = json.loads(line)
    except ValueError:
        reply = {"error": "Apple's model helper stopped. " + problem[:200]}
    if "error" in reply:
        raise RuntimeError(reply["error"])
    return reply


@functools.lru_cache(maxsize=1)
def status():
    """Return {"ready", "context"} or {"error"}. Checked once per run."""
    if not HELPER.exists():
        return {"error": "Build the app first. The built-in model helper is missing."}
    try:
        return ask({"status": True}, 20)
    except (RuntimeError, OSError) as error:
        return {"error": str(error)}


def relevant(question, topics):
    """Names of the few tools that fit this request. topics maps words to less common tools."""
    names = []
    for words, tools in list(GROUPS.items()) + list(topics.items()):
        if re.search(r"(?:\b|(?=\.))(?:"+words+")", question, re.I):
            names += tools.split()
    return list(dict.fromkeys(names))[:14] or "apps_open files_search files_read recall preferences health".split()


def first(text, limit=160):
    """Keep the first sentence of a tool description."""
    return " ".join(text.split()).split(". ")[0][:limit]


class Talk:
    """One conversation with the model. It waits whenever it has asked for a tool."""
    def __init__(self, instructions, tools):
        self.waiting = None
        self.seen = 1
        self.job = subprocess.Popen([str(HELPER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, text=True)
        atexit.register(self.job.kill)
        self.write({"instructions": instructions, "tools": [
            {"name": t["name"], "description": first(t["description"]),
             "fields": [{"name": k, "description": v.get("description", k)} for k, v in t["inputSchema"]["properties"].items()]}
            for t in tools]})

    def write(self, value):
        try:
            self.job.stdin.write(json.dumps(value)+"\n")
            self.job.stdin.flush()
        except OSError as error:
            raise RuntimeError("Apple's model helper stopped.") from error

    def next(self, messages, timeout=90):
        """Send what is new and return {"tool", "arguments"} or {"answer"}."""
        new, self.seen = messages[self.seen:], len(messages)
        parts = []
        for m in new:
            if m["role"] == "tool":
                other = self.waiting and m["tool_name"] != self.waiting
                parts.append((self.waiting+" has not run yet. First use these exact values from "+m["tool_name"]+", then call it again: "
                              if other else "") + m["content"][:4000])
            elif m["role"] == "user":
                parts.append(m["content"][:6000])
        self.write({"result" if self.waiting else "prompt": "\n".join(parts)})
        late = []
        timer = threading.Timer(timeout, lambda: (late.append(1), self.job.kill()))
        timer.start()
        try:
            line = self.job.stdout.readline()
        finally:
            timer.cancel()
        if late:
            raise RuntimeError(f"Apple's model did not answer within {timeout} seconds.")
        reply = parse(line)
        if "answer" in reply:
            self.waiting = None
            return {"answer": reply["answer"].strip()}
        self.waiting = reply["call"]["name"]
        return {"tool": self.waiting, "arguments": reply["call"]["arguments"]}


TALK = {}


def step(messages, catalog, topics):
    """Continue the conversation for these messages, or start one."""
    talk = TALK.get("now")
    if not talk or talk[0] is not messages:
        if talk:
            talk[1].job.kill()
        names = relevant(messages[1]["content"], topics)
        talk = TALK["now"] = (messages, Talk(messages[0]["content"], [t for t in catalog if t["name"] in names]))
    return talk[1].next(messages)


def steps(messages, names):
    prompt = "\n".join(m["content"] for m in messages[1:])
    return ask({"instructions": messages[0]["content"][:9000], "prompt": prompt[:6000], "names": names})["content"]
