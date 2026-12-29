"""Finds the Steam games that are free to play for a few days ("free weekends") and writes weekends.json.

Run by .github/workflows/scores.yml. Steam has no public list of them, but its store data has a start and end time
on a game that has one now. So this goes through Steam's most popular games (6 pages, about 10 seconds, no key).
Valve doesn't document this data: if it changes, the list is simply empty and Loot Radar shows nothing.
"""

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import freegames  # noqa: E402  Steam's reviews and pictures, looked up the way the app does

QUERY = "https://api.steampowered.com/IStoreQueryService/Query/v1/"
HEADERS = {"User-Agent": "LootRadar (free weekends)"}
PAGE, PAGES = 1000, 6
BY_POPULARITY = 10
LONGEST = 21 * 86400  # a "weekend" longer than this is a mistake


def ask(start: int) -> list[dict]:
    q = {"query": {"start": start, "count": PAGE, "sort": BY_POPULARITY, "filters": {"released_only": True, "type_filters": {"include_games": True}}},
         "context": {"language": "english", "country_code": "US"}, "data_request": {"include_basic_info": False}}
    r = requests.get(QUERY, params={"input_json": json.dumps(q)}, headers=HEADERS, timeout=60)
    r.raise_for_status()
    items = (r.json().get("response") or {}).get("store_items")
    if not isinstance(items, list) or not items:
        raise ValueError("Steam sent no games")
    return items


def weekend(item: dict, now: int) -> dict | None:
    """The free weekend this game has now or soon, or None."""
    w = item.get("free_weekend")
    if not isinstance(w, dict) or not item.get("appid") or not item.get("name"):
        return None
    try:
        start, end = int(w.get("start_time") or 0), int(w.get("end_time") or 0)
    except (TypeError, ValueError):
        return None
    if end <= now or end - max(start, now) > LONGEST:
        return None
    return {"appid": int(item["appid"]), "name": str(item["name"]), "start": start, "end": end}


def main(new_file: str) -> int:
    now, seen = int(time.time()), {}
    try:
        for n in range(PAGES):
            for item in ask(n * PAGE):
                seen.setdefault(item.get("appid"), item)
            time.sleep(0.5)
    except (requests.RequestException, ValueError) as exc:  # half a list would make weekends disappear
        print(f"Steam didn't answer properly ({exc.__class__.__name__}): keeping the list from last time.")
        return 1
    marked = [i for i in seen.values() if i.get("free_weekend")]
    for i in marked:
        print("Steam says:", i.get("name"), i.get("appid"), json.dumps(i["free_weekend"]))
    games = [g for i in marked if (g := weekend(i, now))]
    try:
        extra = freegames.steam_reviews([g["appid"] for g in games]) if games else {}
    except (requests.RequestException, ValueError):  # nice to have
        extra = {}
    for g in games:
        g.update(extra.get(g["appid"]) or {})
        print(f"{g['name']}: until {datetime.fromtimestamp(g['end'], timezone.utc):%a %d %b %H:%M} UTC")
    print(f"{len(games)} free weekends in Steam's {len(seen)} most popular games.")
    data = {"updated": now, "source": "Steam", "games": sorted(games, key=lambda g: -(g.get("count") or 0))}
    Path(new_file).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
