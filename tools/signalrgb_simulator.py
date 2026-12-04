"""SignalRGB simulator to test ghosting on the Redragon K552 (SMK firmware).

Sends color frames to the LEDs, in the same format as the Redragon_K552_RGB.js plugin,
and counts the keys the K552 "presses" by itself.

Usage: python tools/signalrgb_simulator.py            (each phase lasts 15 s)
       python tools/signalrgb_simulator.py --sec 30   (longer phases)

Nothing to install. It only counts K552 keys while this window is in the
foreground. Nothing is written to a file and nothing is sent to the internet.
"""
import argparse
import ctypes as C
import queue
import random
import threading
import time
import tkinter as tk
from ctypes import wintypes as W
from tkinter import ttk

VID, PID = 0x1209, 0x5552
ROWS, COLS = 6, 17
REPORT_ID_RGB = 8
REPORT_SIZE = ROWS * COLS * 3  # 306
TARGET_FPS = 60  # what SignalRGB tries; the keyboard accepts less (shown on screen)

# ------------------------------------------------------------------ LEDs: colors

def pack_frame(colors):
    """colors[row][column] = (r, g, b) -> report bytes, same as the plugin."""
    d = bytearray(REPORT_SIZE)
    for r in range(ROWS):
        for c in range(COLS):
            vr, vg, vb = colors[r][c]
            base = r * COLS * 3 + c
            d[base] = vg
            d[base + COLS] = vr
            d[base + COLS * 2] = vb
    return bytes([REPORT_ID_RGB]) + bytes(d)


def color_wheel(h):
    h &= 255
    if h < 85:
        return (255 - h * 3, h * 3, 0)
    if h < 170:
        h -= 85
        return (0, 255 - h * 3, h * 3)
    h -= 170
    return (h * 3, 0, 255 - h * 3)


def solid(color):
    return lambda t, state: [[color] * COLS for _ in range(ROWS)]


def rainbow(t, state):
    return [[color_wheel(int(t * 100) + c * 15 + r * 10) for c in range(COLS)] for r in range(ROWS)]


def confetti(t, state):
    """Changes the color of 1 in 10 keys per frame (without flashing the whole keyboard)."""
    if 'colors' not in state:
        state['colors'] = [[color_wheel(random.randrange(256)) for _ in range(COLS)] for _ in range(ROWS)]
    for _ in range(ROWS * COLS // 10):
        state['colors'][random.randrange(ROWS)][random.randrange(COLS)] = color_wheel(random.randrange(256))
    return state['colors']


def busy_screen(t, state):
    """Every key changes color on every frame, like a video or a game in SignalRGB."""
    return [[color_wheel(random.randrange(256)) for _ in range(COLS)] for _ in range(ROWS)]


def alternating_columns(t, state):
    """Neighboring columns fully on/off, swapping twice per second: this is the
    largest electrical difference between columns. Slow on purpose, to avoid flashing."""
    side = int(t * 2) & 1
    return [[(255, 255, 255) if (c + side) & 1 else (0, 0, 0) for c in range(COLS)] for _ in range(ROWS)]


# name, color function (None = send nothing)
PHASES = [
    ('Sending nothing (baseline)', None),
    ('LEDs off', solid((0, 0, 0))),
    ('Rainbow', rainbow),
    ('Confetti', confetti),
    ('Busy screen (all changes)', busy_screen),
    ('Alternating columns', alternating_columns),
    ('Full white', solid((255, 255, 255))),
]

# ----------------------------------------------------------- HID: find and send


class GUID(C.Structure):
    _fields_ = [('a', C.c_ulong), ('b', C.c_ushort), ('c', C.c_ushort), ('d', C.c_ubyte * 8)]


class DevIface(C.Structure):
    _fields_ = [('cb', W.DWORD), ('guid', GUID), ('flags', W.DWORD), ('res', C.c_void_p)]


class IfaceDetail(C.Structure):
    _fields_ = [('cb', W.DWORD), ('path', C.c_wchar * 1024)]


class Attr(C.Structure):
    _fields_ = [('size', C.c_ulong), ('vid', C.c_ushort), ('pid', C.c_ushort), ('ver', C.c_ushort)]


class Caps(C.Structure):
    _fields_ = [('usage', C.c_ushort), ('page', C.c_ushort), ('inlen', C.c_ushort), ('outlen', C.c_ushort),
                ('featlen', C.c_ushort), ('res', C.c_ushort * 17), ('n', C.c_ushort * 10)]


k32 = C.WinDLL('kernel32', use_last_error=True)
hid = C.WinDLL('hid')
setup = C.WinDLL('setupapi')
u32 = C.WinDLL('user32', use_last_error=True)
winmm = C.WinDLL('winmm')

INVALID = C.c_void_p(-1).value
k32.CreateFileW.restype = C.c_void_p
k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, C.c_void_p]
k32.WriteFile.argtypes = [C.c_void_p, C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]
k32.CloseHandle.argtypes = [C.c_void_p]
hid.HidD_GetAttributes.argtypes = [C.c_void_p, C.POINTER(Attr)]
hid.HidD_GetPreparsedData.argtypes = [C.c_void_p, C.POINTER(C.c_void_p)]
hid.HidD_FreePreparsedData.argtypes = [C.c_void_p]
hid.HidP_GetCaps.argtypes = [C.c_void_p, C.POINTER(Caps)]
setup.SetupDiGetClassDevsW.restype = C.c_void_p
setup.SetupDiGetClassDevsW.argtypes = [C.POINTER(GUID), W.LPCWSTR, C.c_void_p, W.DWORD]
setup.SetupDiEnumDeviceInterfaces.argtypes = [C.c_void_p, C.c_void_p, C.POINTER(GUID), W.DWORD, C.POINTER(DevIface)]
setup.SetupDiGetDeviceInterfaceDetailW.argtypes = [C.c_void_p, C.POINTER(DevIface), C.c_void_p, W.DWORD, C.c_void_p, C.c_void_p]
setup.SetupDiDestroyDeviceInfoList.argtypes = [C.c_void_p]


def hid_paths():
    g = GUID()
    hid.HidD_GetHidGuid(C.byref(g))
    h = setup.SetupDiGetClassDevsW(C.byref(g), None, None, 0x12)
    i, out = 0, []
    while True:
        d = DevIface()
        d.cb = C.sizeof(DevIface)
        if not setup.SetupDiEnumDeviceInterfaces(h, None, C.byref(g), i, C.byref(d)):
            break
        det = IfaceDetail()
        det.cb = 8 if C.sizeof(C.c_void_p) == 8 else 6
        if setup.SetupDiGetDeviceInterfaceDetailW(h, C.byref(d), C.byref(det), C.sizeof(det), None, None):
            out.append(det.path)
        i += 1
    setup.SetupDiDestroyDeviceInfoList(h)
    return out


def find_leds():
    """Path of the K552 LED collection (page FF00, usage 2), or None."""
    for p in hid_paths():
        if 'vid_1209&pid_5552' not in p.lower():
            continue
        h = k32.CreateFileW(p, 0, 3, None, 3, 0, None)  # query only, not opened for writing
        if h == INVALID:
            continue
        a = Attr()
        a.size = C.sizeof(Attr)
        caps, pp, ok = Caps(), C.c_void_p(), False
        if hid.HidD_GetAttributes(h, C.byref(a)) and (a.vid, a.pid) == (VID, PID):
            if hid.HidD_GetPreparsedData(h, C.byref(pp)):
                hid.HidP_GetCaps(pp, C.byref(caps))
                hid.HidD_FreePreparsedData(pp)
                ok = (caps.page, caps.usage, caps.outlen) == (0xFF00, 2, REPORT_SIZE + 1)
        k32.CloseHandle(h)
        if ok:
            return p
    return None


class Sender(threading.Thread):
    """Sends frames nonstop while a pattern is selected."""

    def __init__(self):
        super().__init__(daemon=True)
        self.pattern = None
        self.fps = 0.0
        self.frames = 0
        self.errors = 0
        self.connected = False

    def run(self):
        winmm.timeBeginPeriod(1)
        h, state, current, t0, mark = None, {}, None, time.perf_counter(), time.perf_counter()
        n, next_search = 0, 0.0
        while True:
            now = time.perf_counter()
            if now - mark >= 1:
                self.fps, n, mark = n / (now - mark), 0, now
            if h is None:
                if now < next_search:
                    time.sleep(0.05)
                    continue
                next_search = now + 1
                p = find_leds()
                if p:
                    h = k32.CreateFileW(p, 0x40000000, 3, None, 3, 0, None)
                    if h == INVALID:
                        h = None
                self.connected = h is not None
                continue
            f = self.pattern
            if f is None:
                n = 0
                # the keyboard may have been unplugged: check now and then
                if now >= next_search:
                    next_search = now + 2
                    if find_leds() is None:
                        k32.CloseHandle(h)
                        h = None
                        self.connected = False
                time.sleep(0.02)
                continue
            if f is not current:
                current, state, t0 = f, {}, now
            buf = pack_frame(f(now - t0, state))
            w = W.DWORD()
            if k32.WriteFile(h, buf, len(buf), C.byref(w), None):
                self.frames += 1
                n += 1
            else:
                self.errors += 1
                k32.CloseHandle(h)
                h = None
                self.connected = False
                continue
            wait = 1 / TARGET_FPS - (time.perf_counter() - now)
            if wait > 0:
                time.sleep(wait)


# ------------------------------------------------- K552 keys (raw input)

LRESULT = C.c_ssize_t
PROC = C.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
u32.DefWindowProcW.restype = LRESULT
u32.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
u32.CreateWindowExW.restype = W.HWND
u32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD] + [C.c_int] * 4 + [W.HWND, W.HANDLE, W.HANDLE, C.c_void_p]
u32.GetRawInputData.argtypes = [C.c_void_p, W.UINT, C.c_void_p, C.POINTER(W.UINT), W.UINT]
u32.GetRawInputDeviceInfoW.argtypes = [W.HANDLE, W.UINT, C.c_void_p, C.POINTER(W.UINT)]
u32.GetForegroundWindow.restype = W.HWND
u32.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
u32.GetKeyNameTextW.argtypes = [C.c_long, W.LPWSTR, C.c_int]


class WC(C.Structure):
    _fields_ = [('style', W.UINT), ('proc', PROC), ('a', C.c_int), ('b', C.c_int), ('inst', W.HINSTANCE), ('icon', W.HANDLE),
                ('cur', W.HANDLE), ('bg', W.HANDLE), ('menu', W.LPCWSTR), ('name', W.LPCWSTR)]


class RID(C.Structure):
    _fields_ = [('page', W.USHORT), ('usage', W.USHORT), ('flags', W.DWORD), ('hwnd', W.HWND)]


class HDR(C.Structure):
    _fields_ = [('type', W.DWORD), ('size', W.DWORD), ('dev', W.HANDLE), ('wp', W.WPARAM)]


def window_in_front():
    pid = W.DWORD()
    u32.GetWindowThreadProcessId(u32.GetForegroundWindow(), C.byref(pid))
    return pid.value == k32.GetCurrentProcessId()


class Keys(threading.Thread):
    """Queues (vkey, name) for each K552 key pressed (without auto repeat)."""

    def __init__(self):
        super().__init__(daemon=True)
        self.queue_ = queue.Queue()
        self.down = set()
        self.names = {}

    def is_k552(self, dev):
        if dev not in self.names:
            n = W.UINT(0)
            u32.GetRawInputDeviceInfoW(dev, 0x20000007, None, C.byref(n))
            b = C.create_unicode_buffer(n.value + 1)
            u32.GetRawInputDeviceInfoW(dev, 0x20000007, b, C.byref(n))
            self.names[dev] = 'VID_1209&PID_5552' in b.value.upper()
        return self.names[dev]

    def proc(self, hw, msg, wp, lp):
        if msg == 0xFF:
            n = W.UINT(0)
            u32.GetRawInputData(lp, 0x10000003, None, C.byref(n), C.sizeof(HDR))
            b = C.create_string_buffer(max(n.value, 64))
            u32.GetRawInputData(lp, 0x10000003, b, C.byref(n), C.sizeof(HDR))
            h = HDR.from_buffer(b)
            if h.type == 1 and self.is_k552(h.dev):
                k = C.cast(C.byref(b, C.sizeof(HDR)), C.POINTER(W.USHORT))
                self.key(k[0], k[1], k[3])
        return u32.DefWindowProcW(hw, msg, wp, lp)

    def key(self, scan, flags, vkey):
        ident = (scan, flags & 6)
        if flags & 1:
            self.down.discard(ident)
        elif ident not in self.down:
            self.down.add(ident)
            if window_in_front():  # outside this window the keys are ignored
                t = C.create_unicode_buffer(40)
                u32.GetKeyNameTextW((scan << 16) | ((flags & 2) << 23), t, 40)
                self.queue_.put((vkey, t.value or 'key %d' % vkey))

    def run(self):
        self._cb = PROC(self.proc)
        wc = WC()
        wc.proc = self._cb
        wc.name = 'simsignalrgb'
        u32.RegisterClassW(C.byref(wc))
        hw = u32.CreateWindowExW(0, 'simsignalrgb', 'x', 0, 0, 0, 0, 0, None, None, None, None)
        r = RID(1, 6, 0x100, hw)
        u32.RegisterRawInputDevices(C.byref(r), 1, C.sizeof(RID))
        m = W.MSG()
        while u32.GetMessageW(C.byref(m), None, 0, 0) > 0:
            u32.DispatchMessageW(C.byref(m))


# ---------------------------------------------------------------------- Window

class App:
    def __init__(self, sec):
        self.sec = sec
        self.sender, self.keys = Sender(), Keys()
        self.phase = None
        self.allowed = set()
        self.root = r = tk.Tk()
        r.title('SignalRGB simulator - K552 ghosting test')
        self.status = tk.StringVar()
        self.hint = tk.StringVar(value='Close SignalRGB. Choose a test.')
        ttk.Label(r, textvariable=self.status, padding=8).pack(anchor='w')
        bar = ttk.Frame(r, padding=8)
        bar.pack(anchor='w')
        # takefocus=0: the keyboard space bar or Enter does not trigger the buttons
        for txt, cmd in (('Test 1: do not touch the keyboard', lambda: self.start('')),
                         ('Test 2: only A S D and J K L', lambda: self.start('ASDJKL')),
                         ('Stop', self.stop)):
            ttk.Button(bar, text=txt, command=cmd, takefocus=0).pack(side='left', padx=4)
        ttk.Label(r, textvariable=self.hint, padding=8, font=('Segoe UI', 12, 'bold'), wraplength=760).pack(anchor='w')
        cols = ('test', 'phase', 'ghosts', 'which', 'right', 'fps', 'note')
        self.tab = ttk.Treeview(r, columns=cols, show='headings', height=12, takefocus=0)
        for c, t, w in zip(cols, ('Test', 'LEDs', 'Ghosts', 'Which keys', 'Right keys', 'Frames/s', 'Note'),
                           (60, 190, 80, 200, 90, 80, 160)):
            self.tab.heading(c, text=t)
            self.tab.column(c, width=w)
        self.tab.pack(padx=8, pady=8, fill='both', expand=True)
        self.sender.start()
        self.keys.start()
        self.test = ''
        self.tick()

    def start(self, allowed):
        if not self.sender.connected:
            self.hint.set('K552 not found. Plug the keyboard into USB and wait 10 seconds.')
            return
        self.allowed = {ord(c) for c in allowed}
        self.test = '2' if allowed else '1'
        self.root.focus_force()
        self.new_phase(0)

    def new_phase(self, i):
        while not self.keys.queue_.empty():
            self.keys.queue_.get()
        self.keys.down.clear()
        self.phase = i
        self.ghosts, self.right, self.lost_focus, self.dropped, self.err0 = {}, 0, False, False, self.sender.errors
        self.frames0, self.phase_t0 = self.sender.frames, time.perf_counter()
        self.end = time.monotonic() + self.sec
        self.sender.pattern = PHASES[i][1]

    def close_phase(self, stopped=False):
        name, f = PHASES[self.phase]
        dt = max(time.perf_counter() - self.phase_t0, 0.001)
        fps = '-' if f is None else '%.0f' % ((self.sender.frames - self.frames0) / dt)
        note = [m for c, m in ((self.lost_focus, 'window lost focus'), (self.dropped, 'keyboard disconnected'),
                              (self.sender.errors > self.err0, 'send error'), (stopped, 'stopped')) if c]
        which = ', '.join('%s x%d' % kv for kv in sorted(self.ghosts.items(), key=lambda x: -x[1]))
        self.tab.insert('', 'end', values=(self.test, name, sum(self.ghosts.values()), which, self.right, fps, '; '.join(note)))

    def stop(self):
        if self.phase is not None:
            self.close_phase(stopped=True)
        self.phase, self.sender.pattern = None, None
        self.hint.set('Stopped.')

    def tick(self):
        self.status.set('K552: %s   |   %s' % ('connected' if self.sender.connected else 'NOT found',
                        '%.0f frames/s' % self.sender.fps if self.sender.pattern else 'not sending colors'))
        if self.phase is not None:
            while not self.keys.queue_.empty():
                vk, name = self.keys.queue_.get()
                if vk in self.allowed:
                    self.right += 1
                else:
                    self.ghosts[name] = self.ghosts.get(name, 0) + 1
            self.lost_focus |= not window_in_front()
            self.dropped |= not self.sender.connected
            left = self.end - time.monotonic()
            what = ('hold A S D and press J, K and L several times' if self.allowed else 'DO NOT touch the keyboard')
            self.hint.set('Phase %d of %d - %s: %s. %d s' % (self.phase + 1, len(PHASES), PHASES[self.phase][0], what, max(left, 0)))
            if left <= 0:
                self.close_phase()
                if self.phase + 1 < len(PHASES):
                    self.new_phase(self.phase + 1)
                else:
                    self.phase, self.sender.pattern = None, None
                    self.hint.set('Test %s finished. Ghosts = keys that showed up without being pressed.' % self.test)
        self.root.after(100, self.tick)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--sec', type=int, default=15, help='seconds per phase')
    App(ap.parse_args().sec).root.mainloop()
