"""Alerts: the one list behind Free games, deal alerts and Steam news, and who gets told about it.

Everything worth knowing goes into this list first. A Windows pop-up and a Discord message are extra
ways to pass it on, chosen per type in Settings > Alerts (CHANNELS below); nothing depends on them.
Technical messages (the drop miner, updates, failed checks) don't belong here: they're in the log
(store.log), shown as Settings > System logs.

The list lives in data/alerts.json: {"items": {id: item}, "scores": {...}, "free": {...}}.
An item: id, kind (free | deal | news), title, game, platform, text, url, image, appid, ts, ends,
seen (you've looked at it), got (you ticked "Got it"), plus whatever its kind needs.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime

import store

PATH = store.DATA_DIR / "alerts.json"
DEFAULT = {"items": {}, "scores": {}, "free": {}}
NEWS_KEEP_SECONDS = 45 * 86400
NEWS_KEEP = 200

# Which alerts go where. "app" is inside Loot Radar (Loot and Discover; extras: their block under Free games); weekends, shows, releases, drops, sign-in and system messages
# have their own places (Free games, Discover, Drops, System logs), so they only have the other two.
CHANNELS = {
    "free":   {"app": True, "windows": True, "discord": False},
    "weekends": {"windows": True, "discord": False},
    "extras": {"app": True, "windows": False, "discord": False},
    "deals":  {"app": True, "windows": True, "discord": True},
    "news":   {"app": True, "windows": False, "discord": True},
    "shows":  {"windows": True, "discord": False},
    "releases": {"windows": True, "discord": False},
    "drops":  {"windows": False, "discord": True},
    "login":  {"windows": True, "discord": True},
    "system": {"windows": False, "discord": True},
}
KIND_ROW = {"free": "free", "deal": "deals", "news": "news"}  # an item's kind -> its row above


# ------------------------------------------------------------------ settings
def channels(cfg: dict | None = None) -> dict:
    """Your choices over the defaults (so a new row or column always has a value)."""
    saved = (cfg if cfg is not None else store.load_config()).get("alert_channels")
    saved = saved if isinstance(saved, dict) else {}
    out = {}
    for row, cols in CHANNELS.items():
        mine = saved.get(row) if isinstance(saved.get(row), dict) else {}
        out[row] = {c: bool(mine.get(c, on)) for c, on in cols.items()}
    return out


def wants(row: str, channel: str, cfg: dict | None = None) -> bool:
    return channels(cfg)[row].get(channel, False)


def hook(row: str, cfg: dict, webhook: str | None = None) -> str:
    """The Discord link to use for this type of alert ("" = don't send it)."""
    link = cfg.get("discord_webhook", "") if webhook is None else webhook
    return link if link and wants(row, "discord", cfg) else ""


def _minutes(text) -> int | None:
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(text or "").strip())
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def quiet_now(cfg: dict, now: datetime | None = None) -> bool:
    """Inside the quiet hours for pop-ups? They may run past midnight (22:00 to 08:00)."""
    if not cfg.get("quiet_hours"):
        return False
    a, b = _minutes(cfg.get("quiet_from")), _minutes(cfg.get("quiet_to"))
    if a is None or b is None or a == b:
        return False
    now = now or datetime.now()
    t = now.hour * 60 + now.minute
    return a <= t < b if a < b else t >= a or t < b


# ------------------------------------------------------------------ the list
def load() -> dict:
    with store._lock:
        data = store._read(PATH, DEFAULT)
    for key in DEFAULT:
        if not isinstance(data.get(key), dict):
            data[key] = {}
    return data


@contextmanager
def edit():
    """Read, change and save the list with nothing else saving in between."""
    with store._lock:
        data = load()
        yield data
        _trim(data["items"])
        store._write(PATH, data)


def _trim(items: dict) -> None:
    news = sorted((i for i in items.values() if i.get("kind") == "news"), key=lambda i: -(i.get("ts") or 0))
    oldest = time.time() - NEWS_KEEP_SECONDS
    for n, i in enumerate(news):
        if n >= NEWS_KEEP or (i.get("ts") or 0) < oldest:
            items.pop(i["id"], None)


def add(items: dict, item: dict, seen: bool = False) -> bool:
    """Put an item on the list, or refresh the one that's there. True if it wasn't there yet.
    What you did with it (seen, got it) and when it first showed up are kept."""
    old = items.get(item["id"])
    if old:
        items[item["id"]] = {**old, **item, "seen": old.get("seen", False), "got": old.get("got", False),
                             "ts": old.get("ts") or item.get("ts")}
        return False
    items[item["id"]] = {"got": False, **item, "seen": seen, "ts": item.get("ts") or int(time.time())}
    return True


def ended(item: dict, now: float | None = None) -> bool:
    """A giveaway past its end time (the next check takes it off the list)."""
    return item.get("kind") == "free" and bool(item.get("ends")) and item["ends"] <= (now or time.time())


def shown(data: dict, cfg: dict) -> list[dict]:
    """What Loot and Discover show, newest first: only the types you want there, nothing that's over."""
    ch = channels(cfg)
    if not cfg.get("deals_enabled"):
        ch["deals"]["app"] = False  # nobody refreshes them then
    out = [i for i in data["items"].values() if ch.get(KIND_ROW.get(i.get("kind"), ""), {}).get("app") and not ended(i)]
    return sorted(out, key=lambda i: -(i.get("ts") or 0))


def is_unseen(item: dict) -> bool:
    return not item.get("seen") and not item.get("got") and not item.get("owned") and not item.get("via")


def summary(cfg: dict) -> dict:
    """For the menu's numbers: how many you haven't seen, per kind. rev changes whenever the list does."""
    try:
        data = load()
        rev = PATH.stat().st_mtime_ns if PATH.exists() else 0
    except OSError:
        return {"kinds": {}, "rev": "0"}
    return {"kinds": Counter(i["kind"] for i in shown(data, cfg) if is_unseen(i)), "rev": str(rev)}


def mark_seen(ids: list | None = None) -> int:
    """These ones, or all of them (ids=None)."""
    n = 0
    with edit() as data:
        for i in data["items"].values():
            if not i.get("seen") and (ids is None or i["id"] in ids):
                i["seen"] = True
                n += 1
    return n


def mark_got(item_id: str, on: bool) -> bool:
    with edit() as data:
        item = data["items"].get(item_id)
        if not item:
            return False
        item["got"], item["seen"] = on, True
    return True


# ------------------------------------------------------------------ Windows pop-ups
def popup(row: str, title: str, text: str, page: str = "", cfg: dict | None = None) -> bool:
    """A Windows notification, if you want them for this type and it isn't quiet time.
    Clicking it opens Loot Radar at `page` ("alerts/free")."""
    cfg = cfg if cfg is not None else store.load_config()
    if not wants(row, "windows", cfg) or quiet_now(cfg):
        return False
    import tray
    tray.notify(text, title, page)
    return True


def popup_for(row: str, items: list[dict], one: str, many: str, page: str, cfg: dict | None = None) -> bool:
    """One pop-up for any number of new items: never a pile of them."""
    if not items:
        return False
    if len(items) == 1:
        i = items[0]
        return popup(row, f"{one}: {i['title']}", i.get("text") or "", page, cfg)
    names = [i["title"] for i in items]
    text = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
    return popup(row, f"{len(items)} {many}", text, page, cfg)
