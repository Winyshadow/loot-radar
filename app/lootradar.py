"""Loot Radar — watches your Steam games for Twitch drops and news, pings Discord, and collects drops.

Run with START.bat (zip copy) or LootRadar.exe (installed app). Dashboard: http://127.0.0.1:5577
"""

from __future__ import annotations

import argparse
import copy
import os
import re
import sys
import threading
import time
import webbrowser
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

import alerts
import autostart
import checks
import deals
import extras
import feedback
import freegames
import memguard
import minerctl
import linkwatch
import loginwatch
import minerwatch
import updates
import notify
import paths
import waits
import phone
import shops
import sister
import steam
import store
import releases
import trailers
import tray
import weekends
import window
from miner import Miner, MinerError, link_free
from miner import linked as miner_linked

WEB = paths.WEB_DIR
PORT = 5577
URL = f"http://127.0.0.1:{PORT}"

app = Flask(__name__, static_folder=None)
watcher = None  # MutedWatcher, created at startup


DISCORD_HOSTS = {"discord.com", "discordapp.com", "ptb.discord.com", "canary.discord.com"}


def is_discord_webhook(url: str) -> bool:
    """A real Discord webhook link: https://discord.com/api/webhooks/... (not just a link that
    mentions it somewhere, e.g. in its query)."""
    from urllib.parse import urlsplit
    try:
        u = urlsplit(str(url).strip())
    except ValueError:
        return False
    return (u.scheme == "https" and (u.hostname or "").lower() in DISCORD_HOSTS
            and u.path.startswith("/api/webhooks/"))


def _err(msg: str, code: int = 400):
    return jsonify({"ok": False, "error": msg}), code


def _bg(fn, *a, **kw):
    threading.Thread(target=fn, args=a, kwargs=kw, daemon=True).start()


LOCAL_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}", f"[::1]:{PORT}"}
_refused_logged = {"at": 0.0}


def foreign_reason(req) -> str | None:
    """Why a request didn't come from Loot Radar's own page (None if it did).

    Any website open in your browser can send requests to 127.0.0.1. These rules make sure only
    Loot Radar's own dashboard (and the phone page, with its PIN) can read or change anything:
      * the PC dashboard must be addressed as 127.0.0.1 / localhost (stops "DNS rebinding"),
      * a request sent by a web page must come from Loot Radar's own address (stops other sites).
    Programs on the PC that send no Origin (Loot Radar's own checks) are unaffected."""
    host = (req.host or "").lower()
    if not phone.is_phone_request(req) and host not in LOCAL_HOSTS:
        return "unknown address"
    if req.method in ("POST", "PUT", "PATCH", "DELETE") or req.path.startswith("/api/"):
        origin = (req.headers.get("Origin") or "").lower()
        if origin and origin != f"http://{host}":
            return "another website"
        if req.headers.get("Sec-Fetch-Site", "").lower() in ("cross-site", "same-site"):
            return "another website"
    return None


@app.before_request
def _own_page_only():
    why = foreign_reason(request)
    if not why:
        return None
    if time.time() - _refused_logged["at"] > 60:  # at most one log line a minute
        _refused_logged["at"] = time.time()
        store.log(f"Refused a request from {why} ({request.method} {request.path}).", "warn")
    return _err("Refused: this request didn't come from Loot Radar's own page.", 403)


@app.before_request
def _phone_gate():
    """Requests through the phone server need the PIN cookie; PC-only things are refused."""
    if not phone.is_phone_request(request):
        return None
    path = request.path
    if not phone.settings()["enabled"]:
        return _err("Phone access is switched off on the PC.", 403)
    if path in phone.OPEN_PATHS:
        return None
    if not phone.authorized(request):
        if path.startswith("/api/"):
            return _err("Enter the PIN first.", 401)
        return phone.PIN_PAGE, 200, {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"}
    if any(path == p or path.startswith(p + "/") for p in phone.PC_ONLY_PATHS):
        return _err("That can only be done on the PC.", 403)
    return None


@app.post("/api/phone-login")
def api_phone_login():
    if not phone.is_phone_request(request):
        return _err("Only for the phone.", 404)
    ok, msg = phone.check_pin(request.remote_addr or "?", (request.get_json(silent=True) or {}).get("pin", ""))
    if not ok:
        return _err(msg, 401)
    store.log(f"A phone signed in to Loot Radar ({request.remote_addr}).")
    resp = jsonify({"ok": True})
    resp.set_cookie(phone.COOKIE, phone.settings()["token"], max_age=180 * 86400, httponly=True, samesite="Lax")
    return resp


@app.get("/manifest.webmanifest")
def manifest():
    """Lets "Add to Home Screen" on a phone show Loot Radar like an app."""
    return jsonify({
        "name": "Loot Radar", "short_name": "Loot Radar", "start_url": "/#/home", "display": "standalone",
        "background_color": "#070708", "theme_color": "#070708",
        "icons": [{"src": "/icon.png", "sizes": "512x512", "type": "image/png", "purpose": "any"}],
    }), 200, {"Content-Type": "application/manifest+json"}


@app.get("/api/phone")
def api_phone():
    """Phone access details for Settings on the PC (the gate keeps the phone itself out)."""
    s, addrs = phone.settings(), phone.addresses()
    return jsonify({"ok": True, "enabled": s["enabled"], "running": phone.running(), "pin": s["pin"],
                    "port": phone.PORT, "wifi": addrs["wifi"], "tailscale": addrs["tailscale"]})


@app.post("/api/phone/config")
def api_phone_config():
    data = request.get_json(force=True) or {}
    if data.get("new_pin"):
        phone.new_pin()
        store.log("Made a new phone PIN; phones need to enter it again.")
    if "enabled" in data:
        store.update_config(phone_access=bool(data["enabled"]))
    status = phone.sync(app)
    if status == "error":
        store.update_config(phone_access=False)
        return _err(f"Couldn't open port {phone.PORT} (another program may be using it).", 500)
    return api_phone()


@app.get("/api/phone/tailscale")
def api_phone_tailscale():
    """The Tailscale checklist for "away from home" (PC only, like everything under /api/phone)."""
    return jsonify({"ok": True, **phone.tailscale_status(force=request.args.get("fresh") == "1")})


@app.get("/api/phone/qr.png")
def api_phone_qr():
    addr = request.args.get("addr", "")
    allowed = phone.addresses()
    if addr not in allowed["wifi"] + allowed["tailscale"]:
        return _err("Unknown address.", 400)
    png = phone.qr_png(phone.url_for(addr) + "#pin-" + phone.settings()["pin"])
    return png, 200, {"Content-Type": "image/png", "Cache-Control": "no-store"}


@app.get("/api/ping")
def api_ping():
    """"Is Loot Radar running?" for a second start (launcher.py). Never waits on anything."""
    return jsonify({"ok": True})


@app.get("/")
def index():
    return send_from_directory(WEB, "index.html")


# Said here, not looked up: some PCs have a wrong type for .js in the registry, and the page would stay empty.
WEB_FILES = {"png": "image/png", "ico": "image/x-icon", "webp": "image/webp", "woff": "font/woff", "woff2": "font/woff2",
             "css": "text/css", "js": "text/javascript"}


@app.get("/<path:name>.<ext>")
def static_file(name, ext):
    if ext not in WEB_FILES:
        return _err("Not found.", 404)
    return send_from_directory(WEB, f"{name}.{ext}", mimetype=WEB_FILES[ext])


def show_dashboard(page: str = "") -> None:
    """Bring up the dashboard: Loot Radar's own window, or a browser tab. page: "alerts/free", ..."""
    if window.active():
        window.show(page)
    else:
        webbrowser.open(f"{URL}/#/{page}" if page else URL)


@app.post("/api/show")
def api_show():
    """Starting Loot Radar again while it's running (shortcut, Start menu) lands here."""
    if phone.is_phone_request(request):
        return _err("Only on the PC.", 403)
    show_dashboard()
    return jsonify({"ok": True})


_account = {"at": 0.0, "value": {"state": "unknown", "user": "", "status": ""}}


def _miner_account(running: bool) -> dict:
    """Which Twitch account the miner is signed in to (asked at most every 15 s), so the
    dashboard can show it without anyone opening the miner itself."""
    if time.time() - _account["at"] < 15:
        return _account["value"]
    if not running:
        value = {"state": "stopped", "user": "", "status": ""}
    else:
        cfg = store.load_config()
        try:
            login = Miner(cfg["miner_url"], cfg.get("miner_password", "")).status().get("login") or {}
            user, status = login.get("user_login") or "", login.get("status") or ""
            signed_in = bool(user) and "logged in" in status.lower()
            if loginwatch.current().get("state") == "dead":  # the miner itself doesn't notice
                signed_in, status = False, "Twitch signed it out"
            value = {"state": "in" if signed_in else "out", "user": user, "status": status}
        except MinerError as exc:
            value = {"state": "unknown", "user": "", "status": str(exc)}
    _account.update(at=time.time(), value=value)
    return value


def _alerts_summary(cfg: dict) -> dict:
    """alerts.summary, whose rev also changes when a free weekend starts or ends."""
    out = alerts.summary(cfg)
    return {**out, "rev": f"{out['rev']}|{weekends.rev()}|{extras.rev()}"}


@app.get("/api/state")
def api_state():
    cfg = store.load_config()
    state = store.load_state()
    games = [{"appid": appid, **g} for appid, g in (cfg.get("games") or {}).items()]
    games.sort(key=lambda g: -(g.get("playtime_min") or 0))
    settings = {k: v for k, v in cfg.items() if k != "games"}
    settings["start_with_windows"] = autostart.enabled()  # lives in Windows, not in config.json
    settings["alert_channels"] = alerts.channels(cfg)  # with the defaults filled in
    remote = phone.is_phone_request(request)
    if not remote:  # the page only asks while it's on screen
        tray.seen()
    settings = phone.redact(settings) if remote else {k: v for k, v in settings.items() if k != "phone_token"}
    miner_running, miner_builtin_running = minerctl.run_state()  # one look at the process list
    return jsonify({
        "remote": remote,
        "settings": {**settings, "deals_old_alerts": bool(deals.old_marks(cfg))},
        "games": games,
        "campaigns": state.get("campaigns") or [],
        "completed": list(reversed(state.get("completed_drops") or [])),
        "claimed_total": state.get("claimed_total") or 0,
        "log": list(reversed(state.get("log") or [])),
        "alerts": _alerts_summary(cfg),
        "miner_status": state.get("miner_status", "unknown"),
        "miner_paused_by_us": state.get("miner_paused_by_us", False),
        "muted": watcher.status if watcher else {"state": "off"},
        "muted_manual": state.get("muted_manual"),
        "miner_memory": state.get("miner_memory"),
        "miner_watch": state.get("miner_watch") or {},
        "miner_twitch": state.get("miner_twitch") or {},
        "links_lost": (state.get("links") or {}).get("lost"),
        "miner_login": getattr(watcher, "miner_login", {"state": "idle", "note": ""}),
        "miner_account": _miner_account(miner_running),
        "last_check": state.get("last_check", 0),
        "library_updated": state.get("library_updated", 0),
        "version": updates.current_version(),
        "app_mode": paths.APP_MODE,
        "own_window": window.active(),
        "updates": state.get("updates") or {},
        "update_job": updates.job,
        "miner_job": minerctl.job,
        "miner_builtin": minerctl.installed(),
        "miner_running": miner_running,
        "miner_running_builtin": miner_builtin_running,
        "now": int(time.time()),
    })


_points_cache: dict[str, tuple[float, int]] = {}


@app.get("/api/now")
def api_now():
    """What's being mined right now: current drop with exact time left, the channel being
    watched (viewers, logo) and channel points. Polled every few seconds by Drops and Home."""
    cfg = store.load_config()
    m = Miner(cfg["miner_url"], cfg.get("miner_password", ""))
    out = {"ok": True, "online": False, "muted": watcher.status if watcher else {"state": "off"}}
    try:
        st = m.status()
    except MinerError as exc:
        out["error"] = str(exc)
        return jsonify(out)
    out.update(online=True, status=st.get("status"), paused=st.get("paused"),
               paused_until=st.get("paused_until"), drop=st.get("current_drop"))

    # channel being watched (+ viewers from the channel list)
    ch = st.get("watching_channel")
    try:
        chans = m.channels()
    except MinerError:
        chans = []
    if ch:
        info = next((c for c in chans if str(c.get("id")) == str(ch.get("id"))), {})
        ch = {**ch, "viewers": info.get("viewers"), "drops_enabled": info.get("drops_enabled"),
              "online": info.get("online", True), "game_icon": info.get("game_icon")}
    out["channel"] = ch
    out["channel_count"] = sum(1 for c in chans if c.get("online"))

    # channel points: live balance for the current channel (cached 2 min), recent ones from history
    points = {}
    try:
        for login, snaps in (m.points_history() or {}).items():
            if snaps:
                points[login] = {"balance": snaps[-1].get("balance") or 0, "ts": snaps[-1].get("ts")}
    except MinerError:
        pass
    if ch and ch.get("login"):
        login = ch["login"].lower()
        cached = _points_cache.get(login)
        if not cached or time.time() - cached[0] > 120:
            try:
                bal = int(m.channel_points(login).get("balance") or 0)
                _points_cache[login] = cached = (time.time(), bal)
            except (MinerError, ValueError, TypeError):
                pass
        if cached:
            points[login] = {"balance": cached[1], "ts": None, "live": True}
    out["points"] = sorted(({"login": k, **v} for k, v in points.items()),
                           key=lambda p: (not p.get("live"), -(p["balance"] or 0)))[:8]

    # why running games aren't being mined (offline channels, no streams, waiting their turn)
    camps = store.load_state().get("campaigns") or []
    try:
        out["waits"] = waits.reasons(st, chans, camps, out["muted"])
    except Exception:  # never let this break the Now mining card
        out["waits"] = {}

    # add what Loot Radar knows: reward image, game art, drops left in this campaign
    d = out["drop"]
    if d:
        camp = next((c for c in camps if c.get("id") == d.get("campaign_id")), None)
        if camp:
            pending = [x for x in camp["drops"] if not x.get("claimed") and not checks.is_sub_drop(x)]
            d["image"] = next((x.get("image") for x in camp["drops"] if x.get("id") == d.get("drop_id")), "")
            d["box_art"] = camp.get("box_art")
            d["drops_left"] = len(pending)
            d["campaign_minutes_left"] = sum(max(0, x["required"] - x["current"]) for x in pending)
            d["ends_at"] = camp.get("ends_at")
            d["mode"] = camp.get("mode")
    return jsonify(out)


# Settings → Preferences → Seasonal look. A season added to SEASONS in index.html goes here too.
SEASON_THEMES = ("auto", "off", "newyear", "christmas", "halloween", "easter")


@app.post("/api/settings")
def api_settings():
    data = request.get_json(force=True) or {}
    if phone.is_phone_request(request):  # the phone may change everyday options, not secrets or PC things
        data = {k: v for k, v in data.items() if k not in phone.PC_ONLY_SETTINGS}
    data.pop("phone_access", None)  # only through Settings > Phone access (/api/phone/config)
    if "start_with_windows" in data:
        if not autostart.supported():
            return _err("Starting with Windows only works on Windows.")
        try:
            autostart.set_enabled(bool(data["start_with_windows"]))
        except OSError as exc:
            return _err(f"Windows didn't allow changing the startup setting: {exc}")
        store.log("Loot Radar will now start when you sign in to Windows." if data["start_with_windows"]
                  else "Loot Radar will no longer start with Windows.")
    cfg = store.load_config()
    before = copy.deepcopy(cfg)
    for key in ("steam_api_key", "discord_webhook", "miner_url", "miner_password", "news_mode",
                "ggdeals_key", "deals_webhook"):
        if key in data:
            cfg[key] = str(data[key]).strip()
    if "deals_region" in data:
        r = str(data["deals_region"]).strip().lower()
        cfg["deals_region"] = r if r in deals.REGIONS else ""
    if "deals_currency" in data:
        c = str(data["deals_currency"]).strip().upper()
        cfg["deals_currency"] = c if re.fullmatch(r"[A-Z]{3}|NONE", c) else ""
    if "deals_min_discount" in data:
        try:
            cfg["deals_min_discount"] = min(95, max(5, int(data["deals_min_discount"])))
        except (TypeError, ValueError):
            pass
    for key in ("deals_enabled", "deals_keyshops"):
        if key in data:
            cfg[key] = bool(data[key])
    # (only checked when you change it, so an older saved link never blocks other settings)
    if cfg.get("deals_webhook") and cfg["deals_webhook"] != before.get("deals_webhook") \
            and not is_discord_webhook(cfg["deals_webhook"]):
        return _err("The deals channel link doesn't look like a Discord webhook (it should start with https://discord.com/api/webhooks/).")
    for key, low in (("check_minutes", 5), ("news_check_hours", 1), ("miner_memory_limit_mb", 0)):
        if key in data:
            try:
                value = int(data[key])
                cfg[key] = 0 if key == "miner_memory_limit_mb" and value <= 0 else max(low, value)
                if key == "miner_memory_limit_mb" and 0 < cfg[key] < 512:
                    cfg[key] = 512  # the miner legitimately needs a few hundred MB
            except (TypeError, ValueError):
                pass
    for key in ("auto_start_miner", "auto_update_miner", "miner_watchdog", "alert_library_drops", "priority_auto_sort",
                "steam_skipped", "discord_skipped", "setup_done", "use_browser", "migrated_note_done"):
        if key in data:
            cfg[key] = bool(data[key])
    if isinstance(data.get("alert_channels"), dict):  # only the boxes sent; the rest stay as they are
        now_on = alerts.channels(cfg)
        for row, cols in data["alert_channels"].items():
            if row in now_on and isinstance(cols, dict):
                now_on[row].update({c: bool(v) for c, v in cols.items() if c in now_on[row]})
        cfg["alert_channels"] = now_on
    if data.get("free_notify") in ("good", "all"):
        cfg["free_notify"] = data["free_notify"]
    if data.get("trailers_in") in ("app", "youtube"):
        cfg["trailers_in"] = data["trailers_in"]
    if isinstance(data.get("play_on"), list):
        cfg["play_on"] = releases.play_on(data)
    if data.get("open_in") in ("browser", "app"):
        cfg["open_in"] = data["open_in"]
    if "quiet_hours" in data:
        cfg["quiet_hours"] = bool(data["quiet_hours"])
    for key in ("quiet_from", "quiet_to"):
        if key in data:
            if alerts._minutes(data[key]) is None:
                return _err("Quiet hours need a time like 22:00.")
            cfg[key] = str(data[key]).strip()
    if "sync_miner_webhook" in data:
        cfg["sync_miner_webhook"] = bool(data["sync_miner_webhook"])
    if "season_theme" in data:  # the dashboard's seasonal look (SEASONS in index.html)
        s = str(data["season_theme"]).strip().lower()
        cfg["season_theme"] = s if s in SEASON_THEMES else "auto"
    if cfg.get("discord_webhook") and cfg["discord_webhook"] != before.get("discord_webhook") \
            and not is_discord_webhook(cfg["discord_webhook"]):
        return _err("That doesn't look like a Discord webhook link (it should start with https://discord.com/api/webhooks/).")
    profile = str(data.get("steam_profile_input", cfg.get("steam_profile_input", ""))).strip()
    if profile and (profile != cfg.get("steam_profile_input") or not cfg.get("steam_id")):
        if not cfg.get("steam_api_key"):
            return _err("Add your Steam API key first.")
        try:
            cfg["steam_id"] = steam.resolve_steam_id(cfg["steam_api_key"], profile)
        except steam.SteamError as exc:
            return _err(str(exc))
        cfg["steam_profile_input"] = profile
    # Save only what this request changed (Steam may have taken a moment to answer above, and
    # the background checks may have saved other things meanwhile).
    cfg = store.update_config(**{k: v for k, v in cfg.items() if before.get(k) != v})
    if cfg.get("play_on") != before.get("play_on"):
        releases.settle()
    first_library = cfg.get("steam_id") and cfg.get("steam_api_key") and not cfg.get("games")
    if first_library:
        try:
            checks.refresh_library()
        except steam.SteamError as exc:
            return _err(str(exc))
    return jsonify({"ok": True})


@app.post("/api/library/refresh")
def api_refresh():
    try:
        n = checks.refresh_library()
    except steam.SteamError as exc:
        return _err(str(exc))
    return jsonify({"ok": True, "count": n})


@app.post("/api/library/scan")
def api_scan():
    try:
        res = checks.scan_pc()
    except Exception as exc:
        return _err(f"Scan failed: {exc}")
    _bg(checks.run_cycle, watcher)
    return jsonify({"ok": True, **res})


@app.post("/api/games/<appid>")
def api_game(appid):
    data = request.get_json(force=True) or {}
    if "mode" in data and data["mode"] not in store.MODES:
        return _err("Unknown mode.")
    with store.edit_config() as cfg:
        g = (cfg.get("games") or {}).get(appid)
        if g:
            if "mode" in data:
                g["mode"] = data["mode"]
            if appid.startswith("tw:") and g.get("mode") == "off":
                del cfg["games"][appid]
            elif "twitch_name" in data:
                g["twitch_name"] = str(data["twitch_name"]).strip()
    if not g:
        return _err("Unknown game.", 404)
    if appid.startswith("tw:") and g.get("mode") == "off":
        store.log(f"{g['name']}: removed (Twitch-only game).")
        _bg(checks.run_cycle, watcher)
        return jsonify({"ok": True})
    if "mode" in data:
        store.log(f"{g['name']}: set to {dict(off='Off', alerts='Alerts', miner='Auto-mine', muted='Muted stream')[g['mode']]}.")
    _bg(checks.run_cycle, watcher)  # apply right away (miner list, muted mode)
    return jsonify({"ok": True})


_streams_cache: dict[str, tuple[float, list]] = {}


@app.get("/api/streamers")
def api_streamers():
    """Live drops-enabled streamers for a game (for sub-only drops: pick who to sub to)."""
    game = (request.args.get("game") or "").strip()
    if not game:
        return _err("Which game?")
    from watcher import drops_streams
    cached = _streams_cache.get(game.lower())
    if not cached or time.time() - cached[0] > 180:
        try:
            cached = _streams_cache[game.lower()] = (time.time(), drops_streams(game, 30))
        except Exception as exc:  # network trouble or Twitch changed something
            return _err(f"Couldn't load streamers from Twitch: {exc}", 502)
    return jsonify({"ok": True, "streamers": cached[1]})


@app.get("/api/deals")
def api_deals():
    """Your wishlist deals, as saved by the last check (deals.py)."""
    block = dict(store.load_state().get("deals") or {"rows": [], "updated": 0})
    if block.get("rows") and block.get("has_gg"):
        try:  # follows the currency setting straight away, with the latest saved (or fetched) rate
            block["fx"] = deals.fx_for(block, store.load_config())
        except Exception:
            pass
    cfg = store.load_config()
    marks, own = deals.marked(cfg), deals.own_prices(cfg)
    block["rows"] = [{**r, "alert": r["appid"] in marks, **({"my_price": own[r["appid"]]} if r["appid"] in own else {})} for r in block.get("rows") or []]
    return jsonify({"ok": True, **block, "checking": deals._lock.locked()})


@app.get("/api/deals/search")
def api_deals_search():
    """Search the Steam store by name (or a store link / app ID) with Steam and key-shop prices."""
    q = " ".join((request.args.get("q") or "").split())
    if len(q) < 2:
        return _err("Type at least 2 letters of a game's name.")
    try:
        return jsonify({"ok": True, **deals.search(q)})
    except deals.DealsError as exc:
        return _err(str(exc), 502)


@app.post("/api/deals/check")
def api_deals_check():
    if not store.load_config().get("deals_enabled"):
        return _err("Switch Deals on in Settings first.")
    _bg(deals.check, True)
    return jsonify({"ok": True})


@app.post("/api/deals/test")
def api_deals_test():
    cfg = store.load_config()
    if not (cfg.get("deals_webhook") or cfg.get("discord_webhook")):
        return _err("Add a deals Discord channel link (or the main Discord link) first.")
    if not deals.test_ping():
        return _err("Discord didn't accept the message. Check the channel link.")
    return jsonify({"ok": True})


@app.post("/api/deals/watch")
def api_deals_watch():
    """Add or remove a game by Steam store link or app ID (covers a hidden or empty wishlist)."""
    data = request.get_json(force=True) or {}
    appid = deals.appid_from(data.get("game", ""))
    if not appid:
        return _err("Paste a Steam store link (store.steampowered.com/app/…) or an app ID.")
    with store.edit_config() as cfg:
        cfg["deals_alerts"] = sorted(deals.marked(cfg))  # first: a game you add has no alert until you set a price
        extra = [int(x) for x in cfg.get("deals_extra") or [] if int(x) != appid]
        cfg["deals_extra"] = extra if data.get("remove") else extra + [appid]
    if data.get("remove"):
        deals.set_alert(appid)
    if store.load_config().get("deals_enabled"):
        _bg(deals.check, True)
    return jsonify({"ok": True, "appid": appid})


@app.post("/api/deals/alert")
def api_deals_alert():
    """"Set my price" on the Deals page: {"appid": 123, "price": 250, "currency": "ZAR"}, or {"appid": 123, "on": false}
    to stop. "now": it's that price already."""
    data = request.get_json(force=True) or {}
    appid = deals.appid_from(str(data.get("appid") or ""))
    if not appid:
        return _err("Which game?")
    price = data.get("price")
    if data.get("on") is False:
        deals.set_alert(appid)
        return jsonify({"ok": True, "now": False})
    cur = str(data.get("currency") or "").upper()
    if isinstance(price, bool) or not isinstance(price, (int, float)) or not 0.01 <= price < 1e8 or not re.fullmatch(r"[A-Z]{3}", cur):
        return _err("Type a price, like 250.")
    return jsonify({"ok": True, "now": deals.set_alert(appid, price, cur)})


@app.get("/api/alerts")
def api_alerts():
    """The list of alerts (free games, deals and news), newest first (alerts.py)."""
    cfg, data = store.load_config(), alerts.load()
    free, state = data["free"], store.load_state()
    have = freegames.owned_index(cfg.get("games") or {})
    for i in data["items"].values():  # worked out fresh: you may have claimed or installed it since the last check
        if i.get("kind") == "free":  # or it was just found, and your list of games hears of it a moment later
            was = i.get("owned") or ""
            i["owned"] = freegames.owned_in(i, have) or (was if was in freegames.stores_of(i) else "")
    names = {str(r["appid"]): r["name"] for r in (state.get("deals") or {}).get("rows") or []}
    waiting = sorted(names[str(a)] for a in deals.marked(cfg) if str(a) in names and f"deal:{a}" not in data["items"])
    return jsonify({"ok": True, "items": alerts.shown(data, cfg), "deals_waiting": waiting, "rev": _alerts_summary(cfg)["rev"], "weekends": weekends.on_now(), "extras": extras.page(cfg),
                    "checked": free.get("checked") or 0, "errors": free.get("errors") or [], "checking": freegames.checking()})


@app.get("/api/trailers")
def api_trailers():
    """News: trailers from the big shows, and what's coming up (trailers.py)."""
    return jsonify({"ok": True, **trailers.page()})


@app.get("/api/releases")
def api_releases():
    """News > Release radar: the games you're waiting for (releases.py)."""
    return jsonify({"ok": True, **releases.page()})


@app.post("/api/wishlist/look")
def api_wishlist_look():
    """Is there something new on your Steam wishlist? For the tick on the store buttons (shops.py)."""
    changed = shops.look()
    if changed and store.load_config().get("deals_enabled"):
        _bg(_price_new_wishes)
    return jsonify({"ok": True, "changed": changed})


def _price_new_wishes() -> None:
    """Something new on your wishlist: have it on the Deals page now, not in 6 hours."""
    for _ in range(60):  # a check that's already running may have started before you added it
        if not deals._lock.locked():
            break
        time.sleep(5)
    if shops.unpriced():
        deals.check(True)


@app.get("/api/releases/search")
def api_releases_search():
    return jsonify({"ok": True, "games": releases.search(request.args.get("q", "")[:80])})


@app.post("/api/releases/remind")
def api_releases_remind():
    """"Remind me": {"id": 123, "on": true}."""
    data = request.get_json(force=True) or {}
    try:
        game = releases.remind(int(data.get("id") or 0), bool(data.get("on")))
    except (TypeError, ValueError) as exc:
        return _err(str(exc) if "reminders" in str(exc) else "Which game?")
    return jsonify({"ok": True, "game": game}) if game else _err("That game isn't on the list anymore.", 404)


@app.post("/api/feedback")
def api_feedback():
    """May this message go out? The page sends it itself (feedback.py)."""
    data = request.get_json(force=True) or {}
    answer = feedback.may_send(str(data.get("text") or ""), str(data.get("email") or ""))
    return jsonify({"ok": True, "version": updates.current_version(), **answer})


@app.post("/api/feedback/sent")
def api_feedback_sent():
    feedback.sent(str((request.get_json(force=True) or {}).get("text") or ""))
    return jsonify({"ok": True})


@app.post("/api/alerts/seen")
def api_alerts_seen():
    """{"ids": [...]} or {"all": true}."""
    data = request.get_json(force=True) or {}
    ids = data.get("ids")
    if not data.get("all") and not isinstance(ids, list):
        return _err("Say which alerts.")
    return jsonify({"ok": True, "marked": alerts.mark_seen(None if data.get("all") else ids)})


@app.post("/api/alerts/got")
def api_alerts_got():
    data = request.get_json(force=True) or {}
    if not alerts.mark_got(str(data.get("id") or ""), bool(data.get("on", True))):
        return _err("That one isn't on the list anymore.", 404)
    freegames.stop_claiming(str(data.get("id") or ""))
    return jsonify({"ok": True})


@app.post("/api/alerts/claiming")
def api_alerts_claiming():
    """You pressed Claim on a free game: {"id": ...}. looking: it will move to "Already yours" by itself."""
    return jsonify({"ok": True, "looking": freegames.claiming(str((request.get_json(force=True) or {}).get("id") or ""))})


@app.post("/api/alerts/look")
def api_alerts_look():
    """You opened Free games or came back to it: a quick look in your libraries on this PC."""
    return jsonify({"ok": True, "found": freegames.look() if alerts.wants("free", "app") else []})


@app.post("/api/alerts/check")
def api_alerts_check():
    if not alerts.wants("free", "app"):
        return _err("Free games are switched off in Settings > Alerts.")
    found = freegames.look()  # the libraries on this PC answer straight away, the websites take a while
    _bg(freegames.check)
    if alerts.wants("extras", "app"):
        _bg(extras.check)
    return jsonify({"ok": True, "found": found})


@app.post("/api/extras/got")
def api_extras_got():
    """"Got it" on an in-game extra: {"id": 123, "on": true}."""
    data = request.get_json(force=True) or {}
    if not extras.mark_got(data.get("id"), bool(data.get("on"))):
        return _err("That one isn't on the list any more.")
    return jsonify({"ok": True})


@app.post("/api/test-popup")
def api_test_popup():
    if not tray.available():
        return _err("Loot Radar's tray icon isn't running, and pop-ups come from there.")
    tray.notify("This is what a pop-up looks like. Click it to open your alerts.", "Loot Radar works", "alerts")
    return jsonify({"ok": True})


def steam_link(url: str) -> str:
    """The same page in the Steam program: a steam:// link ("" if it isn't a Steam page)."""
    from urllib.parse import urlsplit
    try:
        u = urlsplit(str(url).strip())
    except ValueError:
        return ""
    if u.scheme != "https" or (u.hostname or "").lower() not in ("store.steampowered.com", "steamcommunity.com") or u.username or u.port:
        return ""
    if re.search(r"[^\w\-./?=&%~:+,@#]", url):  # nothing odd is ever handed to Windows
        return ""
    m = re.fullmatch(r"/app/(\d+)(?:/.*)?", u.path) if u.hostname.lower() == "store.steampowered.com" else None
    return f"steam://store/{m.group(1)}" if m else f"steam://openurl/{url.strip()}"


def epic_link(url: str) -> str:
    """The same game page in the Epic Games Launcher ("" if it isn't one)."""
    m = re.fullmatch(r"https://store\.epicgames\.com/(?:[a-z]{2}(?:-[A-Za-z]{2,4})?/)?p/([\w-]+)/?(?:[?#].*)?", str(url).strip())
    return f"com.epicgames.launcher://store/p/{m.group(1)}" if m else ""


def store_page(url: str) -> str:
    """Where a GamerPower "claim" link leads, asked at the moment you click it (other links: themselves)."""
    url = str(url).strip()
    if not re.fullmatch(r"https://www\.gamerpower\.com/open/[\w-]+", url):
        return url
    import requests
    try:
        r = requests.get(url, headers=freegames.HEADERS, timeout=4, allow_redirects=False)
    except requests.RequestException:
        return ""
    return r.headers.get("Location") or ""


def has_program(link: str) -> bool:
    """Is there a program on this PC for this kind of link? (Without one, Windows would show its own question.)"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, link.split(":", 1)[0] + r"\shell\open\command"):
            return True
    except (ImportError, OSError):
        return False


@app.post("/api/open-app")
def api_open_app():
    """Open a Steam or Epic page in its own program (Settings > Alerts). opened: "" = the page should
    open the link in the browser: it leads somewhere else, or that program isn't installed."""
    page = store_page((request.get_json(force=True) or {}).get("url") or "")
    for name, link in (("Steam", steam_link(page)), ("Epic", epic_link(page))):
        if link and has_program(link):
            try:
                os.startfile(link)
            except (OSError, AttributeError):
                break
            return jsonify({"ok": True, "opened": name})
    return jsonify({"ok": True, "opened": ""})


@app.get("/api/kura")
def api_kura():
    """The K.U.R.A. card on Home: is it running, only on this PC, or can you get it? (sister.py)"""
    return jsonify({"ok": True, **sister.state()})


@app.post("/api/kura/open")
def api_kura_open():
    """Open K.U.R.A., or start it when it's closed. Only when you press the button."""
    try:
        did = sister.open_kura()
    except OSError as exc:
        store.log(f"Couldn't start K.U.R.A.: {exc}", "warn")
        return _err("K.U.R.A. couldn't be started. Try its own shortcut.")
    return jsonify({"ok": True, "did": did}) if did else _err("K.U.R.A. isn't on this PC any more.", 404)


@app.get("/api/twitch-drops")
def api_twitch_drops():
    """Every campaign the miner can see, grouped by Twitch game, with your mode for each."""
    cfg = store.load_config()
    games = cfg.get("games") or {}
    try:
        campaigns = Miner(cfg["miner_url"], cfg.get("miner_password", "")).campaigns()
    except MinerError as exc:
        return _err(str(exc), 503)
    groups: dict[str, dict] = {}
    for c in campaigns:
        if c.get("expired"):
            continue
        name = c.get("game_name") or "?"
        grp = groups.setdefault(name, {"game_name": name, "box_art": c.get("game_box_art_url") or "",
                                       "campaigns": [], "active": False})
        grp["active"] = grp["active"] or bool(c.get("active"))
        grp["campaigns"].append({
            "name": c.get("name"), "active": c.get("active"), "upcoming": c.get("upcoming"),
            "starts_at": c.get("starts_at"), "ends_at": c.get("ends_at"), "linked": miner_linked(c),
            "no_link": link_free(c),
            "link_url": c.get("link_url"), "claimed_drops": c.get("claimed_drops"),
            "total_drops": c.get("total_drops"),
            "sub_only": bool(c.get("drops")) and all(checks.is_sub_drop(d) for d in c["drops"]),
            "rewards": [b.get("name") for d in c.get("drops") or [] for b in d.get("benefits") or [] if b.get("name")],
        })
    out = []
    for name, grp in groups.items():
        m = checks.match_game(games, name, include_off=True)
        tw = games.get(checks.twitch_key(name))
        if tw:
            grp.update(appid=checks.twitch_key(name), mode=tw.get("mode", "off"), owned=None)
        elif m:
            src = None if m[0].startswith("tw:") else (m[1].get("source") or "steam")
            grp.update(appid=m[0], mode=m[1].get("mode", "off"),
                       owned=None if src is None else m[1]["name"], source=src,
                       installed=m[1].get("installed", True) if src not in (None, "steam") else None)
        else:
            grp.update(appid=None, mode="off", owned=None)
        out.append(grp)
    # games you have first, then live campaigns, then A-Z
    out.sort(key=lambda g: (not g.get("owned"), not g["active"], g["game_name"].lower()))
    return jsonify({"ok": True, "games": out})


@app.post("/api/twitch-game")
def api_twitch_game():
    """Add / change / remove a Twitch-only game (any Twitch category, e.g. ExileCon)."""
    data = request.get_json(force=True) or {}
    name = str(data.get("name", "")).strip()
    mode = data.get("mode", "miner")
    if not name:
        return _err("Type the game's name exactly as Twitch shows it.")
    if mode not in store.MODES:
        return _err("Unknown mode.")
    key = checks.twitch_key(name)
    with store.edit_config() as cfg:
        games = cfg.setdefault("games", {})
        if mode == "off":
            removed = games.pop(key, None)
        else:
            g = games.get(key) or {"playtime_min": 0, "last_played": 0, "order": 0, "source": "twitch"}
            g.update(name=name, twitch_name=name, mode=mode)
            if data.get("box_art"):
                g["box_art"] = str(data["box_art"])
            games[key] = g
    if mode == "off":
        if removed:
            store.log(f"{name}: removed (Twitch-only game).")
    else:
        label = dict(alerts="Alerts", miner="Auto-mine", muted="Muted stream")[mode]
        store.log(f"{name}: added from Twitch, set to {label}.")
    _bg(checks.run_cycle, watcher)
    return jsonify({"ok": True})


@app.post("/api/completed/clear")
def api_clear_completed():
    hours = float((request.get_json(silent=True) or {}).get("older_than_hours") or 0)
    n = checks.clear_completed(hours)
    return jsonify({"ok": True, "cleared": n})


@app.post("/api/miner/install")
def api_miner_install():
    if not minerctl.install_async():
        return _err("An install is already running.")
    store.log("Installing the latest drop miner…")
    return jsonify({"ok": True})


@app.post("/api/miner/start")
def api_miner_start():
    if minerctl.running():
        return jsonify({"ok": True, "note": "The miner is already running."})
    if not minerctl.start():
        return _err("The built-in miner isn't installed yet. Press Install first.")
    store.log("Started the drop miner.")
    _bg(checks.run_cycle, watcher)
    return jsonify({"ok": True})


@app.post("/api/miner/stop")
def api_miner_stop():
    store.patch_state(miner_stopped_by_user=True)  # so the watchdog doesn't start it again
    minerctl.stop()
    store.log("Stopped the drop miner.")
    return jsonify({"ok": True})


@app.post("/api/updates/check")
def api_updates_check():
    _bg(updates.check, True)
    return jsonify({"ok": True})


@app.post("/api/updates/apply")
def api_updates_apply():
    if not updates.configured():
        return _err("Updates aren't set up for this copy of Loot Radar.")
    if not updates.update_loot_radar_async(_restart_for_update):
        return _err("An update is already running.")
    return jsonify({"ok": True})


@app.post("/api/updates/switch")
def api_updates_switch():
    """Zip copy: move to the installed app (copies settings and the miner, then opens its setup)."""
    if phone.is_phone_request(request):
        return _err("That can only be done on the PC.", 403)
    if paths.FROZEN:
        return _err("This is already the installed app.")
    if not updates.switch_to_installer_async(_restart_for_update):
        return _err("An update is already running.")
    return jsonify({"ok": True})


def _restart_for_update(code: int = updates.RESTART_CODE):
    """Called after an update: close the muted-mode browser, then exit. Code 3 tells launcher.py
    to install any new packages and start the new version; 0 means a setup file takes over."""
    def go():
        time.sleep(1.5)  # let the dashboard see the "restarting" message
        _shutdown(False, code)
    threading.Thread(target=go, daemon=True).start()


@app.post("/api/priority")
def api_priority():
    data = request.get_json(force=True) or {}
    if data.get("sort") == "ending":
        order = checks.sort_priority_by_end()
    elif isinstance(data.get("order"), list):
        order = checks.set_priority([str(k) for k in data["order"]])
    else:
        return _err("Nothing to change.")
    _bg(checks.run_cycle, watcher)  # tell the miner right away
    return jsonify({"ok": True, "priority": order})


@app.post("/api/check")
def api_check():
    _bg(checks.run_cycle, watcher, True)
    return jsonify({"ok": True})


@app.post("/api/test-discord")
def api_test_discord():
    cfg = store.load_config()
    hook = (request.get_json(silent=True) or {}).get("webhook") or cfg.get("discord_webhook")
    if not hook:
        return _err("Paste your Discord webhook link first.")
    if not is_discord_webhook(hook):  # never send anything to an address that isn't Discord
        return _err("That doesn't look like a Discord webhook link (it should start with https://discord.com/api/webhooks/).")
    ok = notify.simple(hook, "✅ Loot Radar is connected",
                       "Drop campaigns and news for the games you pick will show up here.")
    return jsonify({"ok": ok}) if ok else _err("Discord didn't accept the message. Check the webhook link.")


@app.post("/api/test-miner")
def api_test_miner():
    cfg = store.load_config()
    try:
        n = len(Miner(cfg["miner_url"], cfg.get("miner_password", "")).campaigns())
    except MinerError as exc:
        return _err(str(exc))
    return jsonify({"ok": True, "campaigns": n})


@app.post("/api/miner/login")
def api_miner_login():
    import miner_bridge
    if not hasattr(watcher, "login_for_miner"):
        return _err("The login window is disabled in this mode.")

    def install(token: str, unique_id: str) -> str:
        msg = miner_bridge.install_session(token, unique_id)
        loginwatch.signed_in()
        _account["at"] = 0.0
        return msg

    watcher.login_for_miner(install, bool((request.get_json(silent=True) or {}).get("switch")))
    store.log("Opening a Twitch sign-in window for the drop miner…")
    return jsonify({"ok": True})


@app.post("/api/miner/recheck")
def api_miner_recheck():
    """You linked an account: have the miner ask Twitch now instead of within 30 minutes."""
    try:
        result = loginwatch.recheck()
    except MinerError as exc:
        return _err(str(exc))
    if result == "ok":
        checks.run_cycle(watcher, wait=30)
    _account["at"] = 0.0
    unlinked = sorted({c["game_name"] for c in store.load_state().get("campaigns") or []
                       if c.get("active") and not c.get("linked") and c.get("mode") in ("miner", "muted")})
    return jsonify({"ok": True, "result": result, "unlinked": unlinked})


@app.post("/api/links/ok")
def api_links_ok():
    """"Got it" on the "Twitch dropped your links" message."""
    linkwatch.dismiss()
    return jsonify({"ok": True})


@app.post("/api/muted/watch")
def api_muted_watch():
    game = str((request.get_json(force=True) or {}).get("game_name", "")).strip()
    if not game:
        return _err("Which game?")
    store.patch_state(muted_manual=game)
    store.log(f"Muted mode: you asked to watch {game}.")
    watcher.want(game)
    watcher.resume_after_close()
    return jsonify({"ok": True})


@app.post("/api/muted/stop")
def api_muted_stop():
    store.patch_state(muted_manual=None)
    watcher.want(None)
    store.log("Muted mode stopped.")
    _bg(checks.run_cycle, watcher)
    return jsonify({"ok": True})


@app.post("/api/muted/resume")
def api_muted_resume():
    watcher.resume_after_close()
    _bg(checks.run_cycle, watcher)
    return jsonify({"ok": True})


CHECK_SECONDS = 120  # drop progress refresh (the miner is local, so this is cheap)


def scheduler():
    """Drops + progress every 2 minutes (Steam news on its own slower timer); a light miner
    pause/resume sync and memory check every 30 seconds."""
    last_full = 0.0
    failed = False  # stays on until a complete round, drop check included, went well (tray icon)
    time.sleep(3)
    while True:
        full = time.time() - last_full >= CHECK_SECONDS
        try:
            if full:
                last_full = time.time()
                checks.run_cycle(watcher)
            checks.sync_pause(watcher)
            updates.check()  # only actually checks GitHub every 6 hours
            if os.name == "nt" and time.time() - (store.load_state().get("pc_scanned") or 0) > 6 * 3600:
                checks.scan_pc()
            if freegames.due():
                _bg(freegames.check)
            if extras.due():
                _bg(extras.check)
            if deals.due():  # wishlist deals every 6 hours, in the background (it makes a few web calls)
                _bg(deals.check)
            if trailers.due():
                _bg(trailers.check)
            trailers.announce()
            if weekends.due():
                _bg(weekends.check)
            weekends.announce()
            if releases.due():
                _bg(releases.check)
            releases.announce()
            memguard.check()
            minerwatch.tick()  # restart a crashed miner, or let muted mode stand in
            loginwatch.tick()  # Twitch may have signed the miner out
            failed = failed and not full
            now = store.load_state()
            tray.error(failed or bool((now.get("miner_watch") or {}).get("fallback"))
                       or (now.get("miner_twitch") or {}).get("state") == "dead")
        except Exception as exc:  # never let the timer die
            failed = True
            tray.error(True)
            store.log(f"Check failed: {exc}", "error")
        time.sleep(30)


LOG_PATH = paths.LOG_PATH


def _log_to_file() -> None:
    """With no console window, everything that used to print there goes to data/lootradar.log."""
    store.DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > 2_000_000:
            LOG_PATH.replace(LOG_PATH.with_suffix(".old.log"))
    except OSError:
        pass
    f = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = f


def _already_running() -> bool:
    """Same check as launcher.running(): any answer from /api/ping (quick even when busy)."""
    try:
        import requests
        requests.get(f"http://127.0.0.1:{PORT}/api/ping", timeout=(3, 10))
        return True
    except Exception:
        return False


def _shutdown(stop_miner: bool = False, code: int = 0) -> None:
    """Close the muted-mode browser and the tray icon, optionally the miner, then exit."""
    try:
        if stop_miner:
            minerctl.stop()
            store.log("Stopped the drop miner.")
        if watcher and hasattr(watcher, "shutdown"):
            watcher.shutdown()
            time.sleep(2)
    finally:
        t = threading.Thread(target=tray.stop, daemon=True)  # never let the icon block an exit
        t.start()
        t.join(2)
        os._exit(code)


def _serve() -> None:
    try:
        from waitress import serve
        serve(app, host="127.0.0.1", port=PORT, threads=6, _quiet=True)
    except ImportError:
        app.run(host="127.0.0.1", port=PORT, threaded=True)


def main():
    global watcher
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true", help="start quietly in the tray")
    parser.add_argument("--no-muted", action="store_true", help="disable muted-stream mode (testing)")
    parser.add_argument("--console", action="store_true", help="log to this window, no tray icon")
    parser.add_argument("--run", action="store_true", help=argparse.SUPPRESS)        # installed app: see launcher.py
    parser.add_argument("--restarted", action="store_true", help=argparse.SUPPRESS)  # after a restart from the tray
    args, _ = parser.parse_known_args()

    url = URL
    store.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if _already_running():
        # START.bat / the shortcut / the Start menu while Loot Radar is already running: show it.
        if not args.no_browser:
            try:
                import requests
                requests.post(url + "/api/show", timeout=5).raise_for_status()
            except Exception:  # an older Loot Radar is running
                webbrowser.open(url)
        return 0
    if not args.console:
        _log_to_file()

    if args.no_muted:
        class _Off:
            status = {"state": "off"}
            def want(self, *_): pass
            def skip_channel(self): pass
            def resume_after_close(self): pass
        watcher = _Off()
    else:
        from watcher import MutedWatcher
        watcher = MutedWatcher(store.DATA_DIR / "browser-profile")

    cfg = store.load_config()
    # The installed app shows the dashboard in its own window (unless you chose your browser).
    use_window = paths.FROZEN and not args.console and not cfg.get("use_browser") and window.available()
    store.log(f"Loot Radar {updates.current_version()} started"
              + (" (installed app)." if paths.FROZEN else "."))
    updates.after_start()  # no "update available" for the version now running; old setup files go
    autostart.refresh_path()
    sister.say_where_we_are()
    _bg(minerctl.autostart)
    threading.Thread(target=scheduler, name="scheduler", daemon=True).start()
    if not args.no_browser and not use_window and not args.restarted:  # after a restart the tab is still open
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()

    phone.sync(app)  # phone access, if you switched it on (its own server, port 5578)
    if args.console or not tray.available():
        print(f"\n  Loot Radar is running. Dashboard: {url}\n  Close this window to stop it.\n", flush=True)
        _serve()
        return 0

    threading.Thread(target=_serve, name="web", daemon=True).start()
    state = store.load_state()
    first = not state.get("tray_tip_shown")
    if first:
        store.patch_state(tray_tip_shown=True)
    tray_args = dict(on_quit=lambda stop_miner: _shutdown(stop_miner, 0),
                     on_restart=lambda: _shutdown(False, updates.RESTART_CODE),
                     miner_url=cfg.get("miner_url") or "http://127.0.0.1:8080", log_path=LOG_PATH,
                     first_time=first and not use_window, on_open=show_dashboard)
    if not use_window:
        tray.run(url, **tray_args)
        return 0

    # Own window: it needs the main thread, so the tray icon gets a thread of its own.
    tray_thread = threading.Thread(target=tray.run, args=(url,), kwargs=tray_args, name="tray", daemon=True)
    tray_thread.start()

    def first_close():
        if not store.load_state().get("close_tip_shown"):
            store.patch_state(close_tip_shown=True)
            tray.notify("Loot Radar keeps collecting drops in the tray. Double-click its icon to open it "
                        "again; right-click it to quit.")
    try:
        window.run(url, hidden=args.no_browser, storage=str(store.DATA_DIR / "webview"), on_first_close=first_close)
    except Exception as exc:  # no WebView2 on this PC: fall back to the browser
        store.log(f"Couldn't open Loot Radar's own window ({exc}); using your browser instead.", "warn")
        if not args.no_browser:
            webbrowser.open(url)
        tray_thread.join()
    return 0


if __name__ == "__main__":
    sys.exit(main())
