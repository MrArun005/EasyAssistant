# EasyAssistant 0.7

The macOS app is currently named MacLocal.
## Screen-aware requests

In **Type a request** or **Start speaking**, select **Read screen text during this task** for Apple Vision OCR or **See screen images during this task** for visual analysis. Ask about the visible app or give it a goal. Screen context starts off and resets with every request. The menu shows ◉ Screen on while the option is enabled. For the console use `python3 assistant.py --screen text` or `python3 assistant.py --screen vision`.

For general planner requests, the assistant samples the primary display at the start and after changing actions. It replaces older observations and stops after five samples or three minutes. It does not continuously record video. **Stop after current step** prevents subsequent samples. Preview and fixed commands skip automatic sampling. The standalone `Read my screen` command performs one reviewed OCR read without Ollama. Image mode defaults to the local `gemma3:4b` model. Install it with `ollama pull gemma3:4b` before disconnecting.

Close sensitive windows and notifications first. Screen capture includes everything visible on the primary display. Images use temporary files removed on ordinary completion. OCR text or local visual descriptions are included in local model context. Enable Screen Recording only for the intended host and disable Ollama cloud features. Model interpretations may be inaccurate. A control still needs a separate action and review.

## How a task runs

[Operating brief](PRODUCT.md) · [All MCP tools](TOOLS.md)

- Enter **Preview** followed by a request for a proposed sequence. Preview can use local Ollama for planning but never dispatches tools or saves a recipe. `Preview /wifi_power off` works without a model. Running a normal request afterward starts a fresh plan.
- The planner must ground device, display, tab, volume and process IDs in unique recent observations. These expire after 90 seconds or another change. Direct commands resolve names explicitly. A missing or ambiguous match stops the operation.
- Use **Stop after current step** to cancel subsequent operations. If a review dialog is open choose Cancel. An in-flight system call can finish. A stop does not undo completed actions.
- **Activity** separates reads, verified changes, requests without independent proof, denials and interruptions. Per-request activity lives in memory. MCP results include this information in `_meta` under `easyassistant/activity`. An action may have partially completed if it was interrupted. Check the target before running it again.
- Changes use an exclusive lock in ~/.maclocal for each tool call. The lock is released while a review dialog is open, and when that call or process ends. If the process dies during a change, the next request names that change so you can check it. It is never repeated automatically. Only the tool name and time are stored. Other apps and people can still modify the same state. App activation checks the path, bundle and launch state. Device changes and file creation check the resulting state. Commands like a generic context-menu request cannot establish an application-specific outcome.
- Teach a reusable sequence with `learn <name> | <request>` or end the request with `remember this workflow as <name>`. Stored recipes support a restricted set of actions. Fields of all saved steps are checked before replay. Each step still uses live review.

## System controls

After building, open **MacLocal → System controls**. Pick a read-only report or use **Type a request** or **Start speaking** to enter one of these commands. Exact phrases and slash commands work offline without Ollama. Free-form requests use the local planner. All changes below require review.

| Try | What it does |
|---|---|
| Running apps · Hide app Notes · Activate app Notes · Quit app Notes | Checks the running app by bundle ID and process ID. Quit requests normal termination. Check save prompts if the app stays open. |
| Top CPU · Top memory | Ranks this user's processes. CPU is a snapshot, memory is resident MiB. |
| Displays · Audio devices | Lists screen work areas, current modes and available Core Audio endpoints. |
| Audio output to MacBook Pro Speakers | Selects a unique listed device name. Use audio input to switch microphones. Apps with explicit routes can ignore the default. |
| Wi-Fi status · Wi-Fi on · Wi-Fi off | Uses the default CoreWLAN interface. Turning it off interrupts connections. |
| Bluetooth devices · Connect Bluetooth Desk Speaker | Uses paired Bluetooth Classic devices. Disconnect Bluetooth followed by an exact name closes its connection. Avoid disconnecting input devices in use. |
| Power status · Battery display sleep 8 minutes · AC sleep 30 minutes | Checks timers per profile. Timer changes require macOS administrator authorization. To restore, use the original value or System Settings. |
| Volumes · Backup status · Start backup | Lists mounted volumes or checks Time Machine. Starting a backup can contact the configured destination. A running backup is not a completed backup. |
| Dock autohide on · Dock magnification off | Changes the Dock through System Events and verifies the reported value. |
| Printers · Storage usage · Local snapshots | Reports printer queues, the largest immediate folders in the document root and Time Machine snapshots. |
| Permissions · Print jobs | Checks the helper's Accessibility and screen capture permissions or your print queue. |

**Direct tool calls.** Use `/app_commands com.apple.finder` to inspect an installed application’s local scripting dictionary. It lists commands without executing them. Use `/printer_default Office` to select a listed print queue. Type `/help` to list positional arguments. Examples include `/app_capabilities com.google.Chrome`, `/display_modes 1` and `/window_tile "Google Chrome" "Example Domain" 1 left`. Replace sample names, IDs and titles with live results. Use `/display_mode 1 "Built-in Retina Display" 123` only with a matching display name, ID and mode. The helper asks you to keep the change for 12 seconds. Cancellation or timeout attempts to restore the former mode. Do not terminate the helper during this process. Volume unmount only accepts an external volume with matching mount, device and UUID from the same listing. It never forces the volume offline.

**UI actions.** Use a single planner request or persistent MCP session to search and act. Ask it to call ax_find with query actions to see advertised operations. References expire in two minutes and cannot be reused in a separate console process. The helper rechecks the target's identifiers, state and actions before pressing, selecting, adjusting, toggling, scrolling or opening a contextual menu. A partial or empty scan after an AX press stops the planner. A successful scan alone does not prove the intended effect.

**Permissions and testing.** Only grant permissions to trusted hosts as required. Bluetooth may ask for Bluetooth access. The menu bar app, Terminal and your MCP client may receive different grants. Network, storage, audio and device support depend on the OS, hardware and management policy. The macOS build check runs via `bash macos-check.command` with Node installed. It builds and signs the local app, exercises read-only native requests and compiles fixed AppleScripts. It does not change hardware settings.


## Try the invoice workflow

After building, enter **Remember invoice workflow** in the menu bar or in `python3 assistant.py`. This command launches Google Chrome, finds the newest matching download, asks you to review the source and extracted fields, creates and verifies an Excel workbook, and offers to save the sequence as **invoices**. Say **Run workflow invoices** next time. The file is selected again on each replay. Chrome must be installed for this version of the command. **Invoice** alone runs the export without Chrome. These fixed commands work without Ollama. The usual language planner can also call invoice_export with a specific filename.

The source is the local Downloads folder, independent of browser history. Latest means newest filesystem creation time among visible regular PDF, TXT, PNG and JPEG files with invoice or bill in the name. Files are limited to 25 MB. The reader uses up to 12,000 characters and performs OCR on textless PDF pages among the first five. English labeled fields work best. If parsing fails, enter corrected values from the original in the local dialog. Verify the vendor, number, date and total before accepting. Readback checks the XLSX values, not whether the source is accurate. Financial data stays in the local workflow for the fixed commands. Choose local folders outside iCloud if you need offline storage.

Each distinct input produces a separate Invoice-*.xlsx under MACLOCAL_ROOT (default Documents). Duplicate exports reuse identical workbooks. Changed workbooks are preserved. If a file conflicts, move it aside and retry. Export uses hard links on the output filesystem.

## Reusable commands and visual questions

* Type `learn morning | open Calculator and check battery health` to offer to save the tool sequence chosen by Ollama. Review the steps. Use `list workflows` and `run workflow morning`. Delete via workflow_delete. Recipes use a limited set of tools and store arguments in plaintext in ~/.maclocal/notes.db. Replay obtains fresh results and stops at errors. It does not undo earlier steps or reproduce the model's reasoning.
* Optional visual reasoning requires local Ollama with cloud features disabled. Pull a compatible model first, e.g. `ollama pull gemma3:4b`, then build with `MACLOCAL_VISION=gemma3:4b bash build.command`. The screen_analyze tool sends the whole primary display to localhost after review. Close private windows first. Visual answers may be wrong.
* For a per-user install use `bash install.command` instead of the build command. Open ~/Applications/MacLocal.app. The installer preserves existing copies. The app uses the Python path available during the build. This is an ad hoc signed local build.


Local Mac assistant with 80 MCP tools, a Swift menu bar client and a Python command console. Target macOS 14+ with Python 3.9+ and current Xcode Command Line Tools. The included build script creates an ad hoc signed local app. Hardware and privacy permissions are specific to each Mac.

## First run

Extract the archive into Downloads. Install Python from python.org if needed, and run `xcode-select --install` if developer tools are missing. In Terminal run

```sh
cd ~/Downloads/EasyAssistant
bash build.command
open MacLocal.app
```

On Apple silicon with macOS 26 or newer, requests use the language model built into macOS. Turn on Apple Intelligence in System Settings, and nothing else needs downloading. Everything runs on this Mac. Check that it is ready with `echo '{"status":true}' | ./brain`.

On other Macs, or if you prefer another model, install Ollama and run `ollama pull qwen3:4b-instruct` while online. It is used when the built-in model is not ready. To always use it, build with `MACLOCAL_MODEL=qwen3:4b-instruct bash build.command`. Use `MACLOCAL_MODEL=apple` to always use the built-in one.

Choose MacLocal in the menu bar → Type a request. Try “Open Calculator”, then “List the windows you can see”. For voice choose Start speaking, speak, then choose Stop and review within 20 seconds. Correct any partial transcript before Run. Input requires US English on-device recognition. If unsupported, type instead. Replies use the configured Mac voice, limited to 500 characters. Use a downloaded voice. For private answers rebuild with `MACLOCAL_MUTE=1 bash build.command`. Quit the app before rebuilding. To launch at login, add the built app to Login Items.

For a larger installed model or a dedicated folder, create the directory first and rebuild with e.g. `MACLOCAL_ROOT="$HOME/Documents/MacLocal" MACLOCAL_MODEL=qwen2.5:7b bash build.command`. The app stores these settings and Python's absolute path at build time.

## Offline checks and controls

Disconnect networking after setup. Planning uses only the model built into macOS, or Ollama at 127.0.0.1:11434, which must then be running. Disable Ollama cloud features and use local weights. Apps and Shortcuts may themselves use networks. Review what a Shortcut does before allowing it. No third-party Python libraries are needed.

Grant Microphone and Speech Recognition for voice, Accessibility and Automation for System Events, Screen Recording for OCR and folder permissions only as needed under System Settings → Privacy & Security. Grant permissions to the requesting host. Reopen after changes. Local ad hoc signing may require reauthorization after rebuilding.

Try “Remember that I prefer Markdown”, then “What file format do I prefer?” Explicit memories are plaintext in ~/.maclocal/notes.db. Delete that file with the app closed to clear them. Each request otherwise starts fresh. To test OCR, show harmless text on the main display and ask “Use screen_read to read the display”. The temporary screenshot is removed after OCR on normal completion.

Try “Inspect Calculator controls and tell me their labels”, then request a specific button by label. Only accessible first-window controls and direct menu items are supported. Duplicate labels can prevent actions. Verify the target window before approving. Press and menu results acknowledge requests only. The model can misunderstand tasks or read misleading screen text. Review each prompt. Cancellation ends that run and leaves prior changes in place. Never supply passwords or sensitive data.

Search defaults to ~/Documents. Try “Find report.md and summarize it”. Reads cover the first 12,000 characters of UTF-8 text, Markdown, CSV or selectable PDF text (first 50 pages). New notes are limited to 900 characters. No overwrite or deletion tool. Use a dedicated folder outside cloud sync for offline documents. Scope checks are not a security sandbox.

## Other entry points

Run `python3 assistant.py` for one natural-language request. Run `python3 talk.py` for the simpler fixed-command console below without Ollama. The GUI and CLI call the same Python tools as MCP directly. External MCP clients can instead launch server.py. Build first for OCR and PDF support.

## Mac smoke test

Enter one line at a time or dictate into Terminal at the console prompt and press Return. Only use dictation while the console is active. The console accepts fixed English commands.

| Command | Expected behavior |
|---|---|
| system | Print OS, architecture and RAM |
| say Hello there | Hear the system voice |
| apps | List discovered bundles |
| open Calculator | Request launch, then check that Calculator appears |
| windows | After switching back to Terminal, look for Calculator in the list |
| menus | Show the frontmost app's menu headings, usually Terminal |
| find invoice | Show up to 40 matching names under Documents |
| quit | Exit to the shell |

Allow the host app to control System Events under Privacy & Security → Automation and grant Accessibility for windows and menus. Only grant Files and Folders access if needed. Restart the host after permission changes. No Full Disk Access required. To change the search folder, run e.g. `MACLOCAL_ROOT="$HOME/Downloads" python3 talk.py`.

## Connect a local MCP client

Run `command -v python3` and `pwd` from the extracted folder. Substitute absolute paths below in your client's stdio configuration. The JSON layout varies by client.

```json
{
  "mcpServers": {
    "maclocal": {
      "command": "/absolute/path/to/python3",
      "args": ["/absolute/path/to/EasyAssistant/server.py"],
      "env": {"MACLOCAL_ROOT": "/Users/YOURNAME/Documents"}
    }
  }
}
```

Try asking the client to call apps_list and then apps_open for Calculator. Keep approval enabled for app launches. Installed apps can execute code or access the network. Window titles and filenames can be sensitive. Use a trusted local client and model with cloud fallbacks disabled. The server makes no network requests and stores no history. It does not enforce network isolation on other software.


## Verification

Run `python3 -m unittest -v` for Python checks. The build also runs these checks, compiles the native helpers and verifies the local signature. After building, try `python3 -c 'import server; print(server.ui_inspect("Calculator"))'` with Calculator open. Verify microphone, OCR, model output, menus and cancellation independently before trusting workflows. No universal app compatibility, always-on listening or unrestricted shell execution is included.

## Testing the offline brain

Unit tests use a scripted model, so they cannot show whether a real one picks the right tool. With Ollama running, `python3 eval_brain.py` gives the configured model everyday requests on a simulated Mac and checks what changed there. It never touches the real system. Add words to run part of it, such as `python3 eval_brain.py tab volume`. Set MACLOCAL_MODEL to compare models. Run it after changing the prompt, a tool description or the model.

The planner offers about two dozen everyday tools plus those matching the subject of the request. When adding a tool, list it in CORE or TOPICS in assistant.py and describe its arguments in HELP in server.py.

## Desktop controls in 0.3

After building, open Chrome with a disposable ordinary tab and run `python3 check_mac.py --chrome` from the source folder. This checks model availability and read access without printing window or tab contents on success. Terminal, your MCP client and the menu bar app may require separate permissions. Allow Automation for Google Chrome and System Events only for trusted hosts. No Chrome extension or remote debugging port is required.

| Try asking | Tools and boundaries |
|---|---|
| List my normal Chrome tabs and focus the one titled Example Domain | chrome_tabs and chrome_tab use exact IDs and current URL. Incognito windows are skipped. Tab titles and URLs may contain private information. |
| Open https://example.com in Chrome | chrome_open accepts HTTP(S). Loading remote pages needs connectivity. |
| Reload that page | Each request starts fresh. Include the title or URL so the model can list tabs and match again. Closing can lose edits. |
| Show the File menu commands in TextEdit | menu_items and ui_menu depend on the process name and menu language. |
| Move the Calculator window to 50, 50 and resize to 420 by 600 | window_place uses the exact window title. Apps may constrain sizes. window_control supports minimize, restore and focus. |
| Set volume to 25 and turn on dark mode | preferences returns observed settings. Also supports mute. |
| Create Reports and move report.md into it | folder_create and files_move stay under MACLOCAL_ROOT. Use finder_reveal to locate a document. |
| Forget my Markdown preference | recall and forget match saved text. |
| Check battery, free disk space and network status | health and network_status query local tools. development_status checks executable paths only. |
| Show loaded services | services_list lists the current user domain. user_service_start requests a start of an already loaded third-party GUI agent. This can execute that agent's code. |
| Show update history and open Software Update | update_history and settings_open leave installation to you. Settings links vary by OS version. |
| Review Example.pkg from Downloads | installer_review runs pkgutil and Gatekeeper checks and opens Apple Installer. Check publisher and contents yourself. |
| Set AC display sleep to 15 minutes | ac_display_sleep accepts 5, 10, 15, 30 or 60. Apple prompts for administrator authorization. Check Energy or Lock Screen settings to revert. |

The elevated operations use validated pmset sleep timers. There is no installed root daemon or XPC helper. Do not run the app as root. The generic controls and Shortcuts can still have serious effects. Cancel any unexpected request. Approval previews show escaped JSON and very long previews are refused. A cancellation stops the run. There is no rollback. Files reach the model up to 12,000 characters and other results up to 4,000. It has up to 12 planning turns and three corrections for malformed requests, failed lookups or changes that were refused before acting. It stops on any other action error and blocks identical repeated changes within a request. Each run prints the changes that were really requested, taken from the calls and not from the model. Always confirm the resulting state.

For deterministic MCP calls, use tools/list or see [TOOLS.md](TOOLS.md). Run `node test_chrome.js` for simulated Chrome tests if Node is installed. Native JXA, AppleScript, Swift and permissions still need verification on your Mac. These controls do not automate arbitrary web page content or guarantee control of every application.

## Native accessibility in 0.4

Rebuild with bash build.command and reopen the app. Grant Accessibility to the responsible host if prompted. Open demo.html in a normal Chrome window and keep it selected. This local page uses no external resources. Try “Use ax_find in com.google.Chrome for Project name. Fill that field with Aurora.” Then “Find and press Show preview in com.google.Chrome and check for Preview ready for Aurora.” Confirm the displayed text yourself.

For other apps use apps_list to get the bundle ID. Search by label substring or role such as AXLink. Each ax_find replaces the previous set of references in that process. It walks up to 1,800 elements for up to about 15 seconds and returns up to 32 matches. The native helper checks the process ID, focused window title, accessibility path, role, label, web area URL and link when exposed. It omits controls marked secure or protected. Some apps hide these details or do not support these actions. Identical replacement controls can be indistinguishable. Never use this on secret fields, sensitive pages or private windows. OS accessibility can expose private browsing content independently of the Chrome tab adapter.

Review the displayed target before accepting. A ref expires in 120 seconds and is consumed on use. Pressing a link or button can submit data. ax_fill compares the reported value after writing. The planner requires a new scan of the same app after ax_press before continuing. A scan alone cannot prove the intended outcome. These safeguards apply to the ax tools. The older ui tools use label matching. No extension or browser debugging service is needed.
