"""Collects the trailers from the big game shows (IGDB) and our own event dates into trailers.json.

Run by .github/workflows/scores.yml, next to scores.py and with the same IGDB key. Without the key,
or when IGDB doesn't answer, it writes nothing and the file from last time stays.
"""

import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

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
KEEP_DAYS = 365
MIN_GAMES = 3        # fewer trailers than this: the list isn't filled in yet
VIDEOS_PER_GAME = 3
EVENTS = Path(__file__).resolve().parents[1] / "events.json"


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


def game(g: dict, shown: list[dict]) -> dict | None:
    """One card: the trailers from this show, else (for a game that isn't out yet) its newest video."""
    videos = shown or (sorted(g.get("videos") or [], key=lambda v: -v["id"])[:1] if (g.get("first_release_date") or 9e12) > time.time() else [])
    videos = [{"id": v["video_id"], "name": v.get("name") or "Trailer"} for v in videos if re.fullmatch(r"[\w-]{11}", v.get("video_id") or "")]
    if not videos:
        return None
    return {"id": g["id"], "name": g["name"], "hype": g.get("hypes") or 0, "out": g.get("first_release_date") or 0, "when": when(g),
            "on": families(g.get("platforms") or []), "pic": picture(g), "videos": videos[:VIDEOS_PER_GAME]}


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


def main(new_file: str) -> int:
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

    def by_ids(what: str, ids: list[int], fields: str) -> list[dict]:
        return [x for n in range(0, len(ids), 200)
                for x in ask(what, f"fields {fields}; where id = ({','.join(map(str, ids[n:n + 200]))}); limit 500;")]

    now = int(time.time())
    events = ask("events", "fields name,start_time,live_stream_url,games,videos; "
                 f"where start_time > {now - KEEP_DAYS * 86400}; sort start_time desc; limit 500;")
    shows = []
    for e in events:
        name = show_name(e["name"])
        if not name or e["start_time"] > now or not e.get("games"):
            continue
        tied: dict[int, list] = {}
        for v in by_ids("game_videos", e.get("videos") or [], "name,video_id,game"):
            tied.setdefault(v.get("game"), []).append(v)
        games = by_ids("games", e["games"], "name,hypes,first_release_date,release_dates.date,release_dates.human,platforms.name,"
                       "cover.image_id,artworks.image_id,screenshots.image_id,videos.video_id,videos.name")
        cards = [c for g in games if (c := game(g, tied.get(g["id"], [])))]
        if len(cards) >= MIN_GAMES:
            shows.append({"id": e["id"], "name": name, "ts": e["start_time"], "games": sorted(cards, key=lambda c: -c["hype"])})
            print(f"{e['name']}: {len(cards)} of {len(games)} games have a trailer.")
    if not shows:
        print("IGDB had no shows: keeping the file from last time.")
        return 1
    own = json.loads(EVENTS.read_text(encoding="utf-8"))
    data = {"updated": now, "source": "IGDB.com", "shows": shows, "events": coming(events, now), "undated": own.get("undated", [])}
    Path(new_file).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
