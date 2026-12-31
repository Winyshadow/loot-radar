"""Deals: watches your Steam wishlist (plus games you add by hand) for discounts.

Every 6 hours (or when you press "Check deals now") it:
  * reads your Steam wishlist (IWishlistService, needs no key; the wishlist must be visible),
  * asks the Steam store for each game's price in your own currency,
  * asks GG.deals (official Prices API, free for hobby use, "Prices by GG.deals" credit required)
    for the cheapest key shop and its all-time low (GG.deals also sends the cheapest official
    store; it's kept in the data but not shown or pinged, since Steam's own price covers that),
  * and pings Discord when a game is at least N% off on Steam, or the key-shop price has just
    dropped to its lowest ever. Only for games you marked (marked), and one alert
    per sale: see should_ping for when a game may alert again.

Prices are shown in each source's own currency. GG.deals has no South Africa region, so its prices
also get an estimate in your currency (your Steam currency, or the one picked in Settings), using the
latest exchange rate (ExchangeRate-API, no key needed; the European Central Bank's rates via
Frankfurter as a backup), refreshed every 6 hours.
"""

from __future__ import annotations

import html
import re
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import requests

import alerts as alert_list
import notify
import store

STEAM_API = "https://api.steampowered.com"
STORE = "https://store.steampowered.com"
GG_API = "https://api.gg.deals/v1/prices/by-steam-app-id/"
GG_SUB_API = "https://api.gg.deals/v1/prices/by-steam-sub-id/"   # one edition (a Steam "package")
CHECK_SECONDS = 6 * 3600
RETRY_SECONDS = 30 * 60      # after a check that hit a problem: try again sooner
WISHLIST_WAITS = (5, 20)     # seconds between tries when Steam can't be reached
TIMEOUT = 25
HEADERS = {"User-Agent": "LootRadar (desktop app; deals check)"}
REGIONS = ("us", "eu", "gb", "au", "ca", "br", "pl", "de", "fr", "nl", "se", "dk", "no", "ch")

_lock = threading.Lock()


class DealsError(Exception):
    pass


# ------------------------------------------------------------------ sources
def wishlist(steam_id: str, waits: tuple = WISHLIST_WAITS) -> list[int]:
    """App IDs on your Steam wishlist, highest priority first. Empty if it's empty or hidden.
    A connection problem or a Steam error is tried again a couple of times, then raises DealsError
    (never an empty list, which would look like an empty or hidden wishlist)."""
    problem = ""
    for wait in (0, *waits):
        time.sleep(wait)
        try:
            r = requests.get(f"{STEAM_API}/IWishlistService/GetWishlist/v1/", params={"steamid": steam_id},
                             headers=HEADERS, timeout=TIMEOUT)
            if r.status_code != 200:
                problem = f"Steam answered with error {r.status_code}"
                continue
            items = (r.json().get("response") or {}).get("items") or []
            break
        except (requests.RequestException, ValueError) as exc:
            problem = "couldn't reach Steam (no internet, or Steam is down)" if isinstance(
                exc, (requests.ConnectionError, requests.Timeout)) else f"Steam's answer was unreadable ({exc.__class__.__name__})"
    else:
        raise DealsError(f"Couldn't read your Steam wishlist: {problem}.")
    items.sort(key=lambda i: (i.get("priority") or 0) or 10**6)
    return [int(i["appid"]) for i in items if i.get("appid")]


def home_currency(prices) -> str:
    """The currency most of these Steam prices are in: yours."""
    seen = Counter(p["currency"] for p in prices if p and p.get("currency"))
    return seen.most_common(1)[0][0] if seen else ""


def steam_prices(appids: list[int]) -> dict[int, dict]:
    """Steam store price per game, in your currency. Free or unlisted games come back without a price."""
    out = _steam_prices(appids)
    # Steam's answers come from shared caches, so now and then one was made for another country: ask again, with yours
    home = home_currency(out.values())
    wrong = [a for a, p in out.items() if p.get("currency") and p["currency"] != home]
    if wrong and len(wrong) * 2 < sum(bool(p.get("currency")) for p in out.values()) and home in CURRENCY_COUNTRY:
        out.update({a: p for a, p in _steam_prices(wrong, CURRENCY_COUNTRY[home]).items() if p.get("currency") == home})
    return out


def _steam_prices(appids: list[int], country: str = "") -> dict[int, dict]:
    out: dict[int, dict] = {}
    for i in range(0, len(appids), 50):
        chunk = appids[i:i + 50]
        try:
            r = requests.get(f"{STORE}/api/appdetails", params={"appids": ",".join(map(str, chunk)),
                             "filters": "price_overview", **({"cc": country} if country else {})}, headers=HEADERS, timeout=TIMEOUT)
            data = r.json() or {}
        except (requests.RequestException, ValueError) as exc:
            raise DealsError(f"Couldn't get prices from Steam ({exc.__class__.__name__}).") from exc
        for k, v in data.items():
            d = (v or {}).get("data") if (v or {}).get("success") else None
            po = d.get("price_overview") if isinstance(d, dict) else None
            if not po:  # free, not released yet, or not sold here (the name lookup says which)
                out[int(k)] = {"price": None}
                continue
            out[int(k)] = {
                "price": po.get("final", 0) / 100, "initial": po.get("initial", 0) / 100,
                "discount": int(po.get("discount_percent") or 0), "currency": po.get("currency", ""),
                "text": po.get("final_formatted") or "", "initial_text": po.get("initial_formatted") or "",
            }
        time.sleep(0.4)  # be gentle with the store API
    return out


def steam_basics(appid: int) -> dict:
    """Name and cover picture for one game (looked up once, then cached)."""
    try:
        r = requests.get(f"{STORE}/api/appdetails", params={"appids": appid, "filters": "basic"},
                         headers=HEADERS, timeout=TIMEOUT)
        d = (r.json() or {}).get(str(appid)) or {}
        data = d.get("data") if d.get("success") else None
    except (requests.RequestException, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {"name": data.get("name") or "", "image": data.get("header_image") or "", "free": bool(data.get("is_free"))}


# Steam's bulk lookup needs a country; we take it from the currency Steam shows your prices in.
CURRENCY_COUNTRY = {"ZAR": "ZA", "USD": "US", "EUR": "DE", "GBP": "GB", "AUD": "AU", "CAD": "CA", "NZD": "NZ",
                    "BRL": "BR", "PLN": "PL", "INR": "IN", "JPY": "JP", "CNY": "CN", "KRW": "KR", "RUB": "RU",
                    "TRY": "TR", "MXN": "MX", "CHF": "CH", "NOK": "NO", "SEK": "SE", "DKK": "DK", "SGD": "SG",
                    "HKD": "HK", "TWD": "TW", "PHP": "PH", "IDR": "ID", "MYR": "MY", "THB": "TH", "VND": "VN",
                    "UAH": "UA", "KZT": "KZ", "CLP": "CL", "PEN": "PE", "COP": "CO", "UYU": "UY", "ILS": "IL",
                    "SAR": "SA", "AED": "AE", "QAR": "QA", "KWD": "KW", "CRC": "CR"}


def steam_basics_bulk(api_key: str, appids: list[int], country: str = "US") -> dict[int, dict]:
    """Names, cover pictures, free / coming-soon for many games at once (needs your Steam API key)."""
    import json as _json
    out: dict[int, dict] = {}
    for i in range(0, len(appids), 100):
        req = {"ids": [{"appid": a} for a in appids[i:i + 100]], "context": {"language": "english", "country_code": country},
               "data_request": {"include_assets": True, "include_release": True}}
        try:
            r = requests.get(f"{STEAM_API}/IStoreBrowseService/GetItems/v1/",
                             params={"key": api_key, "input_json": _json.dumps(req)}, headers=HEADERS, timeout=TIMEOUT)
            items = (r.json().get("response") or {}).get("store_items") or []
        except (requests.RequestException, ValueError):
            break
        for it in items:
            if not it.get("appid") or not it.get("name"):
                continue
            a = it.get("assets") or {}
            fmt, header = a.get("asset_url_format") or "", a.get("header") or ""
            img = ("https://shared.akamai.steamstatic.com/store_item_assets/" + fmt.replace("${FILENAME}", header)) if fmt and header else ""
            out[int(it["appid"])] = {"name": it["name"], "image": img, "free": bool(it.get("is_free")),
                                     "soon": bool((it.get("release") or {}).get("is_coming_soon"))}
    return out


def _num(v):
    try:
        return round(float(v), 2) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def ggdeals_prices(key: str, appids: list[int], region: str = "", subs: bool = False) -> dict[int, dict]:
    """Cheapest official store and key shop (now and all-time low) per game, from GG.deals.
    subs=True: the ids are Steam package ids (one edition each) instead of game ids."""
    out: dict[int, dict] = {}
    for i in range(0, len(appids), 100):
        chunk = appids[i:i + 100]
        params = {"ids": ",".join(map(str, chunk)), "key": key}
        if region:
            params["region"] = region
        try:
            r = requests.get(GG_SUB_API if subs else GG_API, params=params, headers=HEADERS, timeout=TIMEOUT)
            j = r.json()
        except (requests.RequestException, ValueError) as exc:
            raise DealsError(f"Couldn't reach GG.deals ({exc.__class__.__name__}).") from exc
        if r.status_code != 200 or j.get("success") is False:
            data = j.get("data") if isinstance(j.get("data"), dict) else {}
            msg = data.get("message") or j.get("message") or f"HTTP {r.status_code}"
            if r.status_code in (401, 403):
                msg = "GG.deals didn't accept the API key. Check it in Settings → Deals."
            raise DealsError(f"GG.deals: {msg}")
        for k, v in (j.get("data") or {}).items():
            if not isinstance(v, dict):
                continue
            p = v.get("prices") if isinstance(v.get("prices"), dict) else v
            row = {
                "title": v.get("title") or "", "url": v.get("url") or "", "currency": p.get("currency") or "",
                "retail": _num(p.get("currentRetail")), "keyshop": _num(p.get("currentKeyshops")),
                "low_retail": _num(p.get("historicalRetail")), "low_keyshop": _num(p.get("historicalKeyshops")),
            }
            if row["retail"] == 0:  # free game: GG.deals' other numbers for it aren't meaningful
                row.update(retail=None, keyshop=None, low_retail=None, low_keyshop=None)
            out[int(k)] = row
        time.sleep(1)
    return out


# ------------------------------------------------------------------ editions and add-ons
# A game's full store details list every way to buy it ("package_groups": Standard, Deluxe, …),
# each with its own price, and say whether the app is itself an add-on (type "dlc") and for which game.
DETAILS_SECONDS = 6 * 3600       # editions are looked up again after this
DETAILS_PER_CHECK = 80           # at most this many lookups per deals check (big wishlists take turns)
DETAILS_WAIT = 1.0               # seconds between lookups in the background check (Steam limits these)
ADDON_TYPES = ("dlc", "music", "demo", "video", "episode", "series", "mod")   # shown apart from full games
_TAG = re.compile(r"<[^>]+>")
_ORIG = re.compile(r'<span[^>]*discount_original_price[^>]*>(.*?)</span>', re.S)
_PCT = re.compile(r"(\d+)\s*%")


def _plain(text: str) -> str:
    return " ".join(html.unescape(_TAG.sub(" ", text or "")).split())


def editions_from(data: dict, currency: str = "") -> list[dict]:
    """Every paid way to buy a game, cheapest first: [{sub, name, price, text, initial_text, discount, currency}]."""
    out, seen = [], set()
    for grp in data.get("package_groups") or []:
        for sub in (grp or {}).get("subs") or []:
            if not isinstance(sub, dict):
                continue
            pid, cents = sub.get("packageid"), sub.get("price_in_cents_with_discount")
            if not str(pid or "").isdigit() or int(pid) in seen or sub.get("is_free_license"):
                continue
            if not isinstance(cents, (int, float)) or cents <= 0:
                continue
            seen.add(int(pid))
            raw = str(sub.get("option_text") or "")
            m = _ORIG.search(raw)
            orig = _plain(m.group(1)) if m else ""
            text = _plain(_ORIG.sub(" ", raw))  # "The Blood of Dawnwalker - R 1 039.20"
            name, final = (text.rsplit(" - ", 1) if " - " in text else (text, ""))
            if not re.search(r"\d", final):    # not the usual "Name - price" shape: the page formats the price
                name, final = text, ""
            pct = int(sub.get("percent_savings") or 0)
            if not pct:
                pm = _PCT.search(str(sub.get("percent_savings_text") or ""))
                pct = int(pm.group(1)) if pm else 0
            out.append({"sub": int(pid), "name": name.strip() or data.get("name") or "", "price": round(cents / 100, 2),
                        "text": final.strip(), "initial_text": orig if pct else "", "discount": pct, "currency": currency})
    out.sort(key=lambda e: e["price"])
    return out


def app_details(appid: int, home: str = "", country: str = "") -> dict | None:
    """One game's full store details, boiled down: price, editions, add-on or not, picture.
    home: your currency; a price in another one is asked again for your country (see steam_prices). None if Steam couldn't be reached (an app Steam doesn't sell here comes back with ok=False)."""
    try:
        r = requests.get(f"{STORE}/api/appdetails", params={"appids": appid, **({"cc": country} if country else {})}, headers=HEADERS, timeout=TIMEOUT)
        if r.status_code == 429:
            return None
        d = (r.json() or {}).get(str(appid)) or {}
    except (requests.RequestException, ValueError):
        return None
    data = d.get("data") if d.get("success") else None
    if not isinstance(data, dict):
        return {"ok": False}
    po = data.get("price_overview") if isinstance(data.get("price_overview"), dict) else None
    steam = {"price": None} if not po else {
        "price": po.get("final", 0) / 100, "initial": po.get("initial", 0) / 100,
        "discount": int(po.get("discount_percent") or 0), "currency": po.get("currency", ""),
        "text": po.get("final_formatted") or "", "initial_text": po.get("initial_formatted") or "",
    }
    if home in CURRENCY_COUNTRY and not country and steam.get("currency") not in (None, "", home):
        return app_details(appid, home, CURRENCY_COUNTRY[home])
    full = data.get("fullgame") if isinstance(data.get("fullgame"), dict) else {}
    eds = editions_from(data, steam.get("currency") or "")
    return {
        "ok": True, "name": data.get("name") or "", "image": data.get("header_image") or "",
        "type": str(data.get("type") or "game").lower(), "free": bool(data.get("is_free")),
        "soon": bool((data.get("release_date") or {}).get("coming_soon")), "steam": steam,
        "for": {"appid": int(full["appid"]), "name": full.get("name") or ""} if str(full.get("appid") or "").isdigit() else None,
        "editions": eds if len(eds) > 1 else [],   # one way to buy it: nothing to choose between
    }


def details_many(appids: list[int], workers: int = 4, home: str = "") -> dict[int, dict]:
    """app_details for a handful of games at once (the search box: up to 10)."""
    if not appids:
        return {}
    with ThreadPoolExecutor(max_workers=min(workers, len(appids))) as ex:
        return {a: d for a, d in zip(appids, ex.map(lambda a: app_details(a, home), appids)) if d}


def edition_gg(cfg: dict, editions: list[dict], ceiling: float | None, gg: dict[int, dict] | None = None) -> None:
    """Add each edition's GG.deals prices (in place) from a by-package lookup."""
    for e in editions:
        g = (gg or {}).get(e["sub"]) or {}
        e["gg"] = screen_keyshop(g, {"price": e["price"]}, ceiling) if g else {}
        e["store_url"] = f"{STORE}/sub/{e['sub']}/"


def gg_for_editions(cfg: dict, editions: list[dict]) -> tuple[dict[int, dict], str]:
    """GG.deals prices per edition ({} and the problem if it couldn't be fetched)."""
    subs = sorted({e["sub"] for e in editions})
    if not subs or not cfg.get("ggdeals_key"):
        return {}, ""
    try:
        return ggdeals_prices(cfg["ggdeals_key"], subs, cfg.get("deals_region") or "", subs=True), ""
    except DealsError as exc:
        return {}, str(exc)


# ------------------------------------------------------------------ currency estimates
FX_SECONDS = 6 * 3600
FX_SYMBOLS = {"ZAR": "R", "USD": "$", "EUR": "€", "GBP": "£", "AUD": "A$", "CAD": "C$", "NZD": "NZ$", "INR": "₹",
              "JPY": "¥", "BRL": "R$", "PLN": "zł", "CHF": "CHF", "SEK": "kr", "NOK": "kr", "DKK": "kr"}


def _fetch_rates(base: str) -> dict | None:
    """Today's rates from `base` to every other currency, or None if both sources are down."""
    try:
        r = requests.get(f"https://open.er-api.com/v6/latest/{base}", headers=HEADERS, timeout=12)
        j = r.json()
        if j.get("result") == "success" and isinstance(j.get("rates"), dict):
            when = j.get("time_last_update_unix") or time.time()
            return {"rates": j["rates"], "date": time.strftime("%Y-%m-%d", time.gmtime(when)),
                    "source": "Exchange Rate API", "source_url": "https://www.exchangerate-api.com"}
    except (requests.RequestException, ValueError):
        pass
    try:  # backup: the European Central Bank's daily rates (fewer currencies, but includes ZAR)
        r = requests.get("https://api.frankfurter.dev/v1/latest", params={"base": base}, headers=HEADERS, timeout=12)
        j = r.json()
        if isinstance(j.get("rates"), dict) and j["rates"]:
            return {"rates": j["rates"], "date": j.get("date") or "",
                    "source": "European Central Bank (Frankfurter)", "source_url": "https://frankfurter.dev"}
    except (requests.RequestException, ValueError):
        pass
    return None


def fx_rates(base: str) -> dict | None:
    """Latest rates from `base`, fetched at most every 6 hours (older saved rates if offline)."""
    base = (base or "").upper()
    if not base:
        return None
    saved = (store.load_state().get("fx") or {}).get(base)
    if saved and time.time() - (saved.get("at") or 0) < FX_SECONDS:
        return saved
    fresh = _fetch_rates(base)
    if not fresh:
        return saved
    fresh["at"] = int(time.time())
    fx = dict(store.load_state().get("fx") or {})
    fx[base] = fresh
    store.patch_state(fx=fx)
    return fresh


def target_currency(cfg: dict, steam_currency: str) -> str:
    """The currency to estimate in: the one picked in Settings, else your Steam currency. "" = none."""
    pick = (cfg.get("deals_currency") or "").upper()
    if pick == "NONE":
        return ""
    return pick or (steam_currency or "").upper()


def fx_for(block: dict, cfg: dict) -> dict | None:
    """How to turn GG.deals prices in this deals block into estimates (None = no estimate needed)."""
    rows = block.get("rows") or []
    steam_cur = next(((r.get("steam") or {}).get("currency") for r in rows if (r.get("steam") or {}).get("currency")), "")
    gg_cur = next(((r.get("gg") or {}).get("currency") for r in rows if (r.get("gg") or {}).get("currency")), "")
    to = target_currency(cfg, steam_cur)
    if not gg_cur or not to or to == gg_cur.upper():
        return None
    rates = fx_rates(gg_cur)
    rate = ((rates or {}).get("rates") or {}).get(to)
    if not rate:
        return None
    return {"from": gg_cur.upper(), "to": to, "rate": float(rate), "date": rates.get("date") or "",
            "source": rates.get("source") or "", "source_url": rates.get("source_url") or "",
            "auto": not cfg.get("deals_currency")}


def approx(value, fx: dict | None) -> str:
    """'≈ R 165' for a GG.deals price, or '' when there's no estimate."""
    if value is None or not fx:
        return ""
    v = value * fx["rate"]
    sym = FX_SYMBOLS.get(fx["to"], fx["to"])
    return f"≈ {sym} {v:,.0f}" if v >= 100 else f"≈ {sym} {v:,.2f}"


# ------------------------------------------------------------------ fake key-shop listings
# Some resellers list games that aren't out yet at a made-up price (often about $105, the same on
# several games) before any official price exists. GG.deals passes these on as "the cheapest key"
# and, being the only price ever seen, "the lowest ever". We hide such prices instead of showing or
# pinging them.
KEY_MAX_RATIO = 1.5        # a key costing 50% more than the official store is not a real deal price
KEY_CEILING_USD = 80.0     # with no official price yet: above any normal launch price = placeholder


def key_ceiling(currency: str) -> float | None:
    """KEY_CEILING_USD in GG.deals' currency (None if no exchange rate is known)."""
    cur = (currency or "").upper()
    if cur in ("", "USD"):
        return KEY_CEILING_USD
    rate = ((fx_rates("USD") or {}).get("rates") or {}).get(cur)
    return KEY_CEILING_USD * float(rate) if rate else None


def screen_keyshop(g: dict, steam: dict, ceiling: float | None) -> dict:
    """The GG.deals row with a fake-looking key-shop price taken out (kept in "key_hidden" to show why)."""
    key, retail = g.get("keyshop"), g.get("retail")
    if key is None:
        return g
    why = ""
    if retail:
        if key > retail * KEY_MAX_RATIO:
            why = "far above the official store price"
    elif steam.get("price") is None and ceiling is not None and key > ceiling:
        why = "no official price yet, and higher than any normal launch price"
    if not why:
        return g
    return {**g, "keyshop": None, "low_keyshop": None, "key_hidden": {"price": key, "why": why}}


# ------------------------------------------------------------------ deciding what's a deal
def reasons(row: dict, min_discount: int, keyshops: bool, prev: dict | None) -> list[str]:
    """Why this game is worth a ping right now (empty = not a deal).
    "Lowest ever" only counts when the price has just dropped (or Steam has it on sale), so a game
    that has simply never been discounted doesn't count as a deal. It also needs an official price
    (Steam's or another store's) to compare with: a key for a game nobody sells yet can't be a deal."""
    out = []
    s, g, prev = row.get("steam") or {}, row.get("gg") or {}, prev or {}
    if (s.get("discount") or 0) >= min_discount:
        out.append("steam_sale")
    on_sale = (s.get("discount") or 0) > 0
    official = s.get("price") is not None or bool(g.get("retail"))
    if keyshops and official:  # the official-store price isn't used for pings (Steam's own price covers that)
        now, ever, before = g.get("keyshop"), g.get("low_keyshop"), prev.get("keyshop")
        if now is not None and ever is not None and now <= ever and (on_sale or (before is not None and now < before)):
            out.append("key_low")
    return out


# GG.deals only tells us the cheapest key-shop price, not which platform (DRM) or region that key
# is for, so every key-shop price carries this reminder.
KEY_REGION_TIP = ("**DRM:** GG.deals doesn't say which platform the cheapest key is for, and it's sometimes an "
                  "Xbox or other non-Steam key, so check it says **Steam**.\n"
                  "**Region:** **GLOBAL** or **ROW** (Rest of World) keys work in South Africa; EU-, US-, UK-, "
                  "Asia- or RU/CIS-only keys may not activate on your Steam account.\n"
                  "**Account/key:** buy a **game key** (\"Steam Key\" / \"CD Key\"), not an **account** or "
                  "\"gift\": accounts aren't yours and can be taken back.\n"
                  "\"All prices on GG.deals\" lists each offer.")

REASON_TEXT = {
    "steam_sale": "big Steam sale",
    "store_low": "lowest price ever (official stores)",
    "key_low": "lowest price ever (key shops)",
}


def marked(cfg: dict) -> set[int]:
    """The games you want deal alerts for ("Set my price" or "Any sale" on the Deals page). Never a whole wishlist."""
    ids = cfg.get("deals_alerts")
    if not isinstance(ids, list):  # never chosen: the games you added by hand
        ids = cfg.get("deals_extra") or []
    return {int(x) for x in ids if str(x).isdigit()}


def set_alert(appid: int, on: bool, price: float | None = None, currency: str = "") -> bool:
    """Alerts on or off for one game: on any sale, or (with a price) once it costs that or less.
    A sale that's already running goes on the list quietly; a price it already has is worth one alert,
    straight away. True when it's that price now."""
    with store.edit_config() as cfg:
        ids = marked(cfg)
        ids.add(appid) if on else ids.discard(appid)
        cfg["deals_alerts"] = sorted(ids)
        mine = {k: v for k, v in (cfg.get("deals_prices") or {}).items() if k != str(appid)}
        if on and price:
            mine[str(appid)] = {"price": round(float(price), 2), "currency": currency.upper()}
        cfg["deals_prices"] = mine
    now = int(time.time())
    row = next((r for r in (store.load_state().get("deals") or {}).get("rows") or [] if r.get("appid") == appid), None)
    want = own_prices(cfg).get(appid)
    offer = new = kept = None
    if want and row:
        told = (store.load_state().get("deal_own") or {}).get(str(appid))
        offer, new, kept = own_step(row, want, told, cfg.get("deals_keyshops", True), now)
    with store.edit_state() as state:
        state["deal_own"] = {**{k: v for k, v in (state.get("deal_own") or {}).items() if k != str(appid)}, **({str(appid): kept} if kept else {})}
    with alert_list.edit() as data:
        if not on or (want and not offer):
            data["items"].pop(f"deal:{appid}", None)
        elif offer:
            if new:
                data["items"].pop(f"deal:{appid}", None)
            alert_list.add(data["items"], own_item(row, want, offer, now))
        elif row and row.get("why"):
            alert_list.add(data["items"], alert_item(row, row["why"], now), seen=True)
    if new:
        tell([(row, own_item(row, want, offer, now))], cfg)
    return bool(offer)


# ------------------------------------------------------------------ your own price for a game
OWN_AGAIN = 1.03              # key-shop prices are converted, so they wobble a little with the exchange rate
OWN_OVER_SECONDS = 86400      # above your price for less than a day is the same offer (or a hiccup)


def own_prices(cfg: dict) -> dict[int, dict]:
    """{appid: {"price", "currency"}} for the marked games that have one. The other marked games: any sale."""
    marks, out = marked(cfg), {}
    for k, v in (cfg.get("deals_prices") or {}).items():
        if str(k).isdigit() and int(k) in marks and isinstance(v, dict) and _num(v.get("price")) and v.get("currency"):
            out[int(k)] = {"price": _num(v["price"]), "currency": str(v["currency"]).upper()}
    return out


def in_currency(value, cur: str, to: str) -> float | None:
    """A price in another currency at the latest rate (None: no price, or no rate)."""
    if value is None or not cur:
        return None
    if cur.upper() == to:
        return float(value)
    rate = ((fx_rates(cur) or {}).get("rates") or {}).get(to)
    return value * float(rate) if rate else None


def own_offers(row: dict, want: dict, keyshops: bool) -> list[dict]:
    """What it costs on Steam and at the cheapest key shop, in the currency of your price.
    A key only counts when the game has an official price (see reasons)."""
    s, g, cur = row.get("steam") or {}, row.get("gg") or {}, want["currency"]
    out = []
    p = in_currency(s.get("price"), s.get("currency") or "", cur)
    if p is not None:
        out.append({"at": "steam", "price": p, "about": s["currency"].upper() != cur})
    if keyshops and (s.get("price") is not None or g.get("retail")):
        p = in_currency(g.get("keyshop"), g.get("currency") or "", cur)
        if p is not None:
            out.append({"at": "key", "price": p, "about": g["currency"].upper() != cur})
    return sorted(out, key=lambda o: o["price"])


def own_step(row: dict, want: dict, last: dict | None, keyshops: bool, now: int) -> tuple[dict | None, bool, dict]:
    """(the offer at or under your price, is that news, what to remember). Told once; again only after
    it has been above your price for a day. A new price from you starts afresh."""
    if not last or last.get("price") != want["price"] or last.get("currency") != want["currency"]:
        last = {**want, "under": False}
    offers = own_offers(row, want, keyshops)
    best = offers[0] if offers else None
    if best and best["price"] <= want["price"]:
        new = not last["under"] or bool(last.get("over") and now - last["over"] >= OWN_OVER_SECONDS)
        return best, new, {**want, "under": True, "at": best["at"]}
    if last["under"]:
        missing = not best or last.get("at") not in [o["at"] for o in offers] and (last["at"] == "steam" or not row.get("gg"))
        if missing or best["price"] <= want["price"] * OWN_AGAIN:  # the shop didn't answer, or only the exchange rate moved
            return None, False, last
        return None, False, {**last, "over": last.get("over") or now}
    return None, False, last


def own_money(v: float, cur: str) -> str:
    """'R 250' or 'R 249.99'."""
    return f"{FX_SYMBOLS.get(cur, cur)} " + (f"{v:,.0f}" if abs(v - round(v)) < 0.005 else f"{v:,.2f}")


def own_item(row: dict, want: dict, offer: dict, now: int) -> dict:
    """A game at your price, as an entry on the Alerts page."""
    price = f"about {own_money(round(offer['price']) if offer['price'] >= 10 else offer['price'], want['currency'])}" if offer["about"] else own_money(offer["price"], want["currency"])
    where = "on Steam" if offer["at"] == "steam" else "at a key shop"
    text = f"{price} {where}. You asked for {own_money(want['price'], want['currency'])} or less."
    return {**alert_item(row, ["my_price"], now), "text": text[:1].upper() + text[1:], "want": want}


def tell(news: list[tuple[dict, dict]], cfg: dict, fx: dict | None = None) -> None:
    """The Windows pop-up and Discord message for these games: [(row, its alert)]."""
    if not news:
        return
    own = all(i["why"] == ["my_price"] for _, i in news)
    alert_list.popup_for("deals", [i for _, i in news], "At your price" if own else "Deal",
                         "games at your price" if own else "deals on games you marked", "alerts/deal", cfg)
    link = alert_list.hook("deals", cfg, cfg.get("deals_webhook") or cfg.get("discord_webhook") or "")
    if not link:
        return
    embeds = [deal_embed(r, i["why"], cfg.get("deals_keyshops", True), fx, i["text"] if i["why"] == ["my_price"] else "") for r, i in news]

    def send() -> None:
        sent = sum(len(embeds[i:i + 10]) for i in range(0, len(embeds), 10) if notify.send(link, embeds[i:i + 10]))
        if sent:
            store.log(f"Discord: {sent} new game deal{'s' if sent != 1 else ''}.")
    threading.Thread(target=send, daemon=True).start()


def deal_since(old: dict, rows: list[dict], now: int, told: dict) -> dict:
    """When each running deal was first seen: {appid: {"at", "last"}}, for "Newest deals first".
    `told` (deal_alerts) fills in the dates the first time this runs."""
    out = {k: v for k, v in old.items() if now - v["last"] < SALE_OVER_SECONDS}  # a short gap is the same deal
    for r in rows:
        g, key = r.get("gg") or {}, str(r["appid"])
        low = g.get("keyshop") is not None and g.get("low_keyshop") is not None and g["keyshop"] <= g["low_keyshop"]
        if r.get("on_sale") or low:
            at = out[key]["at"] if key in out else (told.get(key) or {}).get("at") if not old else None
            out[key] = {"at": at or now, "last": now}
            r["since"] = out[key]["at"]
    return out


CHEAPER = 0.9                    # "clearly cheaper": at least 10% under the price we last told you
SALE_OVER_SECONDS = 3 * 86400    # a sale back within this long is the same sale (or a hiccup)
KEY_LOW_AGAIN_SECONDS = 90 * 86400


def should_ping(why: list[str], row: dict, last: dict | None, now: float | None = None) -> bool:
    """Once per sale. Again only for a new sale, or when it's clearly cheaper than last time.

    `last` is what we remember about the last alert for this game. It's kept after the deal ends:
    "key_low" is only true at the moment the price drops, so forgetting it then made every tiny
    further drop look like a new deal."""
    if not why:
        return False
    if not last:
        return True
    now = time.time() if now is None else now
    told, prices = set(last.get("why") or []), last.get("prices") or {}

    def cheaper(price, before) -> bool:
        return price is not None and bool(before) and price <= before * CHEAPER

    if "steam_sale" in why:
        over = last.get("sale_over")
        if "steam_sale" not in told or (over and now - over >= SALE_OVER_SECONDS):
            return True
        if cheaper((row.get("steam") or {}).get("price"), prices.get("steam")):
            return True
    if "key_low" in why:
        if not prices.get("keyshop"):
            return "key_low" not in told
        if cheaper((row.get("gg") or {}).get("keyshop"), prices["keyshop"]):
            return True
        return "key_low" in told and now - (last.get("at") or 0) >= KEY_LOW_AGAIN_SECONDS
    return False


def remember(why: list[str], row: dict, last: dict | None, pinged: bool, now: int) -> dict | None:
    """What to keep about this game for next time (None: nothing yet)."""
    s, g = row.get("steam") or {}, row.get("gg") or {}
    if pinged:
        same_sale = last and not last.get("sale_over")
        return {"why": sorted(set(why) | set((last.get("why") or []) if same_sale else [])), "at": now,
                "prices": {"steam": s.get("price"), "retail": g.get("retail"), "keyshop": g.get("keyshop")}}
    if not last:
        return None
    out = dict(last)
    if "steam_sale" in why:
        out.pop("sale_over", None)  # still on, or back after a hiccup
    elif "steam_sale" in (out.get("why") or []) and s.get("price") is not None:  # not when prices just didn't load
        out.setdefault("sale_over", now)
    return out


def alert_item(row: dict, why: list[str], now: int) -> dict:
    """This deal as an entry on the Alerts page."""
    s, g = row.get("steam") or {}, row.get("gg") or {}
    bits = []
    if s.get("discount"):
        bits.append(f"{s['discount']}% off on Steam: {s.get('text') or _money(s.get('price'), s.get('currency', ''))}")
    if "key_low" in why:
        bits.append(f"lowest key-shop price ever: {_money(g.get('keyshop'), g.get('currency', ''))}")
    text = "; ".join(bits)
    return {"id": f"deal:{row['appid']}", "kind": "deal", "title": row["name"], "game": row["name"], "platform": "Steam",
            "text": text[:1].upper() + text[1:], "url": row["store_url"], "gg_url": row.get("gg_url") or "",
            "image": row.get("image") or "", "appid": row["appid"], "ts": now, "why": why, "discount": s.get("discount") or 0,
            "price_text": s.get("text") or "", "initial_text": s.get("initial_text") or "",
            "keyshop": g.get("keyshop") if "key_low" in why else None, "key_currency": g.get("currency") or ""}


def update_alert_list(rows: list[dict], pinged: set[int], now: int, loaded: bool, marks: set[int], own: dict | None = None) -> None:
    """Bring the Alerts page's deals in line with this check: new ones on top, prices refreshed,
    ended ones gone. Only games you marked (`marks`). `loaded`: every price source answered (else nothing is taken off).
    `own`: {appid: its alert, or None when it's above your price} for the games with your own price."""
    with alert_list.edit() as data:
        items, keep = data["items"], set()
        for key in [k for k, i in items.items() if i.get("kind") == "deal" and i.get("appid") not in marks]:
            items.pop(key)
        for row in rows:
            if row["appid"] not in marks:
                continue
            key, why = f"deal:{row['appid']}", row.get("why") or []
            old = items.get(key)
            if row["appid"] in (own or {}):
                item = own[row["appid"]]
                if not item:
                    continue
                if row["appid"] in pinged:
                    items.pop(key, None)
                alert_list.add(items, item, seen=row["appid"] not in pinged)
            elif row["appid"] in pinged:
                items.pop(key, None)  # a new sale is a new alert, also if you'd seen the last one
                alert_list.add(items, alert_item(row, why, now))
            elif "steam_sale" in why:  # already told about (or before this page existed): quietly there
                merged = sorted(set(why) | set((old or {}).get("why") or []))
                alert_list.add(items, alert_item(row, merged, now), seen=True)
            elif old and "key_low" in (old.get("why") or []):
                g = row.get("gg") or {}
                if g.get("keyshop") is None or not old.get("keyshop") or g["keyshop"] > old["keyshop"] * 1.05:
                    continue  # the low price is gone
                alert_list.add(items, alert_item(row, ["key_low"], now))
            else:
                continue
            keep.add(key)
        if loaded:
            for key in [k for k, i in items.items() if i.get("kind") == "deal" and k not in keep]:
                items.pop(key)


def _money(v, cur: str) -> str:
    return "" if v is None else (f"{cur} {v:,.2f}".strip() if cur else f"{v:,.2f}")


def deal_embed(row: dict, why: list[str], keyshops: bool, fx: dict | None = None, text: str = "") -> dict:
    s, g = row.get("steam") or {}, row.get("gg") or {}
    fx = fx if fx and fx.get("from") == (g.get("currency") or "").upper() else None

    def gg_money(v):
        est = approx(v, fx)
        return _money(v, g.get("currency")) + (f" ({est})" if est else "")

    fields = []
    if s.get("price") is not None:
        val = s.get("text") or _money(s["price"], s.get("currency", ""))
        if s.get("discount"):
            val = f"**{val}** ~~{s.get('initial_text') or _money(s.get('initial'), s.get('currency', ''))}~~ (−{s['discount']}%)"
        fields.append({"name": "Steam", "value": val, "inline": True})
    if keyshops and g.get("keyshop") is not None:
        low = " 🏆 lowest ever" if g.get("low_keyshop") is not None and g["keyshop"] <= g["low_keyshop"] else ""
        fields.append({"name": "Key shop (reseller)", "value": gg_money(g["keyshop"]) + low, "inline": True})
        fields.append({"name": "⚠️ Before buying a key, check DRM · region · account/key", "value": KEY_REGION_TIP, "inline": False})
    links = [f"[Steam page]({row['store_url']})"] + ([f"[All prices on GG.deals]({g['url']})"] if g.get("url") else [])
    fields.append({"name": "Links", "value": " · ".join(links), "inline": False})
    embed = {
        "title": f"🏷️ Deal: {row.get('name') or row['appid']}",
        "url": row["store_url"],
        "description": text or "Why: " + ", ".join(REASON_TEXT.get(w, w) for w in why),
        "color": notify.GREEN,
        "fields": fields,
        "image": {"url": row.get("image") or f"https://cdn.cloudflare.steamstatic.com/steam/apps/{row['appid']}/header.jpg"},
    }
    if g:
        foot = "Prices by GG.deals"
        if fx:
            one = f"{FX_SYMBOLS.get(fx['from'], fx['from'])}1 = {FX_SYMBOLS.get(fx['to'], fx['to'])} {fx['rate']:,.2f}"
            foot += f" · ≈ amounts are estimates at {one} (rates by {fx['source']}, {fx['date']})"
        embed["footer"] = {"text": foot}
    return embed


# ------------------------------------------------------------------ the check
def due() -> bool:
    cfg, state = store.load_config(), store.load_state()
    every = RETRY_SECONDS if (state.get("deals") or {}).get("errors") else CHECK_SECONDS
    return bool(cfg.get("deals_enabled")) and time.time() - (state.get("last_deals_check") or 0) > every


def check(force: bool = False, ping: bool = True) -> dict:
    """Refresh every watched game's prices and ping new deals. Returns the saved deals block."""
    if not _lock.acquire(blocking=False):
        return store.load_state().get("deals") or {}
    try:
        return _check(force, ping)
    finally:
        _lock.release()


def _check(force: bool, ping: bool) -> dict:
    cfg, state = store.load_config(), store.load_state()
    if not cfg.get("deals_enabled") and not force:
        return state.get("deals") or {}
    now = int(time.time())
    errors, source = [], []
    wish: list[int] = []
    wish_stale = False
    prev_block = state.get("deals") or {}
    if cfg.get("steam_id"):
        try:
            wish = wishlist(cfg["steam_id"])
            source.append("wishlist")
        except DealsError as exc:
            # Keep the games from the last check (prices still refresh) instead of an empty list.
            wish = [int(r["appid"]) for r in prev_block.get("rows") or [] if not r.get("manual") and r.get("appid")]
            wish_stale = bool(wish)
            errors.append(str(exc) + (" Showing the games from your last check; trying again in 30 minutes."
                                      if wish_stale else " Trying again in 30 minutes."))
    extra = [int(x) for x in cfg.get("deals_extra") or [] if str(x).isdigit()]
    watch = list(dict.fromkeys(wish + extra))
    names = dict(state.get("deal_names") or {})
    steam: dict[int, dict] = {}
    gg: dict[int, dict] = {}
    if watch:
        try:
            steam = steam_prices(watch)
        except DealsError as exc:
            errors.append(str(exc))
        if cfg.get("ggdeals_key"):
            try:
                gg = ggdeals_prices(cfg["ggdeals_key"], watch, cfg.get("deals_region") or "")
            except DealsError as exc:
                errors.append(str(exc))
        missing = [a for a in watch if str(a) not in names]
        if missing and cfg.get("steam_api_key"):  # all names and pictures in a few calls
            cur = next((p.get("currency") for p in steam.values() if p.get("currency")), "")
            for a, info in steam_basics_bulk(cfg["steam_api_key"], missing, CURRENCY_COUNTRY.get(cur, "US")).items():
                names[str(a)] = info
        looked = 0
        for a in watch:  # without a Steam key (or for any it missed): a few per check
            if str(a) not in names and looked < 25:
                info = steam_basics(a)
                if info:
                    names[str(a)] = info
                looked += 1
                time.sleep(0.3)

    # Every edition of each game (Standard, Deluxe, …) with its own price: one store lookup per game,
    # refreshed on each regular check; a big wishlist takes turns (oldest first).
    eds_state = {k: v for k, v in (state.get("deal_editions") or {}).items() if k.isdigit() and int(k) in watch}
    due_ids = sorted((a for a in watch if now - ((eds_state.get(str(a)) or {}).get("at") or 0) > DETAILS_SECONDS - 900),
                     key=lambda a: (eds_state.get(str(a)) or {}).get("at") or 0)[:DETAILS_PER_CHECK]
    for n, a in enumerate(due_ids):
        d = app_details(a, home_currency(steam.values()))
        if d is None:  # Steam is busy or unreachable: the rest wait for the next check
            break
        eds_state[str(a)] = {"at": now, "list": (d.get("editions") or []) if d.get("ok") else []}
        if n + 1 < len(due_ids):
            time.sleep(DETAILS_WAIT)
    all_eds = [e for a in watch for e in (eds_state.get(str(a)) or {}).get("list") or []]
    eds_gg, _ = gg_for_editions(cfg, all_eds) if all_eds else ({}, "")

    prev_prices = state.get("deal_prices") or {}
    alerts = dict(state.get("deal_alerts") or {})
    keyshops = cfg.get("deals_keyshops", True)
    min_disc = int(cfg.get("deals_min_discount") or 50)
    pinged: set[int] = set()
    fresh = store.load_config()  # what you marked while the prices were loading
    marks, wants_own = marked(fresh), own_prices(fresh)
    own_told = store.load_state().get("deal_own") or {}
    own_told = {k: v for k, v in own_told.items() if k.isdigit() and int(k) in wants_own}
    own: dict[int, dict | None] = {}
    # state.json was lost (see store.STATE_LOST): note today's deals without pinging them again
    if state.get("quiet_deals"):
        ping = False
    fx = fx_for({"rows": [{"steam": steam.get(a) or {}, "gg": gg.get(a) or {}} for a in watch]}, cfg) if gg else None
    rows, news = [], []
    ceiling = key_ceiling(next((v.get("currency") for v in gg.values() if v.get("currency")), "")) if gg else None
    for a in watch:
        info, g = names.get(str(a)) or {}, screen_keyshop(gg.get(a) or {}, steam.get(a) or {}, ceiling)
        row = {
            "appid": a, "name": info.get("name") or g.get("title") or f"App {a}", "image": info.get("image") or "",
            "store_url": f"{STORE}/app/{a}/", "gg_url": g.get("url") or "", "manual": a in extra and a not in wish,
            "steam": steam.get(a) or {}, "gg": g, "free": bool(info.get("free")), "soon": bool(info.get("soon")),
        }
        row["editions"] = [dict(e) for e in (eds_state.get(str(a)) or {}).get("list") or []]
        edition_gg(cfg, row["editions"], ceiling, eds_gg)
        why = reasons(row, min_disc, keyshops, prev_prices.get(str(a)))
        row["why"] = why
        # "On sale" also when only one edition is discounted (pings still follow the game's main price)
        row["on_sale"] = (row["steam"].get("discount") or 0) > 0 or any(e.get("discount") for e in row["editions"])
        row["new_low"] = any(w in ("store_low", "key_low") for w in why)
        rows.append(row)
        last = alerts.get(str(a))
        new = should_ping(why, row, last, now)
        if new and ping and a in marks and a not in wants_own:
            pinged.add(a)
            news.append((row, alert_item(row, why, now)))
        if a in wants_own:
            offer, own_new, own_told[str(a)] = own_step(row, wants_own[a], own_told.get(str(a)), keyshops, now)
            own[a] = own_item(row, wants_own[a], offer, now) if offer else None
            if own_new and ping:
                pinged.add(a)
                news.append((row, own[a]))
        kept = remember(why, row, last, new, now)
        if kept:
            alerts[str(a)] = kept
    update_alert_list(rows, pinged, now, loaded=not errors, marks=marks, own=own)
    since = deal_since(state.get("deal_since") or {}, rows, now, state.get("deal_alerts") or {})
    if pinged:
        names_new = [r["name"] for r in rows if r["appid"] in pinged]
        store.log("New deals: " + ", ".join(names_new[:8]) + (f" and {len(names_new) - 8} more" if len(names_new) > 8 else "") + ".")
        tell(news, fresh, fx)
    best = lambda r: max([r["steam"].get("discount") or 0] + [e.get("discount") or 0 for e in r["editions"]])
    rows.sort(key=lambda r: (-best(r), not r["new_low"], r["name"].lower()))
    block = {
        "updated": now, "errors": errors, "source": source, "wishlist_count": len(wish), "extra_count": len(extra),
        "wishlist_failed": bool(cfg.get("steam_id")) and "wishlist" not in source, "wishlist_stale": wish_stale,
        "has_gg": bool(cfg.get("ggdeals_key")), "rows": rows, "fx": fx,
    }
    new_prices = {str(r["appid"]): {"retail": r["gg"].get("retail"), "keyshop": r["gg"].get("keyshop")}
                  for r in rows if r["gg"] or not errors}
    store.patch_state(  # after a problem, prices that couldn't be fetched keep their last known values
        deals=block, deal_names=names, deal_alerts=alerts, last_deals_check=now, deal_editions=eds_state, deal_since=since, deal_own=own_told,
        deal_prices={**prev_prices, **new_prices} if errors else new_prices,
        # a quiet start ends after a check where everything loaded
        quiet_deals=bool(state.get("quiet_deals")) and bool(errors),
    )
    if errors:
        store.log("Deals check: " + " ".join(errors), "warn")
    return block


# ------------------------------------------------------------------ search (Deals page search box)
SEARCH_CACHE_SECONDS = 10 * 60   # the same search again within 10 minutes is answered from memory
SEARCH_MAX = 10                  # Steam's store search returns up to 10 games
HEADER_IMG = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{}/header.jpg"
_search_cache: dict[str, tuple[float, dict]] = {}


def steam_search(term: str, country: str = "") -> list[dict]:
    """Games on the Steam store matching a name (Steam's own store search)."""
    params = {"term": term, "l": "english"}
    if country:
        params["cc"] = country
    try:
        r = requests.get(f"{STORE}/api/storesearch/", params=params, headers=HEADERS, timeout=TIMEOUT)
        j = r.json() or {}
    except (requests.RequestException, ValueError) as exc:
        raise DealsError(f"Couldn't reach the Steam store to search ({exc.__class__.__name__}).") from exc
    out, seen = [], set()
    for it in j.get("items") or []:
        if not isinstance(it, dict) or it.get("type") != "app" or not str(it.get("id") or "").isdigit():
            continue
        a = int(it["id"])
        if a in seen:
            continue
        seen.add(a)
        # The search's own picture is a small capsule; the store's usual header picture looks better
        # (the page falls back to the small one if a game has no header at the usual address).
        out.append({"appid": a, "name": it.get("name") or "", "image": HEADER_IMG.format(a), "image_small": it.get("tiny_image") or ""})
    return out[:SEARCH_MAX]


def search(term: str) -> dict:
    """Search results for the Deals page: Steam price and, with a GG.deals key, the cheapest key shop.

    A Steam store link or app ID finds that one game. Nothing is saved: Watch (/api/deals/watch)
    adds a game to the deals list."""
    term = " ".join(str(term or "").split())[:100]
    cfg, state = store.load_config(), store.load_state()
    key = term.lower()
    hit = _search_cache.get(key)
    if hit and time.time() - hit[0] < SEARCH_CACHE_SECONDS:
        found = hit[1]
    else:
        block = state.get("deals") or {}
        cur = home_currency(r.get("steam") for r in block.get("rows") or [])
        appid = appid_from(term)
        games: list[dict] = []
        if appid:  # a store link, or a number that may be an app ID ("570") or part of a name ("2077")
            info = (state.get("deal_names") or {}).get(str(appid)) or steam_basics(appid)
            if info.get("name") or "/app/" in term:
                games.append({"appid": appid, "name": info.get("name") or f"App {appid}", "image": info.get("image") or "",
                              "free": bool(info.get("free"))})
        if "/app/" not in term:
            games += [g for g in steam_search(term, CURRENCY_COUNTRY.get(cur, "")) if g["appid"] != appid]
            games = games[:SEARCH_MAX]
        ids = [g["appid"] for g in games]
        errors: list[str] = []
        det = details_many(ids, home=cur)  # price, every edition, add-on or not, picture
        missed = [a for a in ids if a not in det]
        if ids and len(missed) == len(ids):
            errors.append("Couldn't get prices from the Steam store just now. Try again in a minute.")
        sold = [a for a in ids if (det.get(a) or {}).get("ok")]
        gg: dict[int, dict] = {}
        eds_gg: dict[int, dict] = {}
        if cfg.get("ggdeals_key") and sold:
            try:
                gg = ggdeals_prices(cfg["ggdeals_key"], sold, cfg.get("deals_region") or "")
            except DealsError as exc:
                errors.append(str(exc))
            if not errors:
                eds_gg, _ = gg_for_editions(cfg, [e for a in sold for e in det[a]["editions"]])
        ceiling = key_ceiling(next((v.get("currency") for v in gg.values() if v.get("currency")), "")) if gg else None
        rows = []
        for g in games:
            a = g["appid"]
            d = det.get(a) or {"ok": True, "name": g["name"], "image": "", "type": "game", "steam": {}, "editions": [],
                               "for": None, "free": bool(g.get("free")), "soon": False}  # Steam didn't answer for this one
            if not d.get("ok"):
                continue  # Steam doesn't sell it here (removed, or not in your region)
            edition_gg(cfg, d["editions"], ceiling, eds_gg)
            rows.append({
                "appid": a, "name": d["name"] or g["name"] or f"App {a}", "image": d["image"] or g["image"],
                "image_small": g.get("image_small") or "", "store_url": f"{STORE}/app/{a}/", "steam": d["steam"],
                "gg": screen_keyshop(gg.get(a) or {}, d["steam"], ceiling), "free": d["free"], "soon": d["soon"],
                "kind": "addon" if d["type"] in ADDON_TYPES else "game", "for": d["for"], "editions": d["editions"],
            })
        for r in rows:
            r["gg_url"] = r["gg"].get("url") or ""
        if missed and not errors:
            errors.append(f"Steam didn't send prices for {len(missed)} of these; search again in a minute.")
        found = {"rows": rows, "errors": errors}
        if not errors:  # don't keep a half-failed search
            _search_cache[key] = (time.time(), found)
        for k in [k for k, (at, _) in _search_cache.items() if time.time() - at > SEARCH_CACHE_SECONDS]:
            _search_cache.pop(k, None)
    # Which results you already watch is worked out fresh each time (you may have just pressed Watch)
    extra = {int(x) for x in cfg.get("deals_extra") or [] if str(x).isdigit()}
    wish = {int(r["appid"]) for r in (state.get("deals") or {}).get("rows") or [] if r.get("appid") and not r.get("manual")}
    rows = [{**r, "watching": "wishlist" if r["appid"] in wish else "added" if r["appid"] in extra else ""}
            for r in found["rows"]]
    fx = None
    if any(r["gg"] for r in rows):
        try:
            fx = fx_for({"rows": rows}, cfg)
        except Exception:
            fx = None
    return {"query": term, "rows": rows, "errors": found["errors"], "has_gg": bool(cfg.get("ggdeals_key")), "fx": fx}


def appid_from(text: str) -> int | None:
    """A Steam store link (…/app/1245620/…) or a plain app ID."""
    text = str(text).strip()
    m = re.search(r"/app/(\d+)", text) or re.fullmatch(r"(\d{1,9})", text)
    return int(m.group(1)) if m else None


def test_ping() -> bool:
    cfg = store.load_config()
    hook = cfg.get("deals_webhook") or cfg.get("discord_webhook") or ""
    row = {"appid": 1245620, "name": "ELDEN RING (test message)", "store_url": f"{STORE}/app/1245620/", "image": "",
           "steam": {"price": 424.5, "initial": 849.0, "discount": 50, "currency": "ZAR", "text": "R 424.50",
                     "initial_text": "R 849.00"},
           "gg": {"retail": 29.99, "keyshop": 24.10, "low_retail": 29.99, "low_keyshop": 24.10, "currency": "USD",
                  "url": "https://gg.deals/"}}
    fx = fx_for({"rows": [row]}, cfg)
    return notify.send(hook, [deal_embed(row, ["steam_sale", "key_low"], cfg.get("deals_keyshops", True), fx)],
                       content="Test from Loot Radar: this is what a deal ping looks like.")
