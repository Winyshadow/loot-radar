"""The Feedback button: what the page needs to send a message to the maker of Loot Radar.

The page itself sends the message to Web3Forms (web3forms.com), which passes it on as an email: their
free plan only takes messages from a web page, not from a program. The form's key may be public. It's
in feedback.json on GitHub instead of in the app, so it can be changed or switched off without a new
version.

Against spam: an email address is required, at most 3 messages a day, and not the same message twice.
Each copy has a random number (LR-1A2B3C4D) that goes along with its messages. Putting it in "blocked" in
feedback.json on GitHub stops that copy. Kept in data/feedback.json: that number, and per message when
it went out and a code per word, never what it said.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import threading
import time

import requests

import store

URL = "https://raw.githubusercontent.com/Winyshadow/loot-radar/main/feedback.json"
PATH = store.DATA_DIR / "feedback.json"
DEFAULT = {"id": "", "sent": []}
HEADERS = {"User-Agent": "LootRadar (desktop app; feedback)"}
KEY = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
EMAIL = re.compile(r"[^\s@]+@[^\s@.]+(\.[^\s@.]+)*\.[^\W\d_]{2,}|[^\s@]+@[^\s@]+\.xn--[\w-]+")
SENDER = re.compile(r"LR-[0-9A-F]{8}")
KEEP_SECONDS = 600
PER_DAY = 3
DAY = 86400
REMEMBER = 30 * DAY  # the same message isn't sent again within this time
SAME = 0.8           # this much of the words in common is the same message

_lock = threading.Lock()
_form = {"at": 0.0, "key": "", "blocked": []}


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
        blocked = data.get("blocked") if isinstance(data, dict) else None
        _form.update(at=time.time(), key=key if isinstance(key, str) and KEY.fullmatch(key) else "",
                     blocked=blocked if isinstance(blocked, list) else [])
        return _form["key"]


def _words(text: str) -> list[str]:
    """A message as a set of short codes, one per word: enough to spot a repeat, not to read it."""
    words = set(re.findall(r"\w+", text.lower())) or {text.strip()}  # only smileys or signs
    return sorted(hashlib.sha256(w.encode("utf-8")).hexdigest()[:8] for w in words)


def _same(a: list[str], b: list[str]) -> bool:
    """The same message again, perhaps with a word changed or added."""
    x, y = set(a), set(b)
    return bool(x and y) and len(x & y) / len(x | y) >= SAME


def _load() -> dict:
    """{"id", "sent"} with only the messages that still matter. Makes the id the first time."""
    now = time.time()
    with store._lock:
        data = store._read(PATH, DEFAULT)
        rows = data.get("sent") if isinstance(data.get("sent"), list) else []
        rows = [r for r in rows if isinstance(r, dict) and isinstance(r.get("ts"), (int, float))
                and isinstance(r.get("words"), list) and 0 <= now - r["ts"] < REMEMBER]
        sender = data.get("id")
        if not (isinstance(sender, str) and SENDER.fullmatch(sender)):
            sender = "LR-" + secrets.token_hex(4).upper()
            store._write(PATH, {"id": sender, "sent": rows})
    return {"id": sender, "sent": rows}


def may_send(text: str, email: str) -> dict:
    """{"state", "key", "sender"}: whether the page can send this message now. The key only comes with "on".
    email: no proper address. limit: enough for today. repeat: sent before. blocked: this copy was
    switched off for spamming. off: feedback is closed. offline: GitHub can't be reached."""
    no = lambda state: {"state": state, "key": "", "sender": ""}  # noqa: E731
    if not EMAIL.fullmatch(email.strip()):
        return no("email")
    mine, now = _load(), time.time()
    if sum(now - r["ts"] < DAY for r in mine["sent"]) >= PER_DAY:
        return no("limit")
    if any(_same(_words(text), r["words"]) for r in mine["sent"]):
        return no("repeat")
    try:
        key = _key()
    except (requests.RequestException, ValueError):
        return no("offline")
    if not key:
        return no("off")
    if mine["id"] in _form["blocked"]:
        return no("blocked")
    return {"state": "on", "key": key, "sender": mine["id"]}


def sent(text: str) -> None:
    """A message went out: counts towards the limit per day (this PC and its phones together)."""
    with store._lock:
        mine = _load()
        store._write(PATH, {**mine, "sent": [*mine["sent"], {"ts": int(time.time()), "words": _words(text)}]})
