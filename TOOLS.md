# EasyAssistant MCP reference

All arguments are required strings. Numbers also use strings.

### `ac_display_sleep(minutes)`

Admin operation. Set display sleep on AC power to 5, 10, 15, 30 or 60 minutes. Requires review.

### `apps_list()`

List installed application bundles in common Applications directories.

### `apps_open(app)`

Launch or activate a unique installed app by exact name or bundle ID. Requires review.

### `ax_fill(ref, text)`

Replace an ordinary named text field from latest ax_find. Never enter secrets. Requires review.

### `ax_find(bundle, query)`

Search focused window by label or AX role, * for all. Chrome bundle com.google.Chrome. Requires review.

### `ax_press(ref)`

Press a labeled control or link from latest ax_find. Rescan to verify. Requires review.

### `ax_reveal(ref)`

Scroll an accessible element into view if supported. Requires review.

### `chrome_open(url)`

Open an HTTP(S) URL in a new ordinary Chrome tab. Uses network if available. Requires review.

### `chrome_tab(action, window, tab, url)`

Use focus, reload or close with exact window, tab and url strings from chrome_tabs. Requires review.

### `chrome_tabs()`

List normal Chrome tabs with window and tab IDs, URLs and titles. Requires review.

### `development_status()`

Report local developer tool locations without running project code.

### `files_create(path, text)`

Create a new short TXT or MD note under the search folder. Never overwrite. Requires review.

### `files_move(source, destination)`

Move or rename a document within the root without replacing another. Keep extension. Requires review.

### `files_read(path)`

Read first 12000 characters of a relative TXT, MD, CSV or text PDF. Requires review.

### `files_search(query)`

Find up to 40 matching filenames in MACLOCAL_ROOT (default ~/Documents). Requires review.

### `finder_reveal(path)`

Reveal a supported document in Finder under the configured root. Requires review.

### `folder_create(folder)`

Make one visible folder below the document root. Parent must exist. Requires review.

### `forget(note)`

Remove one exact saved preference. Requires review.

### `front_menu()`

List top-level menu headings of the active app via Accessibility. Requires review.

### `health()`

Local storage, battery, uptime and memory pressure indicators.

### `installer_review(package)`

Check a signed .pkg filename in Downloads and open Installer for manual review. Requires review.

### `invoice_export(filename)`

Review and export Downloads invoice to XLSX. Use latest or exact basename. Requires review.

### `menu_items(app, menu)`

List direct commands of a named menu in a running process. Requires review.

### `network_status()`

Show current macOS network reachability and interfaces without sending probes. Requires review.

### `preferences(setting, value)`

Set volume 0..100, mute on/off or dark on/off. Use get to read. Requires review.

### `recall(query)`

Search saved notes by substring or use * for latest 20. Requires review.

### `remember(note)`

Save an explicit preference locally only when requested. Requires review.

### `screen_analyze(question)`

Ask a local vision model about the primary display, including non-text controls. Requires review.

### `screen_read()`

Recognize text on primary display locally using Apple Vision. Requires review.

### `services_list()`

List loaded user launchd services, PIDs and last exit status. Requires review.

### `settings_open(panel)`

Open a Settings panel: software_update, login_items, network, storage, privacy, accessibility. Requires review.

### `shortcut_run(name)`

Run one named Shortcut. It may have external effects. Requires review.

### `shortcuts_list()`

List available Apple Shortcuts. Requires review.

### `speak(message)`

Speak text aloud through the Mac's configured voice.

### `system_info()`

Report macOS version, architecture and physical memory.

### `ui_fill(app, label, text)`

Replace a uniquely labeled ordinary text field. Never use for secrets. Requires review.

### `ui_inspect(app)`

List labeled controls in first window by running process name from windows_list. Requires review.

### `ui_menu(app, menu, item)`

Click a named direct menu item such as File > New in a running process. Requires review.

### `ui_press(app, label)`

Press one uniquely labeled button, checkbox, radio or popup. Requires review.

### `update_history()`

Show recent software update installation history from this Mac. Requires review.

### `user_service_start(label)`

Ask launchd to start an already registered non-Apple service in your GUI session. Requires review.

### `window_control(app, title, action)`

Focus, minimize or restore one exact named window. Use lowercase action. Requires review.

### `window_place(app, title, x, y, width, height)`

Move and resize an exact titled window using integer screen points. Requires review.

### `windows_list()`

Read visible processes and window titles. Requires Accessibility. Requires review.

### `workflow_delete(name)`

Delete a named saved workflow. Requires review.

### `workflow_list()`

List saved workflows by name. Requires review.

### `workflow_run(name)`

Replay a previously reviewed workflow with fresh data and approvals. Requires review.

