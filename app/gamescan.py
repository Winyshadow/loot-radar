"""Scan this PC for games installed through other launchers (read-only, no logins).

Sources:
  Epic        - the launcher's install files in ProgramData\\Epic\\EpicGamesLauncher\\Data\\Manifests
  EA app, Battle.net, Rockstar, Riot, Ubisoft, GOG
              - Windows' installed-programs list (the same one "Apps > Installed apps" shows)
  Ubisoft     - also Ubisoft Connect's own install records in the registry
  Xbox        - games in XboxGames folders (Xbox app / Game Pass)
  GOG Galaxy  - its library database, which also lists games from stores you linked to it,
                including ones you own but haven't installed, and play time
  Epic library- the list of your games that Epic's new launcher (2026) keeps on this PC. Never its
                "auth" folder: that holds your sign-in
Steam games are skipped here; Loot Radar already gets those from Steam.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import string
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

SOURCES = {
    "epic": "Epic", "ea": "EA app", "battlenet": "Battle.net", "ubisoft": "Ubisoft",
    "xbox": "Xbox", "rockstar": "Rockstar", "riot": "Riot", "gog": "GOG", "amazon": "Amazon",
}

# A game here can come from a subscription (Game Pass, EA Play, Ubisoft+), also one that ended long ago: GOG
# Galaxy lists every Xbox game you ever started as if you own it. So these never prove that you own a game.
SUBSCRIPTIONS = {"xbox", "ea"}


def yours(g: dict) -> bool:
    """Is this game really yours in its store, not just played or installed?"""
    return g["source"] not in SUBSCRIPTIONS and (g["source"] != "ubisoft" or bool(g.get("owned_only")))


# Things in the installed-programs list that belong to a launcher but aren't games.
JUNK = re.compile(
    r"launcher|anti-?cheat|vanguard|redist|runtime|directx|vc_?redist|visual c\+\+|social club|"
    r"prerequisite|installer|updater|\bupdate\b|helper|overlay|background service|\bservices?$|sdk|benchmark|"
    r"^battle\.net$|^ea app$|^origin$|^ubisoft connect$|^riot client$|^gog galaxy|^xbox$|"
    r"punkbuster|easyanticheat|battleye|\bdemo\b|dedicated server|soundtrack|artbook",
    re.I,
)


def program_data() -> Path:
    return Path(os.environ.get("PROGRAMDATA") or r"C:\ProgramData")


def clean(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[™®©]", "", name or "")).strip()


def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", clean(name).lower().replace("&", " and ")).strip("-")
    return s or "game"


# ------------------------------------------------------------------ Epic
def epic() -> list[dict]:
    folder = program_data() / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    out = []
    for f in sorted(folder.glob("*.item")) if folder.exists() else []:
        try:
            m = json.loads(f.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        name = clean(m.get("DisplayName", ""))
        cats = [str(c).lower() for c in m.get("AppCategories") or []]
        if not name or m.get("bIsIncompleteInstall"):
            continue
        if cats and "games" not in cats:
            continue  # Unreal Engine, plugins, etc.
        main = m.get("MainGameAppName")
        if main and main != m.get("AppName"):
            continue  # DLC
        out.append({"name": name, "source": "epic", "id": m.get("AppName") or name})
    return out


# ------------------------------------------------------------------ Windows installed programs
def installed_programs() -> list[dict]:
    try:
        import winreg
    except ImportError:
        return []
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    out = []
    for hive, path in roots:
        try:
            root = winreg.OpenKey(hive, path)
        except OSError:
            continue
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            try:
                with winreg.OpenKey(root, sub) as k:
                    entry = {"key": sub}
                    for field in ("DisplayName", "Publisher", "UninstallString", "InstallLocation", "SystemComponent"):
                        try:
                            entry[field] = winreg.QueryValueEx(k, field)[0]
                        except OSError:
                            entry[field] = ""
                    out.append(entry)
            except OSError:
                continue
    return out


def classify(entry: dict) -> str | None:
    """Which launcher installed this program (None = not a launcher game)."""
    name = clean(str(entry.get("DisplayName") or ""))
    pub = str(entry.get("Publisher") or "").lower()
    un = str(entry.get("UninstallString") or "").lower()
    key = str(entry.get("key") or "").lower()
    if not name or str(entry.get("SystemComponent")) == "1" or JUNK.search(name):
        return None
    if "steam://" in un or key.startswith("steam app"):
        return None
    if "uplay://" in un or "ubisoft game launcher" in un or key.startswith("uplay install"):
        return "ubisoft"
    if "battle.net" in un or pub.startswith("blizzard"):
        return "battlenet"
    if "riotclientservices" in un or pub.startswith("riot games"):
        return "riot"
    if "ea desktop" in un or "eainstaller" in un or "\\origin" in un or pub.startswith("electronic arts"):
        return "ea"
    if pub.startswith("rockstar games"):
        return "rockstar"
    if pub.startswith("gog") or "gog.com" in un or "gog galaxy" in un:
        return "gog"
    if "amazon games" in un or pub.startswith("amazon game"):
        return "amazon"
    return None


def from_installed_programs() -> list[dict]:
    out = []
    for e in installed_programs():
        src = classify(e)
        if src:
            out.append({"name": clean(e["DisplayName"]), "source": src, "id": e.get("key")})
    return out


# ------------------------------------------------------------------ Ubisoft Connect's own records
def ubisoft() -> list[dict]:
    try:
        import winreg
    except ImportError:
        return []
    out = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs")
    except OSError:
        return []
    i = 0
    while True:
        try:
            gid = winreg.EnumKey(root, i)
        except OSError:
            break
        i += 1
        try:
            with winreg.OpenKey(root, gid) as k:
                folder = str(winreg.QueryValueEx(k, "InstallDir")[0]).rstrip("/\\")
        except OSError:
            continue
        if folder and Path(folder).exists():
            out.append({"name": clean(Path(folder).name), "source": "ubisoft", "id": gid})
    return out


# ------------------------------------------------------------------ Xbox / Game Pass
def _gaming_root(drive: Path) -> Path | None:
    """The Xbox app writes a small '.GamingRoot' file at the top of each drive it installs to."""
    f = drive / ".GamingRoot"
    try:
        data = f.read_bytes()
    except OSError:
        return None
    try:
        rel = data[8:].decode("utf-16-le").split("\x00")[0].strip()
    except UnicodeDecodeError:
        return None
    return drive / rel if rel else None


def xbox() -> list[dict]:
    if os.name != "nt" and not os.environ.get("LOOTRADAR_XBOX_ROOTS"):
        return []
    roots = []
    if os.environ.get("LOOTRADAR_XBOX_ROOTS"):  # tests
        roots = [Path(p) for p in os.environ["LOOTRADAR_XBOX_ROOTS"].split(os.pathsep)]
    else:
        for letter in string.ascii_uppercase:
            drive = Path(f"{letter}:\\")
            if not drive.exists():
                continue
            gr = _gaming_root(drive)
            for cand in (gr, drive / "XboxGames"):
                if cand and cand.exists() and cand not in roots:
                    roots.append(cand)
    out = []
    for root in roots:
        try:
            dirs = [d for d in root.iterdir() if d.is_dir()]
        except OSError:
            continue
        for d in dirs:
            cfgs = [d / "Content" / "MicrosoftGame.config", d / "MicrosoftGame.config"]
            name = None
            for cfg in cfgs:
                if cfg.exists():
                    try:
                        tree = ET.parse(cfg)
                        sv = next((el for el in tree.iter() if el.tag.endswith("ShellVisuals")), None)
                        name = sv.get("DefaultDisplayName") if sv is not None else None
                    except (ET.ParseError, OSError):
                        name = None
                    break
            if name or any(c.exists() for c in cfgs):
                out.append({"name": clean(name or d.name), "source": "xbox", "id": d.name})
    return out


# ------------------------------------------------------------------ GOG Galaxy (owned + play time)
GALAXY_PREFIX = {"gog": "gog", "epic": "epic", "origin": "ea", "uplay": "ubisoft", "battlenet": "battlenet",
                 "xboxone": "xbox", "xbox": "xbox", "rockstar": "rockstar", "riot": "riot", "amazon": "amazon"}


def galaxy_db() -> Path:
    return Path(os.environ.get("LOOTRADAR_GALAXY_DB") or program_data() / "GOG.com" / "Galaxy" / "storage" / "galaxy-2.0.db")


def _copy_galaxy(db: Path, tmp: Path) -> None:
    """Galaxy keeps the file open, so read a copy. Its newest changes (a game you just claimed) are in a
    second file, "-wal", until Galaxy works them into the first. The two only belong together while the
    start of that second file stays the same; when it changed during copying, copy again."""
    wal, mine = Path(f"{db}-wal"), Path(f"{tmp}-wal")

    def start() -> bytes:
        try:
            with open(wal, "rb") as f:
                return f.read(32)
        except OSError:
            return b""
    for _ in range(3):
        before = start()
        shutil.copy2(db, tmp)
        mine.unlink(missing_ok=True)
        if not before:
            return
        shutil.copy2(wal, mine)
        with open(mine, "rb") as f:
            if f.read(32) == before:
                return
    mine.unlink(missing_ok=True)


def gog_galaxy() -> list[dict]:
    db = galaxy_db()
    if not db.exists():
        return []
    tmp = Path(tempfile.mkdtemp()) / "galaxy.db"
    con = None
    try:
        _copy_galaxy(db, tmp)
        con = sqlite3.connect(str(tmp))
        rows = con.execute(
            "SELECT DISTINCT lr.releaseKey, gp.value FROM LibraryReleases lr "
            "JOIN GamePieces gp ON gp.releaseKey = lr.releaseKey "
            "JOIN GamePieceTypes t ON t.id = gp.gamePieceTypeId WHERE t.type = 'title'"
        ).fetchall()
        try:
            times = dict(con.execute("SELECT releaseKey, MAX(minutesInGame) FROM GameTimes GROUP BY releaseKey").fetchall())
        except sqlite3.Error:
            times = {}
    finally:
        if con:
            con.close()
        shutil.rmtree(tmp.parent, ignore_errors=True)
    out, seen = [], set()
    for key, value in rows:
        prefix = str(key).split("_", 1)[0].lower()
        src = GALAXY_PREFIX.get(prefix)
        if not src or key in seen:  # steam_ and unknown stores are skipped
            continue
        seen.add(key)
        try:
            name = clean(json.loads(value).get("title") or "")
        except (ValueError, AttributeError):
            continue
        if name and not JUNK.search(name):
            out.append({"name": name, "source": src, "id": key, "owned_only": True,
                        "playtime_min": int(times.get(key) or 0)})
    return out


# ------------------------------------------------------------------ Epic's new launcher (owned)
def epic_list() -> Path | None:
    """The launcher's own list of your games (None: that launcher isn't on this PC). It writes it again
    seconds after you claim something."""
    base = Path(os.environ.get("LOOTRADAR_EPIC_DIR") or Path(os.environ.get("LOCALAPPDATA") or "") / "com.epicgames.eglv2")
    lists = [(f.stat().st_mtime, f) for f in base.glob("cache/prod/account/*/library-cache.json")]
    return max(lists)[1] if lists else None  # more than one account: the one used last


def _read_json(path: Path):
    for left in (2, 1, 0):  # the launcher may be writing it right now
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            if not left:
                raise
            time.sleep(.4)


def epic_library() -> list[dict]:
    path = epic_list()
    if not path:
        return []
    items = _read_json(path)["items"]
    try:  # what each one is: a game, an add-on, a tool
        about = {c["item"]["id"]: c["item"] for c in _read_json(path.parents[2] / "catalog-cache.json")["items"].values()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        about = {}
    out = []
    for i in items:
        name, app = clean(i.get("title") or ""), i.get("appId") or {}
        if not name or JUNK.search(name) or not i.get("owned") or i.get("recordType") != "APPLICATION":
            continue
        c = about.get(app.get("itemId"))
        if c:
            kinds = {(k.get("path") if isinstance(k, dict) else k) for k in c.get("categories") or []}
            if c.get("mainGameItem") or "games" not in kinds or kinds & {"digitalextras", "engines", "software"}:
                continue
        out.append({"name": name, "source": "epic", "id": app.get("appName") or name, "owned_only": True, "playtime_min": 0})
    return out


def epic_stamp() -> tuple | None:
    """Changes when the launcher writes its list again (None: no such list)."""
    try:
        path = epic_list()
        st = path.stat() if path else None
    except OSError:  # being replaced right now
        return ("busy",)
    return (str(path), st.st_mtime_ns, st.st_size) if st else None


def libraries(galaxy: bool = True) -> list[dict]:
    """Only the lists of games you own, installed or not: quick enough to look at right after a claim.
    Epic's list takes no time at all; Galaxy's is a copy of its whole database."""
    out = []
    for reader in (gog_galaxy, epic_library) if galaxy else (epic_library,):
        try:
            out += reader()
        except Exception:  # busy: the next look is moments away
            continue
    return out


# ------------------------------------------------------------------ all together
READERS = (epic, from_installed_programs, ubisoft, xbox, gog_galaxy, epic_library)


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", clean(name).lower().replace("&", " and ")).strip()


def scan() -> tuple[list[dict], list[str], dict[str, list[str]]]:
    """All games found on this PC (one entry per game), any readers that failed, and the names of the games
    that are yours per store. That last one keeps both when you have a game in two stores."""
    found: dict[str, dict] = {}
    own: dict[str, set] = {}
    ids: dict[str, str] = {}  # Epic and Galaxy can spell one game's name differently, but its id is the same
    errors = []
    for reader in READERS:
        try:
            items = reader()
        except Exception as exc:  # one broken launcher must never stop the others
            errors.append(f"{reader.__name__}: {exc}")
            continue
        for g in items:
            n = norm(g["name"])
            if not n:
                continue
            if yours(g):
                own.setdefault(g["source"], set()).add(g["name"])
            if g["source"] == "epic":
                n = ids.setdefault(str(g["id"]).lower().removeprefix("epic_"), n)
            have = found.get(n)
            if have is None:
                found[n] = {**g, "installed": not g.get("owned_only")}
            else:  # same game from two places: installed beats owned-only, keep play time
                if not g.get("owned_only"):
                    have["installed"] = True
                    if have.get("owned_only"):
                        have.update(source=g["source"], id=g["id"], owned_only=False)
                have["playtime_min"] = max(have.get("playtime_min", 0), g.get("playtime_min", 0))
    # The same game under a longer store name ("Tom Clancy's Rainbow Six Siege" vs "Rainbow Six
    # Siege"): keep one, preferring the installed copy.
    import checks
    items = sorted(found.values(), key=lambda g: (not g.get("installed"), -len(g["name"])))
    merged = checks.SameGame()
    for g in items:
        twin = merged.find(g["name"])
        if twin is None:
            merged.add(g["name"], g)
        else:
            twin["playtime_min"] = max(twin.get("playtime_min", 0), g.get("playtime_min", 0))
    return merged.items, errors, {s: sorted(names) for s, names in own.items()}
