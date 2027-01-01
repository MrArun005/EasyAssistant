"""Learn reviewed sequences from completed requests, never background input."""
import json
from contextlib import closing
import re

REUSABLE = set("""apps_open preferences settings_open files_search health network_status
development_status system_info invoice_export chrome_tabs windows_list front_menu
update_history menu_items shortcuts_list displays audio_devices running_apps
permissions_status wifi_status power_status volumes process_usage backup_status print_jobs""".split())


def table(memory):
    db = memory()
    db.execute("CREATE TABLE IF NOT EXISTS recipes(name TEXT PRIMARY KEY, steps TEXT NOT NULL)")
    return db


def preflight_name(memory, name):
    name = name.strip().lower()
    if not re.fullmatch(r"[\w -]{1,50}",name):
        raise ValueError("Use a short workflow name")
    with closing(table(memory)) as db, db:
        if db.execute("SELECT 1 FROM recipes WHERE name=?",(name,)).fetchone():
            raise ValueError("Name already in use. Choose another name.")


def save(memory, approve, name, steps):
    name = name.strip().lower()
    if not re.fullmatch(r"[\w -]{1,50}",name) or not 1 <= len(steps) <= 10:
        raise ValueError("Use a short workflow name and 1 to 10 steps")
    if any(n not in REUSABLE for n,a in steps):
        raise ValueError("Completed request contains actions unsuitable for replay. No workflow saved.")
    preflight_name(memory,name)
    approve("Remember workflow",{"name":name,"steps":steps})
    with closing(table(memory)) as db, db:
        db.execute("INSERT INTO recipes VALUES (?,?)",(name,json.dumps(steps)))


def register(tool, memory, invoke, approve, validate):
    @tool()
    def workflow_list():
        """List saved workflows by name."""
        with closing(table(memory)) as db, db:
            return [r[0] for r in db.execute("SELECT name FROM recipes ORDER BY name")]

    @tool(name=50)
    def workflow_run(name):
        """Replay a previously reviewed workflow with fresh data and approvals."""
        with closing(table(memory)) as db, db:
            row = db.execute("SELECT steps FROM recipes WHERE name=?",(name.lower(),)).fetchone()
        if not row:
            raise ValueError("Unknown workflow")
        steps = json.loads(row[0])
        if not 1 <= len(steps) <= 10 or any(n not in REUSABLE for n,a in steps):
            raise ValueError("Invalid workflow")
        for n,a in steps:
            validate(n,a)
        approve("Replay workflow",{"steps":steps})
        results = []
        for n,a in steps:
            try:
                result = invoke(n,a)
                if isinstance(result,dict) and result.get("verified") is False:
                    raise ValueError("Verification failed")
                results.append({n:result})
            except Exception as e:
                raise RuntimeError(f"Stopped at {n} after {len(results)} completed steps. {e}") from e
        return results

    @tool(name=50)
    def workflow_delete(name):
        """Delete a named saved workflow."""
        with closing(table(memory)) as db, db:
            return {"deleted":db.execute("DELETE FROM recipes WHERE name=?",(name.lower(),)).rowcount}
