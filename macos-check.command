#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
bash build.command
node test_chrome.js
python3 - <<'PY'
import json, pathlib, subprocess, tempfile
res = pathlib.Path("MacLocal.app/Contents/Resources").resolve()
for op in ("running_apps", "displays"):
    data = subprocess.check_output([str(res / "mac-control")], input=json.dumps({"operation":op}),text=True,timeout=15)
    assert isinstance(json.loads(data), list), op
# Ensure the packaged python entrypoint resolves its own resources, without a model.
response = subprocess.check_output([str(res / "launch")], input="/help",text=True,timeout=20)
assert len(json.loads(response)) >= 80
# Ready or not, the built-in model helper must say so clearly.
brain = subprocess.run([str(res / "brain")], input='{"status":true}',capture_output=True,text=True,timeout=30)
print("Built-in model:", brain.stdout.strip() or brain.stderr[:500])
assert brain.returncode == 0 and set(json.loads(brain.stdout)) & {"ready","error"}
import server
assert server.TOOLS["process_usage"][0]("cpu")
assert server.system_info()["memory_GiB"] > 0
with tempfile.TemporaryDirectory() as d:
    # Compile every fixed AppleScript without invoking it.
    import ast
    errors = []
    for file in ["desktop.py", "server.py", "controls.py"]:
        for call in ast.walk(ast.parse(pathlib.Path(file).read_text())):
            if not isinstance(call,ast.Call) or not call.args: continue
            if not isinstance(call.func,ast.Name) or call.func.id not in ("osa","run"): continue
            if call.func.id=="osa":
                arg=call.args[0]
                if not isinstance(arg,ast.Constant): continue
                source="on run argv\n"+arg.value+"\nend run"
            else:
                if len(call.args)<3 or getattr(call.args[1],"value",None)!="-e" or getattr(call.args[0],"value",None)!="/usr/bin/osascript": continue
                arg=call.args[2]
                if not isinstance(arg,ast.Constant): continue
                source=arg.value
            job = subprocess.run(["osacompile","-o",str(pathlib.Path(d)/f"{file}-{call.lineno}.scpt"),"-e",source],timeout=30)
            if job.returncode: errors.append((file,call.lineno,source))
    # Capture generated preference scripts with a fake runner. Only compile them.
    import desktop
    scripts = []
    def capture(*args):
        scripts.append(args[2])
        return "25" if "output volume" in args[2] else "true"
    ops = {}
    def register(**fields):
        def add(fn):
            ops[fn.__name__] = fn
            return fn
        return add
    desktop.register(register, capture, None, None)
    for setting, value in [("dark","on"),("volume","25"),("mute","on")]:
        ops["preferences"](setting,value)
    for idx,source in enumerate(scripts):
        subprocess.run(["osacompile","-o",str(pathlib.Path(d)/f"pref{idx}.scpt"),"-e",source],check=True,timeout=30)
    if errors: raise SystemExit(str(errors))
print("Native helper smoke tests and script compilation passed")
PY
