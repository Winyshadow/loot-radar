"""Release radar (Discover > Release radar): games you're waiting for, and one alert on the day each of them is out.

The games and their dates come from releases.json, made by our GitHub job from IGDB.com
(.github/scripts/releases.py). Searching happens in our copy of that file, so what you look for and
what you're waiting for never leave this PC.
data/releases.json: {"data": the file, "checked", "ok", "error", "by": the version that fetched it}. data/reminders.json: {"games": {id: game}},
a game as in the file plus "added", "told" (you had its alert) and "was" ({platform: the date before it moved}).
"""

from __future__ import annotations

import re
import threading
import time
import unicodedata
from datetime import date, datetime

import requests

import alerts
import notify
import shops
import store
import trailers

URL = "https://raw.githubusercontent.com/Winyshadow/loot-radar/scores/releases.json"
PATH = store.DATA_DIR / "releases.json"
MINE = store.DATA_DIR / "reminders.json"
DEFAULT = {"data": {}, "checked": 0, "ok": 0, "error": "", "by": ""}
HEADERS = {"User-Agent": "LootRadar (desktop app; release dates)"}
PLATFORMS = ("PC", "PlayStation", "Xbox", "Nintendo")
CHECK_SECONDS = 6 * 3600
RETRY_SECONDS = 30 * 60
FRESH_SECONDS = 24 * 3600   # no alert on older dates than this: the game may have been moved meanwhile
LATE_DAYS = 14              # PC off on the day itself: you still hear about it this long
KEEP_DAYS = 30              # then it leaves the radar by itself
MOST = 300                  # reminders

_lock = threading.Lock()


def load() -> dict:
    with store._lock:
        return store._read(PATH, DEFAULT)


def _games(saved: dict) -> list[dict]:
    data = saved["data"] if isinstance(saved["data"], dict) else {}
    return [g for g in data.get("games") or [] if isinstance(g, dict) and g.get("id") and g.get("name")]


def mine() -> dict[str, dict]:
    with store._lock:
        games = store._read(MINE, {"games": {}})["games"]
    return games if isinstance(games, dict) else {}


def _save_mine(games: dict) -> None:
    store._write(MINE, {"games": games})


def due() -> bool:
    saved = load()
    return saved["by"] != trailers.by() or time.time() - (saved["checked"] or 0) > (RETRY_SECONDS if saved["error"] else CHECK_SECONDS)


def check() -> None:
    if not _lock.acquire(blocking=False):
        return
    try:
        now = int(time.time())
        try:
            r = requests.get(URL, headers=HEADERS, timeout=25)
            r.raise_for_status()
            data = r.json()
            if not isinstance(data, dict) or not isinstance(data.get("games"), list) or not data["games"]:
                raise ValueError("unexpected answer")
        except (requests.RequestException, ValueError) as exc:  # the dates from last time stay
            with store._lock:
                store._write(PATH, {**store._read(PATH, DEFAULT), "checked": now, "error": "The release dates couldn't be refreshed.", "by": trailers.by()})
            store.log(f"Release dates check failed ({exc.__class__.__name__}).", "warn")
            return
        with store._lock:
            store._write(PATH, {"data": data, "checked": now, "ok": now, "error": "", "by": trailers.by()})
        refresh(_games({"data": data}))
    finally:
        _lock.release()


def refresh(fresh: list[dict], today: date | None = None) -> None:
    """Put the newest dates on your games, note the ones that moved, and drop what's been out for a while."""
    today, new, play = today or date.today(), {str(g["id"]): g for g in fresh}, play_on()
    with store._lock:
        games = mine()
        before = repr(games)
        for key, old in list(games.items()):
            if key in new:
                was = dict(old.get("was") or {})
                for name, (day, said) in dates(old).items():
                    now_day, now_said = dates(new[key]).get(name, ("", ""))
                    if day and now_said and now_day != day and not old.get("rough"):  # it had an exact day: remember it
                        was.setdefault(name, said)
                    if was.get(name) == now_said:  # moved back again
                        was.pop(name, None)
                games[key] = {**new[key], "added": old.get("added") or 0, "told": old.get("told") or "", "was": was}
            out = day_of(pick(games[key], play)["day"])
            if out and (today - out).days > KEEP_DAYS:
                del games[key]
        if repr(games) != before:
            _save_mine(games)


# ------------------------------------------------------------------ dates
def day_of(text) -> date | None:
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def dates(g: dict) -> dict[str, tuple[str, str]]:
    """{platform: (exact day or "", the date in words)}"""
    found = g.get("dates") if isinstance(g.get("dates"), dict) else {}
    return {n: (v[0] if day_of(v[0]) else "", str(v[1])) for n, v in found.items() if isinstance(v, list) and len(v) == 2 and v[1]}


def rough_key(said: str) -> tuple[int, int]:
    """To sort "Q3 2027", "Mar 2027" and "2027": the year and the last month it can mean."""
    year = re.search(r"\d{4}", said)
    quarter = re.search(r"Q([1-4])", said)
    month = re.match(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", said, re.I)
    names = "jan feb mar apr may jun jul aug sep oct nov dec".split()
    return (int(year.group()) if year else 9999, int(quarter.group(1)) * 3 if quarter else names.index(month.group(1).lower()) + 1 if month else 12)


def play_on(cfg: dict | None = None) -> list[str]:
    """The platforms you play on, chosen on the Release radar. [] = all of them."""
    chosen = (cfg if cfg is not None else store.load_config()).get("play_on")
    mine = [p for p in PLATFORMS if p in chosen] if isinstance(chosen, list) else []
    return [] if len(mine) == len(PLATFORMS) else mine


def pick(g: dict, play: list[str]) -> dict:
    """The date that counts for you: the first one on a platform you play on.
    {"day": exact day or "", "said": in words, "places": platforms with that date, "only": True if none of yours is announced}"""
    known = dates(g)
    yours = {n: v for n, v in known.items() if not play or n in play}
    if yours:
        exact = [v for v in yours.values() if v[0]]
        best = min(exact) if exact else min(yours.values(), key=lambda v: rough_key(v[1]))
        return {"day": best[0], "said": best[1], "places": [n for n, v in yours.items() if v == best], "only": False}
    on = g.get("on") or []
    return {"day": "", "said": "", "places": [n for n in on if not play or n in play], "only": bool(play and on and not set(on) & set(play))}


def public(g: dict, play: list[str], today: date, wish: set[int] | None = None) -> dict:
    """A game the way the page shows it."""
    p = pick(g, play)
    out, was, steam, slug = day_of(p["day"]), g.get("was") or {}, g.get("steam"), str(g.get("slug") or "")
    url = f"https://store.steampowered.com/app/{int(steam)}/" if steam and (not play or "PC" in play) else f"https://www.igdb.com/games/{slug}" if re.fullmatch(r"[\w-]+", slug) else ""
    if out and out <= today and "PC" in p["places"]:  # it's out: our list may still say pre-order or wishlist for some hours
        g = {**g, "sale": {"pre": "out", "soon": ""}.get(g.get("sale"), g.get("sale"))}
    return {"id": g["id"], "name": g["name"], "pic": g.get("pic") or "", "on": g.get("on") or [], "url": url, "off": bool(g.get("off")), **p,
            "buy": {} if g.get("off") else shops.buttons(g, shops.wished() if wish is None else wish),
            "left": (out - today).days if out else None, "was": next((was[n] for n in p["places"] if n in was and was[n] != p["said"]), "")}


# ------------------------------------------------------------------ the page
def from_trailers() -> list[dict]:
    """The games on the Trailers page, for one that isn't in the list (yet). Their one date is for all their platforms."""
    data, out = trailers.load()["data"], {}
    for show in (data.get("shows") or [] if isinstance(data, dict) else []):
        for g in show["games"]:
            said = g.get("when") or ""
            exact = re.fullmatch(r"[A-Z][a-z]{2,8} \d{1,2}, \d{4}", said) and g.get("out")
            day = time.strftime("%Y-%m-%d", time.gmtime(g["out"])) if exact else ""
            out.setdefault(g["id"], {"id": g["id"], "name": g["name"], "hype": g.get("hype") or 0, "on": g.get("on") or [], "pic": g.get("pic") or "", "rough": True,
                                     **{k: g[k] for k in ("steam", "sale", "shops") if g.get(k)},
                                     "dates": {n: [day, said] for n in g.get("on") or []} if said and said != "TBD" else {}})
    return list(out.values())


def order(g: dict) -> tuple:
    return (g["off"], not g["day"], g["day"], rough_key(g["said"]) if g["said"] else (9999, 13), g["name"].lower())


def page() -> dict:
    saved, play, today, wish = load(), play_on(), date.today(), shops.wished()
    return {"games": sorted((public(g, play, today, wish) for g in mine().values()), key=order), "known": len(_games(saved)),
            "checked": saved["checked"], "error": saved["error"]}


def plain(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return re.sub(r"[^\w]+", " ", text.replace("'", "").replace("’", "").casefold()).strip()


def search(term: str, most: int = 24) -> list[dict]:
    """Games still to come (for you) with these words in their name, best match first."""
    words, play, today, wish = plain(term).split(), play_on(), date.today(), shops.wished()
    if not words:
        return []
    have, hits = set(), []
    for g in _games(load()) + from_trailers():
        name = plain(g["name"])
        if g["id"] in have or not all(w in name for w in words):
            continue
        have.add(g["id"])
        shown = public(g, play, today, wish)
        if not g.get("off") and (shown["left"] is None or shown["left"] > 0):
            hits.append(((not name.startswith(words[0]), -(g.get("hype") or 0), name), shown))
    return [shown for _, shown in sorted(hits, key=lambda h: h[0])[:most]]


def remind(game_id: int, on: bool) -> dict | None:
    """"Remind me" on or off. The game as the page shows it, or None: it isn't in any list."""
    key = str(game_id)
    with store._lock:
        games = mine()
        g = games.pop(key, None) if not on else games.get(key) or next((x for x in _games(load()) + from_trailers() if str(x["id"]) == key), None)
        if not g:
            return None
        if on and key not in games:
            if len(games) >= MOST:
                raise ValueError(f"That's {MOST} reminders. Take a few off first.")
            out = pick(g, play_on())["day"]
            games[key] = {**g, "added": int(time.time()), "told": out if out and out <= date.today().isoformat() else "", "was": {}}
        _save_mine(games)
    return public(g, play_on(), date.today())


def settle() -> None:
    """You changed your platforms: what's already out there isn't news."""
    today, play = date.today().isoformat(), play_on()
    with store._lock:
        games = mine()
        for g in games.values():
            day = pick(g, play)["day"]
            if day and day <= today:
                g["told"] = max(day, g.get("told") or "")
        if games:
            _save_mine(games)


# ------------------------------------------------------------------ the alert
def announce(today: date | None = None) -> None:
    """Once per game, on the day it's out on a platform of yours (or as soon as the PC is on again)."""
    today, cfg = today or date.today(), store.load_config()
    now, play = [], play_on(cfg)
    for key, g in mine().items():
        day = pick(g, play)["day"]
        out = day_of(day)
        if out and not g.get("off") and day > (g.get("told") or "") and 0 <= (today - out).days <= LATE_DAYS:
            now.append((key, g, day))
    if not now or alerts.quiet_now(cfg) or time.time() - (load()["ok"] or 0) > FRESH_SECONDS:
        return  # quiet hours, or our dates are old: it waits
    with store._lock:
        games = mine()
        now = [n for n in now if n[0] in games]
        for key, _, day in now:
            games[key]["told"] = day
        _save_mine(games)
    late = any(day != today.isoformat() for _, _, day in now)
    items = []
    for _, g, day in now:
        shown = public(g, play, today)
        text = ("" if day == today.isoformat() else f"Since {day_of(day).day} {day_of(day):%B}. ") + (f"On {', '.join(shown['places'])}." if shown["places"] else "")
        items.append({"title": g["name"], "text": text, "url": shown["url"], "word": "Out today" if day == today.isoformat() else "Out now"})
    alerts.popup_for("releases", items, items[0]["word"], "games you waited for are out" if late else "games you waited for are out today", "alerts/radar", cfg)
    link = alerts.hook("releases", cfg)
    if link and items:
        cards = [{"title": f"{i['word']}: {i['title']}", "description": i["text"], "color": notify.GREEN, **({"url": i["url"]} if i["url"] else {})} for i in items]
        if not all(notify.send(link, cards[n:n + 10]) for n in range(0, len(cards), 10)):
            store.log("Discord message failed: check the webhook link in Settings.", "warn")
