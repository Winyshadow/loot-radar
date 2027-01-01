"""Looks up critic and player scores for the current free games on IGDB and writes scores.json.

Run by .github/workflows/scores.yml. It needs an IGDB key (a Twitch "client ID" and "client secret"),
which may never be part of the app, so it lives in the repository's secrets and only the scores are
published. Without the key this does nothing.
"""

import json
import os
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import checks  # noqa: E402  the same name matching the app uses
import freegames  # noqa: E402

KEEP_SECONDS = 30 * 86400
TRIES, PAUSE = 3, 20
freegames.TIMEOUT = 60  # GamerPower sometimes takes 20 seconds or more, and nobody is waiting for this job
FIELDS = "name,aggregated_rating,aggregated_rating_count,rating,rating_count"


def pick(title: str, games: list[dict]) -> dict | None:
    """The game with exactly this name; if IGDB has several, the one with the most ratings."""
    same = [g for g in games if checks.norm(g.get("name")) == checks.norm(title)]
    return max(same, key=lambda g: (g.get("aggregated_rating_count") or 0) + (g.get("rating_count") or 0), default=None)


def entry(g: dict, now: int) -> dict:
    critics, players = g.get("aggregated_rating_count") or 0, g.get("rating_count") or 0
    # IGDB sometimes gives a round score (70, 80) from 0 ratings: that isn't a score
    return {"critic": round(g.get("aggregated_rating") or 0) if critics else 0, "critic_count": critics,
            "player": round(g.get("rating") or 0) if players else 0, "player_count": players, "at": now}


def titles_from(name: str, ask) -> set[str] | None:
    """The games one site gives away now, or None when it doesn't answer."""
    for n in range(1, TRIES + 1):
        try:
            return {g["title"] for g in ask()}
        except (requests.RequestException, ValueError) as e:
            print(f"{name} didn't answer, try {n} of {TRIES}: {type(e).__name__}")
            if n < TRIES:
                time.sleep(PAUSE)
    return None


def main(old_file: str, new_file: str) -> int:
    client, secret = os.environ.get("IGDB_CLIENT_ID"), os.environ.get("IGDB_CLIENT_SECRET")
    if not client or not secret:
        print("No IGDB key in the repository's secrets yet: nothing to do.")
        return 0
    now = int(time.time())
    try:
        games = json.loads(Path(old_file).read_text(encoding="utf-8"))["games"]
    except (OSError, ValueError, KeyError):
        games = {}
    games = {k: v for k, v in games.items() if now - v.get("at", 0) < KEEP_SECONDS}

    r = requests.post("https://id.twitch.tv/oauth2/token", timeout=30,
                      data={"client_id": client, "client_secret": secret, "grant_type": "client_credentials"})
    if r.status_code != 200:
        print(f"Twitch refused the IGDB key ({r.status_code}).")
        return 1
    headers = {"Client-ID": client, "Authorization": f"Bearer {r.json()['access_token']}"}

    lists = [titles_from("GamerPower", freegames.from_gamerpower), titles_from("Epic", lambda: freegames.from_epic(now))]
    if lists == [None, None]:
        print("No list of free games this time: the scores from last time stay.")
        return 1
    titles = set().union(*(t for t in lists if t))
    found = 0
    for title in sorted(titles):
        words = title.replace("\\", " ").replace('"', " ")
        r = requests.post("https://api.igdb.com/v4/games", headers=headers, timeout=30,
                          data=f'search "{words}"; fields {FIELDS}; limit 20;'.encode())
        if r.status_code == 200 and (g := pick(title, r.json())):
            games[checks.norm(title)] = entry(g, now)
            found += 1
        time.sleep(0.3)  # IGDB allows 4 requests a second
    Path(new_file).write_text(json.dumps({"updated": now, "source": "IGDB.com", "games": games}, indent=1), encoding="utf-8")
    print(f"Scores for {found} of {len(titles)} free games.")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
