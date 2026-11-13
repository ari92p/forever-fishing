// Builds the app icon from assets/icon_source.png: rounded macOS square with the image.
// Usage: make_icon <source image> <output.png> [pixels=1024]
import Cocoa

let args = CommandLine.arguments
guard args.count > 2, let src = NSImage(contentsOfFile: args[1]) else { print("Usage: make_icon <source> <output.png> [pixels]"); exit(1) }
let px = args.count > 3 ? Int(args[3]) ?? 1024 : 1024
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
                           hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
let gc = NSGraphicsContext(bitmapImageRep: rep)!
NSGraphicsContext.current = gc
gc.imageInterpolation = .high
let s = CGFloat(px) / 1024
let body = NSRect(x: 100 * s, y: 100 * s, width: 824 * s, height: 824 * s)
let path = NSBezierPath(roundedRect: body, xRadius: 185 * s, yRadius: 185 * s)
let ctx = gc.cgContext
ctx.saveGState()
ctx.setShadow(offset: CGSize(width: 0, height: -10 * s), blur: 24 * s, color: CGColor(gray: 0, alpha: 0.35))
NSColor.black.setFill(); path.fill()
ctx.restoreGState()
path.addClip()
src.draw(in: body, from: .zero, operation: .sourceOver, fraction: 1)
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: args[2]))
