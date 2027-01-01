import AppKit
import ApplicationServices

func fail(_ reason: String) -> Never {
    FileHandle.standardError.write(Data(reason.utf8))
    exit(1)
}

func attr(_ el: AXUIElement, _ key: String) -> AnyObject? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(el, key as CFString, &value) == .success else { return nil }
    return value
}
func text(_ el: AXUIElement, _ key: String) -> String {
    return attr(el, key) as? String ?? ""
}
func label(_ el: AXUIElement, _ role: String) -> String {
    var keys = ["AXTitle", "AXDescription", "AXPlaceholderValue"]
    if role == "AXStaticText" || role == "AXHeading" { keys.append("AXValue") }
    for key in keys {
        let s = text(el,key).trimmingCharacters(in:.whitespacesAndNewlines)
        if !s.isEmpty { return String(s.prefix(180)) }
    }
    return ""
}
func url(_ el: AXUIElement) -> String {
    return (attr(el,"AXURL") as? URL)?.absoluteString ?? text(el,"AXURL")
}
func emit<T: Encodable>(_ result: T) {
    guard let data = try? JSONEncoder().encode(result) else { fail("Encoding error") }
    FileHandle.standardOutput.write(data)
}
func canWrite(_ el: AXUIElement, _ key: String) -> Bool {
    var result: DarwinBoolean = false
    return AXUIElementIsAttributeSettable(el,key as CFString,&result) == .success && result.boolValue
}
func actions(_ el: AXUIElement) -> [String] {
    var names: CFArray?
    guard AXUIElementCopyActionNames(el,&names) == .success else { return [] }
    return names as? [String] ?? []
}
func numeric(_ el: AXUIElement) -> Double? {
    return (attr(el,"AXValue") as? NSNumber)?.doubleValue
}
func waitUntil(_ test: () -> Bool) -> Bool {
    for _ in 0..<15 {
        if test() { return true }
        Thread.sleep(forTimeInterval:0.07)
    }
    return test()
}
struct Target: Codable {
    let bundle: String
    let pid: Int32
    let window: String
    let page: String
    let path: [Int]
    let role: String
    let name: String
    let link: String
    let supported: [String]
    let state: Double?
    let identifier: String
}
struct Input: Decodable {
    let bundle: String
    let action: String
    let target: Target?
    let value: String?
}
struct Snapshot: Encodable {
    let controls: [Target]
    let limited: Bool
}
let input = try JSONDecoder().decode(Input.self, from: FileHandle.standardInput.readDataToEndOfFile())
guard AXIsProcessTrusted() else { fail("Enable Accessibility for the host and retry") }
let apps = NSRunningApplication.runningApplications(withBundleIdentifier: input.bundle)
guard apps.count == 1, let app = apps.first else { fail("Need one running app for this bundle ID") }
let root = AXUIElementCreateApplication(app.processIdentifier)
AXUIElementSetMessagingTimeout(root, 1)
// Chrome and Electron apps hide their page contents until an assistive app asks for them.
let browsers = ["com.google.Chrome","com.microsoft.edgemac","com.brave.Browser","org.chromium.Chromium"]
let isBrowser = browsers.contains(input.bundle)
func switchOn(_ name: String) -> Bool {
    if attr(root,name) as? Bool == true { return true }
    return AXUIElementSetAttributeValue(root,name as CFString,kCFBooleanTrue) == .success
}
let electron = switchOn("AXManualAccessibility")
if isBrowser { _ = switchOn("AXEnhancedUserInterface") }
func firstWindow() -> AXUIElement {
    guard let win = attr(root,"AXFocusedWindow"), CFGetTypeID(win) == AXUIElementGetTypeID() else {
        fail("No focused window in this application")
    }
    return win as! AXUIElement
}
let win = firstWindow()
let title = text(win,"AXTitle")
func children(_ el: AXUIElement) -> [AXUIElement] {
    return attr(el,"AXChildren") as? [AXUIElement] ?? []
}
func secure(_ el: AXUIElement) -> Bool {
    return text(el,"AXSubrole").lowercased().contains("secure") ||
        (attr(el,"AXProtectedContent") as? Bool == true)
}
let pressRoles = ["AXButton","AXLink","AXCheckBox","AXRadioButton","AXMenuButton","AXPopUpButton","AXDisclosureTriangle","AXSwitch","AXTab"]
let fieldRoles = ["AXTextField","AXTextArea","AXComboBox"]
let adjustRoles = ["AXSlider","AXIncrementor"]
let toggleRoles = ["AXCheckBox","AXSwitch"]
let selectRoles = ["AXRow","AXCell","AXTab"]
let roles = pressRoles + fieldRoles + adjustRoles + ["AXStaticText","AXHeading","AXWebArea","AXGroup","AXRow","AXCell","AXImage"]
func target(_ el: AXUIElement, _ path: [Int], _ page: String) -> Target {
    let role = text(el,"AXRole")
    let name = label(el,role)
    var supported = [String]()
    let state = (toggleRoles + adjustRoles).contains(role) ? numeric(el) : nil
    if !name.isEmpty && attr(el,"AXEnabled") as? Bool == true {
        let available = actions(el)
        if pressRoles.contains(role) && available.contains("AXPress") {
            supported.append("press")
            if toggleRoles.contains(role) && state != nil { supported.append("toggle") }
        }
        if fieldRoles.contains(role) && canWrite(el,"AXValue") { supported.append("fill") }
        if selectRoles.contains(role) && canWrite(el,"AXSelected") { supported.append("select") }
        if available.contains("AXScrollToVisible") { supported.append("reveal") }
        if available.contains("AXShowMenu") { supported.append("menu") }
        if adjustRoles.contains(role) && state != nil {
            if available.contains("AXIncrement") { supported.append("increment") }
            if available.contains("AXDecrement") { supported.append("decrement") }
        }
    }
    return Target(bundle:input.bundle,pid:app.processIdentifier,window:title,page:page,path:path,
                  role:role,name:name,link:role == "AXLink" ? url(el) : "",supported:supported,
                  state:state,identifier:text(el,"AXIdentifier"))
}
if input.action == "scan" {
    var rows = [Target]()
    var remaining = 1800
    var limited = false
    let until = Date().addingTimeInterval(15)
    let pageUntil = Date().addingTimeInterval(3)
    func visit(_ el: AXUIElement, _ path: [Int], _ inherited: String) {
        if remaining <= 0 || Date() > until || path.count > 45 { limited = true; return }
        remaining -= 1
        if secure(el) { return }
        let role = text(el,"AXRole")
        let page = role == "AXWebArea" ? url(el) : inherited
        if roles.contains(role) {
            let row = target(el,path,page)
            if !row.name.isEmpty { rows.append(row) }
        }
        for (i,child) in children(el).enumerated() {
            if remaining <= 0 || Date() > until { limited = true; break }
            visit(child,path+[i],page)
        }
    }
    visit(win,[],"")
    // The page tree is built a moment after it is asked for.
    while (isBrowser || electron) && !limited && Date() < pageUntil &&
          !rows.contains(where: { !$0.page.isEmpty && $0.role != "AXWebArea" }) {
        Thread.sleep(forTimeInterval:0.3)
        rows = []
        remaining = 1800
        visit(win,[],"")
    }
    emit(Snapshot(controls:rows,limited:limited))
} else {
    guard let old = input.target, old.bundle == input.bundle, old.pid == app.processIdentifier,
          old.window == title else { fail("App or window changed") }
    var current = win
    var page = ""
    for index in old.path {
        let list = children(current)
        guard list.indices.contains(index) else { fail("Control moved") }
        current = list[index]
        if secure(current) { fail("Protected control") }
        if text(current,"AXRole") == "AXWebArea" { page = url(current) }
    }
    let now = target(current,old.path,page)
    guard CFEqual(win,firstWindow()), text(win,"AXTitle") == title, now.role == old.role,
          now.name == old.name, page == old.page, now.link == old.link, now.identifier == old.identifier,
          now.state == old.state, now.supported.contains(input.action),
          attr(current,"AXEnabled") as? Bool == true else { fail("Target changed or disabled. Scan again.") }
    switch input.action {
    case "toggle":
        guard let value = input.value, ["on","off"].contains(value) else { fail("Choose on or off") }
        let wanted: Double = value == "on" ? 1 : 0
        if numeric(current) != wanted {
            guard AXUIElementPerformAction(current,"AXPress" as CFString) == .success else { fail("Toggle unavailable") }
        }
        emit(["verified":waitUntil { numeric(current) == wanted }])
    case "select":
        if attr(current,"AXSelected") as? Bool != true {
            guard AXUIElementSetAttributeValue(current,"AXSelected" as CFString,kCFBooleanTrue) == .success else { fail("Selection unavailable") }
        }
        emit(["verified":waitUntil { attr(current,"AXSelected") as? Bool == true }])
    case "increment", "decrement":
        let up = input.action == "increment"
        let op = up ? "AXIncrement" : "AXDecrement"
        guard let before = now.state, AXUIElementPerformAction(current,op as CFString) == .success else { fail("Adjustment unavailable") }
        emit(["verified":waitUntil {
            guard let after = numeric(current) else { return false }
            return up ? after > before : after < before
        }])
    case "menu":
        guard AXUIElementPerformAction(current,"AXShowMenu" as CFString) == .success else { fail("Menu unavailable") }
        emit(["status":"Context menu requested"])
    case "press":
        guard pressRoles.contains(old.role), AXUIElementPerformAction(current,"AXPress" as CFString) == .success else { fail("Press unavailable") }
        emit(["status":"Press requested. Inspect the result before claiming success."])
    case "reveal":
        guard AXUIElementPerformAction(current,"AXScrollToVisible" as CFString) == .success else { fail("Scroll unavailable") }
        emit(["status":"Scroll requested"])
    case "fill":
        guard fieldRoles.contains(old.role), let value = input.value,
              AXUIElementSetAttributeValue(current,"AXValue" as CFString,value as CFString) == .success else { fail("Cannot set field") }
        emit(["verified":waitUntil { text(current,"AXValue") == value }])
    default: fail("Unknown operation")
    }
}
