// Mini window: start/stop for fish.py, shows status and counters.
import Cocoa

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

final class Panel: NSObject, NSApplicationDelegate {
    var window: NSWindow!
    let dot = NSView()
    let statusLabel = label("Stopped", size: 13, weight: .medium, color: .secondaryLabelColor)
    let bigCount = label("0", size: 60, weight: .bold, rounded: true, mono: true)
    let bigCaption = label("CATCHES", size: 10, weight: .semibold, color: .tertiaryLabelColor)
    let timeoutTile = Tile(caption: "Timeouts", initial: "0")
    let timeTile = Tile(caption: "Runtime", initial: "00:00:00")
    let hintLabel = label("Do not minimize WoW", size: 10, color: .quaternaryLabelColor)
    let button = NSButton(title: "", target: nil, action: nil)
    let resetButton = NSButton(title: "", target: nil, action: nil)

    var proc: Process?
    var permTimer: Timer?
    var wantStart = false
    var catches = 0, timeouts = 0
    var startTime: Date?
    var accumulated: TimeInterval = 0   // runtime of earlier runs
    var pauseUntil: Date?
    var timer: Timer?
    var pending = ""

    func applicationDidFinishLaunching(_ n: Notification) {
        let mainMenu = NSMenu()
        let appItem = NSMenuItem()
        mainMenu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(NSMenuItem(title: "Quit Forever Fishing", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"))
        appItem.submenu = appMenu
        NSApp.mainMenu = mainMenu

        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 280, height: 304),
                          styleMask: [.titled, .closable, .miniaturizable, .fullSizeContentView],
                          backing: .buffered, defer: false)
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
        window.contentMinSize = NSSize(width: 280, height: 304)
        window.contentMaxSize = NSSize(width: 280, height: 304)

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

        for v in [dot, title, statusLabel, resetButton, bigCount, bigCaption, timeoutTile, timeTile, button, hintLabel] as [NSView] {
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
            resetButton.trailingAnchor.constraint(equalTo: fx.trailingAnchor, constant: -pad),
            resetButton.centerYAnchor.constraint(equalTo: dot.centerYAnchor),
            resetButton.widthAnchor.constraint(equalToConstant: 24), resetButton.heightAnchor.constraint(equalToConstant: 24),

            bigCount.topAnchor.constraint(equalTo: dot.bottomAnchor, constant: 8),
            bigCount.leadingAnchor.constraint(equalTo: fx.leadingAnchor, constant: pad - 2),
            bigCaption.topAnchor.constraint(equalTo: bigCount.bottomAnchor, constant: -6),
            bigCaption.leadingAnchor.constraint(equalTo: fx.leadingAnchor, constant: pad),

            timeoutTile.topAnchor.constraint(equalTo: bigCaption.bottomAnchor, constant: 14),
            timeoutTile.leadingAnchor.constraint(equalTo: fx.leadingAnchor, constant: pad),
            timeTile.topAnchor.constraint(equalTo: timeoutTile.topAnchor),
            timeTile.leadingAnchor.constraint(equalTo: timeoutTile.trailingAnchor, constant: 10),
            timeTile.trailingAnchor.constraint(equalTo: fx.trailingAnchor, constant: -pad),
            timeoutTile.widthAnchor.constraint(equalTo: timeTile.widthAnchor, multiplier: 0.8),

            button.topAnchor.constraint(equalTo: timeoutTile.bottomAnchor, constant: 18),
            button.leadingAnchor.constraint(equalTo: fx.leadingAnchor, constant: pad),
            button.trailingAnchor.constraint(equalTo: fx.trailingAnchor, constant: -pad),
            button.heightAnchor.constraint(equalToConstant: 40),

            hintLabel.centerXAnchor.constraint(equalTo: fx.centerXAnchor),
            hintLabel.topAnchor.constraint(equalTo: button.bottomAnchor, constant: 10),
        ])
        setMood(.idle, "Stopped")
        styleButton(running: false)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in self?.tick() }
        _ = requirePermission(forStart: false)   // check the permission right at app start
        if UserDefaults.standard.bool(forKey: "autostart") {
            UserDefaults.standard.set(false, forKey: "autostart")
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { [weak self] in self?.start() }
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ n: Notification) { stop() }

    var lastMood = Mood.idle
    func setMood(_ m: Mood, _ text: String) {
        lastMood = m
        dot.layer?.backgroundColor = m.color.cgColor
        statusLabel.stringValue = text
        statusLabel.toolTip = text          // full text on hover when it is truncated
        statusLabel.textColor = m == .idle ? .secondaryLabelColor : .labelColor
    }

    func styleButton(running: Bool) {
        let c: NSColor = running ? .systemRed : .systemGreen
        button.layer?.backgroundColor = c.withAlphaComponent(0.85).cgColor
        let p = NSMutableParagraphStyle(); p.alignment = .center
        button.attributedTitle = NSAttributedString(string: running ? "Stop" : "Start", attributes: [
            .font: NSFont.systemFont(ofSize: 14, weight: .semibold), .foregroundColor: NSColor.white, .paragraphStyle: p])
    }

    @objc func resetCounters() {
        catches = 0; timeouts = 0; accumulated = 0
        startTime = proc != nil ? Date() : nil     // if the loop is running, the runtime restarts from now
        timeTile.value.stringValue = "00:00:00"
        update()
    }

    @objc func toggle() { proc == nil ? start() : stop() }

    func start() {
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
                s.styleButton(running: false)
                if s.lastMood != .error { s.setMood(.idle, "Stopped") }
            }
        }
        do { try p.run() } catch { setMood(.error, "Error: \(error.localizedDescription)"); return }
        proc = p; startTime = Date()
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
            setMood(.bite, "Bite! Reeling in …")
        }
        else if l.hasPrefix("reeled in") { catches += 1; setMood(.caught, "Reeled in") }
        else if l.hasPrefix("Random pause:") {
            let secondsText = l.components(separatedBy: ":").dropFirst().joined(separator: ":").trimmingCharacters(in: .whitespaces)
            let seconds = Double(secondsText.replacingOccurrences(of: "s", with: "")) ?? 0
            pauseUntil = Date().addingTimeInterval(seconds)
            setMood(.pause, "Random pause · \(Int(ceil(seconds))) s")
        }
        else if l.hasPrefix("Timeout") { timeouts += 1; setMood(.waiting, "No bite – casting again") }
        else if l.hasPrefix("Audio ok") { setMood(.waiting, "Audio ok") }
        else if l.hasPrefix("Starting") || l.hasPrefix("Waiting for bite") { setMood(.waiting, "Waiting for bite …") }
        else if l.hasPrefix("ERROR") || l.contains("Traceback") {
            setMood(.error, "Stopped: " + (l.hasPrefix("ERROR: ") ? String(l.dropFirst(7)) : l))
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

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let delegate = Panel()
app.delegate = delegate
app.run()
