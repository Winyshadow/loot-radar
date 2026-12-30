"""The store buttons under the trailers and on the Release radar: wishlist a game, or compare its prices.

Steam is often not the cheapest, so nothing here sends you there to buy or pre-order: a game that's for sale
gets "Compare prices", which looks it up on the Deals page (Steam and key shops). Steam is for the wishlist.

Our GitHub job finds the store pages (.github/scripts/shops.py). A console game without a known page gets
that store's own search. These are only links: Loot Radar never reads the console stores.
The tick "on your wishlist" comes from your Steam wishlist: the last deals check, or a newer look at it
(look), so it's there when you come back from Steam. You put a game on it yourself, on Steam.
"""

from __future__ import annotations

import re
import threading
import time
from urllib.parse import quote

import deals
import store

PLATFORMS = ("PC", "PlayStation", "Xbox", "Nintendo")
SITES = {"Epic": "https://store.epicgames.com/", "GOG": "https://www.gog.com/", "PlayStation": "https://store.playstation.com/",
         "Xbox": "https://www.xbox.com/", "Nintendo": "https://www.nintendo.com/"}
SEARCH = {"PlayStation": "https://store.playstation.com/search/{}", "Xbox": "https://www.xbox.com/search/results?q={}",
          "Nintendo": "https://www.nintendo.com/us/search/#q={}"}  # PlayStation and Xbox go to your own country by themselves
STEAM_SAYS = {"soon": "Wishlist on Steam", "pre": "Wishlist on Steam", "free": "Free on Steam"}
LOOK_SECONDS = 15  # at most one look at the wishlist in this time

_lock = threading.Lock()
_seen: dict = {"at": 0.0, "id": "", "ids": set()}  # the newest look, until the program stops


def wished() -> set[int]:
    """The games on your Steam wishlist, as far as we know."""
    block = store.load_state().get("deals") or {}
    if _seen["at"] > (block.get("updated") or 0) and _seen["id"] == store.load_config().get("steam_id"):
        return _seen["ids"]
    return {int(r["appid"]) for r in block.get("rows") or [] if r.get("appid") and not r.get("manual")}


def look() -> bool:
    """Read your Steam wishlist now (one question, no key). True: something was added or taken off."""
    steam_id = store.load_config().get("steam_id")
    if not steam_id or not _lock.acquire(blocking=False):
        return False
    try:
        if _seen["id"] == steam_id and time.time() - _seen["at"] < LOOK_SECONDS:
            return False
        before = wished()
        ids = set(deals.wishlist(steam_id, waits=()))
        _seen.update(at=time.time(), id=steam_id, ids=ids)
        return ids != before
    except deals.DealsError:
        return False
    finally:
        _lock.release()


def unpriced() -> bool:
    """Is there a game on your wishlist that the Deals page doesn't have yet?"""
    return bool(wished() - {int(r["appid"]) for r in (store.load_state().get("deals") or {}).get("rows") or [] if r.get("appid")})


def buttons(g: dict, wish: set[int]) -> dict[str, dict]:
    """{platform: {"url", "say", "exact": this game's own page (not a search), "wish": on your wishlist}}
    A PC game on Steam also has "app" and "sale": "pre" | "out" = it has a price to compare."""
    out, pages = {}, g.get("shops") if isinstance(g.get("shops"), dict) else {}
    known = {s: u for s, u in pages.items() if s in SITES and isinstance(u, str) and u.startswith(SITES[s]) and not re.search(r"[\s\"'<>]", u)}
    for on in g.get("on") or []:
        if on == "PC":
            other = next((s for s in ("Epic", "GOG") if s in known), "")
            if g.get("steam"):
                app = int(g["steam"])
                out[on] = {"url": f"https://store.steampowered.com/app/{app}/", "say": STEAM_SAYS.get(g.get("sale"), "Open on Steam"), "exact": True, "wish": app in wish,
                           "app": app, "sale": g.get("sale") if g.get("sale") in ("pre", "out") else ""}
            elif other:
                out[on] = {"url": known[other], "say": f"Open on {other}", "exact": True, "wish": False}
        elif on in known:
            out[on] = {"url": known[on], "say": f"Open on {on}", "exact": True, "wish": False}
        elif on in SEARCH:
            out[on] = {"url": SEARCH[on].format(quote(str(g.get("name") or ""), safe="")), "say": f"Find on {on}", "exact": False, "wish": False}
    return out
