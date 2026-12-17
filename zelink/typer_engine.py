from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import random
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import ImageGrab

# --- Win32 constants ---
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
VK_RETURN = 0x0D
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_ESCAPE = 0x1B

VK_F2 = 0x71
VK_F3 = 0x72
VK_F4 = 0x73
VK_F5 = 0x74
VK_F6 = 0x75
VK_F7 = 0x76
VK_F8 = 0x77
VK_F9 = 0x78
VK_F10 = 0x79

MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

HWND_TOPMOST = ctypes.c_void_p(-1)
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SW_HIDE = 0
SW_SHOW = 5
WDA_EXCLUDEFROMCAPTURE = 0x00000011

ULONG_PTR = ctypes.c_size_t


# --- Exact 40-byte x64 INPUT structures ---
class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wt.LONG),
        ("dy", wt.LONG),
        ("mouseData", wt.DWORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wt.WORD),
        ("wScan", wt.WORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wt.DWORD),
        ("wParamL", wt.WORD),
        ("wParamH", wt.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wt.DWORD),
        ("ii", _INPUT_UNION),
    ]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("flags", wt.DWORD),
        ("hwndActive", wt.HWND),
        ("hwndFocus", wt.HWND),
        ("hwndCapture", wt.HWND),
        ("hwndMenuOwner", wt.HWND),
        ("hwndMoveSize", wt.HWND),
        ("hwndCaret", wt.HWND),
        ("rcCaret", wt.RECT),
    ]


# --- Bind Win32 functions with strict 64-bit argtypes/restype ---
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
shell32 = ctypes.windll.shell32

user32.GetForegroundWindow.restype = wt.HWND
kernel32.GetConsoleWindow.restype = wt.HWND
user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetGUIThreadInfo.argtypes = [wt.DWORD, ctypes.POINTER(GUITHREADINFO)]
user32.GetGUIThreadInfo.restype = wt.BOOL
user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wt.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindow.restype = wt.BOOL
user32.SetWindowPos.argtypes = [
    wt.HWND,
    wt.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wt.UINT,
]
user32.SetWindowPos.restype = wt.BOOL
user32.SetWindowDisplayAffinity.argtypes = [wt.HWND, wt.DWORD]
user32.SetWindowDisplayAffinity.restype = wt.BOOL
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.RegisterHotKey.restype = wt.BOOL
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wt.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.GetMessageW.restype = wt.BOOL
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostThreadMessageW.restype = wt.BOOL

if hasattr(user32, "GetWindowLongPtrW"):
    _GetWindowLong = user32.GetWindowLongPtrW
    _SetWindowLong = user32.SetWindowLongPtrW
    _GetWindowLong.argtypes = [wt.HWND, ctypes.c_int]
    _GetWindowLong.restype = ctypes.c_ssize_t
    _SetWindowLong.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
    _SetWindowLong.restype = ctypes.c_ssize_t
else:
    _GetWindowLong = user32.GetWindowLongW
    _SetWindowLong = user32.SetWindowLongW
    _GetWindowLong.argtypes = [wt.HWND, ctypes.c_int]
    _GetWindowLong.restype = wt.LONG
    _SetWindowLong.argtypes = [wt.HWND, ctypes.c_int, wt.LONG]
    _SetWindowLong.restype = wt.LONG


PROFILES: dict[str, dict[str, Any]] = {
    "steady": {"batch": 1, "min_ms": 55, "max_ms": 95, "punct_ms": 60},
    "natural": {"batch": 1, "min_ms": 22, "max_ms": 55, "punct_ms": 45},
    "fast": {"batch": 3, "min_ms": 10, "max_ms": 18, "punct_ms": 10},
    "kilat": {"batch": 20, "min_ms": 8, "max_ms": 12, "punct_ms": 0},
    "hyper": {"batch": 50, "min_ms": 4, "max_ms": 6, "punct_ms": 0},
}
PROFILE_ORDER = list(PROFILES.keys())


def is_admin() -> bool:
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> None:
    params = " ".join(f'"{a}"' if " " in a else a for a in sys.argv if a != "--admin")
    exe = sys.executable
    # If invoked via zelink console script, run python -m zelink.cli
    if Path(sys.argv[0]).name.lower().startswith("zelink"):
        script_args = " ".join(f'"{a}"' if " " in a else a for a in sys.argv[1:] if a != "--admin")
        params = f"-m zelink.cli {script_args}"
    rc = shell32.ShellExecuteW(None, "runas", exe, params, os.getcwd(), 1)
    if rc <= 32:
        raise RuntimeError(f"UAC elevation failed (code {rc}).")
    sys.exit(0)


def get_focus_signature() -> tuple[int, int]:
    fg = user32.GetForegroundWindow()
    if not fg:
        return (0, 0)
    tid = user32.GetWindowThreadProcessId(fg, None)
    gti = GUITHREADINFO()
    gti.cbSize = ctypes.sizeof(GUITHREADINFO)
    if user32.GetGUIThreadInfo(tid, ctypes.byref(gti)):
        return (int(fg), int(gti.hwndFocus or 0))
    return (int(fg), 0)


def wait_modifiers_released(timeout_s: float = 0.6) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        ctrl = user32.GetAsyncKeyState(VK_CONTROL) & 0x8000
        alt = user32.GetAsyncKeyState(VK_MENU) & 0x8000
        if not ctrl and not alt:
            return
        time.sleep(0.015)


def send_text_batch(chunk: str) -> int:
    events: list[INPUT] = []
    for ch in chunk:
        if ch == "\n":
            for flags in (0, KEYEVENTF_KEYUP):
                inp = INPUT(type=INPUT_KEYBOARD)
                inp.ii.ki = KEYBDINPUT(wVk=VK_RETURN, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)
                events.append(inp)
        else:
            raw = ch.encode("utf-16-le")
            for i in range(0, len(raw), 2):
                code_unit = int.from_bytes(raw[i : i + 2], "little")
                for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
                    inp = INPUT(type=INPUT_KEYBOARD)
                    inp.ii.ki = KEYBDINPUT(wVk=0, wScan=code_unit, dwFlags=flags, time=0, dwExtraInfo=0)
                    events.append(inp)
    if not events:
        return 1
    arr = (INPUT * len(events))(*events)
    return int(user32.SendInput(len(events), arr, ctypes.sizeof(INPUT)))


class ToastHUD:
    """Non-focus-stealing, capture-excluded bottom-right status toast."""

    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.configure(bg="#11181c")
        self.label = tk.Label(
            self.root,
            text="zelink ready",
            fg="#e5f4f1",
            bg="#11181c",
            font=("Consolas", 10, "bold"),
            padx=12,
            pady=6,
            justify="left",
        )
        self.label.pack()
        self.root.update_idletasks()
        self.hwnd = int(user32.GetParent(self.root.winfo_id()) or self.root.winfo_id())

        ex = _GetWindowLong(self.hwnd, GWL_EXSTYLE)
        _SetWindowLong(
            self.hwnd,
            GWL_EXSTYLE,
            ex | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT,
        )
        user32.SetWindowDisplayAffinity(self.hwnd, WDA_EXCLUDEFROMCAPTURE)
        user32.ShowWindow(self.hwnd, SW_HIDE)
        self._hide_after_id: str | None = None

    def show_toast(self, msg: str, duration_ms: int = 1600) -> None:
        def _do() -> None:
            self.label.config(text=msg)
            self.root.update_idletasks()
            w = self.root.winfo_reqwidth()
            h = self.root.winfo_reqheight()
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            x = sw - w - 18
            y = sh - h - 56
            user32.SetWindowPos(
                self.hwnd, HWND_TOPMOST, x, y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW
            )
            if self._hide_after_id:
                try:
                    self.root.after_cancel(self._hide_after_id)
                except Exception:
                    pass
            self._hide_after_id = self.root.after(
                duration_ms, lambda: user32.ShowWindow(self.hwnd, SW_HIDE)
            )

        self.root.after(0, _do)

    def quit(self) -> None:
        self.root.after(0, self.root.quit)


class ZelinkEngine:
    STATE_FILE = Path(".zelink_state.json")

    def __init__(
        self,
        payload_path: str | Path = "payload.json",
        profile: str = "steady",
        background: bool = False,
        start_index: int | None = None,
        resume: bool = False,
        course: str = "DE",
        evidence_dir: str | None = None,
        captures_dir: str | Path = "captures",
    ) -> None:
        self.payload_path = Path(payload_path)
        self.final_payload_path = Path("payload_final.json")
        self.active_path = self.payload_path
        self.profile = profile if profile in PROFILES else "steady"
        self.course = course.upper()
        self.evidence_dir = evidence_dir
        self.captures_dir = Path(captures_dir)
        self.captures_dir.mkdir(parents=True, exist_ok=True)

        self.items: list[dict[str, Any]] = []
        self.idx = 0
        self.char_idx = 0
        self.running = False
        self.stop_flag = threading.Event()
        self.lock = threading.Lock()
        self.target_sig: tuple[int, int] = (0, 0)
        self.solving = False

        self.console_hwnd = int(kernel32.GetConsoleWindow() or 0)
        self.console_hidden = False
        self.hud = ToastHUD()
        self._hk_thread_id = 0

        self._load_payload(self.payload_path)
        if resume:
            self._load_state()
        if start_index is not None:
            self.idx = max(0, min(len(self.items) - 1, start_index - 1)) if self.items else 0
            self.char_idx = 0

        if background:
            self.set_console_visible(False)

    def _normalize_text(self, raw: str) -> str:
        return raw.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "  ")

    def _load_payload(self, path: Path) -> bool:
        if not path.exists():
            return False
        data = json.loads(path.read_text(encoding="utf-8"))
        with self.lock:
            self.items = data
            self.active_path = path
            if self.idx >= len(self.items):
                self.idx = 0
            self.char_idx = 0
        return True

    def _save_state(self) -> None:
        self.STATE_FILE.write_text(
            json.dumps({"active_path": str(self.active_path), "idx": self.idx}, indent=2),
            encoding="utf-8",
        )

    def _load_state(self) -> None:
        if not self.STATE_FILE.exists():
            return
        try:
            st = json.loads(self.STATE_FILE.read_text(encoding="utf-8"))
            self.idx = max(0, min(len(self.items) - 1, int(st.get("idx", 0)))) if self.items else 0
        except Exception:
            pass

    def set_console_visible(self, visible: bool) -> None:
        if not self.console_hwnd:
            return
        user32.ShowWindow(self.console_hwnd, SW_SHOW if visible else SW_HIDE)
        self.console_hidden = not visible

    def _status_text(self, prefix: str = "") -> str:
        if not self.items:
            return f"{prefix}EMPTY QUEUE"
        cur = self.items[self.idx]
        prof = cur.get("profile") or self.profile
        state = "TYPING" if self.running else ("PAUSED" if self.char_idx > 0 else "READY")
        head = f"{prefix} | " if prefix else ""
        return f"{head}[{self.idx + 1}/{len(self.items)}] {cur.get('label', '')}\n{state} | {prof} | ch {self.char_idx}"

    def _toggle_typing(self) -> None:
        with self.lock:
            if not self.items:
                self.hud.show_toast("NO PAYLOAD LOADED")
                return
            if self.running:
                self.running = False
                self.hud.show_toast(self._status_text("PAUSED"))
                return

            sig = get_focus_signature()
            if sig[0] in (0, self.console_hwnd, self.hud.hwnd):
                self.hud.show_toast("FOCUS TARGET BOX FIRST")
                return

            self.target_sig = sig
            self.running = True
            self.hud.show_toast(self._status_text("GO"))

        threading.Thread(target=self._type_worker, daemon=True).start()

    def _type_worker(self) -> None:
        wait_modifiers_released()
        while True:
            with self.lock:
                if not self.running or self.stop_flag.is_set() or self.idx >= len(self.items):
                    self.running = False
                    return
                item = self.items[self.idx]
                text = self._normalize_text(item.get("text", ""))
                prof_name = item.get("profile") or self.profile
                cfg = PROFILES.get(prof_name, PROFILES["steady"])

                if self.char_idx >= len(text):
                    self.running = False
                    self.char_idx = 0
                    if self.idx + 1 < len(self.items):
                        self.idx += 1
                        self._save_state()
                        self.hud.show_toast(self._status_text("DONE -> NEXT"))
                    else:
                        self._save_state()
                        self.hud.show_toast("QUEUE COMPLETE")
                    return

                # Focus Guard check before every batch
                if get_focus_signature() != self.target_sig:
                    self.running = False
                    self.hud.show_toast(self._status_text("FOCUS LOST - PAUSED"))
                    return

                chunk = text[self.char_idx : self.char_idx + cfg["batch"]]
                sent = send_text_batch(chunk)
                if sent == 0:
                    self.running = False
                    self.hud.show_toast("UIPI BLOCKED - RUN --admin", 2500)
                    return

                self.char_idx += len(chunk)
                last_ch = chunk[-1]

            delay = random.uniform(cfg["min_ms"], cfg["max_ms"]) / 1000.0
            if cfg["punct_ms"] and last_ch in ".!?\n":
                delay += cfg["punct_ms"] / 1000.0
            time.sleep(delay)

    def _stop_reset(self) -> None:
        with self.lock:
            self.running = False
            self.char_idx = 0
        self.hud.show_toast(self._status_text("STOP/RESET"))

    def _move_item(self, delta: int) -> None:
        with self.lock:
            self.running = False
            if self.items:
                self.idx = max(0, min(len(self.items) - 1, self.idx + delta))
                self.char_idx = 0
                self._save_state()
        self.hud.show_toast(self._status_text("NEXT" if delta > 0 else "PREV"))

    def _cycle_profile(self) -> None:
        with self.lock:
            i = (PROFILE_ORDER.index(self.profile) + 1) % len(PROFILE_ORDER)
            self.profile = PROFILE_ORDER[i]
        self.hud.show_toast(f"SPEED: {self.profile}")

    def _silent_capture(self) -> None:
        def _cap() -> None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
            out = self.captures_dir / f"cap_{ts}.png"
            img = ImageGrab.grab()
            img.save(out)
            count = len(list(self.captures_dir.glob("*.png")))
            self.hud.show_toast(f"CAPTURED ({count})")

        threading.Thread(target=_cap, daemon=True).start()

    def _clear_captures(self) -> None:
        removed = 0
        for p in self.captures_dir.iterdir():
            if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                p.unlink(missing_ok=True)
                removed += 1
        self.hud.show_toast(f"CLEARED {removed} CAPS")

    def _background_solve(self) -> None:
        if self.solving:
            self.hud.show_toast("SOLVER ALREADY RUNNING")
            return
        self.solving = True
        count = len([p for p in self.captures_dir.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg"}])
        self.hud.show_toast(f"SOLVING {count} IMGS...", 2200)

        def _run() -> None:
            try:
                from .solver import solve_folder

                items = solve_folder(
                    imgs_dir=self.captures_dir,
                    course=self.course,
                    payload_path=self.payload_path,
                    evidence_dir=self.evidence_dir,
                    out_path=self.final_payload_path,
                    profile=self.profile,
                )
                with self.lock:
                    self.running = False
                    self.items = items
                    self.active_path = self.final_payload_path
                    self.idx = 0
                    self.char_idx = 0
                    self._save_state()
                self.hud.show_toast(f"FINAL READY ({len(items)} Qs)", 2500)
            except Exception as exc:
                self.hud.show_toast(f"SOLVE ERR: {str(exc)[:42]}", 3000)
            finally:
                self.solving = False

        threading.Thread(target=_run, daemon=True).start()

    def _reload_file(self, final: bool = False) -> None:
        target = self.final_payload_path if final else self.payload_path
        with self.lock:
            self.running = False
        if self._load_payload(target):
            with self.lock:
                self.idx = 0
                self.char_idx = 0
                self._save_state()
            self.hud.show_toast(f"LOADED {target.name} ({len(self.items)})")
        else:
            self.hud.show_toast(f"NOT FOUND: {target.name}")

    def _hotkey_loop(self) -> None:
        self._hk_thread_id = kernel32.GetCurrentThreadId()
        bindings = [
            (1, MOD_NOREPEAT, VK_F9),
            (2, MOD_NOREPEAT, VK_F6),
            (3, MOD_NOREPEAT, VK_F8),
            (4, MOD_NOREPEAT, VK_F7),
            (5, MOD_NOREPEAT, VK_F10),
            (6, MOD_NOREPEAT, VK_F4),
            (7, MOD_NOREPEAT, VK_F2),
            (8, MOD_NOREPEAT, VK_F3),
            (9, MOD_SHIFT | MOD_NOREPEAT, VK_F3),
            (10, MOD_CONTROL | MOD_NOREPEAT, VK_F3),
            (11, MOD_NOREPEAT, VK_F5),
            (12, MOD_SHIFT | MOD_NOREPEAT, VK_F5),
            (13, MOD_CONTROL | MOD_NOREPEAT, VK_F8),
            (14, MOD_SHIFT | MOD_NOREPEAT, VK_ESCAPE),
        ]
        for hk_id, mod, vk in bindings:
            user32.RegisterHotKey(None, hk_id, mod, vk)

        msg = wt.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    hid = msg.wParam
                    if hid in (1, 2):
                        self._toggle_typing()
                    elif hid == 3:
                        self._stop_reset()
                    elif hid == 4:
                        self._move_item(-1)
                    elif hid == 5:
                        self._move_item(1)
                    elif hid == 6:
                        self._cycle_profile()
                    elif hid == 7:
                        self.hud.show_toast(self._status_text("PEEK"))
                    elif hid == 8:
                        self._silent_capture()
                    elif hid == 9:
                        self._background_solve()
                    elif hid == 10:
                        self._clear_captures()
                    elif hid == 11:
                        self._reload_file(final=False)
                    elif hid == 12:
                        self._reload_file(final=True)
                    elif hid == 13:
                        self.set_console_visible(self.console_hidden)
                    elif hid == 14:
                        self.stop_flag.set()
                        self.set_console_visible(True)
                        self.hud.quit()
                        break
        finally:
            for hk_id, _, _ in bindings:
                user32.UnregisterHotKey(None, hk_id)

    def start(self) -> None:
        if not self.console_hidden:
            print(f"[zelink] Loaded {len(self.items)} items from {self.active_path} | profile={self.profile}")
            print("  F9/F6: Go/Pause | F8: Stop | F7/F10: Prev/Next | F4: Speed | F2: HUD")
            print("  F3: Capture | Shift+F3: Solve | Ctrl+F3: Clear | F5/Shift+F5: Reload/Final")
            print("  Ctrl+F8: Hide/Show Console | Shift+ESC: Exit")
        self.hud.show_toast(self._status_text("ZELINK READY"), 2000)
        threading.Thread(target=self._hotkey_loop, daemon=True).start()
        try:
            self.hud.root.mainloop()
        except KeyboardInterrupt:
            pass
        finally:
            self.stop_flag.set()
            if self._hk_thread_id:
                user32.PostThreadMessageW(self._hk_thread_id, WM_QUIT, 0, 0)
            self.set_console_visible(True)