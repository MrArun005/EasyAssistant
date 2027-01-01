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
        alert.accessoryView = field
        alert.window.initialFirstResponder = field
        alert.addButton(withTitle: "Run")
        alert.addButton(withTitle: "Cancel")
        guard alert.runModal() == .alertFirstButtonReturn, !field.stringValue.isEmpty else { return }
        execute(field.stringValue)
    }
    func execute(_ command: String) {
        busy = true
        status.button?.title = "Working…"
        let input = Data(command.utf8)
        DispatchQueue.global().async {
            let process = Process(), output = Pipe(), pipe = Pipe()
            let dir = Bundle.main.resourceURL!
            process.executableURL = dir.appendingPathComponent("launch")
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
