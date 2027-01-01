from server import invoke

commands = {"apps": ("apps_list", ""), "open": ("apps_open", "app"),
            "find": ("files_search", "query"), "windows": ("windows_list", ""),
            "system": ("system_info", ""), "menus": ("front_menu", ""),
            "say": ("speak", "message")}

print("Type or dictate, then press Return. Try open Calculator, find invoice, apps, windows, menus, system, say hello or quit.")
while True:
    try:
        words = input("> ").strip().rstrip(".").split(maxsplit=1)
        if not words:
            continue
        command = words[0].lower()
        if command == "quit":
            break
        if command not in commands:
            print("Commands:", ", ".join(commands))
            continue
        name, field = commands[command]
        if bool(field) != (len(words) == 2):
            print("Expected", command, field)
            continue
        result = invoke(name, {field: words[1]} if field else {"query": "*"} if command == "apps" else {})
        if command == "apps":
            result = [a["name"] for a in result]
        if isinstance(result, list):
            print(*result, sep="\n")
            summary = f"{len(result)} results"
        elif command == "open":
            summary = ("Running " if result["verified"] else "Could not verify ") + result["app"]
        else:
            summary = str(result)
        print(summary)
        if command not in ("say", "windows"):
            invoke("speak", {"message": summary[:250]})
    except (EOFError, KeyboardInterrupt):
        break
    except Exception as exc:
        print(exc)
