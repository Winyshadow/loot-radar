"""Trailers from the big game shows, and what's coming up (Discover > Trailers).

Our GitHub job collects them from IGDB.com twice a day (.github/scripts/trailers.py), because the IGDB
key may never be in the app. Loot Radar only reads that one file; nothing about you is sent anywhere.
Kept in data/trailers.json: {"data": the file, "checked", "error", "by": the version that fetched it, "told": [events you had a pop-up for]}.
"""

from __future__ import annotations

import threading
import time
from datetime import date, datetime

import requests

import alerts
import notify
import paths
import shops
import store

URL = "https://raw.githubusercontent.com/Winyshadow/loot-radar/scores/trailers.json"
PATH = store.DATA_DIR / "trailers.json"
DEFAULT = {"data": {}, "checked": 0, "error": "", "by": "", "told": []}
HEADERS = {"User-Agent": "LootRadar (desktop app; trailers)"}
CHECK_SECONDS = 6 * 3600
RETRY_SECONDS = 30 * 60

_lock = threading.Lock()


def by() -> str:
    """This version. After an update the lists are fetched straight away: the new version may show more of them."""
    try:
        return paths.VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def load() -> dict:
    with store._lock:
        return store._read(PATH, DEFAULT)


def _save(**changes) -> None:
    with store._lock:
        store._write(PATH, {**store._read(PATH, DEFAULT), **changes})


def due() -> bool:
    saved = load()
    return saved["by"] != by() or time.time() - (saved["checked"] or 0) > (RETRY_SECONDS if saved["error"] else CHECK_SECONDS)


def check() -> None:
    if not _lock.acquire(blocking=False):
        return
    try:
        r = requests.get(URL, headers=HEADERS, timeout=25)
        r.raise_for_status()
        data = r.json()
        if not isinstance(data, dict) or not isinstance(data.get("shows"), list) or not isinstance(data.get("events"), list):
            raise ValueError("unexpected answer")
        _save(data=data, checked=int(time.time()), error="", by=by())
    except (requests.RequestException, ValueError) as exc:  # the trailers from last time stay
        _save(checked=int(time.time()), error="The trailers couldn't be refreshed.", by=by())
        store.log(f"Trailers check failed ({exc.__class__.__name__}).", "warn")
    finally:
        _lock.release()


def first_day(event: dict) -> date | None:
    """The day it starts, on your clock (a show at night in the US is the next day here)."""
    try:
        return datetime.fromtimestamp(event["ts"]).date() if event.get("ts") else date.fromisoformat(event["start"])
    except (KeyError, TypeError, ValueError, OSError, OverflowError):
        return None


def last_day(event: dict) -> date | None:
    try:
        return date.fromisoformat(event["end"]) if event.get("end") else first_day(event)
    except (TypeError, ValueError):
        return None


def main_year(today: date) -> int:
    """The list starts with this year's shows. In January last year's are still in it, because hardly anything
    is shown that month; on 1 February they move to the archive, and what was in there is gone."""
    return today.year if today.month > 1 else today.year - 1


def show_year(show: dict) -> int:
    try:
        return datetime.fromtimestamp(show["ts"]).year
    except (KeyError, TypeError, ValueError, OSError, OverflowError):
        return 0


def page(today: date | None = None) -> dict:
    saved, today = load(), today or date.today()
    data = saved["data"] if isinstance(saved["data"], dict) else {}
    events = []
    for e in data.get("events") or []:
        first, last = first_day(e), last_day(e)
        if last and last >= today:
            events.append({**e, "first": first.isoformat() if first else "", "last": last.isoformat()})
    events.sort(key=lambda e: (e["first"], e["last"]))  # no first day: it's already on
    wish = shops.wished()
    shows = [{**s, "games": [{**g, "buy": shops.buttons(g, wish)} for g in s["games"]]} for s in data.get("shows") or []]
    year = main_year(today)
    old = [s for s in shows if show_year(s) == year - 1]
    return {"shows": [s for s in shows if show_year(s) >= year], "archive": {"year": year - 1, "last": year == today.year, "shows": old} if old else None, "events": events, "undated": data.get("undated") or [],
            "updated": data.get("updated") or 0, "checked": saved["checked"], "error": saved["error"]}


def announce(today: date | None = None) -> None:
    """One pop-up on the day something starts, never twice. In quiet hours it waits until they're over."""
    today, saved = today or date.today(), load()
    events = saved["data"].get("events") if isinstance(saved["data"], dict) else None
    now = [e for e in events or [] if first_day(e) == today and f"{e['name']} {today}" not in saved["told"]]
    if not now:
        return
    cfg = store.load_config()
    if alerts.quiet_now(cfg):
        return
    _save(told=(saved["told"] + [f"{e['name']} {today}" for e in now])[-50:])
    items = [{"title": e["name"], "text": f"Starts at {datetime.fromtimestamp(e['ts']):%H:%M}." if e.get("ts") else "It starts today."} for e in now]
    alerts.popup_for("shows", items, "Today", "game events start today", "alerts/news", cfg)
    link = alerts.hook("shows", cfg)
    if link and not notify.send(link, [{"title": f"📅 Today: {i['title']}", "description": i["text"], "color": notify.GREEN} for i in items]):
        store.log("Discord message failed: check the webhook link in Settings.", "warn")
