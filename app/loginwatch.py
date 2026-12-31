"""Is the drop miner's Twitch login still good, and can it still load your drops?

The miner checks its login only when it starts. If Twitch ends that login later (turning on two-factor
or changing the password signs you out everywhere), the miner keeps saying "Logged in" while every
update from Twitch fails: no new campaigns, no newly linked accounts, no mining. So Loot Radar:
  - asks Twitch whether the miner's login is still valid (tick, from the 30-second scheduler),
  - reads in the miner's own log whether its updates work,
  - can have the miner ask Twitch again right away (recheck, the "Check again" button).

The result is state "miner_twitch": {"state": "ok" | "dead" | "failing", "since": time}.
The login itself only ever goes to Twitch, and never into a log or message.
"""

from __future__ import annotations

import asyncio
import json
import re
import threading
import time
from datetime import datetime

import alerts
import miner_bridge
import minerctl
import minerwatch
import notify
import store
from miner import Miner

CHECK_EVERY = 900      # ask Twitch about the login this often
FAILING_AFTER = 1500   # updates have been failing for this long: say so
FAIL_GAP = 2400        # the miner tries at least every 30 minutes; a longer gap isn't one streak
RECHECK_WAIT = 60      # how long "Check again" waits for the miner's answer
RECHECK_PLAIN = 25     # after this, a round without the usual "Reward inventory" line counts too

FAILED, LOADED, ROUND = "Inventory fetch failed", "Reward inventory:", "inventory has "
_mem = {"checked": 0.0, "cookie": None, "fail": 0.0, "rejected": 0}
_recheck_lock = threading.Lock()


# ------------------------------------------------------------------ what we can see
def token() -> str:
    """The miner's Twitch login from its cookie file ("" if there is none)."""
    path = miner_bridge.cookies_path()
    if not path.is_file():
        return ""
    try:  # how the miner saves it: {"twitch.tv|": {"auth-token": {"value": ...}}}
        for cookies in json.loads(path.read_bytes().decode("utf-8")).values():
            if (cookies.get("auth-token") or {}).get("value"):
                return cookies["auth-token"]["value"]
        return ""
    except (OSError, ValueError, AttributeError, TypeError):
        pass  # the older format, which Loot Radar writes after a sign-in (until the miner saves it again)
    import aiohttp

    async def _go():
        jar = aiohttp.CookieJar()
        jar.load(path)
        return next((c.value for c in jar if c.key == "auth-token"), "")

    try:
        return asyncio.run(_go())
    except Exception:
        return ""


def events() -> list[tuple[float, str]]:
    """The miner's updates from Twitch, oldest first, from the end of its log."""
    out = []
    for ln in minerwatch._tail(minerwatch.data_dir() / "logs" / "TDM.log").splitlines():
        kind = next((k for k in (FAILED, LOADED, ROUND) if k in ln), None)
        m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d{4})", ln) if kind else None
        if m:
            out.append((datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S%z").timestamp(), kind))
    return out


def failing_since(evs: list, now: float, login_at: float = 0) -> float | None:
    """When the current run of failed updates began, or None if the last one worked.
    Failures from before the login was last saved (`login_at`) don't count."""
    first = last = None
    for ts, kind in evs:
        if ts < login_at:
            continue
        if kind == LOADED:
            first = last = None
        elif kind == FAILED:
            if last is None or ts - last > FAIL_GAP:
                first = ts
            last = ts
    return first if last is not None and now - last <= FAIL_GAP else None


# ------------------------------------------------------------------ the regular check
def current() -> dict:
    return store.load_state().get("miner_twitch") or {}


def _set(state: str, since: float) -> None:
    old = current()
    if old.get("state", "ok") == state:
        return
    store.patch_state(miner_twitch={"state": state, "since": int(since)})
    if state == "dead":
        store.log("Twitch signed the drop miner out, so it can't mine or see newly linked accounts. This happens "
                  "after you turn on two-factor or change your password. Sign in again under Drops.", "error")
        cfg = store.load_config()
        title = "Sign in to Twitch again"
        text = "Twitch signed the drop miner out, so no drops are being mined. Open Loot Radar to sign in again."
        alerts.popup("login", title, text, "drops/overview", cfg)
        hook = alerts.hook("login", cfg)
        if hook:
            notify.simple(hook, "⚠️ " + title, text, notify.ORANGE)
    elif state == "failing":
        store.log("The drop miner's updates from Twitch keep failing. It tries again by itself.", "warn")
    else:
        store.log("The drop miner can load your drops from Twitch again.")


def signed_in() -> None:
    """You just signed the miner in again."""
    _mem.update(checked=time.time(), rejected=0, cookie=_cookie_time())
    _set("ok", time.time())


def _cookie_time() -> float | None:
    try:
        return miner_bridge.cookies_path().stat().st_mtime
    except OSError:
        return None


def login_state() -> str:
    """Ask Twitch: "ok", "dead", or "unknown" (no login saved, or Twitch can't be reached)."""
    t = token()
    if not t:
        return "unknown"
    try:
        miner_bridge.validate(t)
        return "ok"
    except miner_bridge.LoginExpired:
        return "dead"
    except miner_bridge.BridgeError:
        return "unknown"


def tick(now: float | None = None) -> None:
    now = now or time.time()
    if not minerctl.running():
        _mem["rejected"] = 0
        return
    evs = events()
    last_fail = max((ts for ts, kind in evs if kind == FAILED), default=0.0)
    cookie = _cookie_time()
    if not (now - _mem["checked"] >= CHECK_EVERY or cookie != _mem["cookie"] or last_fail > _mem["fail"]
            or _mem["rejected"] == 1):
        return
    _mem.update(checked=now, cookie=cookie, fail=last_fail)
    login = login_state()
    if login == "dead":
        _mem["rejected"] += 1
        if _mem["rejected"] >= 2:  # asked twice, 30 seconds apart: not a hiccup at Twitch
            _set("dead", failing_since(evs, now, cookie or 0) or now)
        return
    _mem["rejected"] = 0
    if login == "unknown" and current().get("state") == "dead":
        return  # no news
    since = failing_since(evs, now, cookie or 0)
    if since and now - since >= FAILING_AFTER:
        _set("failing", since)
    elif not since:
        _set("ok", now)
    elif current().get("state") == "dead":  # signed in again, its next update hasn't come yet
        _set("ok", now)


# ------------------------------------------------------------------ "Check again"
def _answer(start: float, now: float) -> str | None:
    """How the update the miner started at `start` went: "ok", "failed", or None (not done yet)."""
    loaded = False
    for ts, kind in events():
        if ts < int(start):
            continue
        if kind == FAILED:
            return "failed"
        if kind == LOADED:
            loaded = True
        elif loaded or now - start >= RECHECK_PLAIN:
            return "ok"
    return None


def recheck() -> str:
    """Have the miner load everything from Twitch now. Returns "ok", "failed", "dead" (signed out),
    "paused", "slow" (no answer within a minute) or "busy" (already at it). Raises MinerError."""
    if not _recheck_lock.acquire(blocking=False):
        return "busy"
    try:
        cfg = store.load_config()
        miner = Miner(cfg["miner_url"], cfg.get("miner_password", ""))
        if miner.status().get("paused"):
            return "paused"  # asking for an update would end the pause
        if login_state() == "dead":
            _set("dead", time.time())
            return "dead"
        start = time.time()
        miner.reload()
        while time.time() - start < RECHECK_WAIT:
            time.sleep(1)
            answer = _answer(start, time.time())
            if answer:
                return answer
        return "slow"
    finally:
        _recheck_lock.release()
