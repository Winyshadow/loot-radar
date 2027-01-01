"""Collects the trailers from the big game shows (IGDB) and our own event dates into trailers.json.

Run by .github/workflows/scores.yml, next to scores.py and with the same IGDB key. Without the key,
or when IGDB doesn't answer, it writes nothing and the file from last time stays.

A Nintendo Direct shows the Switch version of a game, which usually looks worse than the others. For a
game that's also on PC, PlayStation or Xbox we take its normal trailer when IGDB has one. IGDB only calls
a video "Trailer", so YouTube's public oEmbed lookup (no key) tells us its real title and channel.
"""

import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

import shops

# Only the big shows: IGDB lists about 200 a year, mostly small indie showcases. (IGDB's name, our name)
SHOWS = [
    (r"the game awards \d{4}$", "The Game Awards"),
    (r"summer game fest \d{4}$", "Summer Game Fest"),
    (r"gamescom opening night live\b", "gamescom Opening Night Live"),
    (r"xbox games showcase\b", "Xbox Games Showcase"),
    (r"xbox developer_direct\b", "Xbox Developer_Direct"),
    (r"xbox partner preview\b", "Xbox Partner Preview"),
    (r"(playstation )?state of play\b", "State of Play"),
    (r"playstation showcase\b", "PlayStation Showcase"),
    (r"nintendo direct:? partner showcase\b", "Nintendo Direct Partner Showcase"),
    (r"nintendo direct( mini)?( |:|$)", "Nintendo Direct"),
]
FAMILIES = [("PC", r"windows|linux|\bmac\b"), ("PlayStation", r"playstation"), ("Xbox", r"xbox"),
            ("Nintendo", r"nintendo|switch"), ("Phone", r"android|\bios\b")]
FIRST_YEAR = 2026     # the first year the Trailers page had; nothing older
MIN_GAMES = 3        # fewer trailers than this: the list isn't filled in yet
VIDEOS_PER_GAME = 3
OEMBED = "https://www.youtube.com/oembed"
LOOK_BACK = 10       # how many of a game's other videos to try for a normal trailer
EVENTS = Path(__file__).resolve().parents[1] / "events.json"


def since(now: int) -> int:
    """From when the shows are kept: last year's stay in the archive until 1 February a year later (app/trailers.py, main_year)."""
    day = datetime.fromtimestamp(now, timezone.utc)
    year = (day.year if day.month > 1 else day.year - 1) - 1
    return int(datetime(max(year, FIRST_YEAR), 1, 1, tzinfo=timezone.utc).timestamp())


def show_name(name: str) -> str:
    return next((ours for pattern, ours in SHOWS if re.match(pattern, name.strip(), re.I)), "")


def families(platforms: list) -> list[str]:
    names = " / ".join(p.get("name", "") for p in platforms if isinstance(p, dict))
    return [ours for ours, pattern in FAMILIES if re.search(pattern, names, re.I)]


def picture(g: dict) -> str:
    for key in ("artworks", "screenshots", "cover"):
        got = g.get(key)
        got = got[0] if isinstance(got, list) and got else got
        if isinstance(got, dict) and re.fullmatch(r"\w+", got.get("image_id") or ""):
            return got["image_id"]
    return ""


def when(g: dict) -> str:
    """The release date the way IGDB words it: "Feb 12, 2027", "Q3 2027", "2027". A bare 31 December
    in first_release_date often only means "some time that year"."""
    out = g.get("first_release_date")
    if not out:
        return ""
    same = [d.get("human") for d in g.get("release_dates") or [] if isinstance(d, dict) and d.get("date") == out and d.get("human")]
    return same[0] if same else str(datetime.fromtimestamp(out, timezone.utc).year)


def is_nintendo(title: str, channel: str) -> bool:
    """The Switch version? From Nintendo's own channel, or named after the Switch and no other platform."""
    return bool(re.match(r"nintendo\b", channel, re.I) or (re.search(r"\bnintendo\b|\bswitch 2\b", title, re.I)
                                                          and not re.search(r"\b(pc|ps[45]|playstation|xbox|steam)\b", title, re.I)))


def real_trailer(title: str, name: str) -> bool:
    """Its own title says trailer, and it isn't about review scores, an anniversary or an interview
    (unless the game itself is called that: "Fallout 4: Anniversary Edition")."""
    extra = {w.lower() for w in re.findall(r"accolades|anniversary|interview", title, re.I)}
    return bool(re.search(r"trailer|teaser|reveal|\bPV\b|トレーラー|ティザー", title, re.I)) and all(w in name.lower() for w in extra)


_kinds: dict[str, str] = {}
_titles: dict[str, str] = {}
_silent = [0]  # times in a row YouTube didn't answer


def kind(video_id: str) -> str:
    """"nintendo" | "normal" | "" (YouTube doesn't say: gone, private or not answering)."""
    if video_id in _kinds or _silent[0] >= 5:
        return _kinds.get(video_id, "")
    out = ""
    try:
        r = requests.get(OEMBED, params={"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"}, timeout=10)
        _silent[0] = 0 if r.status_code in (200, 400, 401, 403, 404) else _silent[0] + 1
        if r.status_code == 200:
            d = r.json()
            _titles[video_id] = str(d.get("title") or "")
            out = "nintendo" if is_nintendo(_titles[video_id], str(d.get("author_name") or "")) else "normal"
    except (requests.RequestException, ValueError):
        _silent[0] += 1
    _kinds[video_id] = out
    return out


def prefer_normal(videos: list[dict], g: dict) -> list[dict]:
    """The same list without Switch versions, or the game's newest normal trailer (a real one before an
    accolades video, an interview or an ad). Nothing better known, or a game that's only on Nintendo: the
    list stays as it is."""
    on = families(g.get("platforms") or [])
    if "Nintendo" not in on or not {"PC", "PlayStation", "Xbox"} & set(on):
        return videos
    normal = [v for v in videos if kind(v["video_id"]) != "nintendo"]
    if normal or not videos:
        return normal
    had = {v["video_id"] for v in videos}
    others = [v for v in newest(g.get("videos")) if v["video_id"] not in had and re.search(r"trailer|teaser|reveal", v.get("name") or "", re.I)]
    second_best = videos
    for v in others[:LOOK_BACK]:
        if kind(v["video_id"]) == "normal":
            if real_trailer(_titles[v["video_id"]], g["name"]):
                return [v]
            if second_best is videos:
                second_best = [v]
    return second_best


def usable(videos: list | None) -> list[dict]:
    return [v for v in videos or [] if re.fullmatch(r"[\w-]{11}", v.get("video_id") or "")]  # a real YouTube id


def newest(videos: list | None) -> list[dict]:
    return sorted(usable(videos), key=lambda v: -v["id"])


def game(g: dict, shown: list[dict]) -> dict | None:
    """One card: the trailers from this show, else (for a game that isn't out yet) its newest video."""
    videos = usable(shown)
    if not shown and (g.get("first_release_date") or 9e12) > time.time():
        videos = newest(g.get("videos"))[:1]
    videos = [{"id": v["video_id"], "name": v.get("name") or "Trailer"} for v in prefer_normal(videos, g)]
    if not videos:
        return None
    return {"id": g["id"], "name": g["name"], "hype": g.get("hypes") or 0, "out": g.get("first_release_date") or 0, "when": when(g),
            "on": families(g.get("platforms") or []), "pic": picture(g), "videos": videos[:VIDEOS_PER_GAME], **shops.links(g)}


def coming(events: list[dict], now: int) -> list[dict]:
    """Our own dates, plus the big shows IGDB already has a time for (that time wins over our date)."""
    mine = json.loads(EVENTS.read_text(encoding="utf-8"))["events"]
    for e in events:
        name, ts = show_name(e["name"]), e.get("start_time") or 0
        if not name or ts <= now:
            continue
        day = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")
        mine = [m for m in mine if not (m["name"] == name and (m.get("start") or "")[:7] == day[:7])]
        link = e.get("live_stream_url") or ""
        mine.append({"name": name, "kind": "show", "start": day, "ts": ts, "url": link if link.startswith("https://") else ""})
    return mine


def connect():
    """A function that asks IGDB something, or (no key, or it's refused) the number to stop the script with."""
    client, secret = os.environ.get("IGDB_CLIENT_ID"), os.environ.get("IGDB_CLIENT_SECRET")
    if not client or not secret:
        print("No IGDB key in the repository's secrets yet: nothing to do.")
        return 0
    r = requests.post("https://id.twitch.tv/oauth2/token", timeout=30,
                      data={"client_id": client, "client_secret": secret, "grant_type": "client_credentials"})
    if r.status_code != 200:
        print(f"Twitch refused the IGDB key ({r.status_code}).")
        return 1
    headers = {"Client-ID": client, "Authorization": f"Bearer {r.json()['access_token']}"}

    def ask(what: str, body: str) -> list[dict]:
        time.sleep(0.3)  # IGDB allows 4 requests a second
        a = requests.post(f"https://api.igdb.com/v4/{what}", headers=headers, data=body.encode(), timeout=30)
        a.raise_for_status()
        return a.json()

    return ask


def main(new_file: str) -> int:
    ask = connect()
    if isinstance(ask, int):
        return ask

    def by_ids(what: str, ids: list[int], fields: str) -> list[dict]:
        return [x for n in range(0, len(ids), 200)
                for x in ask(what, f"fields {fields}; where id = ({','.join(map(str, ids[n:n + 200]))}); limit 500;")]

    now = int(time.time())
    events = []
    for page in range(6):  # about 200 a year, and it can be two years
        got = ask("events", "fields name,start_time,live_stream_url,games,videos; "
                  f"where start_time >= {since(now)}; sort start_time desc; limit 500; offset {page * 500};")
        events += got
        if len(got) < 500:
            break
    shows = []
    for e in events:
        name = show_name(e["name"])
        if not name or e["start_time"] > now or not e.get("games"):
            continue
        tied: dict[int, list] = {}
        for v in by_ids("game_videos", e.get("videos") or [], "name,video_id,game"):
            tied.setdefault(v.get("game"), []).append(v)
        games = by_ids("games", e["games"], "name,hypes,first_release_date,release_dates.date,release_dates.human,platforms.name,"
                       "cover.image_id,artworks.image_id,screenshots.image_id,videos.video_id,videos.name," + shops.FIELDS)
        cards = [c for g in games if (c := game(g, tied.get(g["id"], [])))]
        if len(cards) >= MIN_GAMES:
            shows.append({"id": e["id"], "name": name, "ts": e["start_time"], "games": sorted(cards, key=lambda c: -c["hype"])})
            print(f"{e['name']}: {len(cards)} of {len(games)} games have a trailer.")
    found = list(_kinds.values())
    print(f"YouTube: {len(found)} videos looked up, {found.count('nintendo')} are Switch versions, {found.count('')} unknown.")
    if not shows:
        print("IGDB had no shows: keeping the file from last time.")
        return 1
    shops.ask_steam([g for s in shows for g in s["games"]])
    own = json.loads(EVENTS.read_text(encoding="utf-8"))
    data = {"updated": now, "source": "IGDB.com", "shows": shows, "events": coming(events, now), "undated": own.get("undated", [])}
    Path(new_file).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
