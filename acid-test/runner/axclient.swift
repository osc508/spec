// Reads what an app shows assistive technology through the accessibility API,
// as a screen reader does. run.py talks to it in JSON, one object per line.
// The process that starts it needs the Accessibility permission.
import AppKit
import ApplicationServices

setbuf(stdout, nil)
var app: AXUIElement!
var elements: [AXUIElement] = []
var notes: [[String: Any]] = []
var observer: AXObserver?
let started = Date()

func copy(_ e: AXUIElement, _ name: String) -> CFTypeRef? {
    var v: CFTypeRef?
    return AXUIElementCopyAttributeValue(e, name as CFString, &v) == .success ? v : nil
}

func index(_ e: AXUIElement) -> Int? { elements.firstIndex { CFEqual($0, e) } }

/// JSON has no infinity, and a frame that's nowhere has it.
func finite(_ v: [CGFloat]) -> Any { v.map { $0.isFinite ? $0 : ($0 > 0 ? 1e30 : -1e30) } }

func plain(_ v: Any?, _ ids: [AXUIElement: Int]) -> Any {
    guard let v else { return NSNull() }
    let cf = v as CFTypeRef
    if CFGetTypeID(cf) == AXUIElementGetTypeID() { return ["ref": ids[cf as! AXUIElement] ?? -1] }
    if CFGetTypeID(cf) == AXValueGetTypeID() {
        let value = cf as! AXValue
        switch AXValueGetType(value) {
        case .cgPoint: var p = CGPoint.zero; AXValueGetValue(value, .cgPoint, &p); return finite([p.x, p.y])
        case .cgSize: var s = CGSize.zero; AXValueGetValue(value, .cgSize, &s); return finite([s.width, s.height])
        case .cgRect:
            var r = CGRect.zero; AXValueGetValue(value, .cgRect, &r)
            return finite([r.origin.x, r.origin.y, r.width, r.height])
        case .cfRange: var r = CFRange(); AXValueGetValue(value, .cfRange, &r); return [r.location, r.length]
        default: return NSNull()
        }
    }
    if let a = v as? [Any] { return a.map { plain($0, ids) } }
    if let s = v as? String { return s }
    if let s = v as? NSAttributedString { return s.string }
    if let d = v as? Data {  // AXCustomContent
        let types = [NSArray.self, AXCustomContent.self]
        let content = try? NSKeyedUnarchiver.unarchivedObject(ofClasses: types, from: d) as? [AXCustomContent]
        return content.map { $0.map { $0.label.isEmpty ? $0.value : "\($0.label): \($0.value)" }.joined(separator: ", ") } ?? String(describing: d)
    }
    if let n = v as? NSNumber { return n.doubleValue.isFinite ? n : String(describing: n) }
    return String(describing: v)
}

func dump(_ limit: Int) -> [String: Any] {
    elements = []
    var ids: [AXUIElement: Int] = [:]
    var parents: [Int] = []
    var todo: [(AXUIElement, Int)] = ((copy(app, "AXWindows") as? [AXUIElement]) ?? []).reversed().map { ($0, -1) }
    var repeated = 0
    while let (e, parent) = todo.popLast(), elements.count < limit {
        if ids[e] != nil { repeated += 1; continue }
        ids[e] = elements.count
        elements.append(e)
        parents.append(parent)
        let me = elements.count - 1
        for c in ((copy(e, "AXChildren") as? [AXUIElement]) ?? []).reversed() { todo.append((c, me)) }
    }
    var out: [[String: Any]] = []
    for (i, e) in elements.enumerated() {
        var names: CFArray?
        AXUIElementCopyAttributeNames(e, &names)
        let list = (names as? [String]) ?? []
        var values: CFArray?
        AXUIElementCopyMultipleAttributeValues(e, list as CFArray, [], &values)
        var attrs: [String: Any] = [:]
        for (n, v) in zip(list, (values as? [Any]) ?? []) {
            let cf = v as CFTypeRef
            if CFGetTypeID(cf) == AXValueGetTypeID(), AXValueGetType(cf as! AXValue) == .axError { continue }
            attrs[n] = plain(v, ids)
        }
        var actions: CFArray?
        AXUIElementCopyActionNames(e, &actions)
        var settable: [String] = []
        for n in ["AXValue", "AXSelectedTextRange", "AXExpanded", "AXDisclosing", "AXSelected"] where list.contains(n) {
            var yes: DarwinBoolean = false
            if AXUIElementIsAttributeSettable(e, n as CFString, &yes) == .success, yes.boolValue { settable.append(n) }
        }
        out.append(["parent": parents[i], "attrs": attrs, "actions": (actions as? [String]) ?? [], "settable": settable])
    }
    var focused: Any = NSNull()
    if let f = copy(app, "AXFocusedUIElement") { focused = ids[f as! AXUIElement] ?? -1 }
    return ["elements": out, "focused": focused, "repeated": repeated, "front": (copy(app, "AXFrontmost") as? Bool) ?? false]
}

let watched = ["AXFocusedUIElementChanged", "AXValueChanged", "AXTitleChanged", "AXSelectedTextChanged", "AXSelectedChildrenChanged",
               "AXSelectedRowsChanged", "AXLayoutChanged", "AXUIElementDestroyed", "AXRowExpanded", "AXRowCollapsed", "AXAnnouncementRequested"]

func attach(_ pid: pid_t) -> [String: Any] {
    app = AXUIElementCreateApplication(pid)
    AXUIElementSetMessagingTimeout(app, 5)
    let callback: AXObserverCallbackWithInfo = { _, e, name, info, _ in
        var note: [String: Any] = ["time": Date().timeIntervalSince(started), "name": name as String]
        for a in ["AXRole", "AXTitle", "AXDescription", "AXValue"] {
            if let v = copy(e, a) { note[a] = plain(v, [:]) }
        }
        if let i = info as? [String: Any], let t = i["AXAnnouncementKey"] {
            note["announcement"] = plain(t, [:])
            note["priority"] = plain(i["AXPriorityKey"], [:])
        }
        notes.append(note)
    }
    AXObserverCreateWithInfoCallback(pid, callback, &observer)
    var failed: [String] = []
    for n in watched where AXObserverAddNotification(observer!, app, n as CFString, nil) != .success { failed.append(n) }
    CFRunLoopAddSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(observer!), .defaultMode)
    return ["trusted": AXIsProcessTrusted(), "unwatched": failed]
}

func answer(_ q: [String: Any]) -> [String: Any] {
    let e = (q["element"] as? Int).flatMap { elements.indices.contains($0) ? elements[$0] : nil }
    switch q["cmd"] as? String {
    case "attach": return attach(pid_t(q["pid"] as! Int))
    case "dump":
        var out = dump(q["limit"] as? Int ?? 5000)
        out["notes"] = notes
        notes = []
        return out
    case "perform":
        guard let e else { return ["error": "no element"] }
        return ["result": AXUIElementPerformAction(e, q["action"] as! CFString).rawValue]
    case "set":
        guard let e else { return ["error": "no element"] }
        var v: CFTypeRef = q["value"] as CFTypeRef
        if let r = q["range"] as? [Int] {
            var range = CFRange(location: r[0], length: r[1])
            v = AXValueCreate(.cfRange, &range)!
        }
        return ["result": AXUIElementSetAttributeValue(e, q["attr"] as! CFString, v).rawValue]
    case "read":  // a parameterised attribute, such as AXStringForRange
        guard let e else { return ["error": "no element"] }
        var p: CFTypeRef = (q["value"] ?? 0) as CFTypeRef
        if let r = q["range"] as? [Int] {
            var range = CFRange(location: r[0], length: r[1])
            p = AXValueCreate(.cfRange, &range)!
        }
        var v: CFTypeRef?
        let r = AXUIElementCopyParameterizedAttributeValue(e, q["attr"] as! CFString, p, &v)
        return ["result": r.rawValue, "value": plain(v, [:])]
    case "menu":  // choose a menu item by name, without showing the menu
        var todo = [copy(app, "AXMenuBar")].compactMap { $0 as! AXUIElement? }
        while let m = todo.popLast() {
            if copy(m, "AXTitle") as? String == q["title"] as? String, copy(m, "AXRole") as? String == "AXMenuItem" {
                return ["result": AXUIElementPerformAction(m, "AXPress" as CFString).rawValue]
            }
            todo += (copy(m, "AXChildren") as? [AXUIElement]) ?? []
        }
        return ["result": -1]
    case "hit":
        var hit: AXUIElement?
        let r = AXUIElementCopyElementAtPosition(app, Float(q["x"] as! Double), Float(q["y"] as! Double), &hit)
        return ["result": r.rawValue, "element": hit.flatMap(index) ?? -1]
    default: return ["error": "unknown command"]
    }
}

DispatchQueue.global().async {
    while let line = readLine() {
        let q = (try? JSONSerialization.jsonObject(with: Data(line.utf8))) as? [String: Any] ?? [:]
        DispatchQueue.main.sync {
            let data = try! JSONSerialization.data(withJSONObject: answer(q))
            print(String(data: data, encoding: .utf8)!)
        }
    }
    exit(0)
}
RunLoop.main.run()
