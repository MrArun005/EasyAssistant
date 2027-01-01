# EasyAssistant MCP reference

All arguments are required strings. Numbers also use strings.

### `ac_display_sleep(minutes)`

Admin operation. Set display sleep on AC power to 5, 10, 15, 30 or 60 minutes. Requires review.

### `app_capabilities(bundle)`

Inspect supported window operations and control counts without reading labels. Requires review.

### `app_commands(bundle)`

Inspect local AppleScript command names from an installed app's scripting dictionary. Requires review.

### `app_control(bundle, pid, action)`

Activate, hide, show or quit a running app using exact bundle and pid. Lowercase action. Requires review.

### `apps_list(query)`

Find installed apps and bundle IDs by part of the name or ID. Use * for all.

### `apps_open(app)`

Launch or activate a unique installed app by exact name or bundle ID. Requires review.

### `audio_devices()`

List Core Audio input and output devices and defaults. Requires review.

### `audio_route(direction, device, name)`

Choose which speaker plays sound or which microphone is used. Needs device and name from audio_devices. Requires review.

### `ax_adjust(ref, direction)`

Move an accessible slider or stepper by one increment or decrement. Requires review.

### `ax_fill(ref, text)`

Replace an ordinary named text field from latest ax_find. Never enter secrets. Requires review.

### `ax_find(bundle, query)`

Search focused window by label or AX role, * for all, actions for actionable controls. Chrome bundle com.google.Chrome. Requires review.

### `ax_menu(ref)`

Ask the target control to show its contextual menu. Requires review.

### `ax_press(ref)`

Press a labeled control or link from latest ax_find. Rescan to verify. Requires review.

### `ax_reveal(ref)`

Scroll an accessible element into view if supported. Requires review.

### `ax_select(ref)`

Select a named row, cell or tab and verify selection. Requires review.

### `ax_toggle(ref, state)`

Set a checkbox or switch on or off and verify the desired state. Requires review.

### `backup_start()`

Start a backup using existing Time Machine configuration and check for activity. Requires review.

### `backup_status()`

Read current Time Machine backup status. Requires review.

### `bluetooth_connection(name, action)`

Connect or disconnect one uniquely named paired Bluetooth Classic device. Requires review.

### `bluetooth_devices()`

List paired Bluetooth Classic devices and their connection status. Requires review.

### `chrome_open(url)`

Open an HTTP(S) URL in a new ordinary Chrome tab. Uses network if available. Requires review.

### `chrome_tab(action, window, tab, url)`

Use focus, reload or close with exact window, tab and url strings from chrome_tabs. Requires review.

### `chrome_tabs()`

List normal Chrome tabs with window and tab IDs, URLs and titles. Requires review.

### `development_status()`

Report local developer tool locations without running project code.

### `display_mode(display, name, mode)`

Try a listed mode on a named display. Confirm Keep locally or revert. Requires review.

### `display_modes(display)`

Available resolution and refresh mode IDs for a display from displays. Requires review.

### `displays()`

List display identifiers, usable window bounds and current modes. Requires review.

### `dock_preference(setting, state)`

Read or set Dock autohide or magnification. Use get, on or off. Requires review.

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

### `local_snapshots()`

List local Time Machine snapshots for the startup disk. Requires review.

### `menu_items(app, menu)`

List direct commands of a named menu in a running process. Requires review.

### `network_status()`

Show current macOS network reachability and interfaces without sending probes. Requires review.

### `permissions_status()`

Check this helper's Accessibility and screen capture access without prompting. Requires review.

### `power_change(source, setting, minutes)`

Set ac or battery displaysleep, disksleep or sleep to 1..180 whole minutes as admin. Requires review.

### `power_status()`

Show sleep timers for all profiles plus battery state and sleep blockers. Requires review.

### `preferences(setting, value)`

Set volume 0..100, mute on/off or dark on/off. Use get to read. Requires review.

### `print_jobs()`

List current user's pending print jobs. Requires review.

### `printer_default(queue)`

Choose an existing CUPS queue as this user's default printer. Requires review.

### `printers()`

Show configured printer queues and current default. Requires review.

### `process_usage(sort)`

Top 20 processes for this user by cpu or memory, excluding command arguments. Requires review.

### `recall(query)`

Search saved notes by substring or use * for latest 20. Requires review.

### `remember(note)`

Save an explicit preference locally only when requested. Requires review.

### `running_apps()`

List regular running apps with bundle ID, pid, hidden and active state. Requires review.

### `screen_analyze(question)`

Ask a local vision model about the primary display, including non-text controls. Requires review.

### `screen_read()`

Recognize text on primary display locally using Apple Vision. Requires review.

### `service_status(label)`

Read state, pid and exit code for a named service in the GUI session. Requires review.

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

### `storage_usage()`

Rank immediate visible folders by disk use in the configured document root. Requires review.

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

### `volume_unmount(mount, device, uuid)`

Unmount one external volume matching mount, device and uuid from volumes. Never force. Requires review.

### `volumes()`

List local mounted volumes, available space and identity for safe unmount. Requires review.

### `wifi_power(state)`

Set local Wi-Fi power on or off. Off interrupts network sessions. Requires review.

### `wifi_status()`

Read default Wi-Fi power, channel and transmit rate. Requires review.

### `window_control(app, title, action)`

Focus, minimize or restore one exact named window. Use lowercase action. Requires review.

### `window_place(app, title, x, y, width, height)`

Move and resize an exact titled window using integer screen points. Requires review.

### `window_tile(app, title, display, layout)`

Move a named window to left, right, top, bottom, center or maximize on a display. Requires review.

### `windows_list()`

Read visible processes and window titles. Requires Accessibility. Requires review.

### `workflow_delete(name)`

Delete a named saved workflow. Requires review.

### `workflow_list()`

List saved workflows by name. Requires review.

### `workflow_run(name)`

Replay a previously reviewed workflow with fresh data and approvals. Requires review.

