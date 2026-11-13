// keypress <keycode> [count=1] [gap_ms=150] [pid]   send key presses (needs the Accessibility permission)
// keypress --check                                    exit 0 if the Accessibility permission is granted, else 3
// keypress --visible <pid>                            exit 0 if the process has a visible window, else 4
import Foundation
import CoreGraphics
import ApplicationServices

let args = CommandLine.arguments
if args.count > 1 && args[1] == "--check" { exit(AXIsProcessTrusted() ? 0 : 3) }   // permission check only
if args.count > 2 && args[1] == "--visible" {
    // Exit 0: the app has a visible window on this desktop; 4: minimized / not on screen
    let target = Int(args[2]) ?? -1
    let list = (CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]]) ?? []
    for w in list {
        guard (w[kCGWindowOwnerPID as String] as? Int) == target, (w[kCGWindowLayer as String] as? Int) == 0,
              (w[kCGWindowAlpha as String] as? Double ?? 1) > 0,
              let b = w[kCGWindowBounds as String] as? [String: Double],
              (b["Width"] ?? 0) > 200, (b["Height"] ?? 0) > 150 else { continue }
        exit(0)
    }
    exit(4)
}
guard args.count > 1, let code = UInt16(args[1]) else {
    FileHandle.standardError.write("Usage: keypress <keycode> [count] [gap_ms] [pid]\n".data(using: .utf8)!)
    exit(1)
}
let count = args.count > 2 ? Int(args[2]) ?? 1 : 1
let gap = args.count > 3 ? Int(args[3]) ?? 150 : 150
let pid: pid_t? = args.count > 4 ? pid_t(args[4]) : nil
func post(_ e: CGEvent?) { if let p = pid { e?.postToPid(p) } else { e?.post(tap: .cghidEventTap) } }
if !AXIsProcessTrusted() {
    // also triggers the macOS permission dialog
    _ = AXIsProcessTrustedWithOptions([kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary)
    FileHandle.standardError.write("Accessibility permission missing\n".data(using: .utf8)!)
    exit(3)
}
let src = CGEventSource(stateID: .hidSystemState)
for i in 0..<count {
    post(CGEvent(keyboardEventSource: src, virtualKey: code, keyDown: true))
    usleep(UInt32.random(in: 40_000...90_000))
    post(CGEvent(keyboardEventSource: src, virtualKey: code, keyDown: false))
    if i < count - 1 { usleep(UInt32(gap) * 1000 + UInt32.random(in: 0...60_000)) }
}
