"""Free weekends (Alerts > Free games): Steam games you can play for free for a few days, never for keeps.

Our GitHub job finds them twice a day, and once more on Thursday when they start (.github/scripts/weekends.py).
Loot Radar only reads that one small file; nothing about you is sent anywhere.
Kept in data/weekends.json: {"data": the file, "checked", "error", "told": {appid: end of the weekend you had an
alert for}, "known": {appid: end}: looked at already, "had": {appid: end}: yours already then, so left out}.
"""

from __future__ import annotations

import re
import threading
import time
from datetime import datetime

import requests

import alerts
import freegames
import notify
import store

URL = "https://raw.githubusercontent.com/Winyshadow/loot-radar/scores/weekends.json"
PATH = store.DATA_DIR / "weekends.json"
DEFAULT = {"data": {}, "checked": 0, "error": "", "told": {}, "had": {}, "known": {}}
HEADERS = {"User-Agent": "LootRadar (desktop app; free weekends)"}
CHECK_SECONDS = 2 * 3600
RETRY_SECONDS = 30 * 60
TOO_LATE = 3 * 3600  # no alert anymore when it's nearly over

_lock = threading.Lock()


def load() -> dict:
    with store._lock:
        return store._read(PATH, DEFAULT)


def _save(**changes) -> None:
    with store._lock:
        store._write(PATH, {**store._read(PATH, DEFAULT), **changes})


def _games(saved: dict) -> list[dict]:
    data = saved["data"] if isinstance(saved["data"], dict) else {}
    return [g for g in data.get("games") or [] if isinstance(g, dict) and isinstance(g.get("appid"), int) and g.get("name")
            and isinstance(g.get("end"), int) and isinstance(g.get("start") or 0, int)]


def due() -> bool:
    saved = load()
    return time.time() - (saved["checked"] or 0) > (RETRY_SECONDS if saved["error"] else CHECK_SECONDS)


def check() -> None:
    if not _lock.acquire(blocking=False):
        return
    try:
        now = int(time.time())
        r = requests.get(URL, headers=HEADERS, timeout=25)
        r.raise_for_status()
        data = r.json()
        if not isinstance(data, dict) or not isinstance(data.get("games"), list):
            raise ValueError("unexpected answer")
        _save(data=data, checked=now, error="")
        look_at(now)
    except (requests.RequestException, ValueError) as exc:  # the ones from last time stay until they end
        _save(checked=int(time.time()), error="The free weekends couldn't be refreshed.")
        store.log(f"Free weekends check failed ({exc.__class__.__name__}).", "warn")
    finally:
        _lock.release()


def look_at(now: float) -> None:
    """Do you have this game on Steam already? Only asked the first time it's on the list: while you play it for free,
    Steam shows it in your library too, and then it would vanish from the page halfway through the weekend."""
    index = freegames.owned_index(store.load_config().get("games") or {})
    with store._lock:  # nothing else may save in between
        saved = load()
        known, had = ({k: v for k, v in saved[key].items() if v > now} for key in ("known", "had"))
        for g in _games(saved):
            key = str(g["appid"])
            if key in had or (key not in known and freegames.owned_in({"title": g["name"], "platform": "Steam", "appid": g["appid"]}, index)):
                had[key] = g["end"]
            known[key] = g["end"]
        _save(known=known, had=had, told={k: v for k, v in saved["told"].items() if v > now - 86400})


def on_now(now: float | None = None) -> list[dict]:
    """The free weekends that are on at this moment, for games you don't have on Steam."""
    saved, now = load(), now or time.time()
    return [{**g, "start": g.get("start") or 0, "url": f"https://store.steampowered.com/app/{g['appid']}/"} for g in _games(saved)
            if (g.get("start") or 0) <= now < g["end"] and str(g["appid"]) not in saved["had"]]


def rev() -> str:
    """Changes when one starts or ends, so an open page refreshes itself."""
    return ",".join(f"{g['appid']}:{g['end']}" for g in on_now())


def until(end: float) -> str:
    d = datetime.fromtimestamp(end)
    return f"{d:%A} {d.day} {d:%B}, {d:%H:%M}"


def announce(now: float | None = None) -> None:
    """Each game once per weekend, all new ones in one message. In quiet hours it waits until they're over."""
    now, saved = now or time.time(), load()
    new = [g for g in on_now(now) if g["end"] - now > TOO_LATE and g["start"] >= saved["told"].get(str(g["appid"]), -1)]
    if not new:
        return
    cfg = store.load_config()
    if alerts.quiet_now(cfg):
        return
    _save(told={**saved["told"], **{str(g["appid"]): g["end"] for g in new}})
    items = [{"title": g["name"], "text": f"On Steam until {until(g['end'])}. Not for keeps."} for g in new]
    alerts.popup_for("weekends", items, "Play free this weekend", "games to play free this weekend", "alerts/free", cfg)
    link = alerts.hook("weekends", cfg)
    if link and not notify.send(link, [_embed(g) for g in new[:10]]):
        store.log("Discord message failed: check the webhook link in Settings.", "warn")


def _embed(g: dict) -> dict:
    lines = [f"Steam: {g['pct']}% of {g['count']:,} player reviews are positive"] if g.get("pct") and g.get("count") else []
    embed = {"title": f"🎮 Play free this weekend: {g['name']}", "url": g["url"], "color": notify.BLUE,
             "description": "\n".join(lines + [f"Free until <t:{g['end']}:f>, not for keeps."])}
    if re.match(r"https://", str(g.get("image") or "")):
        embed["image"] = {"url": g["image"]}
    return embed
