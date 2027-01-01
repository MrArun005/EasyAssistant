// Run with xcrun swift CheckControls.swift com.google.Chrome com.apple.finder
// No clicks, typed text, window titles, field values, screen images or prompts.
import AppKit
import ApplicationServices
import CoreGraphics
import Foundation

func attribute(_ element: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, key as CFString, &result) == .success
        else { return nil }
    return result
}

func writable(_ element: AXUIElement, _ key: String) -> Bool? {
    var result: DarwinBoolean = false
    guard AXUIElementIsAttributeSettable(element, key as CFString, &result) == .success
        else { return nil }
    return result.boolValue
}

func actions(_ element: AXUIElement) -> [String]? {
    var names: CFArray?
    guard AXUIElementCopyActionNames(element, &names) == .success else { return nil }
    return names as? [String]
}

func flag(_ value: Bool?) -> String {
    guard let value = value else { return "unknown" }
    return value ? "yes" : "no"
}

func probe(_ id: String) {
    print("\n\(id)")
    let candidates = NSRunningApplication.runningApplications(withBundleIdentifier: id)
    guard candidates.count == 1, let app = candidates.first else {
        print(candidates.isEmpty ? "  Not running. Open it first." : "  Multiple instances. Cannot select a unique target.")
        return
    }
    let root = AXUIElementCreateApplication(app.processIdentifier)
    AXUIElementSetMessagingTimeout(root, 0.5)
    guard let ref = attribute(root, "AXFocusedWindow"), CFGetTypeID(ref) == AXUIElementGetTypeID() else {
        print("  No readable focused window. Open an ordinary window and retry.")
        return
    }
    let window = ref as! AXUIElement
    print("  Focused window reported by app")
    for (operation, key) in [("move","AXPosition"),("resize","AXSize"),("minimize","AXMinimized"),("full screen","AXFullScreen")] {
        print("    \(operation) writable: \(flag(writable(window,key)))")
    }
    print("    raise advertised: \(flag(actions(window)?.contains("AXRaise")))")
    var queue: [(AXUIElement,Int)] = [(window,0)]
    var seen = 0, press = 0, edit = 0, scroll = 0, web = 0, errors = 0
    let fields = ["AXTextField","AXTextArea","AXComboBox"]
    let deadline = ProcessInfo.processInfo.systemUptime + 12
    var truncated = false
    while seen < queue.count && ProcessInfo.processInfo.systemUptime < deadline {
        let (node, depth) = queue[seen]
        seen += 1
        guard let role = attribute(node,"AXRole") as? String else { errors += 1; continue }
        if (attribute(node,"AXSubrole") as? String ?? "").lowercased().contains("secure")
            || (attribute(node,"AXProtectedContent") as? Bool) == true { continue }
        if role == "AXWebArea" { web += 1 }
        if let names = actions(node) {
            if names.contains("AXPress") { press += 1 }
            if names.contains("AXScrollToVisible") { scroll += 1 }
        } else { errors += 1 }
        if fields.contains(role) && writable(node,"AXValue") == true { edit += 1 }
        if depth >= 45 || queue.count >= 1800 { truncated = true; continue }
        var count = 0
        let rc = AXUIElementGetAttributeValueCount(node,"AXChildren" as CFString,&count)
        if rc == .attributeUnsupported || rc == .noValue { continue }
        guard rc == .success else { errors += 1; continue }
        guard count > 0 else { continue }
        let limit = min(count,1800 - queue.count)
        if limit < count { truncated = true }
        var entries: CFArray?
        guard AXUIElementCopyAttributeValues(node,"AXChildren" as CFString,0,limit,&entries) == .success,
              let children = entries as? [AXUIElement] else { errors += 1; continue }
        queue.append(contentsOf: children.map { ($0,depth+1) })
    }
    print("  Sampled \(seen) elements, web areas \(web), press actions \(press), writable text controls \(edit), scroll-to-visible actions \(scroll)")
    print("  Scan limited: \(flag(truncated || seen < queue.count)), unavailable queries: \(errors)")
    print("  These are advertised capabilities, including potentially disabled or unlabeled controls. No action was tried.")
}

let ids = Array(CommandLine.arguments.dropFirst())
let trusted = AXIsProcessTrusted()
print("Accessibility trusted for this caller: \(flag(trusted))")
print("Screen capture preflight for this caller: \(flag(CGPreflightScreenCaptureAccess()))")
print("The menu bar app, Terminal and other MCP hosts can have different permissions.")
if trusted {
    for id in (ids.isEmpty ? ["com.google.Chrome", "com.apple.finder"] : ids) { probe(id) }
} else {
    print("No Accessibility access. Skipping window checks without requesting privileges.")
}
