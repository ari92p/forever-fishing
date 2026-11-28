"""Windows backend for fish.py (ctypes only, no extra packages): finding WoW, the visibility check, key presses and
the audio tap (audiotap_win.exe, built by build_win.bat)."""
import ctypes, os, random, re, time
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "Windows"

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# Executable names of the WoW clients (Wow.exe = retail / "Forever", WowClassic.exe, WowB.exe = beta, WowT.exe = PTR).
# Not matched: WowVoiceProxy.exe and other helper processes.
WOW_EXE = re.compile(r"^wow(classic)?(-64|b|t)?\.exe$", re.IGNORECASE)

WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
MAPVK_VK_TO_VSC = 0
TH32CS_SNAPPROCESS = 0x2
INVALID_HANDLE = ctypes.c_void_p(-1).value

user32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
kernel32.Process32FirstW.argtypes = kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
user32.SendInput.argtypes = [wintypes.UINT, ctypes.c_void_p, ctypes.c_int]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260)]


def _processes():
    """(pid, exe name) of all running processes."""
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap in (None, INVALID_HANDLE):
        return []
    out = []
    try:
        e = PROCESSENTRY32W(); e.dwSize = ctypes.sizeof(e)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out.append((e.th32ProcessID, e.szExeFile))
            ok = kernel32.Process32NextW(snap, ctypes.byref(e))
    finally:
        kernel32.CloseHandle(snap)
    return out


def _windows_of(pid):
    """Visible, not minimized top-level windows of the process as (hwnd, width, height)."""
    found = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd):
            r = wintypes.RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(r)):
                found.append((hwnd, r.right - r.left, r.bottom - r.top))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return found


def _main_window(pid):
    """The big game window of the process (largest visible window of at least 200x150), or None."""
    big = [w for w in _windows_of(pid) if w[1] > 200 and w[2] > 150]
    return max(big, key=lambda w: w[1] * w[2])[0] if big else None


def wow_pid():
    """PID of the running WoW (preferably the process that has a window), or None."""
    pids = [pid for pid, exe in _processes() if WOW_EXE.match(exe)]
    for pid in pids:
        if _main_window(pid):
            return pid
    return pids[0] if pids else None


def alive(pid):
    """True if the process still exists."""
    h = kernel32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return kernel32.GetLastError() == 5               # access denied: it exists
    try:
        code = wintypes.DWORD()
        return bool(kernel32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
    finally:
        kernel32.CloseHandle(h)


def wow_visible(pid):
    """True if WoW has a visible, not minimized window."""
    return _main_window(pid) is not None


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):       # only here so that the union has the real size
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _send_input(vk, down):
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    flags = 0x8 | (0 if down else 0x2)     # KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP
    i = _INPUT(type=1)
    i.ki = _KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
    user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(i))


def press(keycode, n, gap_ms, pid, foreground=False):
    """Press the key (a virtual-key code) n times. Raises RuntimeError with a message on failure.

    Default: window messages (WM_KEYDOWN / WM_KEYUP) posted straight to the WoW window, which works while another window
    is in front. foreground=True: bring WoW to the front and use SendInput instead (the fallback when WoW ignores messages).
    """
    hwnd = _main_window(pid)
    if not hwnd:
        raise RuntimeError("WoW has no visible window")
    scan = user32.MapVirtualKeyW(keycode, MAPVK_VK_TO_VSC)
    down_l = 1 | (scan << 16)
    up_l = down_l | (1 << 30) | (1 << 31)
    if foreground:
        user32.ShowWindow(hwnd, 9)           # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.15)
    for i in range(n):
        if foreground:
            _send_input(keycode, True)
        elif not user32.PostMessageW(hwnd, WM_KEYDOWN, keycode, down_l):
            err = ctypes.get_last_error()
            raise RuntimeError("Key press blocked - WoW runs as administrator? Start Forever Fishing as administrator too"
                               if err == 5 else f"Key press failed (error {err})")
        time.sleep(random.uniform(0.04, 0.09))
        if foreground:
            _send_input(keycode, False)
        else:
            user32.PostMessageW(hwnd, WM_KEYUP, keycode, up_l)
        if i < n - 1:
            time.sleep(gap_ms / 1000 + random.uniform(0, 0.06))


def key_name(vk):
    """Display name of a virtual-key code."""
    special = {0x0D: "Return", 0x09: "Tab", 0x20: "Space", 0x08: "Backspace", 0x25: "←", 0x26: "↑", 0x27: "→", 0x28: "↓",
               0x2D: "Insert", 0x2E: "Delete", 0x24: "Home", 0x23: "End", 0x21: "PgUp", 0x22: "PgDn"}
    if vk in special:
        return special[vk]
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x6F}"
    if 0x60 <= vk <= 0x69:
        return f"Num {vk - 0x60}"
    ch = user32.MapVirtualKeyW(vk, 2) & 0x7FFFFFFF      # MAPVK_VK_TO_CHAR
    return chr(ch).upper() if ch > 32 else f"Key {vk}"


def audiotap_cmd(pid):
    """Command of the helper that writes WoW's audio as Float32 mono, 48 kHz, to stdout."""
    return [os.path.join(HERE, "audiotap_win.exe"), str(pid)]
