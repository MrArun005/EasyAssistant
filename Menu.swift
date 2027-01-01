import Cocoa
import Speech
import AVFoundation

class Controller: NSObject, NSApplicationDelegate {
    let status = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    let engine = AVAudioEngine()
    let speech = SFSpeechRecognizer(locale: Locale(identifier: "en-US"))
    var task: SFSpeechRecognitionTask?
    var request: SFSpeechAudioBufferRecognitionRequest?
    var transcript = ""
    var busy = false
    var stopFile: URL?
    let stopItem = NSMenuItem(title:"Stop after current step",action:#selector(Controller.cancelRun),keyEquivalent:"")
    var recording = false
    var token = UUID()
    let mic = NSMenuItem(title: "Start speaking", action: #selector(Controller.toggle), keyEquivalent: "")
    func applicationDidFinishLaunching(_ notification: Notification) {
        status.button?.title = "MacLocal"
        let menu = NSMenu()
        let ask = NSMenuItem(title: "Type a request…", action: #selector(Controller.typeRequest), keyEquivalent: "")
        for item in [mic, ask] { item.target = self; menu.addItem(item) }
        let controls = NSMenuItem(title: "System controls", action: nil, keyEquivalent: "")
        let choices = NSMenu()
        for command in ["Running apps", "Top CPU", "Top memory", "Displays", "Audio devices",
                        "Bluetooth devices", "Wi-Fi status", "Power status", "Volumes",
                        "Backup status", "Local snapshots", "Storage usage", "Printers", "Print jobs", "Permissions"] {
            let item = NSMenuItem(title: command, action: #selector(Controller.quick(_:)), keyEquivalent: "")
            item.target = self
            choices.addItem(item)
        }
        controls.submenu = choices
        menu.addItem(controls)
        stopItem.target = self
        stopItem.isHidden = true
        menu.addItem(stopItem)
        menu.addItem(.separator())
        menu.addItem(withTitle: "Quit", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        status.menu = menu
    }
    func show(_ text: String) {
        NSApp.activate(ignoringOtherApps: true)
        let alert = NSAlert()
        alert.messageText = "MacLocal"
        let scroll = NSScrollView(frame: NSRect(x: 0, y: 0, width: 490, height: 320))
        scroll.hasVerticalScroller = true
        let view = NSTextView(frame: scroll.contentView.bounds)
        view.isEditable = false
        view.isSelectable = true
        view.font = NSFont.monospacedSystemFont(ofSize: 12, weight: .regular)
        view.isVerticallyResizable = true
        view.autoresizingMask = [.width]
        view.textContainer?.widthTracksTextView = true
        view.string = text
        scroll.documentView = view
        alert.accessoryView = scroll
        alert.runModal()
    }
    @objc func quick(_ sender: NSMenuItem) {
        if !busy && !recording { execute(sender.title) }
    }
    @objc func typeRequest() { if !busy && !recording { review("") } }
    func review(_ text: String) {
        NSApp.activate(ignoringOtherApps: true)
        let alert = NSAlert()
        alert.messageText = "Ask MacLocal"
        let field = NSTextField(frame: NSRect(x: 0,y: 0,width: 420,height: 26))
        field.stringValue = text
        field.placeholderString = "Open Calculator"
        let screen = NSPopUpButton(frame: .zero, pullsDown: false)
        screen.addItems(withTitles: ["Screen off","Read screen text during this task","See screen images during this task"])
        let stack = NSStackView(views: [field, screen])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 8
        field.widthAnchor.constraint(equalToConstant:420).isActive = true
        stack.frame = NSRect(x:0,y:0,width:420,height:66)
        alert.informativeText = "For AI requests, optionally share the primary display with local models up to five times for three minutes. Close sensitive windows first."
        alert.accessoryView = stack
        alert.window.initialFirstResponder = field
        alert.addButton(withTitle: "Run")
        alert.addButton(withTitle: "Cancel")
        guard alert.runModal() == .alertFirstButtonReturn, !field.stringValue.isEmpty else { return }
        execute(field.stringValue, screen: ["off","text","vision"][screen.indexOfSelectedItem])
    }
    @objc func cancelRun() {
        guard let file = stopFile else { return }
        do {
            try Data().write(to:file, options:.atomic)
            status.button?.title = "Stopping…"
        } catch { show("Stop request failed. Cancel any remaining review dialogs.") }
    }
    func execute(_ command: String, screen: String = "off") {
        let marker = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        stopFile = marker
        stopItem.isHidden = false
        busy = true
        status.button?.title = screen == "off" ? "Working…" : "◉ Screen on"
        let input = Data(command.utf8)
        DispatchQueue.global().async {
            let process = Process(), output = Pipe(), pipe = Pipe()
            let dir = Bundle.main.resourceURL!
            process.executableURL = dir.appendingPathComponent("launch")
            var env = ProcessInfo.processInfo.environment
            env["MACLOCAL_STOP_FILE"] = marker.path
            env["MACLOCAL_RUN_SCREEN"] = screen
            process.environment = env
            process.standardInput = pipe
            process.standardOutput = output
            process.standardError = output
            var message = ""
            do {
                try process.run()
                pipe.fileHandleForWriting.write(input)
                pipe.fileHandleForWriting.closeFile()
                message = String(decoding: output.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
                process.waitUntilExit()
            } catch { message = error.localizedDescription }
            let answer = message
            DispatchQueue.main.async {
                self.busy = false
                try? FileManager.default.removeItem(at: marker)
                self.stopFile = nil
                self.stopItem.isHidden = true
                self.status.button?.title = "MacLocal"
                self.show(answer)
            }
        }
    }
    @objc func toggle() {
        if recording { stop(); return }
        guard !busy else { return }
        busy = true
        SFSpeechRecognizer.requestAuthorization { auth in
            AVCaptureDevice.requestAccess(for: .audio) { allowed in
                DispatchQueue.main.async {
                    self.busy = false
                    guard allowed, auth == .authorized, self.speech?.supportsOnDeviceRecognition == true else {
                        self.show("Enable microphone and speech access and install US English on-device recognition. You can also type.")
                        return
                    }
                    self.listen()
                }
            }
        }
    }
    func listen() {
        let req = SFSpeechAudioBufferRecognitionRequest()
        req.requiresOnDeviceRecognition = true
        req.shouldReportPartialResults = true
        request = req
        transcript = ""
        let node = engine.inputNode
        let format = node.outputFormat(forBus: 0)
        guard format.channelCount > 0, format.sampleRate > 0 else { show("No microphone"); return }
        node.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in req.append(buffer) }
        do { try engine.start() } catch {
            node.removeTap(onBus: 0); show(error.localizedDescription); return
        }
        recording = true
        mic.title = "Stop and review"
        status.button?.title = "● Listening"
        let id = UUID()
        token = id
        task = speech?.recognitionTask(with: req) { result, error in
            DispatchQueue.main.async {
                guard self.token == id else { return }
                if let r = result { self.transcript = r.bestTranscription.formattedString }
                if error != nil || result?.isFinal == true { self.stop() }
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now()+20) { if self.token == id { self.stop() } }
    }
    func stop() {
        token = UUID()
        recording = false
        engine.stop()
        engine.inputNode.removeTap(onBus: 0)
        request?.endAudio()
        task?.cancel()
        task = nil
        request = nil
        status.button?.title = "MacLocal"
        mic.title = "Start speaking"
        review(transcript)
    }
}
let app = NSApplication.shared
let controller = Controller()
app.delegate = controller
app.setActivationPolicy(.accessory)
app.run()
