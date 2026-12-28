"""The Feedback button: what the page needs to send a message to the maker of Loot Radar.

The page itself sends the message to Web3Forms (web3forms.com), which passes it on as an email: their
free plan only takes messages from a web page, not from a program. The form's key may be public. It's
in feedback.json on GitHub instead of in the app, so it can be changed or switched off without a new
version. Kept in data/feedback.json: when messages were sent ({"sent": [times]}), never what they said.
"""

from __future__ import annotations

import re
import threading
import time

import requests

import store

URL = "https://raw.githubusercontent.com/Winyshadow/loot-radar/main/feedback.json"
PATH = store.DATA_DIR / "feedback.json"
DEFAULT = {"sent": []}
HEADERS = {"User-Agent": "LootRadar (desktop app; feedback)"}
KEY = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
KEEP_SECONDS = 600
PER_DAY = 5
DAY = 86400

_lock = threading.Lock()
_form = {"at": 0.0, "key": ""}


def _key() -> str:
    """The form's key, or "" while feedback is switched off. Raises when GitHub can't be reached."""
    with _lock:
        if time.time() - _form["at"] < KEEP_SECONDS:
            return _form["key"]
        r = requests.get(URL, headers=HEADERS, timeout=10)
        data = {} if r.status_code == 404 else None
        if data is None:
            r.raise_for_status()
            data = r.json()
        key = data.get("key") if isinstance(data, dict) and data.get("on") is True else ""
        _form.update(at=time.time(), key=key if isinstance(key, str) and KEY.fullmatch(key) else "")
        return _form["key"]


def _recent() -> list[float]:
    now = time.time()
    with store._lock:
        sent = store._read(PATH, DEFAULT)["sent"]
    return [t for t in sent if isinstance(t, (int, float)) and 0 <= now - t < DAY]


def page() -> dict:
    """{"state": "on" | "off" | "limit" | "offline", "key"}: whether the page can send a message now."""
    if len(_recent()) >= PER_DAY:
        return {"state": "limit", "key": ""}
    try:
        key = _key()
    except (requests.RequestException, ValueError):
        return {"state": "offline", "key": ""}
    return {"state": "on" if key else "off", "key": key}


def sent() -> None:
    """A message went out: counts towards the limit per day (this PC and its phones together)."""
    recent = _recent()
    with store._lock:
        store._write(PATH, {"sent": [*recent, int(time.time())][-PER_DAY:]})
