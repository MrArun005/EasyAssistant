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
        """Search focused window by label or AX role, * for all, actions for actionable controls. Chrome bundle com.google.Chrome."""
        # A search for the button must not forget the field found before it. Old refs still expire,
        # and the helper checks role, name, page and window again before acting.
        for ref in [r for r, (until, _) in CACHE.items() if time.monotonic() >= until]:
            del CACHE[ref]
        snap = native(bundle=bundle, action="scan")
        hits = [t for t in snap["controls"] if query=="*" or (query=="actions" and t.get("supported")) or
                query.casefold() in (t["role"]+" "+t["name"]).casefold()]
        # Page contents before toolbar buttons, so a long list never cuts off what was asked about.
        hits.sort(key=lambda t: not t.get("page"))
        rows = []
        for t in hits[:32]:
            ref = secrets.token_hex(5)
            CACHE[ref] = (time.monotonic()+120,t)
            rows.append({"ref":ref,"role":t["role"],"name":t["name"],"link":t["link"],
                         "actions":t.get("supported",[]),"state":t.get("state")})
        return {"limited":snap["limited"] or len(hits)>32,"matches":rows}

    def act(ref, action, value=None):
        item = CACHE.pop(ref,None)
        if not item or time.monotonic() >= item[0]:
            raise ValueError("Expired reference. Run ax_find again.")
        expires, t = item
        if action == "press" and t["role"] not in PRESS or action == "fill" and t["role"] not in FIELDS:
            raise ValueError("Wrong control role")
        if "supported" in t and action not in t["supported"]:
            raise ValueError("Action not advertised by this control. Scan again.")
        details = {k:v for k,v in t.items() if k not in {"path","supported","identifier"} and v is not None and v!=""}
        if value is not None:
            details["desired" if action=="toggle" else "replacement"] = value
        try:
            approve("ax_"+action, details)
        except Exception as e:
            raise PermissionError("Action not approved") from e
        if action != "fill":
            # Anything else may change what is on the page.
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

    @tool(ref=10,state=3)
    def ax_toggle(ref,state):
        """Set a checkbox or switch on or off and verify the desired state."""
        if state not in ("on","off"):
            raise ValueError("Expected on or off")
        return act(ref,"toggle",state)

    @tool(ref=10,direction=9)
    def ax_adjust(ref,direction):
        """Move an accessible slider or stepper by one increment or decrement."""
        if direction not in ("increment","decrement"):
            raise ValueError("Choose increment or decrement")
        return act(ref,direction)

    @tool(ref=10)
    def ax_select(ref):
        """Select a named row, cell or tab and verify selection."""
        return act(ref,"select")

    @tool(ref=10)
    def ax_menu(ref):
        """Ask the target control to show its contextual menu."""
        return act(ref,"menu")
