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
                if len(call.args)<3 or getattr(call.args[0],"value",None)!="/usr/bin/osascript": continue
                arg=call.args[2]
                if not isinstance(arg,ast.Constant): continue
                source=arg.value
            job = subprocess.run(["osacompile","-o",str(pathlib.Path(d)/f"{file}-{call.lineno}.scpt"),"-e",source],timeout=30)
            if job.returncode: errors.append((file,call.lineno,source))
    if errors: raise SystemExit(str(errors))
print("Native helper smoke tests and script compilation passed")
PY
