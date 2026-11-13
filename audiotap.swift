// audiotap: taps the audio of one process via a Core Audio process tap
// and writes raw Float32 mono samples to stdout.
// Usage: audiotap <PID>
import Foundation
import CoreAudio
import AudioToolbox

func fail(_ m: String) -> Never {
    FileHandle.standardError.write((m + "\n").data(using: .utf8)!)
    exit(1)
}

guard CommandLine.arguments.count > 1, var pid = pid_t(CommandLine.arguments[1]) else { fail("Usage: audiotap <PID>") }

var addr = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyTranslatePIDToProcessObject,
                                      mScope: kAudioObjectPropertyScopeGlobal,
                                      mElement: kAudioObjectPropertyElementMain)
var procObj = AudioObjectID(kAudioObjectUnknown)
var size = UInt32(MemoryLayout<AudioObjectID>.size)
var st = AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &addr,
                                    UInt32(MemoryLayout<pid_t>.size), &pid, &size, &procObj)
if st != noErr || procObj == kAudioObjectUnknown { fail("Process \(pid) has no audio object (st=\(st)). Is WoW running and playing sound?") }

let desc = CATapDescription(monoMixdownOfProcesses: [procObj])
desc.uuid = UUID()
desc.muteBehavior = .unmuted
var tapID = AudioObjectID(kAudioObjectUnknown)
st = AudioHardwareCreateProcessTap(desc, &tapID)
if st != noErr { fail("CreateProcessTap failed: \(st)") }

let aggUID = UUID().uuidString
let dict: [String: Any] = [
    kAudioAggregateDeviceNameKey: "fishing-tap",
    kAudioAggregateDeviceUIDKey: aggUID,
    kAudioAggregateDeviceIsPrivateKey: true,
    kAudioAggregateDeviceTapAutoStartKey: true,
    kAudioAggregateDeviceTapListKey: [[
        kAudioSubTapUIDKey: desc.uuid.uuidString,
        kAudioSubTapDriftCompensationKey: true,
    ]],
]
var aggID = AudioObjectID(kAudioObjectUnknown)
st = AudioHardwareCreateAggregateDevice(dict as CFDictionary, &aggID)
if st != noErr { fail("CreateAggregateDevice failed: \(st)") }

// Query the tap format
var fmtAddr = AudioObjectPropertyAddress(mSelector: kAudioTapPropertyFormat,
                                         mScope: kAudioObjectPropertyScopeGlobal,
                                         mElement: kAudioObjectPropertyElementMain)
var asbd = AudioStreamBasicDescription()
var asbdSize = UInt32(MemoryLayout<AudioStreamBasicDescription>.size)
st = AudioObjectGetPropertyData(tapID, &fmtAddr, 0, nil, &asbdSize, &asbd)
if st != noErr { fail("Cannot read tap format: \(st)") }
FileHandle.standardError.write("Tap format: \(asbd.mSampleRate) Hz, \(asbd.mChannelsPerFrame) ch, \(asbd.mBitsPerChannel) bit\n".data(using: .utf8)!)
let ch = Int(max(asbd.mChannelsPerFrame, 1))

var procID: AudioDeviceIOProcID?
st = AudioDeviceCreateIOProcIDWithBlock(&procID, aggID, nil) { _, inData, _, _, _ in
    let abl = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: inData))
    guard let b = abl.first, let p = b.mData else { return }
    let frames = Int(b.mDataByteSize) / (4 * ch)
    let f = p.assumingMemoryBound(to: Float.self)
    var mono = [Float](repeating: 0, count: frames)
    for i in 0..<frames {
        var s: Float = 0
        for c in 0..<ch { s += f[i * ch + c] }
        mono[i] = s / Float(ch)
    }
    mono.withUnsafeBytes { FileHandle.standardOutput.write(Data($0)) }
}
if st != noErr { fail("IOProc failed: \(st)") }
st = AudioDeviceStart(aggID, procID)
if st != noErr { fail("Start failed: \(st)") }
FileHandle.standardError.write("running (\(asbd.mSampleRate) Hz mono)\n".data(using: .utf8)!)
RunLoop.main.run()
