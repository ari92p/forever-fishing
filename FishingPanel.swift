// Mini window: start/stop for fish.py, shows status and counters.
import Cocoa
import UserNotifications

/// Project folder: stored in Resources/project_path when the app is built, otherwise the folder of the executable.
let here: String = {
    if let p = Bundle.main.path(forResource: "project_path", ofType: nil),
       let s = try? String(contentsOfFile: p, encoding: .utf8).trimmingCharacters(in: .whitespacesAndNewlines), !s.isEmpty { return s }
    return URL(fileURLWithPath: CommandLine.arguments[0]).resolvingSymlinksInPath().deletingLastPathComponent().path
}()

enum Mood {
    case idle, waiting, bite, caught, pause, error
    var color: NSColor {
        switch self {
        case .idle: return .systemGray
        case .waiting: return .systemBlue
        case .bite: return .systemOrange
        case .caught: return .systemGreen
        case .pause: return .systemPurple
        case .error: return .systemRed
        }
    }
}

func label(_ s: String, size: CGFloat, weight: NSFont.Weight = .regular, color: NSColor = .labelColor, rounded: Bool = false, mono: Bool = false) -> NSTextField {
    let t = NSTextField(labelWithString: s)
    var f = mono ? NSFont.monospacedDigitSystemFont(ofSize: size, weight: weight) : NSFont.systemFont(ofSize: size, weight: weight)
    if rounded, let d = f.fontDescriptor.withDesign(.rounded), let rf = NSFont(descriptor: d, size: size) { f = rf }
    t.font = f
    t.textColor = color
    t.lineBreakMode = .byTruncatingTail
    t.translatesAutoresizingMaskIntoConstraints = false
    return t
}

final class Tile: NSView {
    let value: NSTextField
    init(caption: String, initial: String) {
        value = label(initial, size: 17, weight: .semibold, rounded: true, mono: true)
        super.init(frame: .zero)
        wantsLayer = true
        layer?.cornerRadius = 12
        layer?.backgroundColor = NSColor.white.withAlphaComponent(0.07).cgColor
        translatesAutoresizingMaskIntoConstraints = false
        let cap = label(caption.uppercased(), size: 9.5, weight: .semibold, color: .tertiaryLabelColor)
        addSubview(cap); addSubview(value)
        NSLayoutConstraint.activate([
            cap.topAnchor.constraint(equalTo: topAnchor, constant: 10),
            cap.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 12),
            value.topAnchor.constraint(equalTo: cap.bottomAnchor, constant: 2),
            value.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 12),
            value.trailingAnchor.constraint(lessThanOrEqualTo: trailingAnchor, constant: -8),
            heightAnchor.constraint(equalToConstant: 54),
        ])
    }
    required init?(coder: NSCoder) { fatalError() }
}

import Carbon.HIToolbox

/// settings.json (shared with fish.py): the fishing key lives in the main window, the rest in the settings window.
let settingsPath = "\(here)/settings.json"
func readSettingsFile() -> [String: Any] {
    guard let d = try? Data(contentsOf: URL(fileURLWithPath: settingsPath)),
          let o = try? JSONSerialization.jsonObject(with: d) as? [String: Any] else { return [:] }
    return o
}
func writeSettingsFile(_ o: [String: Any]) {
    if let d = try? JSONSerialization.data(withJSONObject: o, options: [.prettyPrinted, .sortedKeys]) {
        try? d.write(to: URL(fileURLWithPath: settingsPath), options: .atomic)
    }
}

/// Display name of a key code: special keys by name, everything else as the current keyboard layout prints it.
func keyName(forCode code: Int) -> String {
    let special: [Int: String] = [36: "Return", 48: "Tab", 49: "Space", 51: "Delete", 71: "Clear", 76: "Enter",
        123: "←", 124: "→", 125: "↓", 126: "↑", 122: "F1", 120: "F2", 99: "F3", 118: "F4", 96: "F5", 97: "F6",
        98: "F7", 100: "F8", 101: "F9", 109: "F10", 103: "F11", 111: "F12"]
    if let n = special[code] { return n }
    if let src = TISCopyCurrentKeyboardLayoutInputSource()?.takeRetainedValue(),
       let ptr = TISGetInputSourceProperty(src, kTISPropertyUnicodeKeyLayoutData) {
        let data = unsafeBitCast(ptr, to: CFData.self)
        let layout = unsafeBitCast(CFDataGetBytePtr(data), to: UnsafePointer<UCKeyboardLayout>.self)
        var dead: UInt32 = 0, len = 0
        var chars = [UniChar](repeating: 0, count: 4)
        let r = UCKeyTranslate(layout, UInt16(code), UInt16(kUCKeyActionDisplay), 0, UInt32(LMGetKbdType()),
                               OptionBits(kUCKeyTranslateNoDeadKeysBit), &dead, 4, &len, &chars)
        if r == noErr, len > 0 { return String(utf16CodeUnits: chars, count: len).uppercased() }
    }
    return "Key \(code)"
}

/// Key display in the main window (no box): the key in big type, caption below, right-aligned.
/// A double-click on the key itself (not the whole area) starts picking a new key.
final class KeyTile: NSView {
    let caption = label("FISHING-KEY", size: 9.5, weight: .semibold, color: .tertiaryLabelColor)
    let value = label("#", size: 60, weight: .bold, rounded: true, mono: true)
    var onChange: (() -> Void)?
    var locked = false { didSet { alphaValue = locked ? 0.45 : 1 } }
    private(set) var capturing = false { didSet { refresh() } }

    init() {
        super.init(frame: .zero)
        translatesAutoresizingMaskIntoConstraints = false
        addSubview(caption); addSubview(value)
        caption.alignment = .right; value.alignment = .right
        value.maximumNumberOfLines = 2
        NSLayoutConstraint.activate([
            // vertical position comes from the Panel: baselines are tied to the catch counter, so the font size never moves anything
            value.trailingAnchor.constraint(equalTo: trailingAnchor),
            value.leadingAnchor.constraint(greaterThanOrEqualTo: leadingAnchor),
            caption.trailingAnchor.constraint(equalTo: trailingAnchor),
        ])
        refresh()
    }
    required init?(coder: NSCoder) { fatalError() }

    private func setFont(_ size: CGFloat, _ weight: NSFont.Weight) {
        var f = NSFont.systemFont(ofSize: size, weight: weight)
        if let d = f.fontDescriptor.withDesign(.rounded), let rf = NSFont(descriptor: d, size: size) { f = rf }
        value.font = f
    }
    func setKey(_ name: String) {
        value.stringValue = name
        setFont(name.count <= 1 ? 60 : name.count <= 5 ? 30 : 22, .bold)
    }
    func setCapturing(_ on: Bool) {
        capturing = on
        caption.stringValue = on ? "ESC: CANCEL" : "FISHING-KEY"
        if on { value.stringValue = "Press a key …"; setFont(14, .semibold) }
    }
    /// Only the key text reacts; everywhere else the click passes through.
    override func hitTest(_ p: NSPoint) -> NSView? {
        let local = convert(p, from: superview)
        return value.frame.contains(local) ? self : nil
    }
    override func mouseDown(with e: NSEvent) { if e.clickCount == 2 && !locked { onChange?() } }

    func refresh() {          // no box: the capture state is shown by the accent color
        let c: NSColor = capturing ? .systemBlue : .labelColor
        value.textColor = c
        caption.textColor = capturing ? .systemBlue : .tertiaryLabelColor
    }
}

final class Panel: NSObject, NSApplicationDelegate, NSWindowDelegate, UNUserNotificationCenterDelegate {
    var window: NSWindow!
    let dot = NSView()
    let statusLabel = label("Stopped", size: 13, weight: .medium, color: .secondaryLabelColor)
    let bigCount = label("0", size: 60, weight: .bold, rounded: true, mono: true)
    let bigCaption = label("CATCHES", size: 10, weight: .semibold, color: .tertiaryLabelColor)
    let timeoutTile = Tile(caption: "Timeouts", initial: "0")
    let timeTile = Tile(caption: "Runtime", initial: "00:00:00")
    let lastBiteLabel: NSTextField = { let l = label("No bite yet", size: 11, color: .tertiaryLabelColor); l.alignment = .center; return l }()
    let hintLabel = label("Do not minimize WoW", size: 10, color: .quaternaryLabelColor)
    var baseHint = "Do not minimize WoW"      // what the hint line shows when no note is flashing
    let button = NSButton(title: "", target: nil, action: nil)
    let resetButton = NSButton(title: "", target: nil, action: nil)
    let gearButton = NSButton(title: "", target: nil, action: nil)
    let keyTile = KeyTile()
    var keyCode = 42, keyMonitor: Any?
    let settings = SettingsController()

    var proc: Process?
    var permTimer: Timer?
    var wantStart = false
    var catches = 0, timeouts = 0
    var startTime: Date?
    var accumulated: TimeInterval = 0   // runtime of earlier runs
    var pauseUntil: Date?
    var timer: Timer?
    var pending = ""
    var soundsReady = false, soundProc: Process?, autostartPending = false
    var userStopped = false, stopNotified = false

    func applicationDidFinishLaunching(_ n: Notification) {
        let mainMenu = NSMenu()
        let appItem = NSMenuItem()
        mainMenu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(NSMenuItem(title: "Quit Forever Fishing", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"))
        appItem.submenu = appMenu
        NSApp.mainMenu = mainMenu

        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 280, height: 324),
                          styleMask: [.titled, .closable, .miniaturizable, .fullSizeContentView],
                          backing: .buffered, defer: false)
        window.delegate = self
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.isMovableByWindowBackground = true
        window.level = .normal
        window.appearance = NSAppearance(named: .darkAqua)
        window.center()

        let fx = NSVisualEffectView()
        fx.material = .hudWindow; fx.blendingMode = .behindWindow; fx.state = .active
        window.contentView = fx

        // A long status text must never stretch the window: let the label shrink and truncate instead.
        statusLabel.setContentCompressionResistancePriority(NSLayoutConstraint.Priority(1), for: .horizontal)
        statusLabel.setContentHuggingPriority(NSLayoutConstraint.Priority(1), for: .horizontal)
        window.contentMinSize = NSSize(width: 280, height: 324)
        window.contentMaxSize = NSSize(width: 280, height: 324)

        dot.wantsLayer = true; dot.layer?.cornerRadius = 5
        dot.translatesAutoresizingMaskIntoConstraints = false
        let title = label("Forever Fishing", size: 12, weight: .semibold, color: .secondaryLabelColor)

        button.isBordered = false; button.wantsLayer = true
        button.layer?.cornerRadius = 12
        button.translatesAutoresizingMaskIntoConstraints = false
        button.target = self; button.action = #selector(toggle)

        resetButton.isBordered = false
        resetButton.image = NSImage(systemSymbolName: "arrow.counterclockwise", accessibilityDescription: "Reset counters")
        resetButton.imagePosition = .imageOnly
        resetButton.contentTintColor = .secondaryLabelColor
        resetButton.toolTip = "Reset counters and runtime"
        resetButton.translatesAutoresizingMaskIntoConstraints = false
        resetButton.target = self; resetButton.action = #selector(resetCounters)

        gearButton.isBordered = false
        gearButton.image = NSImage(systemSymbolName: "gearshape", accessibilityDescription: "Settings")
        gearButton.imagePosition = .imageOnly
        gearButton.contentTintColor = .secondaryLabelColor
        gearButton.toolTip = "Settings"
        gearButton.translatesAutoresizingMaskIntoConstraints = false
        gearButton.target = self; gearButton.action = #selector(openSettings)
        settings.onSaved = { [weak self] in self?.flashHint("Settings saved – audio applies from the next cast") }

        for v in [dot, title, statusLabel, resetButton, gearButton, keyTile, bigCount, bigCaption, timeoutTile, timeTile, lastBiteLabel, button, hintLabel] as [NSView] {
            fx.addSubview(v)
        }
        let pad: CGFloat = 18
        NSLayoutConstraint.activate([
            title.topAnchor.constraint(equalTo: fx.topAnchor, constant: 10),
            title.centerXAnchor.constraint(equalTo: fx.centerXAnchor),

            dot.widthAnchor.constraint(equalToConstant: 10), dot.heightAnchor.constraint(equalToConstant: 10),
            dot.leadingAnchor.constraint(equalTo: fx.leadingAnchor, constant: pad),
            dot.topAnchor.constraint(equalTo: fx.topAnchor, constant: 44),
            statusLabel.centerYAnchor.constraint(equalTo: dot.centerYAnchor),
            statusLabel.leadingAnchor.constraint(equalTo: dot.trailingAnchor, constant: 8),
            statusLabel.trailingAnchor.constraint(equalTo: resetButton.leadingAnchor, constant: -8),
            gearButton.trailingAnchor.constraint(equalTo: fx.trailingAnchor, constant: -pad),
            gearButton.centerYAnchor.constraint(equalTo: dot.centerYAnchor),
            gearButton.widthAnchor.constraint(equalToConstant: 24), gearButton.heightAnchor.constraint(equalToConstant: 24),
            resetButton.trailingAnchor.constraint(equalTo: gearButton.leadingAnchor, constant: -4),
            resetButton.centerYAnchor.constraint(equalTo: dot.centerYAnchor),
            resetButton.widthAnchor.constraint(equalToConstant: 24), resetButton.heightAnchor.constraint(equalToConstant: 24),

            bigCount.topAnchor.constraint(equalTo: dot.bottomAnchor, constant: 8),
            bigCount.leadingAnchor.constraint(equalTo: fx.leadingAnchor, constant: pad - 2),
            keyTile.topAnchor.constraint(equalTo: bigCount.topAnchor),
            keyTile.bottomAnchor.constraint(equalTo: bigCaption.bottomAnchor),
            keyTile.value.lastBaselineAnchor.constraint(equalTo: bigCount.lastBaselineAnchor),
            keyTile.caption.lastBaselineAnchor.constraint(equalTo: bigCaption.lastBaselineAnchor),
            keyTile.trailingAnchor.constraint(equalTo: fx.trailingAnchor, constant: -pad),
            keyTile.widthAnchor.constraint(equalTo: timeTile.widthAnchor),
            bigCaption.topAnchor.constraint(equalTo: bigCount.bottomAnchor, constant: -6),
            bigCaption.leadingAnchor.constraint(equalTo: fx.leadingAnchor, constant: pad),

            timeoutTile.topAnchor.constraint(equalTo: bigCaption.bottomAnchor, constant: 14),
            timeoutTile.leadingAnchor.constraint(equalTo: fx.leadingAnchor, constant: pad),
            timeTile.topAnchor.constraint(equalTo: timeoutTile.topAnchor),
            timeTile.leadingAnchor.constraint(equalTo: timeoutTile.trailingAnchor, constant: 10),
            timeTile.trailingAnchor.constraint(equalTo: fx.trailingAnchor, constant: -pad),
            timeoutTile.widthAnchor.constraint(equalTo: timeTile.widthAnchor, multiplier: 0.8),

            lastBiteLabel.centerXAnchor.constraint(equalTo: fx.centerXAnchor),
            lastBiteLabel.topAnchor.constraint(equalTo: timeoutTile.bottomAnchor, constant: 12),
            lastBiteLabel.leadingAnchor.constraint(equalTo: fx.leadingAnchor, constant: pad),
            lastBiteLabel.trailingAnchor.constraint(equalTo: fx.trailingAnchor, constant: -pad),
            button.topAnchor.constraint(equalTo: lastBiteLabel.bottomAnchor, constant: 10),
            button.leadingAnchor.constraint(equalTo: fx.leadingAnchor, constant: pad),
            button.trailingAnchor.constraint(equalTo: fx.trailingAnchor, constant: -pad),
            button.heightAnchor.constraint(equalToConstant: 40),

            hintLabel.centerXAnchor.constraint(equalTo: fx.centerXAnchor),
            hintLabel.topAnchor.constraint(equalTo: button.bottomAnchor, constant: 10),
        ])
        keyCode = (readSettingsFile()["KEYCODE"] as? NSNumber)?.intValue ?? 42
        keyTile.setKey(keyName(forCode: keyCode))
        keyTile.onChange = { [weak self] in self?.startKeyCapture() }
        setMood(.idle, "Stopped")
        styleButton(running: false)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in self?.tick() }
        _ = requirePermission(forStart: false)   // check the permission right at app start
        if CommandLine.arguments.contains("--settings") { settings.show() }   // dev: open the settings window right away
        let nc = UNUserNotificationCenter.current()
        nc.delegate = self
        nc.requestAuthorization(options: [.alert, .sound]) { _, _ in }
        if UserDefaults.standard.bool(forKey: "autostart") {
            UserDefaults.standard.set(false, forKey: "autostart")
            autostartPending = true            // starts as soon as the sounds are there
        }
        checkSounds()
        settings.prefetchDefaults()
    }

    // MARK: Game sounds (the Start button waits until they are there)

    /// Runs sounds.py (downloads missing files, quick when everything is present). Start stays disabled until it succeeds.
    func checkSounds() {
        guard soundProc == nil else { return }
        soundsReady = false
        button.isEnabled = false
        styleButton(running: false, title: "Preparing …", color: .systemGray)
        setMood(.waiting, "Checking game sounds …")
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "\(here)/.venv/bin/python")
        p.arguments = ["-u", "\(here)/sounds.py"]
        p.currentDirectoryURL = URL(fileURLWithPath: here)
        let pipe = Pipe(); p.standardOutput = pipe; p.standardError = pipe
        var downloads = 0
        pipe.fileHandleForReading.readabilityHandler = { [weak self] h in
            let d = h.availableData
            guard !d.isEmpty, let s = String(data: d, encoding: .utf8) else { return }
            downloads += s.components(separatedBy: "\n").filter { $0.hasPrefix("Downloading") }.count
            let n = downloads
            DispatchQueue.main.async { self?.setMood(.waiting, "Downloading game sounds (\(n)) …") }
        }
        p.terminationHandler = { [weak self] proc in
            DispatchQueue.main.async {
                pipe.fileHandleForReading.readabilityHandler = nil
                guard let s = self else { return }
                s.soundProc = nil
                s.button.isEnabled = true
                if proc.terminationStatus == 0 {
                    s.soundsReady = true
                    s.styleButton(running: false)
                    s.setMood(.idle, "Stopped")
                    if s.autostartPending { s.autostartPending = false; s.start() }
                } else {
                    s.styleButton(running: false, title: "Retry download", color: .systemOrange)
                    s.setMood(.error, "Sound download failed – check your internet connection")
                }
            }
        }
        do { try p.run(); soundProc = p } catch {
            button.isEnabled = true
            styleButton(running: false, title: "Retry download", color: .systemOrange)
            setMood(.error, "Error: \(error.localizedDescription)")
        }
    }

    // MARK: Notifications

    func notify(_ title: String, _ body: String) {
        let c = UNMutableNotificationContent()
        c.title = title; c.body = body; c.sound = .default
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: UUID().uuidString, content: c, trigger: nil))
    }

    /// Also show the banner while the app is in front.
    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        completionHandler([.banner, .sound])
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }

    /// Losing focus (another window or app in front) cancels a running key capture.
    func windowDidResignKey(_ n: Notification) {
        if (n.object as? NSWindow) === window, keyMonitor != nil { stopKeyCapture() }
    }

    /// Closing the main window quits the app, including an open settings window.
    func windowWillClose(_ n: Notification) {
        if (n.object as? NSWindow) === window { settings.window?.close(); NSApp.terminate(nil) }
    }
    func applicationWillTerminate(_ n: Notification) { stop() }

    var lastMood = Mood.idle
    func setMood(_ m: Mood, _ text: String) {
        lastMood = m
        dot.layer?.backgroundColor = m.color.cgColor
        statusLabel.stringValue = text
        statusLabel.toolTip = text          // full text on hover when it is truncated
        statusLabel.textColor = m == .idle ? .secondaryLabelColor : .labelColor
    }

    func styleButton(running: Bool, title: String? = nil, color: NSColor? = nil) {
        let c: NSColor = color ?? (running ? .systemRed : .systemGreen)
        button.layer?.backgroundColor = c.withAlphaComponent(0.85).cgColor
        let p = NSMutableParagraphStyle(); p.alignment = .center
        button.attributedTitle = NSAttributedString(string: title ?? (running ? "Stop" : "Start"), attributes: [
            .font: NSFont.systemFont(ofSize: 14, weight: .semibold), .foregroundColor: NSColor.white, .paragraphStyle: p])
    }

    // MARK: Fishing key (tile in the main window)

    func startKeyCapture() {
        if proc != nil || keyMonitor != nil { return }
        keyTile.setCapturing(true)
        keyMonitor = NSEvent.addLocalMonitorForEvents(matching: [.keyDown, .leftMouseDown]) { [weak self] e in
            guard let self = self else { return e }
            if e.type == .leftMouseDown {                          // a click anywhere cancels the capture
                self.stopKeyCapture()
                return e
            }
            if e.keyCode != 53 {                                   // 53 = Esc: cancel, keep the old key
                self.keyCode = Int(e.keyCode)
                var o = readSettingsFile(); o["KEYCODE"] = self.keyCode; o.removeValue(forKey: "KEY_NAME")
                writeSettingsFile(o)
            }
            self.stopKeyCapture()
            return nil                                              // swallow the key
        }
    }

    func stopKeyCapture() {
        if let m = keyMonitor { NSEvent.removeMonitor(m); keyMonitor = nil }
        keyTile.setCapturing(false)
        keyTile.setKey(keyName(forCode: keyCode))
    }

    @objc func openSettings() { settings.show() }

    /// Shows a short note in the hint line below the button, then restores it.
    func flashHint(_ text: String) {
        hintLabel.stringValue = text
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) { [weak self] in self?.hintLabel.stringValue = self?.baseHint ?? "" }
    }

    /// "[10:15:02] BITE after 12.3s (loudness 62, level 0.045)" -> "Last bite: 12.3 s · loudness 62"
    func setLastBite(from l: String) {
        guard let r = l.range(of: "BITE after ") else { return }
        let rest = l[r.upperBound...]
        let secs = rest.prefix { $0 != "s" }
        var text = "Last bite: \(secs) s"
        if let a = rest.range(of: "loudness "), let n = rest[a.upperBound...].split(whereSeparator: { !$0.isNumber }).first { text += " · loudness \(n)" }
        lastBiteLabel.stringValue = text
    }

    func setBaseHint(_ text: String) { baseHint = text; hintLabel.stringValue = text; hintLabel.toolTip = text }

    /// "Loudness: 39" -> "Timeout: Loudness 39"
    func timeoutText(from l: String) -> String {
        "Timeout: " + l.replacingOccurrences(of: "Loudness:", with: "Loudness").trimmingCharacters(in: .whitespaces)
    }

    @objc func resetCounters() {
        catches = 0; timeouts = 0; accumulated = 0
        lastBiteLabel.stringValue = "No bite yet"
        startTime = proc != nil ? Date() : nil     // if the loop is running, the runtime restarts from now
        timeTile.value.stringValue = "00:00:00"
        update()
    }

    @objc func toggle() {
        if !soundsReady { checkSounds(); return }     // "Retry download"
        proc == nil ? start() : stop()
    }

    func start() {
        if !soundsReady { return }
        userStopped = false; stopNotified = false
        setBaseHint("Do not minimize WoW")
        if keyMonitor != nil { stopKeyCapture() }
        // Fail-safe: without the Accessibility permission key presses are silently dropped -> do not start at all
        if !requirePermission(forStart: true) { return }
        update()   // counters and runtime persist across stop/start
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "\(here)/.venv/bin/python")
        p.arguments = ["-u", "\(here)/fish.py"]
        p.currentDirectoryURL = URL(fileURLWithPath: here)
        let pipe = Pipe()
        p.standardOutput = pipe; p.standardError = pipe
        pipe.fileHandleForReading.readabilityHandler = { [weak self] h in
            let d = h.availableData
            guard !d.isEmpty, let s = String(data: d, encoding: .utf8) else { return }
            DispatchQueue.main.async { self?.consume(s) }
        }
        p.terminationHandler = { [weak self] _ in
            DispatchQueue.main.async {
                pipe.fileHandleForReading.readabilityHandler = nil
                guard let s = self else { return }
                s.proc = nil
                if let st = s.startTime { s.accumulated += Date().timeIntervalSince(st) }
                s.startTime = nil
                s.keyTile.locked = false;
                s.styleButton(running: false)
                if s.lastMood != .error {
                    s.setMood(.idle, "Stopped")
                    if !s.userStopped && !s.stopNotified { s.stopNotified = true; s.notify("Forever Fishing stopped", "The loop ended unexpectedly.") }
                }
            }
        }
        do { try p.run() } catch { setMood(.error, "Error: \(error.localizedDescription)"); return }
        proc = p; startTime = Date()
        keyTile.locked = true;
        styleButton(running: true)
        setMood(.waiting, "Starting …")
    }

    /// True if the Accessibility permission is granted. Otherwise macOS shows its own dialog ("Open System Settings" / "Don't Allow");
    /// System Settings only opens through that dialog's button, never from us. The permission is then polled every second.
    func requirePermission(forStart: Bool) -> Bool {
        if AXIsProcessTrusted() { return true }
        wantStart = wantStart || forStart
        let opts = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary
        _ = AXIsProcessTrustedWithOptions(opts)
        if permTimer == nil {
            permTimer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in self?.pollPermission() }
        }
        setMood(.bite, "Waiting for permission (Accessibility) …")
        return false
    }

    /// Polled every second: first in this app, then in a fresh process (no cached trust state).
    func pollPermission() {
        if AXIsProcessTrusted() { permissionGranted(relaunch: false); return }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "\(here)/keypress")
        p.arguments = ["--check"]
        do { try p.run() } catch { return }
        p.waitUntilExit()
        if p.terminationStatus == 0 { permissionGranted(relaunch: true) }
    }

    func permissionGranted(relaunch: Bool) {
        permTimer?.invalidate(); permTimer = nil
        if !relaunch {
            NSApp.activate(ignoringOtherApps: true)
            if wantStart { wantStart = false; start() } else { setMood(.idle, "Ready – permission granted") }
            return
        }
        // Permission granted, but this app instance only sees it after a restart: relaunch (and start if requested)
        UserDefaults.standard.set(wantStart, forKey: "autostart")
        let o = Process()
        o.executableURL = URL(fileURLWithPath: "/usr/bin/open")
        o.arguments = ["-n", Bundle.main.bundleURL.path]
        try? o.run()
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { NSApp.terminate(nil) }
    }

    func stop() {
        guard let p = proc else { return }
        userStopped = true
        kill(p.processIdentifier, SIGINT)
    }

    func consume(_ chunk: String) {
        pending += chunk
        while let r = pending.range(of: "\n") {
            let line = String(pending[..<r.lowerBound]); pending.removeSubrange(..<r.upperBound)
            handle(line.trimmingCharacters(in: .whitespaces))
        }
    }

    func handle(_ l: String) {
        if l.contains("Casting") { setMood(.waiting, "Casting …") }
        else if l.contains("BITE after") {
            setMood(.bite, "Looting …")
            setLastBite(from: l)
            setBaseHint("Do not minimize WoW")
        }
        else if l.hasPrefix("reeled in") { catches += 1 }   // counter only; the status stays on "Looting …" until the next cast
        else if l.hasPrefix("Random pause:") {
            let secondsText = l.components(separatedBy: ":").dropFirst().joined(separator: ":").trimmingCharacters(in: .whitespaces)
            let seconds = Double(secondsText.replacingOccurrences(of: "s", with: "")) ?? 0
            pauseUntil = Date().addingTimeInterval(seconds)
            setMood(.pause, "Random pause · \(Int(ceil(seconds))) s")
        }
        else if l.hasPrefix("Timeout") { timeouts += 1; setMood(.waiting, "No bite – casting again") }
        else if l.hasPrefix("Loudness:") { lastBiteLabel.stringValue = timeoutText(from: l) }
        else if l.hasPrefix("Audio ok") { setMood(.waiting, "Audio ok") }
        else if l.hasPrefix("Starting") || l.hasPrefix("Waiting for bite") { setMood(.waiting, "Waiting for bite …") }
        else if l.hasPrefix("ERROR") || l.contains("Traceback") {
            let reason = l.hasPrefix("ERROR: ") ? String(l.dropFirst(7)) : l
            setMood(.error, "Stopped: " + reason)
            if !stopNotified { stopNotified = true; notify("Forever Fishing stopped", reason) }
        }
        update()
    }

    func update() {
        bigCount.stringValue = "\(catches)"
        timeoutTile.value.stringValue = "\(timeouts)"
    }

    func tick() {
        guard let s = startTime, proc != nil else { return }
        let t = Int(accumulated + Date().timeIntervalSince(s))
        timeTile.value.stringValue = String(format: "%02d:%02d:%02d", t / 3600, (t / 60) % 60, t % 60)
        if lastMood == .pause, let until = pauseUntil {
            let remaining = max(0, Int(ceil(until.timeIntervalSinceNow)))
            if remaining > 0 { statusLabel.stringValue = "Random pause · \(remaining) s" }
            else { pauseUntil = nil; setMood(.waiting, "Waiting for next cast …") }
        }
    }
}

// MARK: - Settings window

enum SettingKind { case double, int, bool, range, rangeInt, slider }

struct Setting {
    let key: String, title: String, hint: String, kind: SettingKind
    var unit = "", min = 0.0, max = Double.infinity
}

/// Sections of the settings window. Keys match fish.py (SETTING_KEYS); the defaults come from `fish.py --defaults`.
let settingSections: [(String, [Setting])] = [
    ("Timing", [
        Setting(key: "REACT_DELAY", title: "Reaction time", hint: "After a bite. The check time of about 1.2 s counts towards it", kind: .range, unit: "s"),
        Setting(key: "LOOT_WAIT", title: "Loot wait", hint: "Wait after reeling in until the loot is done", kind: .range, unit: "s"),
        Setting(key: "RECAST_PAUSE", title: "Pause before next cast", hint: "Random pause between looting and the next cast", kind: .range, unit: "s"),
        Setting(key: "BITE_TIMEOUT", title: "Bite timeout", hint: "No bite within this time: cast again", kind: .double, unit: "s"),
        Setting(key: "RANDOM_PAUSE_EVERY", title: "Extra pause every", hint: "Extra pause after a random number of catches in this range", kind: .rangeInt, unit: "catches"),
        Setting(key: "RANDOM_PAUSE_SECONDS", title: "Extra pause length", hint: "Length of the extra pause", kind: .range, unit: "s"),
    ]),
    ("Audio", [
        Setting(key: "MIN_LOUDNESS", title: "Minimum loudness", hint: "A sound must be at least this loud (0 to 100) to count as a bite. Lower also catches quieter bites, but may react to other players' bites. After a timeout the main window shows how loud the loudest sound was. Applies from the next cast", kind: .slider, max: 100),
    ]),
    ("Safety", [
        Setting(key: "MAX_TIMEOUTS", title: "Max timeouts in a row", hint: "Then the run stops", kind: .int, min: 1),
        Setting(key: "MAX_IGNORED", title: "Max ignored sounds in a row", hint: "Too quiet / too short / wrong sound, then the run stops", kind: .int, min: 1),
        Setting(key: "NO_AUDIO_TIMEOUT", title: "No-audio timeout", hint: "No audio from WoW for this long: the run stops", kind: .double, unit: "s", min: 1),
        Setting(key: "ENV_CHECK_EVERY", title: "WoW check interval", hint: "How often to check that WoW runs and is visible", kind: .double, unit: "s", min: 0.5),
        Setting(key: "NOT_VISIBLE_LIMIT", title: "Max \"not visible\" checks", hint: "In a row, then the run stops", kind: .int, min: 1),
    ]),
    ("Debug", [
        Setting(key: "LOG_FILE", title: "Write log file", hint: "Saves the output of every run to fish.log in the project folder", kind: .bool),
        Setting(key: "DEBUG_SAMPLES", title: "Record samples", hint: "Records the whole run and every bite candidate into samples_run/", kind: .bool),
    ]),
]

final class FlippedView: NSView { override var isFlipped: Bool { true } }

/// Root of the settings window: takes the initial focus so that no text field starts in edit mode.
final class FocusRootView: NSView { override var acceptsFirstResponder: Bool { true } }

/// Cheap 1 px divider (NSBox separators are slow to scroll with dozens of rows).
final class Divider: NSView {
    init() {
        super.init(frame: .zero)
        wantsLayer = true
        translatesAutoresizingMaskIntoConstraints = false
        heightAnchor.constraint(equalToConstant: 1).isActive = true
    }
    required init?(coder: NSCoder) { fatalError() }
    override func updateLayer() { layer?.backgroundColor = NSColor.separatorColor.cgColor }
    override var wantsUpdateLayer: Bool { true }
}

final class SettingsController: NSObject {
    var window: NSWindow?
    var fields: [String: [NSTextField]] = [:]
    var switches: [String: NSSwitch] = [:]
    var sliders: [String: NSSlider] = [:]
    var sliderLabels: [String: NSTextField] = [:]
    var defaults: [String: Any] = [:]
    let message = label("", size: 12, color: .systemRed)
    var onSaved: (() -> Void)?

    /// At app start: loads the defaults in the background (python takes ~0.1 s) and prebuilds the window, so it opens instantly.
    func prefetchDefaults() {
        DispatchQueue.global(qos: .utility).async { [weak self] in
            guard let d = self?.loadDefaults() else { return }
            DispatchQueue.main.async {
                guard let s = self else { return }
                if s.defaults.isEmpty { s.defaults = d }
                if s.window == nil { s.build() }       // build the window while nobody waits; opening it is then instant
            }
        }
    }

    func show() {
        if defaults.isEmpty, let d = loadDefaults() { defaults = d }
        guard !defaults.isEmpty else {
            let a = NSAlert(); a.messageText = "Settings could not be loaded"
            a.informativeText = "Running fish.py --defaults failed. Is the Python environment (.venv) set up?"
            a.runModal(); return
        }
        if window == nil { build() } else { reloadValues() }     // reopening discards edits that were not saved
        window?.makeKeyAndOrderFront(nil)
        window?.makeFirstResponder(window?.contentView)           // no field starts in edit mode
        NSApp.activate(ignoringOtherApps: true)
    }

    /// Puts the saved values (or the defaults) back into the fields.
    func reloadValues() {
        let current = defaults.merging(savedValues()) { _, saved in saved }
        for (_, items) in settingSections {
            for s in items {
                if s.kind == .bool { switches[s.key]?.state = (current[s.key] as? Bool ?? false) ? .on : .off; continue }
                if s.kind == .slider { setSlider(s.key, num(current[s.key]) ?? 50); continue }
                for (tf, t) in zip(fields[s.key] ?? [], texts(for: s, from: current)) { tf.stringValue = t }
            }
        }
        setMessage("")
    }

    /// The defaults live in fish.py only (single source); fish.py prints them as JSON.
    func loadDefaults() -> [String: Any]? {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "\(here)/.venv/bin/python")
        p.arguments = ["\(here)/fish.py", "--defaults"]
        p.currentDirectoryURL = URL(fileURLWithPath: here)
        let pipe = Pipe(); p.standardOutput = pipe; p.standardError = FileHandle.nullDevice
        do { try p.run() } catch { return nil }
        let data = pipe.fileHandleForReading.readDataToEndOfFile(); p.waitUntilExit()
        guard let text = String(data: data, encoding: .utf8),
              let line = text.split(separator: "\n").last(where: { $0.hasPrefix("{") }),
              let obj = try? JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any] else { return nil }
        return obj
    }

    func savedValues() -> [String: Any] {
        guard let d = try? Data(contentsOf: URL(fileURLWithPath: settingsPath)),
              let o = try? JSONSerialization.jsonObject(with: d) as? [String: Any] else { return [:] }
        return o
    }

    func setSlider(_ key: String, _ v: Double) {
        sliders[key]?.doubleValue = v
        sliderLabels[key]?.stringValue = String(Int(v.rounded()))
    }

    func fmt(_ v: Double) -> String { v == v.rounded() && abs(v) < 1e9 ? String(Int(v)) : String(v) }
    func num(_ v: Any?) -> Double? { (v as? NSNumber)?.doubleValue }

    func texts(for s: Setting, from values: [String: Any]) -> [String] {
        switch s.kind {
        case .range, .rangeInt:
            let a = (values[s.key] as? [Any]) ?? []
            return a.count == 2 ? a.map { fmt(num($0) ?? 0) } : ["", ""]
        default: return [fmt(num(values[s.key]) ?? 0)]
        }
    }

    func build() {
        fields = [:]; switches = [:]; sliders = [:]; sliderLabels = [:]
        let current = defaults.merging(savedValues()) { _, saved in saved }

        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 580, height: 700),
                         styleMask: [.titled, .closable], backing: .buffered, defer: false)
        w.title = "Settings"
        w.appearance = NSAppearance(named: .darkAqua)
        w.isReleasedWhenClosed = false
        window = w
        let root = FocusRootView(); w.contentView = root
        w.initialFirstResponder = root

        // Scrollable list of sections
        let scroll = NSScrollView()
        scroll.hasVerticalScroller = true; scroll.drawsBackground = false; scroll.borderType = .noBorder
        scroll.translatesAutoresizingMaskIntoConstraints = false
        let doc = FlippedView(); doc.translatesAutoresizingMaskIntoConstraints = false
        let stack = NSStackView(); stack.orientation = .vertical; stack.alignment = .leading; stack.spacing = 0
        stack.translatesAutoresizingMaskIntoConstraints = false
        doc.addSubview(stack)
        scroll.documentView = doc
        NSLayoutConstraint.activate([
            doc.topAnchor.constraint(equalTo: scroll.contentView.topAnchor),
            doc.leadingAnchor.constraint(equalTo: scroll.contentView.leadingAnchor),
            doc.trailingAnchor.constraint(equalTo: scroll.contentView.trailingAnchor),
            stack.topAnchor.constraint(equalTo: doc.topAnchor, constant: 8),
            stack.bottomAnchor.constraint(equalTo: doc.bottomAnchor, constant: -16),
            stack.leadingAnchor.constraint(equalTo: doc.leadingAnchor, constant: 24),
            stack.trailingAnchor.constraint(equalTo: doc.trailingAnchor, constant: -24),
        ])
        for (name, items) in settingSections {
            let header = label(name.uppercased(), size: 11, weight: .semibold, color: .secondaryLabelColor)
            stack.addArrangedSubview(header)
            stack.setCustomSpacing(8, after: header)
            for (i, s) in items.enumerated() {
                let r = row(s, current: current)
                stack.addArrangedSubview(r)
                r.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
                if i < items.count - 1 {
                    let sep = Divider()
                    stack.addArrangedSubview(sep)
                    sep.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
                }
            }
            if let last = stack.arrangedSubviews.last { stack.setCustomSpacing(26, after: last) }
        }

        // Bottom bar
        let bar = NSView(); bar.translatesAutoresizingMaskIntoConstraints = false
        let line = Divider()
        let defaultsBtn = NSButton(title: "Restore defaults", target: self, action: #selector(restoreDefaults))
        let cancel = NSButton(title: "Cancel", target: self, action: #selector(cancelTapped))
        cancel.keyEquivalent = "\u{1b}"
        let save = NSButton(title: "Save", target: self, action: #selector(saveTapped))
        save.keyEquivalent = "\r"; save.bezelStyle = .rounded
        message.lineBreakMode = .byTruncatingTail
        for v in [defaultsBtn, cancel, save, message, line] as [NSView] {
            v.translatesAutoresizingMaskIntoConstraints = false; bar.addSubview(v)
        }
        root.addSubview(scroll); root.addSubview(bar)
        NSLayoutConstraint.activate([
            bar.leadingAnchor.constraint(equalTo: root.leadingAnchor), bar.trailingAnchor.constraint(equalTo: root.trailingAnchor),
            bar.bottomAnchor.constraint(equalTo: root.bottomAnchor), bar.heightAnchor.constraint(equalToConstant: 72),
            line.topAnchor.constraint(equalTo: bar.topAnchor),
            line.leadingAnchor.constraint(equalTo: bar.leadingAnchor), line.trailingAnchor.constraint(equalTo: bar.trailingAnchor),
            message.topAnchor.constraint(equalTo: bar.topAnchor, constant: 12),
            message.leadingAnchor.constraint(equalTo: bar.leadingAnchor, constant: 24),
            message.trailingAnchor.constraint(equalTo: bar.trailingAnchor, constant: -24),
            defaultsBtn.leadingAnchor.constraint(equalTo: bar.leadingAnchor, constant: 24),
            defaultsBtn.bottomAnchor.constraint(equalTo: bar.bottomAnchor, constant: -16),
            save.trailingAnchor.constraint(equalTo: bar.trailingAnchor, constant: -24),
            save.centerYAnchor.constraint(equalTo: defaultsBtn.centerYAnchor), save.widthAnchor.constraint(equalToConstant: 84),
            cancel.trailingAnchor.constraint(equalTo: save.leadingAnchor, constant: -8),
            cancel.centerYAnchor.constraint(equalTo: defaultsBtn.centerYAnchor), cancel.widthAnchor.constraint(equalToConstant: 84),
            scroll.topAnchor.constraint(equalTo: root.topAnchor),
            scroll.leadingAnchor.constraint(equalTo: root.leadingAnchor), scroll.trailingAnchor.constraint(equalTo: root.trailingAnchor),
            scroll.bottomAnchor.constraint(equalTo: bar.topAnchor),
        ])
        w.center()
    }

    func row(_ s: Setting, current: [String: Any]) -> NSView {
        let title = label(s.title, size: 13, weight: .medium)
        let unitNames = ["s": "seconds", "catches": "catches"]
        let unitSuffix = s.unit.isEmpty ? "" : " (\(unitNames[s.unit] ?? s.unit))"
        let hint = label(s.hint + unitSuffix, size: 11, color: .secondaryLabelColor)
        hint.lineBreakMode = .byWordWrapping; hint.maximumNumberOfLines = s.kind == .slider ? 4 : 2
        hint.preferredMaxLayoutWidth = 366
        let text = NSStackView(views: [title, hint]); text.orientation = .vertical; text.alignment = .leading; text.spacing = 2
        text.setContentHuggingPriority(NSLayoutConstraint.Priority(1), for: .horizontal)
        text.setContentCompressionResistancePriority(NSLayoutConstraint.Priority(250), for: .horizontal)

        let right = NSStackView(); right.orientation = .horizontal; right.spacing = 6; right.alignment = .centerY; right.distribution = .fill
        if s.kind == .bool {
            let sw = NSSwitch(); sw.state = (current[s.key] as? Bool ?? false) ? .on : .off
            switches[s.key] = sw
            right.addArrangedSubview(sw)
        } else if s.kind == .slider {
            let sl = NSSlider(value: 50, minValue: 0, maxValue: 100, target: self, action: #selector(sliderMoved(_:)))
            sl.identifier = NSUserInterfaceItemIdentifier(s.key)
            sl.translatesAutoresizingMaskIntoConstraints = false
            sl.widthAnchor.constraint(greaterThanOrEqualToConstant: 90).isActive = true
            let val = label("", size: 13, weight: .medium)
            val.alignment = .right
            val.translatesAutoresizingMaskIntoConstraints = false
            val.widthAnchor.constraint(equalToConstant: 28).isActive = true
            sliders[s.key] = sl; sliderLabels[s.key] = val
            setSlider(s.key, num(current[s.key]) ?? 50)
            right.addArrangedSubview(sl); right.addArrangedSubview(val)
        } else {
            var fs: [NSTextField] = []
            for (i, t) in texts(for: s, from: current).enumerated() {
                let tf = NSTextField(string: t)
                tf.alignment = .right; tf.font = NSFont.monospacedDigitSystemFont(ofSize: 13, weight: .regular)
                tf.translatesAutoresizingMaskIntoConstraints = false
                tf.widthAnchor.constraint(equalToConstant: 64).isActive = true
                if i == 1 { right.addArrangedSubview(label("–", size: 13, color: .secondaryLabelColor)) }
                right.addArrangedSubview(tf); fs.append(tf)
            }
            fields[s.key] = fs
        }
        // Fixed-width, right-aligned column so all fields line up across rows
        let spacer = NSView(); spacer.translatesAutoresizingMaskIntoConstraints = false
        spacer.setContentHuggingPriority(NSLayoutConstraint.Priority(1), for: .horizontal)
        right.insertArrangedSubview(spacer, at: 0)
        right.translatesAutoresizingMaskIntoConstraints = false
        right.widthAnchor.constraint(equalToConstant: 150).isActive = true
        right.setContentHuggingPriority(NSLayoutConstraint.Priority(1000), for: .horizontal)
        right.setContentCompressionResistancePriority(NSLayoutConstraint.Priority(1000), for: .horizontal)

        let r = NSStackView(views: [text, right]); r.orientation = .horizontal; r.alignment = .centerY; r.spacing = 12
        r.distribution = .fill      // the text stretches, so the input column always sits at the right edge
        r.edgeInsets = NSEdgeInsets(top: 9, left: 0, bottom: 9, right: 0)
        r.translatesAutoresizingMaskIntoConstraints = false
        return r
    }

    func setMessage(_ s: String, ok: Bool = false) {
        message.stringValue = s
        message.textColor = ok ? .secondaryLabelColor : .systemRed
    }

    @objc func restoreDefaults() {
        for (_, items) in settingSections {
            for s in items {
                if s.kind == .bool { switches[s.key]?.state = (defaults[s.key] as? Bool ?? false) ? .on : .off; continue }
                if s.kind == .slider { setSlider(s.key, num(defaults[s.key]) ?? 50); continue }
                for (tf, t) in zip(fields[s.key] ?? [], texts(for: s, from: defaults)) { tf.stringValue = t }
            }
        }
        setMessage("Defaults loaded. Press Save to apply them.", ok: true)
    }

    @objc func sliderMoved(_ sender: NSSlider) {
        if let k = sender.identifier?.rawValue { setSlider(k, sender.doubleValue) }
    }

    @objc func cancelTapped() { window?.close() }

    /// Validates every field; on error shows a message and puts the cursor in the field.
    @objc func saveTapped() {
        var out = savedValues()          // keeps values this window does not show (the fishing key)
        for (_, items) in settingSections {
            for s in items {
                if s.kind == .bool { out[s.key] = switches[s.key]?.state == .on; continue }
                if s.kind == .slider { out[s.key] = Int((sliders[s.key]?.doubleValue ?? 50).rounded()); continue }
                let fs = fields[s.key] ?? []
                var vals: [Double] = []
                for tf in fs {
                    let t = tf.stringValue.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: ",", with: ".")
                    guard let v = Double(t), v.isFinite else { return fail("\(s.title): \"\(tf.stringValue)\" is not a number", tf) }
                    if (s.kind == .int || s.kind == .rangeInt), v != v.rounded() { return fail("\(s.title): whole numbers only", tf) }
                    if v < s.min { return fail("\(s.title): must be at least \(fmt(s.min))", tf) }
                    if v > s.max { return fail("\(s.title): must be at most \(fmt(s.max))", tf) }
                    vals.append(v)
                }
                switch s.kind {
                case .range, .rangeInt:
                    if vals[0] > vals[1] { return fail("\(s.title): the first value must not be larger than the second", fs[0]) }
                    out[s.key] = s.kind == .rangeInt ? vals.map { Int($0) } as [Int] : vals as [Double]
                case .int: out[s.key] = Int(vals[0])
                default: out[s.key] = vals[0]
                }
            }
        }
        for k in ["SENSITIVITY", "BITE_RMS", "BITE_WINDOW", "CONFIRM_RMS", "CONFIRM_SECONDS", "SUSTAIN_FROM", "SUSTAIN_TO", "SUSTAIN_RMS",
                  "SPECTRAL_CHECK", "SPECTRAL_MIN"] { out.removeValue(forKey: k) }    // old detection settings, now internal
        do {
            let data = try JSONSerialization.data(withJSONObject: out, options: [.prettyPrinted, .sortedKeys])
            try data.write(to: URL(fileURLWithPath: settingsPath), options: .atomic)
        } catch { return fail("Could not save: \(error.localizedDescription)", nil) }
        window?.close()
        onSaved?()
    }

    func fail(_ text: String, _ tf: NSTextField?) {
        setMessage(text)
        if let tf = tf { window?.makeFirstResponder(tf) }
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let delegate = Panel()
app.delegate = delegate
app.run()
