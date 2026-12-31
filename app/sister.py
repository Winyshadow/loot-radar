"""How Loot Radar and K.U.R.A., the sister app, find and open each other on this PC.

Every time one of them starts, it writes the full path of what opens it in Windows' registry: value
"Open" in the key of its own name (see KEY). The other one looks there. K.U.R.A. does the same on its
side (its own sister.py). It's only started when you press the button on Home, and never downloaded:
"Get K.U.R.A." opens its page in the browser. That button waits until apps.json on GitHub says K.U.R.A. is out.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

import requests

import paths
import store

KEY = r"Software\solitary_samurai"
US, THEM, VALUE = "Loot Radar", "KURA", "Open"
OPENS_IT = ("kura.exe", "start.bat")  # nothing else is ever started, whatever the registry says
THERE = "http://127.0.0.1:5590"
APPS = "https://raw.githubusercontent.com/Winyshadow/loot-radar/main/apps.json"
OURS = "https://github.com/Winyshadow/"  # the only place "Get K.U.R.A." may lead to
KEEP_SECONDS, AGAIN_SECONDS = 6 * 3600, 600

_page = {"at": 0.0, "url": "", "busy": False}
_lock = threading.Lock()


def _read(app: str) -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{KEY}\\{app}") as k:
            return str(winreg.QueryValueEx(k, VALUE)[0])
    except (ImportError, OSError):
        return ""


def _what_opens_us() -> Path:
    return Path(sys.executable) if paths.FROZEN else paths.INSTALL_DIR / "START.bat"


def say_where_we_are() -> None:
    """So K.U.R.A.'s own button can open Loot Radar. A test copy never says it."""
    us = _what_opens_us()
    if os.environ.get("LOOTRADAR_HOME") or not us.is_file() or _read(US) == str(us):
        return
    try:
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, f"{KEY}\\{US}", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, VALUE, 0, winreg.REG_SZ, str(us))
    except (ImportError, OSError) as exc:
        store.log(f"Couldn't note where Loot Radar is for K.U.R.A.: {exc}", "warn")


def _opens_kura(path: str) -> bool:
    p = Path(path)
    return (len(p.drive) == 2 and p.is_absolute()  # on this PC, not on a network
            and p.name.lower() in OPENS_IT and p.is_file() and p != _what_opens_us())


def where() -> str:
    """What opens K.U.R.A. on this PC, or "". If it hasn't said so yet: where its setup puts it."""
    usual = os.path.join(os.environ.get("LOCALAPPDATA") or "", "Programs", "KURA", "KURA.exe")
    return next((p for p in (_read(THEM), usual) if _opens_kura(p)), "")


def running() -> bool:
    try:
        return requests.get(f"{THERE}/api/ping", timeout=(.4, 2)).json().get("app") == "kura"
    except (requests.RequestException, ValueError, AttributeError):
        return False


def _look_up_page() -> None:
    url, keep = "", KEEP_SECONDS
    try:
        r = requests.get(APPS, headers={"User-Agent": "LootRadar (desktop app)"}, timeout=10)
        r.raise_for_status()
        k = r.json().get("kura")
        if isinstance(k, dict) and k.get("on") is True and str(k.get("page")).startswith(OURS):
            url = k["page"]
    except (requests.RequestException, ValueError, AttributeError):
        url, keep = _page["url"], AGAIN_SECONDS
    _page.update(at=time.time() - KEEP_SECONDS + keep, url=url, busy=False)


def page() -> str:
    """K.U.R.A.'s download page once it's out, else "". Asked in the background, so Home never waits for it."""
    with _lock:
        if time.time() - _page["at"] > KEEP_SECONDS and not _page["busy"]:
            _page["busy"] = True
            threading.Thread(target=_look_up_page, daemon=True).start()
    return _page["url"]


def state() -> dict:
    """{"state": "open" | "start" | "get" | "", "page"}: what the button on Home does. "": no card."""
    if running():
        return {"state": "open", "page": ""}
    if where():
        return {"state": "start", "page": ""}
    url = page()
    return {"state": "get" if url else "", "page": url}


def _may_come_forward() -> None:
    """Windows only lets the program you're using bring another one to the front: pass that on."""
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)


def open_kura() -> str:
    """"open": it's in front now. "start": it's starting, like a double-click on it. "": it isn't on this PC."""
    _may_come_forward()
    if running():
        try:
            requests.post(f"{THERE}/api/show", json={}, timeout=5).raise_for_status()
            return "open"
        except requests.RequestException:  # it closed just now
            pass
    path = where()
    if not path:
        return ""
    os.startfile(path, cwd=os.path.dirname(path))
    store.log("Started K.U.R.A.")
    return "start"
