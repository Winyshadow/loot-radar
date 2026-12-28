"""Miner watchdog: keeps the built-in drop miner going, or stands in for it with muted mode.

Called every 30 seconds by the scheduler. When the built-in miner has stopped by itself:
  1. it reads the miner's own log to say why (the crash message),
  2. sets aside damaged files in the miner's data folder (%APPDATA%\\TwitchDropsMiner) - a
     power cut can leave one full of junk, and the miner then crashes every time it reads it -
     putting back a backup copy where the miner keeps one,
  3. starts the miner again.
If the miner crashes 3 times within 30 minutes anyway, it stops trying for a while and switches
your miner games to muted mode (state "miner_watch.fallback", used by checks._run_cycle) until
the miner has stayed up for 15 minutes again. It tries the miner again every 30 minutes.

A miner you stopped yourself (the Stop button, or closing it from its tray icon) stays stopped.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from pathlib import Path

import alerts
import minerctl
import notify
import store

GRACE = 75            # seconds the miner may be gone first (the memory guard restarts it within that)
HUNG_AFTER = 600      # running, but its API hasn't answered for this long: restart it
LOOP_WINDOW = 1800    # LOOP_LIMIT restarts within this many seconds = it keeps crashing
LOOP_LIMIT = 3
RETRY_EVERY = 1800    # while muted mode stands in, try the miner again this often
STABLE_AFTER = 900    # up and answering this long after a restart = fixed

_mem = {"down_since": None, "api_down_since": None, "seen_running": False, "up_since": None}


def data_dir() -> Path:
    """Where Twitch Drops Miner keeps its login, settings and logs."""
    override = os.environ.get("LOOTRADAR_MINER_DATA")
    if override:
        return Path(override)
    return Path(os.environ.get("APPDATA") or Path.home()) / "TwitchDropsMiner"


# ------------------------------------------------------------------ diagnosis
def _tail(path: Path, size: int = 262144) -> str:
    try:
        with path.open("rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - size))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def last_exit() -> dict:
    """How the miner's last run ended, from its logs/startup.log and logs/TDM.log:
    {"closed": True} when it was closed normally (exit code 0, e.g. from its tray icon),
    otherwise {"closed": False, "reason": "<the crash message>" or ""}."""
    logs = data_dir() / "logs"
    lines = [ln.strip() for ln in _tail(logs / "startup.log", 8192).splitlines() if ln.strip()]
    last = lines[-1] if lines else ""
    started = next((ln[:19] for ln in reversed(lines) if " starting " in ln), "")
    m = re.search(r"exited with code (-?\d+)", last)
    if m and m.group(1) == "0":
        return {"closed": True}
    reason = ""
    text = _tail(logs / "TDM.log")
    at = text.rfind("Fatal error encountered during client run")
    if at >= 0:
        stamp = text[max(0, text.rfind("\n", 0, at) + 1):][:19].replace("T", " ")
        if not started or stamp >= started:  # only a crash from the run that just ended
            for ln in text[at:].splitlines()[1:40]:
                ln = ln.strip()
                if re.match(r"^[A-Za-z_.]*(Error|Exception)\b", ln):
                    reason = ln[:200]
                    break
    if not reason and m:
        reason = f"it closed with error code {m.group(1)}"
    return {"closed": False, "reason": reason}


# ------------------------------------------------------------------ repair
def _valid(path: Path) -> bool:
    try:
        json.loads(path.read_bytes().decode("utf-8-sig"))
        return True
    except (OSError, ValueError):
        return False


def repair() -> list[str]:
    """Set aside the miner's damaged data files (renamed to <name>.damaged-<time>.json, never
    deleted). Where the miner keeps a <name>.bak that is fine, that goes back in its place.
    Only call this while the miner isn't running. Returns what was done, in plain words."""
    d = data_dir()
    done = []
    if not d.is_dir():
        return done
    stamp = int(time.time())
    for p in sorted(d.iterdir()):
        if not p.is_file() or ".damaged-" in p.name:
            continue
        if not (p.suffix.lower() == ".json" or p.name.lower() == "cookies.jar"):
            continue
        if _valid(p):
            continue
        aside = p.with_name(f"{p.stem}.damaged-{stamp}{p.suffix}")
        bak = p.with_name(p.name + ".bak")
        try:
            p.replace(aside)
        except OSError as exc:
            done.append(f"{p.name} is damaged but couldn't be moved ({exc.strerror or exc})")
            continue
        if bak.is_file() and _valid(bak):
            try:
                shutil.copy2(bak, p)
                done.append(f"{p.name} was damaged: put its backup copy back")
                continue
            except OSError:
                pass
        if p.name.lower() == "cookies.jar":
            done.append("cookies.jar (the miner's Twitch login) was damaged: log the miner in to Twitch again")
        else:
            done.append(f"{p.name} was damaged: set it aside, the miner starts that file over")
    return done


# ------------------------------------------------------------------ the 30-second check
def _expected(cfg: dict, state: dict) -> bool:
    """Should the built-in miner be running right now?"""
    import updates
    if not cfg.get("miner_watchdog", True) or not minerctl.EXE.exists():
        return False
    if state.get("miner_stopped_by_user"):
        return False
    if minerctl.job.get("state") in ("downloading", "installing") or updates.job.get("state") == "working":
        return False  # an update stops and starts it on purpose
    return bool(cfg.get("auto_start_miner", True) or _mem["seen_running"])


def _notify(title: str, msg: str, color) -> None:
    cfg = store.load_config()
    alerts.popup("system", re.sub(r"^\W+", "", title), msg, "settings/logs", cfg)
    hook = alerts.hook("system", cfg)
    if hook:
        notify.simple(hook, title, msg, color)


def _end_fallback(w: dict, why: str) -> None:
    if not w.get("fallback"):
        return
    w["fallback"] = None
    store.log(why)
    _notify("✅ Drop miner is back", why, notify.GREEN)


def tick() -> None:
    now = time.time()
    cfg, state = store.load_config(), store.load_state()
    w = dict(state.get("miner_watch") or {})
    before = json.dumps(w, sort_keys=True)
    running = minerctl.running()
    if running and not _mem["seen_running"]:
        _mem["seen_running"] = True

    if not _expected(cfg, state):
        _mem.update(down_since=None, api_down_since=None, up_since=None)
        _end_fallback(w, "Muted mode no longer stands in for the drop miner (the miner was switched off).")
    elif running:
        _mem["down_since"] = None
        _mem["up_since"] = _mem["up_since"] or now
        if state.get("miner_status") == "ok":
            _mem["api_down_since"] = None
            if w.get("fallback") and now - _mem["up_since"] >= STABLE_AFTER:
                _end_fallback(w, "The drop miner has been running fine again for 15 minutes, so it takes "
                                 "over from muted mode.")
        else:
            _mem["api_down_since"] = _mem["api_down_since"] or now
            if now - _mem["api_down_since"] >= HUNG_AFTER and not w.get("fallback"):
                store.log("The drop miner is running but hasn't answered for 10 minutes. Restarting it.", "warn")
                minerctl.stop()
                _restart(w, now)
    else:
        _mem.update(api_down_since=None, up_since=None)
        if _mem["down_since"] is None:
            _mem["down_since"] = now
        elif now - _mem["down_since"] >= GRACE:
            _handle_down(w, now)

    if json.dumps(w, sort_keys=True) != before:
        store.patch_state(miner_watch=w)


def _handle_down(w: dict, now: float) -> None:
    fb = w.get("fallback")
    if fb and now - fb.get("last_try", 0) < RETRY_EVERY:
        return
    ended = last_exit()
    if ended.get("closed"):
        store.patch_state(miner_stopped_by_user=True)
        store.log("The drop miner was closed (from its tray icon or window), so Loot Radar leaves it off. "
                  "Press Start in Settings > Drop miner to run it again.")
        _mem["down_since"] = None
        return
    reason = ended.get("reason") or "no reason in its log"
    fixed = repair()
    w["last_crash"] = {"ts": int(now), "reason": reason, "fixed": fixed}
    msg = f"The drop miner stopped by itself ({reason})."
    if fixed:
        msg += " Fixed: " + "; ".join(fixed) + "."
    recent = [t for t in w.get("restarts") or [] if now - t < LOOP_WINDOW]
    if not fb and len(recent) >= LOOP_LIMIT:
        w["restarts"] = recent
        w["fallback"] = {"since": int(now), "reason": reason, "last_try": int(now)}
        store.log(msg + " It keeps crashing, so muted mode watches your miner games for now. Loot Radar "
                  "tries the miner again every 30 minutes.", "error")
        _notify("⚠️ Drop miner keeps crashing",
                f"{reason}\nMuted mode is watching your drop games until the miner runs again. "
                "Drops earned meanwhile: claim them in your Twitch inventory (or the miner claims them once it's back).",
                notify.ORANGE)
        _mem["down_since"] = None
        return
    if fb:
        fb["last_try"] = int(now)
        msg += " Trying it again (muted mode carries on until it stays up)."
    store.log(msg + ("" if fb else " Starting it again."), "warn")
    _restart(w, now)


def _restart(w: dict, now: float) -> None:
    w["restarts"] = [t for t in w.get("restarts") or [] if now - t < LOOP_WINDOW] + [int(now)]
    _mem.update(down_since=None, api_down_since=None, up_since=None)
    if not minerctl.start():
        store.log("Couldn't start the drop miner (TwitchDropsMiner.exe is missing). Reinstall it in "
                  "Settings > Drop miner.", "error")
