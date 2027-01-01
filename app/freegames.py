"""Free games: everything you can claim for keeps right now, for Loot: Free games.

Every 3 hours it asks
  * GamerPower (https://www.gamerpower.com/api-read; free, no key, needs a link back) for every live
    giveaway of a full game, on all platforms, and
  * Epic's own store page data for its official free games: a backup, and the exact end time
    (GamerPower only gives a day).
It also looks again right after a giveaway ends, and soon after one goes missing (next_looks).
Every giveaway is listed. Scores only help you choose: they never hide a game by themselves.

Scores come from more than one place, because not every game is on Steam:
  * Steam: how many players recommend it, out of how many reviews,
  * Metacritic's critic score, when Steam's store page shows one,
  * IGDB: critic and player scores for any platform. IGDB's key may not be shared, so a scheduled job
    on GitHub (.github/workflows/scores.yml) looks the current free games up and publishes a small
    file, which this reads.
"""

from __future__ import annotations

import calendar
import re
import threading
import time
from datetime import datetime, timezone

import requests

import alerts
import checks
import gamescan
import notify
import steam
import store

GAMERPOWER = "https://www.gamerpower.com/api/giveaways"
EPIC = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"
SCORES_URL = "https://raw.githubusercontent.com/Winyshadow/loot-radar/scores/scores.json"
STEAM_SEARCH = "https://store.steampowered.com/api/storesearch/"
STEAM_DETAILS = "https://store.steampowered.com/api/appdetails"
STEAM_ITEMS = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
HEADER_IMG = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{}/header.jpg"
HEADERS = {"User-Agent": "LootRadar (desktop app; free games check)"}
TIMEOUT = 25
CHECK_SECONDS = 3 * 3600
RETRY_SECONDS = 30 * 60
OWN_RULE = 1                # what counts as "already yours" changed (3.0.1): check once, straight after the update
SCORE_SECONDS = 3 * 86400   # look a game's scores up again after this long
SCORES_PER_CHECK = 60
WARN_SECONDS = 24 * 3600    # "ends soon"

# A giveaway that goes missing before its end may be a hiccup, so it's only taken off when a later check
# misses it too. That's soon for a few; when many vanish at once it's probably the source, so wait longer.
GONE_SECONDS = 10 * 60
GONE_FEW = 5
AFTER_END = (5 * 60, 35 * 60)   # look again this long after one ends (twice: Epic's next game can be a bit late)
EPIC_KEEP_SECONDS = 7 * 86400   # remember when Epic's own giveaways ended: GamerPower can list them for longer

# "Well rated": good according to any one of these, or simply very widely played.
STEAM_GOOD, STEAM_MIN_REVIEWS, STEAM_BIG = 80, 500, 10_000
CRITIC_GOOD, CRITIC_MIN = 75, 3
PLAYER_GOOD, PLAYER_MIN = 80, 20

_lock = threading.Lock()


# ------------------------------------------------------------------ reading the sources
_STORE_WORDS = (
    ("epic", "Epic"), ("steam", "Steam"), ("gog", "GOG"), ("itch", "itch.io"), ("indiegala", "IndieGala"),
    ("ubisoft", "Ubisoft"), ("uplay", "Ubisoft"), ("stove", "Stove"), ("amazon", "Amazon"), ("prime", "Amazon"),
    ("origin", "EA"), ("ea app", "EA"), ("battle.net", "Battle.net"), ("microsoft", "Xbox"), ("xbox", "Xbox"),
    ("playstation", "PlayStation"), ("ps4", "PlayStation"), ("ps5", "PlayStation"),
    ("switch", "Nintendo"), ("nintendo", "Nintendo"), ("oculus", "Meta Quest"), ("rift", "Meta Quest"),
    ("android", "Android"), ("ios", "iOS"),
)


def platform_of(title: str, platforms: str) -> str:
    """The shop you claim it from. The name in brackets says it best ("(IndieGala)"), then the list."""
    for text in re.findall(r"\(([^)]*)\)", title)[::-1] + [p.strip() for p in platforms.split(",")]:
        for word, name in _STORE_WORDS:
            if re.search(rf"\b{re.escape(word)}", text, re.I):
                phone = re.search(r"\(mobile\)", title, re.I) or (re.search(r"\b(android|ios)\b", platforms, re.I) and not re.search(r"\bpc\b", platforms, re.I))
                return "Epic mobile" if name == "Epic" and phone else name  # free in Epic's phone app only
    return "Other"


# Sites that hand out keys. The game is on Steam, but you don't get it there: you need an account on that
# site, and sometimes points you can only earn there. The page must say so (never "Claim on Steam").
_KEY_SITES = (("alienware", "Alienware Arena"), ("fanatical", "Fanatical"), ("humble", "Humble Bundle"), ("indiegala", "IndieGala"),
              ("gleam", "Gleam"), ("steelseries", "SteelSeries"), ("lenovo", "Lenovo"), ("intel", "Intel"), ("discord", "Discord"))


def key_site(title: str, instructions: str) -> tuple[str, str]:
    """("Alienware Arena", "10 ARP") when this is a key from another site, else ("", "")."""
    if not (re.search(r"\bkeys?\s+giveaway\b", title, re.I)
            or re.search(r"\b(?:unlock|get|claim|redeem|reveal)\b[^.]*\bkey\b|\bactivate a product\b", instructions, re.I)):
        return "", ""
    site = next((name for word, name in _KEY_SITES if re.search(rf"\b{word}\b", f"{title} {instructions}", re.I)), "another site")
    points = re.search(r"\b(\d+)\s*ARP\b", instructions)
    return site, f"{points.group(1)} ARP" if points else ""


def clean_title(title: str) -> str:
    """'Dwarven Realms (Steam) Key Giveaway' -> 'Dwarven Realms'."""
    t = re.sub(r"\s*\b(?:steam\s+)?(?:key\s+)?giveaway\s*$", "", title.strip(), flags=re.I)
    t = re.sub(r"^(?:get|claim)\s+(.+?)\s+(?:for\s+)?free\b.*$", r"\1", t, flags=re.I)
    t = re.sub(r"\s*\([^)]*\)\s*(?:key)?\s*$", "", t, flags=re.I)
    return t.strip(" -:") or title.strip()


def _when(text) -> int | None:
    """GamerPower's '2027-01-10 23:59:00' (no time zone given; read as UTC) -> seconds."""
    try:
        return calendar.timegm(time.strptime(str(text), "%Y-%m-%d %H:%M:%S"))
    except ValueError:
        return None  # "N/A"


def _iso(text) -> int | None:
    try:
        return int(datetime.fromisoformat(str(text).replace("Z", "+00:00")).astimezone(timezone.utc).timestamp())
    except ValueError:
        return None


def _get(url: str, params: dict | None = None):
    r = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
    return r.status_code, (r.json() if r.status_code == 200 else None)


def from_gamerpower() -> list[dict]:
    status, data = _get(GAMERPOWER, {"type": "game"})
    if status == 201:  # their "no active giveaways"
        return []
    if not isinstance(data, list):
        raise ValueError(f"answered {status}")
    out = []
    for g in data:
        if not isinstance(g, dict) or not g.get("id") or not g.get("title"):
            continue
        link = str(g.get("open_giveaway_url") or g.get("gamerpower_url") or "")
        if not link.startswith("https://www.gamerpower.com/"):
            continue
        platforms = str(g.get("platforms") or "")
        worth = str(g.get("worth") or "")
        via, points = key_site(str(g["title"]), str(g.get("instructions") or ""))
        out.append({"id": f"free:gp:{g['id']}", "title": clean_title(str(g["title"])),
                    "platform": platform_of(str(g["title"]), platforms), "url": link,
                    "via": via, "points": points,
                    "ends": _when(g.get("end_date")), "worth": worth if worth.startswith("$") else "",
                    "steam_key": "steam" in platforms.lower(), "source": "GamerPower"})
    return out


def from_epic(now: float) -> list[dict]:
    status, data = _get(EPIC, {"locale": "en-US", "country": "US", "allowCountries": "US"})
    if not isinstance(data, dict):
        raise ValueError(f"answered {status}")
    out = []
    for e in (((data.get("data") or {}).get("Catalog") or {}).get("searchStore") or {}).get("elements") or []:
        for block in (e.get("promotions") or {}).get("promotionalOffers") or []:
            for o in block.get("promotionalOffers") or []:
                start, end = _iso(o.get("startDate")), _iso(o.get("endDate"))
                if (o.get("discountSetting") or {}).get("discountPercentage") != 0 or not start or not end or not start <= now < end:
                    continue
                pages = [m.get("pageSlug") for m in (e.get("offerMappings") or []) + ((e.get("catalogNs") or {}).get("mappings") or [])]
                slug = next((s for s in [e.get("productSlug"), *pages] if s and re.fullmatch(r"[\w\-/]+", s)), "")
                pics = {k.get("type"): k.get("url") for k in e.get("keyImages") or []}
                out.append({"id": f"free:epic:{slug or checks.norm(e.get('title'))}", "title": e.get("title") or "?", "platform": "Epic",
                            "url": f"https://store.epicgames.com/en-US/p/{slug.removesuffix('/home')}" if slug else "https://store.epicgames.com/en-US/free-games",
                            "ends": end, "official": True, "source": "Epic",
                            "image": pics.get("OfferImageWide") or pics.get("DieselStoreFrontWide") or ""})
    return out


def remember_epic(known: dict, epic: list[dict], now: float) -> dict:
    """Epic's own facts by name, kept for a while after Epic stops listing the game."""
    out = {k: v for k, v in known.items() if v["ends"] > now - EPIC_KEEP_SECONDS}
    out.update({checks.norm(e["title"]): {"ends": e["ends"], "url": e["url"], "image": e["image"]} for e in epic})
    return out


def merge(gp: list[dict], epic: list[dict], now: float, known: dict | None = None) -> list[dict]:
    """GamerPower's list, with Epic's own facts on top for the games both have. `known` (remember_epic)
    does the same for games Epic no longer lists, so one that ended doesn't get GamerPower's later end."""
    out = [dict(g) for g in gp]
    for g in out:
        if g["platform"] == "Epic" and checks.norm(g["title"]) in (known or {}):
            g.update(known[checks.norm(g["title"])], official=True)
    for e in epic:
        same = next((g for g in out if g["platform"] == "Epic" and checks.norm(g["title"]) == checks.norm(e["title"])), None)
        if same:
            same.update(ends=e["ends"], official=True, image=e["image"], url=e["url"])
        else:
            out.append(dict(e))
    return [g for g in out if not g.get("ends") or g["ends"] > now]


# ------------------------------------------------------------------ scores
def steam_find(title: str) -> int | None:
    """The Steam app with exactly this name (never a guess: a wrong score is worse than none)."""
    status, data = _get(STEAM_SEARCH, {"term": title, "l": "english", "cc": "US"})
    if not isinstance(data, dict):
        raise ValueError(f"answered {status}")
    want = checks.norm(title).replace(" ", "")
    for i in data.get("items") or []:
        if i.get("type") == "app" and checks.norm(i.get("name")).replace(" ", "") == want:
            return int(i["id"])
    return None


def steam_reviews(appids: list[int]) -> dict[int, dict]:
    """{appid: {"pct": 93, "count": 2288, "image": banner}} for many games in one call (no pct without reviews)."""
    import json
    out: dict[int, dict] = {}
    for n in range(0, len(appids), 50):
        q = {"ids": [{"appid": a} for a in appids[n:n + 50]], "context": {"language": "english", "country_code": "US"},
             "data_request": {"include_reviews": True, "include_assets": True}}
        _, data = _get(STEAM_ITEMS, {"input_json": json.dumps(q)})
        for it in ((data or {}).get("response") or {}).get("store_items") or []:
            s = (it.get("reviews") or {}).get("summary_filtered") or {}
            if it.get("appid"):
                out[int(it["appid"])] = {"image": steam.asset_url(it.get("assets")),
                                         **({"pct": int(s.get("percent_positive") or 0), "count": int(s["review_count"])} if s.get("review_count") else {})}
    return out


def metacritic(appid: int) -> int | None:
    _, data = _get(STEAM_DETAILS, {"appids": appid, "filters": "metacritic"})
    d = ((data or {}).get(str(appid)) or {}).get("data")
    m = d.get("metacritic") if isinstance(d, dict) else None  # an empty list when there is none
    return int(m["score"]) if isinstance(m, dict) and m.get("score") else None


def look_up_scores(titles: list[str], cache: dict, now: float) -> None:
    """Fill in scores (by normalised title) for games we don't know yet or last asked about days ago."""
    def is_due(c: dict) -> bool:
        return now - c.get("at", 0) > SCORE_SECONDS or bool(c.get("appid") and "image" not in c)  # 2.6.0 didn't keep the banner
    due = [t for t in dict.fromkeys(titles) if is_due(cache.get(checks.norm(t)) or {})]
    found: dict[str, int] = {}
    for t in due[:SCORES_PER_CHECK]:
        try:
            appid = steam_find(t)
        except (requests.RequestException, ValueError):
            break  # Steam is busy: the rest wait for the next check
        entry = {**(cache.get(checks.norm(t)) or {}), "at": int(now), "appid": appid}
        if appid:
            found[t] = appid
        cache[checks.norm(t)] = entry
        time.sleep(0.4)  # be gentle with the store
    if not found:
        return
    try:
        reviews = steam_reviews(list(found.values()))
    except (requests.RequestException, ValueError):
        reviews = {}
    for t, appid in found.items():
        entry = cache[checks.norm(t)]
        if appid in reviews:
            r = dict(reviews[appid])
            entry["image"] = r.pop("image", "")
            if r:
                entry["steam"] = r
        try:
            entry["critic"] = metacritic(appid)
        except (requests.RequestException, ValueError):
            pass
        time.sleep(0.3)


def gog_picture(g: dict) -> str:
    """The banner from the game's page on GOG, for games Steam doesn't have."""
    if g["platform"] != "GOG":
        return ""
    try:
        r = requests.get(g["url"], headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException:
        return ""
    if r.status_code != 200 or not re.match(r"https://www\.gog\.com/", r.url):
        return ""
    m = re.search(r'property="og:image"\s+content="(https://images[\w.-]*\.gog-statics\.com/[^"]+)"', r.text)
    return m.group(1) if m else ""


def igdb_scores() -> dict:
    """The file our GitHub job publishes; {} when it isn't there (yet)."""
    try:
        _, data = _get(SCORES_URL)
    except (requests.RequestException, ValueError):
        return {}
    games = data.get("games") if isinstance(data, dict) else None
    return games if isinstance(games, dict) else {}


def _score(v) -> int | None:
    return round(v) if isinstance(v, (int, float)) and 0 < v <= 100 else None


def scores_for(title: str, cache: dict, igdb: dict) -> dict:
    c, g = cache.get(checks.norm(title)) or {}, igdb.get(checks.norm(title)) or {}
    out = {}
    if c.get("steam"):
        out["steam"] = c["steam"]
    if c.get("critic"):
        out["metacritic"] = c["critic"]
    if _score(g.get("critic")) and g.get("critic_count"):  # IGDB sometimes gives a round score from 0 ratings
        out["igdb_critic"], out["igdb_critic_count"] = _score(g["critic"]), int(g.get("critic_count") or 0)
    if _score(g.get("player")) and g.get("player_count"):
        out["igdb_player"], out["igdb_player_count"] = _score(g["player"]), int(g.get("player_count") or 0)
    return out


def rating(s: dict, official: bool = False) -> str:
    """good | other | none (no scores found anywhere)."""
    st = s.get("steam") or {}
    if (official or st.get("count", 0) >= STEAM_BIG
            or (st.get("pct", 0) >= STEAM_GOOD and st.get("count", 0) >= STEAM_MIN_REVIEWS)
            or s.get("metacritic", 0) >= CRITIC_GOOD
            or (s.get("igdb_critic", 0) >= CRITIC_GOOD and s.get("igdb_critic_count", 0) >= CRITIC_MIN)
            or (s.get("igdb_player", 0) >= PLAYER_GOOD and s.get("igdb_player_count", 0) >= PLAYER_MIN)):
        return "good"
    return "other" if s else "none"


# ------------------------------------------------------------------ do you have it already?
STORE_NAMES = {"steam": "Steam", "epic": "Epic", "gog": "GOG", "ea": "EA", "ubisoft": "Ubisoft", "xbox": "Xbox",
               "battlenet": "Battle.net", "amazon": "Amazon"}


def owned_index(games: dict, lists: dict | None = None) -> dict[str, set]:
    """What's yours in each store: {"Steam": {"app:620", "portal 2"}, "Epic": {...}}. The Steam games come from
    `games`, the rest from `lists` (names per store; normally what the last PC scan found)."""
    out = {}
    lists = checks.owned_lists() if lists is None else lists
    for key, g in games.items():
        if key.isdigit():
            out.setdefault("Steam", set()).update((f"app:{key}", checks.plain(g.get("name"))))
        elif lists is None and g.get("source") in STORE_NAMES and not g.get("removed") and gamescan.yours({**g, "owned_only": not g.get("installed")}):
            out.setdefault(STORE_NAMES[g["source"]], set()).add(checks.plain(g.get("name")))  # no scan yet since the update
    for src, names in (lists or {}).items():
        out.setdefault(STORE_NAMES.get(src, src.title()), set()).update(map(checks.plain, names))
    return out


def stores_of(item: dict) -> list[str]:
    """The stores you'd have this giveaway in: where it's free, or Steam for a Steam key from another site."""
    return [item.get("platform") or "", *(["Steam"] if item.get("via") and item.get("steam_key") else [])]


def owned_in(item: dict, index: dict) -> str:
    """The store, if you already have the game in the one that gives it away, else "". Having it somewhere else
    never counts: you may want it here too (the owner missed a free game on Epic that way)."""
    name, app = checks.plain(item.get("title")), f"app:{item.get('appid')}"
    return next((s for s in stores_of(item) if name and name in index.get(s, ()) or s == "Steam" and app in index.get(s, ())), "")


def _refresh_libraries(found: list[dict], cfg: dict) -> dict:
    """The Steam library is normally read once a day and the others every 6 hours. While they give away a
    game you don't have, read them now, so one you claimed is recognised at the next check."""
    index = owned_index(cfg.get("games") or {})
    todo = {g["platform"] for g in found if not g.get("via") and can_look(g["platform"], cfg) and not owned_in(g, index)}
    for read in [checks.refresh_library] * ("Steam" in todo) + [checks.scan_pc] * bool(todo - {"Steam"}):
        try:
            read()
        except Exception:  # Steam is busy: the daily refresh reports real problems
            pass
    return owned_index(store.load_config().get("games") or {}) if todo else index


# ------------------------------------------------------------------ did you just claim it?
CLAIM_SECONDS = 20 * 60      # after you press Claim: how long to keep looking (you may have to sign in there first)
CLAIM_TICK = 1               # Epic's new launcher writes its list again after a claim: seen within a second
CLAIM_EVERY = {"GOG": 4, "Steam": 10}  # the others don't show that, so look every few seconds (also Epic through Galaxy)
CLAIM_FAST = 3 * 60          # for 3 minutes,
CLAIM_SLOW = 30              # then twice a minute
LOOK_SECONDS = 15            # opening the page: read Galaxy's database at most this often
_claims: dict[str, tuple] = {}  # item id -> (when you pressed Claim, its store)
_looked: dict[str, object] = {}  # store -> when it was last looked at, or how Epic's list looked then
_claims_lock = threading.Lock()
_claims_on = False


def can_look(platform: str, cfg: dict) -> bool:
    """Can Loot Radar see what you own in this store, also when it isn't installed?"""
    if platform == "Steam":
        return bool(cfg.get("steam_api_key") and cfg.get("steam_id"))
    if platform == "GOG":
        return gamescan.galaxy_db().exists()
    return platform == "Epic" and bool(gamescan.epic_list() or any(  # or Galaxy knows your Epic games
        g.get("source") == "epic" and not g.get("installed") and not g.get("removed") for g in (cfg.get("games") or {}).values()))


def claiming(item_id: str) -> bool:
    """You pressed Claim: look in that store's library for a while, so the game moves to "Already yours"
    by itself. False: that store's library can't be seen, so "Got it" stays the way."""
    global _claims_on
    item = alerts.load()["items"].get(item_id)
    if not item or item.get("kind") != "free" or item.get("via") or not can_look(item.get("platform"), store.load_config()):
        return False
    with _claims_lock:
        _claims[item_id] = (time.time(), item["platform"])
        _looked.pop(item["platform"], None)
        if not _claims_on:
            _claims_on = True
            threading.Thread(target=_claim_loop, daemon=True).start()
    return True


def stop_claiming(item_id: str) -> None:
    with _claims_lock:
        _claims.pop(item_id, None)


def _due(platform: str, every: float) -> bool:
    """Is it time to look in this store's library? (And then: note that you did.)"""
    stamp = gamescan.epic_stamp() if platform == "Epic" else None
    last, now = _looked.get(platform), time.time()
    if stamp == last if stamp else isinstance(last, float) and now - last < every:
        return False
    _looked[platform] = stamp or now
    return True


def _claim_loop() -> None:
    global _claims_on
    while True:
        with _claims_lock:
            now = time.time()
            for i in [i for i, (at, _) in _claims.items() if now - at > CLAIM_SECONDS]:
                del _claims[i]
            if not _claims:
                _claims_on = False
                return
            fast = now - max(at for at, _ in _claims.values()) < CLAIM_FAST
            stores = {p for _, p in _claims.values()}
            due = {p for p in stores if _due(p, CLAIM_EVERY.get(p, CLAIM_EVERY["GOG"]) if fast else CLAIM_SLOW)}
            ids = [i for i, (_, p) in _claims.items() if p in due]
        try:
            for i in look_for(ids) if ids else []:
                stop_claiming(i)
        except Exception:  # a launcher is busy: the next look is moments away
            with _claims_lock:
                for p in due:
                    _looked.pop(p, None)
        time.sleep(CLAIM_TICK)


def look(steam_too: bool = False) -> list[str]:
    """You opened the page, came back to it, or pressed Check now: did you claim something meanwhile?
    Returns the ids of the games that were found."""
    data, cfg = alerts.load(), store.load_config()
    index = owned_index(cfg.get("games") or {})
    todo = [i for i in data["items"].values() if i.get("kind") == "free" and not i.get("via") and not i.get("got")
            and not owned_in(i, index) and can_look(i["platform"], cfg) and (steam_too or i["platform"] != "Steam")]
    with _claims_lock:
        due = {p for p in {i["platform"] for i in todo} if steam_too or _due(p, LOOK_SECONDS)}
    found = [i for i in todo if i["platform"] in due]
    done = set(look_for([i["id"] for i in found])) if found else set()
    return [i["id"] for i in found if i["id"] in done]


def look_for(ids: list[str]) -> list[str]:
    """Look for these free games in your libraries. Returns the ones that need no more looking."""
    items = alerts.load()["items"]
    done = [i for i in ids if i not in items or items[i].get("got")]
    todo = [items[i] for i in ids if i not in done]
    cfg, games, lists = store.load_config(), {}, {}
    others = {i["platform"] for i in todo} - {"Steam"}
    if others:  # Epic's own list is enough when there is one: then Galaxy's database can stay closed
        for g in filter(gamescan.yours, gamescan.libraries(galaxy=others != {"Epic"} or not gamescan.epic_list())):
            lists.setdefault(g["source"], []).append(g["name"])
    if any(i["platform"] == "Steam" for i in todo):
        try:
            games.update({g["appid"]: g for g in steam.owned_games(cfg["steam_api_key"], cfg["steam_id"])})
        except (steam.SteamError, requests.RequestException):  # say nothing about Steam this time
            pass
    index = owned_index(games, lists)
    have = {i["id"]: where for i in todo if (where := owned_in(i, index))}
    if not have:
        return done
    with alerts.edit() as data:  # first, so the page shows it straight away
        for i, where in have.items():
            if i in data["items"]:
                data["items"][i].update(owned=where, seen=True)
    for i in have:
        store.log(f"{items[i]['title']} is in your {have[i]} library now: moved to Already yours.")
    # and into your list of games
    for read in [checks.refresh_library] * ("Steam" in have.values()) + [checks.scan_pc] * bool(set(have.values()) - {"Steam"}):
        try:
            read()
        except Exception:  # Steam is busy: the daily refresh gets it
            pass
    return done + list(have)


# ------------------------------------------------------------------ the check
def gone_wait(missing: int) -> int:
    """How long giveaways must be missing before they're taken off, when this many are."""
    return GONE_SECONDS if missing <= GONE_FEW else CHECK_SECONDS


def next_looks(data: dict) -> list[float]:
    """The moments worth an extra check: just after a giveaway ends, and to see if a missing one is back."""
    free = [i for i in data["items"].values() if i.get("kind") == "free"]
    ends = {i["ends"] for i in free if i.get("ends")} | {e["ends"] for e in (data["free"].get("epic") or {}).values()}
    missed = [i["missed"] for i in free if i.get("missed")]
    return [t + wait for t in ends for wait in AFTER_END] + [t + gone_wait(len(missed)) for t in missed]


def due() -> bool:
    if not alerts.wants("free", "app"):
        return False
    data, now = alerts.load(), time.time()
    info = data["free"]
    checked = info.get("checked") or 0
    if info.get("own_rule") != OWN_RULE:  # straight after the update: some free games were hidden
        return True
    every = RETRY_SECONDS if info.get("errors") else CHECK_SECONDS
    return now - checked > every or any(checked < t <= now for t in next_looks(data))


def checking() -> bool:
    return _lock.locked()


def check() -> None:
    if not _lock.acquire(blocking=False):
        return
    try:
        try:  # your libraries first: the websites can take half a minute
            if checks.owned_lists() is None:
                checks.scan_pc()
            look(steam_too=True)
        except Exception:
            pass
        _check(time.time())
    finally:
        _lock.release()


def _text(g: dict, now: float) -> str:
    bits = [f"Key from {g['via']}" if g.get("via") else f"Free to keep on {g['platform']}" if g["platform"] != "Other" else "Free to keep"]
    if g.get("ends"):
        left = g["ends"] - now
        bits.append("ends in " + (f"{max(1, round(left / 3600))} hours" if left < 48 * 3600 else f"{round(left / 86400)} days"))
    return ", ".join(bits)


def _embed(g: dict) -> dict:
    s, lines = g.get("scores") or {}, []
    if s.get("steam"):
        lines.append(f"Steam: {s['steam']['pct']}% of {s['steam']['count']:,} player reviews are positive")
    if s.get("metacritic") or s.get("igdb_critic"):
        lines.append(f"Critic score: {s.get('metacritic') or s['igdb_critic']} out of 100" + (" (Metacritic)" if s.get("metacritic") else " (IGDB)"))
    if g.get("ends"):
        lines.append(f"Ends <t:{int(g['ends'])}:R>")
    embed = {"title": f"🎁 Free on {g['platform']}: {g['title']}", "url": g["url"], "color": notify.GREEN,
             "description": "\n".join(lines) or "Free to keep.",
             "footer": {"text": "Free games by GamerPower.com" if g.get("source") == "GamerPower" else "From the Epic Games Store"}}
    if g.get("image"):
        embed["image"] = {"url": g["image"]}
    return embed


def _check(now: float) -> None:
    cfg = store.load_config()
    before = alerts.load()
    errors, gp, epic = [], None, None
    try:
        gp = from_gamerpower()
    except (requests.RequestException, ValueError) as exc:
        errors.append(f"GamerPower didn't answer ({exc.__class__.__name__}).")
    try:
        epic = from_epic(now)
    except (requests.RequestException, ValueError) as exc:
        errors.append(f"Epic didn't answer ({exc.__class__.__name__}).")
    if gp is None and epic is None:
        with alerts.edit() as data:
            data["free"].update(checked=int(now), errors=errors, own_rule=OWN_RULE)
        store.log("Free games check: " + " ".join(errors), "warn")
        return

    known = remember_epic(before["free"].get("epic") or {}, epic or [], now)
    found = merge(gp or [], epic or [], now, known)
    cache = {k: v for k, v in before["scores"].items() if now - v.get("at", 0) < 30 * 86400}
    look_up_scores([g["title"] for g in found], cache, now)
    for g in found:
        c = cache.setdefault(checks.norm(g["title"]), {})
        if not g.get("image") and not c.get("appid") and c.get("at") and "image" not in c:
            c["image"] = gog_picture(g)
    igdb = igdb_scores()
    have = _refresh_libraries([g for g in found if g["id"] not in before["items"]], store.load_config())
    first = not before["free"].get("ok")  # the very first list: everything is new, so don't pop up about it

    fresh, ending = [], []
    with alerts.edit() as data:
        items = data["items"]
        for g in found:
            c = cache.get(checks.norm(g["title"])) or {}
            sc = scores_for(g["title"], cache, igdb)
            official = bool(g.get("official"))
            g.update(kind="free", game=g["title"], scores=sc, official=official, rating=rating(sc, official),
                     appid=c.get("appid"), missed=0)
            g["owned"] = owned_in(g, have)
            if not g.get("image"):  # GamerPower's own pictures aren't covered by its API terms
                g["image"] = c.get("image") or (HEADER_IMG.format(c["appid"]) if c.get("appid") else "")
            g["text"] = _text(g, now)
            # the same giveaway under another id (Epic's list first, GamerPower's a bit later): one item
            twin = next((i for i in items.values() if i["kind"] == "free" and i["id"] != g["id"] and i["platform"] == g["platform"]
                         and checks.norm(i["title"]) == checks.norm(g["title"])), None)
            if twin and g["id"] not in items:
                g["id"] = twin["id"]
            was = items.get(g["id"]) or {}
            new = alerts.add(items, g)
            item = items[g["id"]]
            hidden = bool(was.get("owned") and was["owned"] not in stores_of(g) and not item["owned"] and not item["got"])
            if hidden:  # before 3.0.1 a game you had in any other store never got its alert
                item["seen"] = False
            if new or hidden:
                fresh.append(item)
            if item.get("ends") and item["ends"] - now < WARN_SECONDS and not item.get("warned"):
                item["warned"] = True
                if not new and not item["got"] and not item["owned"]:
                    ending.append(item)
        ids = {g["id"] for g in found}
        silent = "GamerPower" if gp is None else "Epic" if epic is None else ""  # didn't answer: says nothing about its giveaways
        gone = []
        for i in [i for i in items.values() if i["kind"] == "free" and i["id"] not in ids]:
            if alerts.ended(i, now):
                items.pop(i["id"])
            elif i.get("source") != silent:
                gone.append(i)
        for i in gone:
            i["missed"] = i.get("missed") or int(now)
            if now - i["missed"] >= gone_wait(len(gone)):
                items.pop(i["id"])
        data["scores"] = cache
        data["free"].update(checked=int(now), errors=errors, ok=int(now), epic=known, own_rule=OWN_RULE)
        fresh, ending = [dict(i) for i in fresh], [dict(i) for i in ending]

    if errors:
        store.log("Free games check: " + " ".join(errors), "warn")
    if fresh:
        store.log(f"Free games: {len(fresh)} new under Loot.")
    if first:
        return
    mine = [i for i in fresh if not i["owned"] and wanted(i, cfg)]
    alerts.popup_for("free", mine, "Free game", "new free games", "alerts/free", cfg)
    alerts.popup_for("free", [i for i in ending if wanted(i, cfg)], "Ends soon", "free games end soon", "alerts/free", cfg)
    link = alerts.hook("free", cfg)
    if link and mine and not notify.send(link, [_embed(i) for i in mine[:10]]):
        store.log("Discord message failed: check the webhook link in Settings.", "warn")


def wanted(item: dict, cfg: dict) -> bool:
    """Pop up / post about this one? Your choice: every free game, or only well-rated ones.
    Never about keys from other sites: those need an account there, and often points."""
    if item.get("via"):
        return False
    return cfg.get("free_notify", "good") == "all" or item.get("rating") == "good"
