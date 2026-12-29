"""Collects the games that are still to come, with their release dates (IGDB), into releases.json.

Run by .github/workflows/scores.yml after trailers.py, with the same IGDB key. Loot Radar's Release radar
(News) searches in this file on the PC itself, so nobody has to send what they're waiting for.
Without the key, or when IGDB doesn't answer, it writes nothing and the file from last time stays.

    releases.py <releases.json from last time> <the new trailers.json> <new releases.json>

A game: {"id", "name", "hype", "on": [platforms], "pic", "steam": app id, "slug", "off": 1 (cancelled),
"dates": {"PC": ["2027-02-12", "Feb 12, 2027"], "Xbox": ["", "Q3 2027"]}}. No day in front: only a rough date.
"""

import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from trailers import connect, families, picture

KEEP_DAYS = 45       # a game stays this long after its release, so every PC hears it's out (or moved)
MIN_HYPE = 3         # with a date: at least this many people waiting for it on IGDB
MIN_HYPE_UNDATED = 20
PAGES = 4            # of 500 games
FIELDS = ("name,slug,hypes,platforms.name,game_status.status,websites.url,cover.image_id,artworks.image_id,screenshots.image_id,"
          "release_dates.date,release_dates.human,release_dates.platform.name,release_dates.status.name,release_dates.release_region.region")
NOT_OUT = r"alpha|beta|offline|cancel|advanced"  # advanced access: a few days early, only for the dearer edition
NEAR = r"europe|america|australia|zealand|world"  # else a game that's first out in Japan would look released


def iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")


def dates(g: dict) -> dict[str, list[str]]:
    """The first release on each platform: ["2027-02-12", "Feb 12, 2027"], or ["", "Q3 2027"] while there's no
    exact day (IGDB then gives the last day of the period: never treat that as the release day)."""
    per: dict[str, list[dict]] = {}
    for d in g.get("release_dates") or []:
        if not isinstance(d, dict) or not d.get("date") or not d.get("human"):
            continue
        if re.search(NOT_OUT, (d.get("status") or {}).get("name") or "", re.I):
            continue
        for name in families([d.get("platform") or {}]):
            per.setdefault(name, []).append(d)
    out = {}
    for name, found in per.items():
        near = [d for d in found if re.search(NEAR, (d.get("release_region") or {}).get("region") or "world", re.I)]
        first = min(near or found, key=lambda d: d["date"])
        exact = re.fullmatch(r"[A-Z][a-z]{2,8} \d{1,2}, \d{4}", first["human"])
        out[name] = [iso(first["date"]) if exact else "", first["human"]]
    return out


def steam_app(g: dict) -> int:
    for w in g.get("websites") or []:
        m = re.match(r"https?://store\.steampowered\.com/app/(\d+)", (w or {}).get("url") or "")
        if m:
            return int(m.group(1))
    return 0


def entry(g: dict) -> dict:
    out = {"id": g["id"], "name": g["name"], "hype": g.get("hypes") or 0, "on": families(g.get("platforms") or []),
           "pic": picture(g), "slug": g.get("slug") or "", "dates": dates(g)}
    if steam_app(g):
        out["steam"] = steam_app(g)
    if re.search(r"cancel", (g.get("game_status") or {}).get("status") or "", re.I):
        out["off"] = 1
    return out


def waiting(e: dict) -> bool:
    """Still to come on at least one platform, or out so recently that somebody may not have heard yet."""
    oldest = iso(int(time.time()) - KEEP_DAYS * 86400)
    if e.get("off") or not e["dates"]:
        return True
    return any(not day or day >= oldest for day, _ in e["dates"].values()) or bool({"PC", "PlayStation", "Xbox", "Nintendo"} & set(e["on"]) - set(e["dates"]))


def read(path: str) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def main(old_file: str, trailers_file: str, new_file: str) -> int:
    ask = connect()
    if isinstance(ask, int):
        return ask
    now = int(time.time())
    cut = now - KEEP_DAYS * 86400
    found: dict[int, dict] = {}

    def collect(where: str) -> int:
        before = len(found)
        for page in range(PAGES):
            got = ask("games", f"fields {FIELDS}; where {where}; sort hypes desc; limit 500; offset {page * 500};")
            found.update({g["id"]: g for g in got})
            if len(got) < 500:
                break
        return len(found) - before

    dated = collect(f"hypes >= {MIN_HYPE} & release_dates.date > {cut}")
    undated = collect(f"hypes >= {MIN_HYPE_UNDATED} & first_release_date = null")
    # Always there: what has a trailer on the News page, and what was on this list before (someone may be waiting for it).
    want = {g["id"] for s in read(trailers_file).get("shows") or [] for g in s["games"] if not g["out"] or g["out"] > cut}
    want |= {g["id"] for g in read(old_file).get("games") or []}
    rest = sorted(want - set(found))
    for n in range(0, len(rest), 200):
        found.update({g["id"]: g for g in ask("games", f"fields {FIELDS}; where id = ({','.join(map(str, rest[n:n + 200]))}); limit 500;")})
    games = sorted((e for g in found.values() if waiting(e := entry(g))), key=lambda e: (-e["hype"], e["name"]))
    if not dated or not games:
        print("IGDB had no upcoming games: keeping the file from last time.")
        return 1
    exact = sum(any(day > iso(now) for day, _ in e["dates"].values()) for e in games)
    print(f"{len(games)} games ({dated} with a date, {undated} without, {len(rest)} looked up by number), {exact} have an exact day.")
    Path(new_file).write_text(json.dumps({"updated": now, "source": "IGDB.com", "games": games}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
