"""Learn reviewed sequences from completed requests, never background input."""
import json
import re

REUSABLE = set("""apps_open preferences settings_open files_search health network_status
development_status system_info invoice_export chrome_tabs windows_list front_menu
update_history menu_items shortcuts_list displays audio_devices running_apps
permissions_status wifi_status power_status volumes process_usage backup_status print_jobs""".split())


def table(memory):
    db = memory()
    db.execute("CREATE TABLE IF NOT EXISTS recipes(name TEXT PRIMARY KEY, steps TEXT NOT NULL)")
    return db


def save(memory, approve, name, steps):
    name = name.strip().lower()
    if not re.fullmatch(r"[\w -]{1,50}",name) or not 1 <= len(steps) <= 10:
        raise ValueError("Use a short workflow name and 1 to 10 steps")
    if any(n not in REUSABLE for n,a in steps):
        raise ValueError("Completed request contains actions unsuitable for replay. No workflow saved.")
    approve("Remember workflow",{"name":name,"steps":steps})
    with table(memory) as db:
        db.execute("INSERT INTO recipes VALUES (?,?)",(name,json.dumps(steps)))


def register(tool, memory, invoke, approve):
    @tool()
    def workflow_list():
        """List saved workflows by name."""
        with table(memory) as db:
            return [r[0] for r in db.execute("SELECT name FROM recipes ORDER BY name")]

    @tool(name=50)
    def workflow_run(name):
        """Replay a previously reviewed workflow with fresh data and approvals."""
        with table(memory) as db:
            row = db.execute("SELECT steps FROM recipes WHERE name=?",(name.lower(),)).fetchone()
        if not row:
            raise ValueError("Unknown workflow")
        steps = json.loads(row[0])
        if not 1 <= len(steps) <= 10 or any(n not in REUSABLE for n,a in steps):
            raise ValueError("Invalid workflow")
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
        with table(memory) as db:
            return {"deleted":db.execute("DELETE FROM recipes WHERE name=?",(name.lower(),)).rowcount}
