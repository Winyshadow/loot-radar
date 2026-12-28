"""Did Twitch drop many of your game links at once?

Changing your Twitch password, for example, can make Twitch forget every game account you linked. Every
game then says "Link account" with no reason given. This compares each check with the one before. When
several links are gone at once, it says so once (alert row "login"), and the Overview lists what to
link again, the most urgent first. One link less is normal (you unlinked it) and stays quiet.

State "links": {"user": Twitch name, "known": {campaign id: game} that were linked last time,
"lost": {"since": time, "ids": {campaign id: game}, "games": [{name, url, ends, todo}]} or None,
"told": time of the last pop-up}.
"""

from __future__ import annotations

import time

import alerts
import notify
import store
from miner import link_free, linked

MANY = 3               # this many games at once can't be your own doing...
TELL_AGAIN = 86400     # ...and if Twitch goes back and forth, one pop-up a day is enough


def compare(old: dict, campaigns: list[dict], user: str, now: float) -> tuple[dict, list[str]]:
    """(new state, games whose link was just lost). An empty list means nothing to report."""
    here = {c["id"]: c for c in campaigns if c.get("id") and not c.get("expired")}
    sure = {i: c for i, c in here.items() if not c.get("link_unknown")}
    known = {i: c.get("game_name") or "?" for i, c in sure.items() if c.get("linked")}
    if old.get("user") and user and old["user"] != user:  # another Twitch account has other links
        return {"user": user, "known": known, "lost": None, "told": 0}, []
    before = old.get("known") or {}
    gone = {i: g for i, g in before.items() if i in sure and i not in known and not link_free(sure[i])}
    games = sorted(set(gone.values()))
    # "All of them" counts too, for someone with only two games linked.
    many = len(games) >= MANY or (len(games) == 2 and set(before.values()) == set(games))
    lost = old.get("lost") or None
    if many:
        lost = {"since": int(now), "ids": {**((lost or {}).get("ids") or {}), **gone}}
    if lost:  # linked again, or its campaign is over: off the list
        ids = {i: g for i, g in lost["ids"].items() if i in here and i not in known}
        lost = {"since": lost["since"], "ids": ids} if ids else None
    # A campaign Twitch says nothing about this time keeps what we knew
    keep = {i: g for i, g in before.items() if i in here and i not in sure}
    return {"user": user or old.get("user") or "", "known": {**keep, **known}, "lost": lost,
            "told": old.get("told") or 0}, games if many else []


def _todo(lost: dict, campaigns: list[dict], mined, has_work) -> list[dict]:
    """The games to link again: those with drops you can still earn now first, the soonest end on top."""
    out = []
    for name in sorted(set(lost["ids"].values())):
        cs = [c for c in campaigns if c.get("game_name") == name and not c.get("expired") and not linked(c)]
        now_on = sorted((c for c in cs if c.get("active") and has_work(c) and mined(name)),
                        key=lambda c: str(c.get("ends_at") or "9"))
        pick = (now_on or cs or [{}])[0]
        out.append({"name": name, "url": pick.get("link_url") or "", "ends": pick.get("ends_at") or "",
                    "todo": bool(now_on)})
    return sorted(out, key=lambda g: (not g["todo"], g["ends"] if g["todo"] else "", g["name"].lower()))


def check(cfg: dict, campaigns: list[dict], user: str, mined, has_work, now: float | None = None) -> None:
    """After every look at the miner's campaigns. `mined(game)`: does the miner or muted mode do this game?"""
    if not campaigns:  # a just-started miner has none yet
        return
    now = now or time.time()
    with store.edit_state() as state:  # "Got it" may be pressed meanwhile
        new, games = compare(state.get("links") or {}, campaigns, user, now)
        if new["lost"]:
            new["lost"]["games"] = _todo(new["lost"], campaigns, mined, has_work)
        tell = bool(games) and now - new["told"] > TELL_AGAIN
        if tell:
            new["told"] = int(now)
        state["links"] = new
    if games:
        store.log(f"Twitch dropped your links to {len(games)} games ({', '.join(games)}). This can happen after you "
                  "change your Twitch password. The Overview shows which to link again first.", "warn")
    if tell:
        first = [g["name"] for g in new["lost"]["games"] if g["todo"]]
        title = f"Twitch dropped {len(games)} of your game links"
        text = (f"Link these first: {', '.join(first[:3])}{f' and {len(first) - 3} more' if len(first) > 3 else ''}."
                if first else "Nothing urgent: you have no drops left to earn there right now.") + " Open Loot Radar for the list."
        alerts.popup("login", title, text, "overview", cfg)
        hook = alerts.hook("login", cfg)
        if hook:
            notify.simple(hook, "⚠️ " + title, text, notify.ORANGE)


def dismiss() -> None:
    """You pressed "Got it"."""
    with store.edit_state() as state:
        if state.get("links"):
            state["links"]["lost"] = None
