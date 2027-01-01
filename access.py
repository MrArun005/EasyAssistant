"""Session-scoped AX references. Only return filtered rows to the caller."""
import json
from pathlib import Path
import secrets
import time

CACHE = {}
PRESS = {"AXButton","AXLink","AXCheckBox","AXRadioButton","AXMenuButton","AXPopUpButton","AXDisclosureTriangle"}
FIELDS = {"AXTextField","AXTextArea","AXComboBox"}


def register(tool, run, approve):
    def native(**args):
        return json.loads(run(str(Path(__file__).resolve().with_name("access-helper")),
                              data=json.dumps(args)))

    @tool(bundle=180, query=120)
    def ax_find(bundle, query):
        """Search focused window by label or AX role, * for all. Chrome bundle com.google.Chrome."""
        CACHE.clear()
        snap = native(bundle=bundle, action="scan")
        hits = [t for t in snap["controls"] if query=="*" or
                query.casefold() in (t["role"]+" "+t["name"]).casefold()]
        rows = []
        for t in hits[:32]:
            ref = secrets.token_hex(5)
            CACHE[ref] = (time.monotonic()+120,t)
            rows.append({"ref":ref,"role":t["role"],"name":t["name"],"link":t["link"]})
        return {"limited":snap["limited"] or len(hits)>32,"matches":rows}

    def act(ref, action, value=None):
        item = CACHE.pop(ref,None)
        if not item or time.monotonic() >= item[0]:
            raise ValueError("Expired reference. Run ax_find again.")
        expires, t = item
        if action == "press" and t["role"] not in PRESS or action == "fill" and t["role"] not in FIELDS:
            raise ValueError("Wrong control role")
        details = {k:v for k,v in t.items() if k!="path" and v}
        if value is not None:
            details["replacement"] = value
        try:
            approve("ax_"+action, details)
        except Exception as e:
            raise PermissionError("Action not approved") from e
        CACHE.clear()
        if time.monotonic() >= expires:
            raise ValueError("Expired during review")
        return native(bundle=t["bundle"], action=action, target=t, value=value)

    @tool(ref=10)
    def ax_press(ref):
        """Press a labeled control or link from latest ax_find. Rescan to verify."""
        return act(ref,"press")

    @tool(ref=10)
    def ax_reveal(ref):
        """Scroll an accessible element into view if supported."""
        return act(ref,"reveal")

    @tool(ref=10, text=500)
    def ax_fill(ref,text):
        """Replace an ordinary named text field from latest ax_find. Never enter secrets."""
        return act(ref,"fill",text)
