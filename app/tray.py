"""Loot Radar's icon in the Windows system tray (the hidden-icons area next to the clock).

Double-click: open the dashboard. Right-click: miner dashboard, log, restart, quit.

The picture shows how things are going (web/brand/tray): idle; the radar sweeping while a check
runs; a found drop, until you open Loot Radar; an error, while the miner or a check needs attention.
"""

from __future__ import annotations

import os
import threading
import time
import webbrowser
from pathlib import Path

import paths

_icon = None

SIZES = (16, 20, 24, 32, 40, 48)  # the pictures' sizes, each made to stay sharp at its own size
FRAMES = 12                       # one turn of the radar
FRAME_SECONDS = 0.09
_state = {"scanning": False, "sweep": False, "found": False, "error": False}
_changed = threading.Event()


def available() -> bool:
    try:
        import pystray  # noqa: F401
        from PIL import Image  # noqa: F401
        return True
    except Exception:
        return False


def stop() -> None:
    """Remove the icon (call before the process exits so no ghost icon is left behind)."""
    global _icon
    if _icon is not None:
        try:
            _icon.stop()
        except Exception:
            pass
        _icon = None


_click_page = ""        # where clicking the newest notification goes ("" = just open Loot Radar)
_on_click = None        # opens Loot Radar at a page; set by run()
CLICKED = 0x0405        # NIN_BALLOONUSERCLICK: Windows says the notification was clicked


def _cut(text: str, limit: int) -> str:
    """Windows takes at most 63 characters of title and 255 of text."""
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def notify(text: str, title: str = "Loot Radar", page: str = "") -> None:
    """A Windows notification from the tray icon (ignored if it isn't showing). Clicking it opens
    Loot Radar at `page`, e.g. "alerts/free"."""
    global _click_page
    try:
        if _icon is not None:
            _click_page = page
            _icon.notify(_cut(text, 255) or " ", _cut(title, 63))
    except Exception:
        pass


def _clicked() -> None:
    if _on_click:
        threading.Thread(target=_on_click, args=(_click_page,), daemon=True).start()


def scanning(on: bool) -> None:
    """A check started or finished. Even a very short one shows one full turn of the radar."""
    _state["scanning"] = on
    if on:
        _state["sweep"] = True
    _changed.set()


def found() -> None:
    """A new drop campaign or a claimed drop: shown until the dashboard is opened."""
    _state["found"] = True
    _changed.set()


def seen() -> None:
    """The dashboard is open on this PC, so whatever was found has been seen."""
    if _state["found"]:
        _state["found"] = False
        _changed.set()


def error(on: bool) -> None:
    """The miner keeps crashing or a check failed (on), or all is well again (off)."""
    if _state["error"] != on:
        _state["error"] = on
        _changed.set()


def _wanted_size() -> int:
    """Windows' small-icon size at the taskbar's display scaling: 16 at 100%, 24 at 150%, ..."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32")
        user32.FindWindowW.argtypes, user32.FindWindowW.restype = [wintypes.LPCWSTR, wintypes.LPCWSTR], wintypes.HWND
        user32.GetDpiForWindow.argtypes = [wintypes.HWND]
        dpi = user32.GetDpiForWindow(user32.FindWindowW("Shell_TrayWnd", None)) or 96
        return user32.GetSystemMetricsForDpi(49, dpi) or 16  # 49 = SM_CXSMICON
    except Exception:  # not Windows 10 or later
        return 16


def _file(name: str, size: int) -> Path:
    """The picture for a size: that exact one, else the next bigger one (Windows scales it down)."""
    best = next((s for s in SIZES if s >= size), SIZES[-1])
    return paths.WEB_DIR / "brand" / "tray" / f"{name}-{best}.png"


def _icon_class():
    """pystray's icon, but drawn at the tray's exact size. pystray itself always makes a 32-pixel
    icon that Windows then shrinks, which blurs the small pictures."""
    import pystray
    if os.name != "nt":
        return pystray.Icon
    import ctypes
    from ctypes import wintypes
    make = ctypes.WinDLL("user32").CreateIconFromResourceEx
    make.argtypes = [ctypes.c_char_p, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    make.restype = wintypes.HICON

    class SharpIcon(pystray.Icon):
        _picture = None  # (file, size) now showing
        _handles: dict = {}  # each picture is loaded once and kept until Loot Radar exits

        def show_picture(self, name: str) -> None:
            size = _wanted_size()
            picture = (_file(name, size), size)
            if picture != self._picture:
                self._picture = picture
                if self.visible:
                    self._update_icon()

        def _on_notify(self, wparam, lparam):
            if lparam == CLICKED:  # pystray itself ignores clicks on notifications
                return _clicked()
            return super()._on_notify(wparam, lparam)

        def _assert_icon_handle(self):
            if self._icon_handle or not self._picture:
                return
            if self._picture not in self._handles:
                file, size = self._picture
                try:
                    data = file.read_bytes()
                    self._handles[self._picture] = make(data, len(data), True, 0x00030000, size, size, 0)
                except OSError:
                    self._handles[self._picture] = None
            self._icon_handle = self._handles[self._picture]
            if not self._icon_handle:
                super()._assert_icon_handle()  # the plain Loot Radar icon

        def _release_icon(self):
            if self._icon_handle in self._handles.values():
                self._icon_handle = None  # kept for next time
            else:
                super()._release_icon()

    return SharpIcon


def _resting() -> str:
    return "error" if _state["error"] else "drop-found" if _state["found"] else "idle"


def _animate(icon) -> None:
    """Keeps the picture in step with _state, on a thread of its own."""
    if not hasattr(icon, "show_picture"):
        return
    while _icon is icon:
        try:
            _changed.clear()
            if _state["scanning"] or _state["sweep"]:
                _state["sweep"] = False
                for i in range(1, FRAMES + 1):
                    icon.show_picture(f"scanning-{i:02}")
                    time.sleep(FRAME_SECONDS)
                continue
            icon.show_picture(_resting())
        except Exception:  # e.g. Explorer is restarting: try again in a moment
            time.sleep(2)
        _changed.wait(30)  # also notices a changed display scaling


def run(url: str, on_quit, on_restart, miner_url: str, log_path: Path, first_time: bool, on_open=None) -> None:
    """Show the tray icon. Blocks until Quit/Restart (the main thread, or a thread of its own
    when Loot Radar's window needs the main thread). on_open: what "Open Loot Radar" does
    (default: the dashboard in your browser)."""
    global _icon, _on_click
    import pystray
    from PIL import Image

    image = Image.open(paths.WEB_DIR / "icon.png")

    def open_dashboard(icon=None, item=None):
        if on_open:
            on_open()
        else:
            webbrowser.open(url)

    _on_click = on_open or (lambda page="": webbrowser.open(f"{url}/#/{page}" if page else url))

    def open_miner(icon=None, item=None):
        webbrowser.open(miner_url)

    def show_log(icon=None, item=None):
        try:
            if hasattr(os, "startfile"):
                os.startfile(str(log_path))
        except OSError:
            pass

    def quit_app(icon, item):
        threading.Thread(target=on_quit, args=(False,), daemon=True).start()

    def quit_all(icon, item):
        threading.Thread(target=on_quit, args=(True,), daemon=True).start()

    def restart(icon, item):
        threading.Thread(target=on_restart, daemon=True).start()

    menu = pystray.Menu(
        pystray.MenuItem("Open Loot Radar", open_dashboard, default=True),
        pystray.MenuItem("Open miner dashboard", open_miner),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Show log", show_log),
        pystray.MenuItem("Restart Loot Radar", restart),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit Loot Radar", quit_app),
        pystray.MenuItem("Quit Loot Radar and the miner", quit_all),
    )
    _icon = _icon_class()("LootRadar", image, "Loot Radar", menu)
    if hasattr(_icon, "show_picture"):
        _icon.show_picture(_resting())

    def setup(icon):
        icon.visible = True
        threading.Thread(target=_animate, args=(icon,), name="tray-picture", daemon=True).start()
        if first_time:
            try:
                icon.notify("Loot Radar runs down here now. Double-click the icon to open it, "
                            "right-click for more.", "Loot Radar")
            except Exception:
                pass

    _icon.run(setup=setup)
