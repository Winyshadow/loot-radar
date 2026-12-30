"""Where to wishlist or buy a game: its page in each store, for trailers.py and releases.py.

IGDB knows the pages (websites and external_games). Steam itself tells which of them you can already
pre-order (no key; Valve doesn't document this: without an answer the button just says "Open on Steam").
We only make links, we never read the console stores. A game gets:

    "steam": app id, "sale": "soon" (wishlist only) | "pre" (pre-order) | "out" | "free" (out, costs nothing),
    "shops": {"Epic" | "GOG" | "PlayStation" | "Xbox" | "Nintendo": address}
"""

import json
import re

import requests

FIELDS = "websites.url,external_games.url"
ITEMS = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
HEADERS = {"User-Agent": "LootRadar (store links)"}
AT_ONCE = 150
LANG = r"(?:[a-z]{2}(?:-[a-z]{2,4})?/)?"
# Addresses without a country: PlayStation and Xbox then open the shop of your own country. A PlayStation "product"
# page is for one part of the world only, so that isn't used (Loot Radar searches by name instead).
PAGES = [
    ("Epic", rf"store\.epicgames\.com/{LANG}p/([\w-]+)", "https://store.epicgames.com/p/{}"),
    ("GOG", rf"gog\.com/{LANG}game/(\w+)", "https://www.gog.com/game/{}"),
    ("PlayStation", rf"store\.playstation\.com/{LANG}concept/(\d+)", "https://store.playstation.com/concept/{}"),
    ("Xbox", rf"xbox\.com/{LANG}games/store/[^/?#]+/(\w{{12}})\b", "https://www.xbox.com/games/store/game/{}"),
    ("Xbox", rf"microsoft\.com/{LANG}(?:store/)?(?:p|apps|productid)/(?:[^/?#]+/)?(\w{{12}})\b", "https://www.xbox.com/games/store/game/{}"),
    ("Nintendo", r"nintendo\.com/us/store/products/([\w-]+)", "https://www.nintendo.com/us/store/products/{}/"),
]


def links(g: dict) -> dict:
    """{"steam": app id, "shops": {store: address}}, only what IGDB has."""
    urls = [str((x or {}).get("url") or "") for key in ("websites", "external_games") for x in g.get(key) or [] if isinstance(x, dict)]
    out: dict = {}
    for url in urls:
        m = re.match(r"https?://store\.steampowered\.com/app/(\d+)", url)
        if m and "steam" not in out:
            out["steam"] = int(m.group(1))
    shops: dict[str, str] = {}
    for store, pattern, page in PAGES:
        for url in urls:
            m = re.match(r"https?://(?:www\.)?" + pattern, url, re.I)
            if m:
                shops.setdefault(store, page.format(m.group(1)))
    return {**out, "shops": shops} if shops else out


def sale(item: dict) -> str:
    if not item.get("visible"):
        return "gone"
    if not (item.get("release") or {}).get("is_coming_soon"):
        return "free" if item.get("is_free") else "out"
    return "pre" if item.get("best_purchase_option") else "soon"


def ask_steam(games: list[dict]) -> None:
    """Puts "sale" on the games. One that Steam doesn't show (anymore) loses its Steam page."""
    ids, said = sorted({g["steam"] for g in games if g.get("steam")}), {}
    for n in range(0, len(ids), AT_ONCE):
        q = {"ids": [{"appid": a} for a in ids[n:n + AT_ONCE]], "context": {"language": "english", "country_code": "US"},
             "data_request": {"include_release": True, "include_all_purchase_options": True}}
        try:
            r = requests.get(ITEMS, params={"input_json": json.dumps(q)}, headers=HEADERS, timeout=60)
            r.raise_for_status()
            items = (r.json().get("response") or {}).get("store_items") or []
        except (requests.RequestException, ValueError, AttributeError) as exc:
            print(f"Steam didn't answer ({exc.__class__.__name__}): these buttons just say Open on Steam.")
            continue
        said.update({i["appid"]: sale(i) for i in items if isinstance(i, dict) and i.get("appid") and i.get("success") == 1})
    for g in games:
        what = said.get(g.get("steam"))
        if what == "gone":
            del g["steam"]
        elif what:
            g["sale"] = what
    count = lambda what: sum(g.get("sale") == what for g in games)
    print(f"Steam pages: {sum('steam' in g for g in games)} of {sum('PC' in g['on'] for g in games)} PC games ({count('soon')} to wishlist, {count('pre')} to pre-order, {count('out')} for sale, {count('free')} free). "
          + ", ".join(f"{s}: {sum(s in (g.get('shops') or {}) for g in games)}" + (f" of {sum(s in g['on'] for g in games)}" if s in ("PlayStation", "Xbox", "Nintendo") else "") for s in ("Epic", "GOG", "PlayStation", "Xbox", "Nintendo")) + ".")
