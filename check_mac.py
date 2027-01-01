"""Interactive, read-only smoke checks on the target Mac."""
import sys
import json
import http.client
import os
import server
import apple
import assistant


def brain():
    if assistant.built_in():
        if "error" in apple.status():
            raise RuntimeError(apple.status()["error"])
        return
    conn = http.client.HTTPConnection("127.0.0.1",11434,timeout=5)
    try:
        conn.request("GET","/api/tags")
        names = [m["name"] for m in json.loads(conn.getresponse().read())["models"]]
        if os.getenv("MACLOCAL_MODEL","qwen3:4b-instruct") not in names:
            raise RuntimeError("Configured model missing from Ollama")
    finally:
        conn.close()


if __name__ == "__main__":
    if sys.platform != "darwin":
        sys.exit("Run on macOS")
    checks = {"local model":brain, "system":server.system_info,"health":server.TOOLS["health"][0],
              "volume":lambda:server.invoke("preferences",{"setting":"volume","value":"get"}),
              "windows":lambda:server.invoke("windows_list",{})}
    if "--chrome" in sys.argv:
        checks["Chrome tabs"] = lambda:server.invoke("chrome_tabs",{})
    failed = False
    for name,check in checks.items():
        try:
            check()
            print("PASS",name)
        except Exception as exc:
            failed = True
            print("FAIL",name,str(exc)[:200])
    sys.exit(int(failed))
