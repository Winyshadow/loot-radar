"""In-game extras (Loot > In-game extras): free skins, packs and beta keys, for games you have.

From GamerPower, like the free games (freegames.py has its rules: a link back, their pictures aren't used).
Its list is long and partly old: many items have no end date and a few are past theirs. Which ones are for
your games is worked out on this PC, fresh each time, from the names in your library; the rest sits behind
"Show all". Pop-ups are off unless you switch them on (alerts.CHANNELS), and never about keys from other sites.
Kept in data/extras.json: {"items": [...], "checked", "error", "known": [ids seen before], "got": [ids],
"pics": {appid: Steam's banner for a game of yours}}.
"""

from __future__ import annotations

import re
import threading
import time

import requests

import alerts
import checks
import freegames
import notify
import store

PATH = store.DATA_DIR / "extras.json"
DEFAULT = {"items": [], "checked": 0, "error": "", "known": [], "got": [], "pics": {}}
KINDS = {"loot": "extra", "beta": "beta"}  # GamerPower's type -> ours

_lock = threading.Lock()


def load() -> dict:
    with store._lock:
        return store._read(PATH, DEFAULT)


def _save(**changes) -> None:
    with store._lock:
        store._write(PATH, {**store._read(PATH, DEFAULT), **changes})


# ------------------------------------------------------------------ whose game is it?
_BREAK = re.compile(r":(?=\s|$)|\s[-–—|]\s")                # "Game: thing" and "Game - thing"
_EDITION = {"remastered", "enhanced", "definitive", "edition", "complete", "goty", "ultimate", "hd", "remake", "deluxe"}
# A word that makes it another game: Tanks and Tanks Blitz, Minecraft and Minecraft Dungeons
_OTHER = {"blitz", "dungeons", "legends", "mobile", "tactics", "arena", "online", "vr", "rivals", "chronicles", "stories",
          "origins", "infinite", "underlords", "sideswipe", "immortal", "world", "pocket", "universe", "zero", "saga"}
_JOIN = {"of", "and", "the", "to", "in", "vs", "s"}      # after a one-word name: "Dream" isn't "Dream of Mirror Online"
_NUMBER = re.compile(r"\d{1,2}|2\d{3}|i{1,3}|iv|vi{0,3}|ix|x")
_COUNTED = {"day", "days", "hour", "hours", "month", "months", "week", "x", "card", "free", "keys", "codes"}


def _words(title: str) -> list[str]:
    """The title in plain words, with "|" where the name of the game may end."""
    out: list[str] = []
    for n, part in enumerate(_BREAK.split(title)):
        out += (["|"] if n else []) + checks.norm(part).split()
    while out and out[0] in ("free", "get", "claim", "|"):
        out.pop(0)
    return out


def _starts_with(words: list[str], name: list[str]) -> bool:
    """Is this title about the game with this name? Whole words only, and it must be the whole name."""
    at = 0
    for w in name:
        if at < len(words) and words[at] == "|":
            at += 1
        if at >= len(words) or words[at] != w:
            return False
        at += 1
    rest = words[at:]
    while rest and rest[0] in _EDITION:
        rest = rest[1:]
    if not rest or rest[0] == "|":
        return True
    if rest[0] in _OTHER or (len(name) == 1 and rest[0] in _JOIN):
        return False
    if _NUMBER.fullmatch(rest[0]) and not (len(rest) > 1 and rest[1] in _COUNTED):  # Path of Exile, Path of Exile 2
        return False
    # "World of Something Else: Pack" when you have "World of Something": the name went on until the break
    return "|" not in rest


def library(games: dict) -> list[dict]:
    """Your games by name, the longest name first, so the closest one wins."""
    out = []
    for key, g in games.items():
        name = checks.norm(checks.base_title(g.get("name"))).split()
        if name and not key.startswith("tw:") and not g.get("removed"):
            out.append({"words": name, "name": g["name"], "appid": int(key) if key.isdigit() else None})
    return sorted(out, key=lambda g: (-len(g["words"]), g["appid"] is None))


def game_for(title: str, mine: list[dict]) -> dict | None:
    words = _words(title)
    return next((g for g in mine if _starts_with(words, g["words"])), None)


# ------------------------------------------------------------------ the check
def clean_title(title: str) -> str:
    """'World of Warships: Holiday Pack Giveaway' -> 'World of Warships: Holiday Pack'."""
    t = re.sub(r"\s*\((?:steam|epic games|dlc|beta)\)", "", title, flags=re.I)
    t = re.sub(r"\s*\b(?:steam\s+)?(?:dlc\s+)?(?:keys?\s+)?giveaway\s*$", "", t.strip(), flags=re.I)
    t = re.sub(r"\s+(?:steam\s+)?keys?$", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip(" -:") or title.strip()


def from_gamerpower(kind: str) -> list[dict]:
    status, data = freegames._get(freegames.GAMERPOWER, {"type": kind})
    if status == 201:  # their "no active giveaways"
        return []
    if not isinstance(data, list):
        raise ValueError(f"answered {status}")
    out = []
    for g in data:
        if not isinstance(g, dict) or not isinstance(g.get("id"), int) or not g.get("title"):
            continue
        link, title = str(g.get("open_giveaway_url") or g.get("gamerpower_url") or ""), str(g["title"])
        if not link.startswith("https://www.gamerpower.com/") or title.lower().startswith("gamerpower"):  # their own app is on it too
            continue
        via, points = freegames.key_site(title, str(g.get("instructions") or ""))
        worth, platforms = str(g.get("worth") or ""), str(g.get("platforms") or "")
        shops = [p for p in platforms.split(",") if p.strip().lower() not in ("", "pc")]
        platform = freegames.platform_of(title, platforms) if len(shops) == 1 else "Other"  # more than one: wherever you play it
        out.append({"id": g["id"], "title": clean_title(title), "kind": KINDS[kind], "url": link, "via": via, "points": points,
                    "platform": platform,
                    "worth": worth if worth.startswith("$") else "", "ends": freegames._when(g.get("end_date")),
                    "since": freegames._when(g.get("published_date"))})
    return out


def due() -> bool:
    if not alerts.wants("extras", "app"):
        return False
    saved = load()
    return time.time() - (saved["checked"] or 0) > (freegames.RETRY_SECONDS if saved["error"] else freegames.CHECK_SECONDS)


def check() -> None:
    if not _lock.acquire(blocking=False):
        return
    now = int(time.time())
    try:
        items = [i for kind in KINDS for i in from_gamerpower(kind)]
    except (requests.RequestException, ValueError) as exc:  # the ones from last time stay until they end
        _save(checked=now, error="The in-game extras couldn't be refreshed.")
        store.log(f"In-game extras check failed ({exc.__class__.__name__}).", "warn")
        return
    finally:
        _lock.release()
    with store._lock:  # nothing else may save in between
        saved = load()
        ids, known = {i["id"] for i in items}, set(saved["known"])
        _save(items=items, checked=now, error="", known=sorted(known | ids), got=[i for i in saved["got"] if i in ids])
    find_pictures(items)
    if known:  # the very first list: everything is new, so don't pop up about it
        announce([i for i in items if i["id"] not in known], now)


def find_pictures(items: list[dict]) -> None:
    """Steam's banners for your games on the list, all in one call (newer games have no fixed address)."""
    mine, pics = library(store.load_config().get("games") or {}), load()["pics"]
    need = {g["appid"] for i in items if (g := game_for(i["title"], mine)) and g["appid"] and str(g["appid"]) not in pics}
    if need:
        try:
            _save(pics={**pics, **{str(a): r["image"] for a, r in freegames.steam_reviews(sorted(need)).items() if r.get("image")}})
        except (requests.RequestException, ValueError):  # the usual address, or the page writes the game's name
            pass


def announce(new: list[dict], now: float) -> None:
    """New ones for your games, all in one message."""
    cfg = store.load_config()
    if not (alerts.wants("extras", "windows", cfg) or alerts.wants("extras", "discord", cfg)):
        return
    mine = library(cfg.get("games") or {})
    news = [{**i, "text": "Free, for a game you have."} for i in new if on_now(i, now) and not i["via"] and game_for(i["title"], mine)]
    alerts.popup_for("extras", news, "In-game extra", "in-game extras for your games", "alerts/extras", cfg)
    link = alerts.hook("extras", cfg)
    if link and news and not notify.send(link, [{"title": f"🎁 In-game extra: {i['title']}", "url": i["url"], "color": notify.GREEN,
                                                "description": i["text"], "footer": {"text": "Found by GamerPower.com"}} for i in news[:10]]):
        store.log("Discord message failed: check the webhook link in Settings.", "warn")


# ------------------------------------------------------------------ the page
def on_now(i: dict, now: float) -> bool:
    return not i.get("ends") or i["ends"] > now


def page(cfg: dict, now: float | None = None) -> dict:
    """Everything that's on, newest first. "game" is yours, "image" its banner on Steam."""
    saved, now = load(), now or time.time()
    if not alerts.wants("extras", "app", cfg):
        return {"on": False, "items": [], "library": 0, "checked": 0, "error": ""}
    mine, got, out = library(cfg.get("games") or {}), set(saved["got"]), []
    for i in saved["items"]:
        if on_now(i, now):
            g = game_for(i["title"], mine)
            out.append({**i, "game": g["name"] if g else "", "appid": g["appid"] if g else None,
                        "image": (saved["pics"].get(str(g["appid"])) or freegames.HEADER_IMG.format(g["appid"])) if g and g["appid"] else "", "got": i["id"] in got})
    out.sort(key=lambda i: -(i.get("since") or 0))
    return {"on": True, "items": out, "library": len(mine), "checked": saved["checked"], "error": saved["error"]}


def mark_got(item_id, on: bool) -> bool:
    with store._lock:
        saved = load()
        if item_id not in [i["id"] for i in saved["items"]]:
            return False
        got = set(saved["got"])
        got.add(item_id) if on else got.discard(item_id)
        _save(got=sorted(got))
    return True


def rev() -> str:
    """Changes with every check and every "Got it", so an open page refreshes itself."""
    saved = load()
    return f"{saved['checked']}.{len(saved['got'])}"
