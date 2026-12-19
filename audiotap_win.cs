// audiotap_win: captures the audio of one process (and its child processes) through the WASAPI process loopback
// (Windows 10 build 20348 / Windows 11 or newer) and writes raw Float32 mono samples at 48 kHz to stdout.
// Same contract as the macOS helper audiotap: `audiotap_win <PID> [<parent PID>]`; with a parent PID it ends when that process is gone. While the process is silent Windows delivers no
// packets, so zeros are written to keep the stream running at real time (fish.py aborts when no data arrives).
// Build (needs no SDK, csc.exe ships with Windows): see build_win.bat
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

static class AudioTap
{
    const int SampleRate = 48000;
    const int Channels = 2;

    [ComImport, Guid("94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IAgileObject { }

    [ComImport, Guid("72A22D78-CDE4-431D-B8CC-843A71199B6D"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IActivateAudioInterfaceAsyncOperation
    {
        [PreserveSig] int GetActivateResult(out int activateResult, [MarshalAs(UnmanagedType.IUnknown)] out object activatedInterface);
    }

    [ComImport, Guid("41D949AB-9862-444A-80F6-C261334DA5EB"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IActivateAudioInterfaceCompletionHandler
    {
        [PreserveSig] int ActivateCompleted(IActivateAudioInterfaceAsyncOperation operation);
    }

    [ComImport, Guid("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IAudioClient
    {
        [PreserveSig] int Initialize(int shareMode, uint streamFlags, long bufferDuration, long periodicity, IntPtr format, IntPtr sessionGuid);
        [PreserveSig] int GetBufferSize(out uint frames);
        [PreserveSig] int GetStreamLatency(out long latency);
        [PreserveSig] int GetCurrentPadding(out uint padding);
        [PreserveSig] int IsFormatSupported(int shareMode, IntPtr format, out IntPtr closest);
        [PreserveSig] int GetMixFormat(out IntPtr format);
        [PreserveSig] int GetDevicePeriod(out long defaultPeriod, out long minimumPeriod);
        [PreserveSig] int Start();
        [PreserveSig] int Stop();
        [PreserveSig] int Reset();
        [PreserveSig] int SetEventHandle(IntPtr eventHandle);
        [PreserveSig] int GetService(ref Guid riid, [MarshalAs(UnmanagedType.IUnknown)] out object service);
    }

    [ComImport, Guid("C8ADBD64-E71E-48A0-A4DE-185C395CD317"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IAudioCaptureClient
    {
        [PreserveSig] int GetBuffer(out IntPtr data, out uint frames, out uint flags, out ulong devicePosition, out ulong qpcPosition);
        [PreserveSig] int ReleaseBuffer(uint frames);
        [PreserveSig] int GetNextPacketSize(out uint frames);
    }

    class Handler : IActivateAudioInterfaceCompletionHandler, IAgileObject
    {
        public readonly ManualResetEvent Done = new ManualResetEvent(false);
        public int Result;
        public object Interface;
        public int ActivateCompleted(IActivateAudioInterfaceAsyncOperation op)
        {
            int hr = op.GetActivateResult(out Result, out Interface);
            if (hr != 0) Result = hr;
            Done.Set();
            return 0;
        }
    }

    [DllImport("Mmdevapi.dll", ExactSpelling = true, PreserveSig = false)]
    static extern void ActivateAudioInterfaceAsync(
        [MarshalAs(UnmanagedType.LPWStr)] string deviceInterfacePath,
        [MarshalAs(UnmanagedType.LPStruct)] Guid riid,
        IntPtr activationParams,
        IActivateAudioInterfaceCompletionHandler completionHandler,
        out IActivateAudioInterfaceAsyncOperation activationOperation);

    [DllImport("kernel32.dll")] static extern IntPtr CreateEvent(IntPtr attrs, bool manualReset, bool initialState, string name);
    [DllImport("kernel32.dll")] static extern uint WaitForSingleObject(IntPtr handle, uint ms);

    static void Fail(string msg)
    {
        Console.Error.WriteLine(msg);
        Environment.Exit(1);
    }

    [MTAThread]
    static int Main(string[] args)
    {
        int pid;
        if (args.Length < 1 || !int.TryParse(args[0], out pid)) { Fail("Usage: audiotap_win <PID>"); return 1; }

        // PROPVARIANT (VT_BLOB) -> AUDIOCLIENT_ACTIVATION_PARAMS { type = PROCESS_LOOPBACK (1), pid, mode = INCLUDE_TARGET_PROCESS_TREE (0) }
        IntPtr ap = Marshal.AllocHGlobal(12);
        Marshal.WriteInt32(ap, 0, 1);
        Marshal.WriteInt32(ap, 4, pid);
        Marshal.WriteInt32(ap, 8, 0);
        int pvSize = IntPtr.Size == 8 ? 24 : 16;
        IntPtr pv = Marshal.AllocHGlobal(pvSize);
        for (int i = 0; i < pvSize; i++) Marshal.WriteByte(pv, i, 0);
        Marshal.WriteInt16(pv, 0, 65);                 // VT_BLOB
        Marshal.WriteInt32(pv, 8, 12);                 // cbSize
        Marshal.WriteIntPtr(pv, IntPtr.Size == 8 ? 16 : 12, ap);

        Handler handler = new Handler();
        IActivateAudioInterfaceAsyncOperation op;
        try
        {
            ActivateAudioInterfaceAsync("VAD\\Process_Loopback", new Guid("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2"), pv, handler, out op);
        }
        catch (Exception e)
        {
            Fail("Process loopback is not available (needs Windows 10 build 20348 or newer / Windows 11): " + e.Message);
            return 1;
        }
        if (!handler.Done.WaitOne(10000)) { Fail("Timeout while activating the audio capture"); return 1; }
        if (handler.Result != 0) { Fail("Activating the audio capture failed: 0x" + handler.Result.ToString("X8") + " (is process " + pid + " running?)"); return 1; }
        IAudioClient client = (IAudioClient)handler.Interface;

        // 48 kHz stereo float; Windows converts whatever the process plays
        IntPtr fmt = Marshal.AllocHGlobal(18);
        Marshal.WriteInt16(fmt, 0, 3);                         // WAVE_FORMAT_IEEE_FLOAT
        Marshal.WriteInt16(fmt, 2, (short)Channels);
        Marshal.WriteInt32(fmt, 4, SampleRate);
        Marshal.WriteInt32(fmt, 8, SampleRate * Channels * 4);
        Marshal.WriteInt16(fmt, 12, (short)(Channels * 4));
        Marshal.WriteInt16(fmt, 14, 32);
        Marshal.WriteInt16(fmt, 16, 0);
        // LOOPBACK | EVENTCALLBACK | AUTOCONVERTPCM | SRC_DEFAULT_QUALITY (NOPERSIST is rejected by process loopback)
        uint flags = 0x00020000u | 0x00040000u | 0x80000000u | 0x08000000u;
        int hr = client.Initialize(0, flags, 200000, 0, fmt, IntPtr.Zero);
        if (hr != 0) { Fail("IAudioClient.Initialize failed: 0x" + hr.ToString("X8")); return 1; }

        IntPtr evt = CreateEvent(IntPtr.Zero, false, false, null);
        hr = client.SetEventHandle(evt);
        if (hr != 0) { Fail("SetEventHandle failed: 0x" + hr.ToString("X8")); return 1; }
        Guid capIid = new Guid("C8ADBD64-E71E-48A0-A4DE-185C395CD317");
        object svc;
        hr = client.GetService(ref capIid, out svc);
        if (hr != 0) { Fail("GetService failed: 0x" + hr.ToString("X8")); return 1; }
        IAudioCaptureClient cap = (IAudioCaptureClient)svc;
        hr = client.Start();
        if (hr != 0) { Fail("Start failed: 0x" + hr.ToString("X8")); return 1; }
        Console.Error.WriteLine("running (" + SampleRate + " Hz mono, process " + pid + ")");

        Process parent = null;
        int parentPid;
        if (args.Length > 1 && int.TryParse(args[1], out parentPid))
        {
            try { parent = Process.GetProcessById(parentPid); } catch (ArgumentException) { return 0; }
        }
        long lastParentCheck = 0;
        Stream stdout = Console.OpenStandardOutput();
        Stopwatch clock = Stopwatch.StartNew();
        long written = 0;                                      // frames written so far
        byte[] pcm = new byte[0];

        while (true)
        {
            WaitForSingleObject(evt, 20);
            if (parent != null && clock.ElapsedMilliseconds - lastParentCheck > 1000)
            {
                lastParentCheck = clock.ElapsedMilliseconds;
                if (parent.HasExited) return 0;
            }
            bool gotData = false;
            while (true)
            {
                uint next;
                if (cap.GetNextPacketSize(out next) != 0 || next == 0) break;
                IntPtr data; uint frames, bflags; ulong dp, qp;
                if (cap.GetBuffer(out data, out frames, out bflags, out dp, out qp) != 0) break;
                int n = (int)frames;
                if (pcm.Length < n * 4) pcm = new byte[n * 4];
                float[] st = new float[n * Channels];
                if ((bflags & 2) != 0)                          // AUDCLNT_BUFFERFLAGS_SILENT
                {
                    Array.Clear(pcm, 0, n * 4);
                }
                else
                {
                    Marshal.Copy(data, st, 0, n * Channels);
                    for (int i = 0; i < n; i++)
                    {
                        float m = (st[i * 2] + st[i * 2 + 1]) * 0.5f;
                        Buffer.BlockCopy(BitConverter.GetBytes(m), 0, pcm, i * 4, 4);
                    }
                }
                cap.ReleaseBuffer(frames);
                try { stdout.Write(pcm, 0, n * 4); stdout.Flush(); } catch (IOException) { return 0; }
                written += n;
                gotData = true;
            }
            // silence: no packets arrive, so fill up with zeros to real time
            long due = (long)(clock.Elapsed.TotalSeconds * SampleRate);
            if (!gotData && due - written >= SampleRate / 50)
            {
                int n = (int)(due - written);
                byte[] z = new byte[n * 4];
                try { stdout.Write(z, 0, z.Length); stdout.Flush(); } catch (IOException) { return 0; }
                written += n;
            }
            else if (gotData && written < due - SampleRate) written = due;   // re-sync after a stall
        }
    }
}
