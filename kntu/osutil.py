"""Everything that differs between Windows and macOS: clipboard, notifications, opening folders,
background jobs (Task Scheduler on Windows, launchd on macOS) and the terminal for Claude Code."""
import json
import os
import plistlib
import subprocess
import sys
from pathlib import Path

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
NO_WINDOW = 0x08000000 if IS_WIN else 0
from .common import ROOT, RES, FROZEN, TASK_PREFIX

if IS_WIN:
    _pw = Path(sys.executable).with_name("pythonw.exe")
    PYW = str(_pw if _pw.exists() else sys.executable)
else:
    PYW = sys.executable


def self_cmd(kind, *args, window=False):
    """Command line that runs one of the app's helpers: 'sync', 'join', 'msgs-login' or 'vc-login'.
    Packaged: the app's own executable with a flag. From source: the matching script."""
    if FROZEN:
        return [sys.executable, f"--{kind}", *args]
    py = PYW if window else sys.executable
    return {"sync": [py, str(ROOT / "sync.py")], "join": [py, str(ROOT / "vc_join.py")],
            "msgs-login": [py, "-m", "kntu.msgs", "login"],
            "vc-login": [py, "-m", "kntu.login"],
            "vc-report": [py, "-m", "kntu.login", "--report"]}[kind] + list(args)


def run(cmd, **kw):
    """subprocess.run without a console window on Windows."""
    if IS_WIN:
        kw.setdefault("creationflags", NO_WINDOW)
    return subprocess.run(cmd, **kw)


def ps(cmd):
    r = run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
    return r.stdout.strip()


# ---------------------------------------------------------------- clipboard / files / notifications
def copy(text):
    if IS_MAC:
        subprocess.run(["pbcopy"], input=text.encode("utf-8"), env={**os.environ, "LANG": "en_US.UTF-8"}, check=True)
        return "ok"
    if not IS_WIN:
        for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"]):
            try:
                subprocess.run(cmd, input=text.encode("utf-8"), check=True)
                return "ok"
            except Exception:
                pass
        return "no clipboard tool"
    import ctypes
    from ctypes import wintypes
    k, u = ctypes.windll.kernel32, ctypes.windll.user32
    k.GlobalAlloc.restype = wintypes.HGLOBAL; k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [wintypes.HGLOBAL]; k.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    u.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    data = (text + "\0").encode("utf-16-le")
    h = k.GlobalAlloc(0x0042, len(data))
    ctypes.memmove(k.GlobalLock(h), data, len(data)); k.GlobalUnlock(h)
    u.OpenClipboard(None); u.EmptyClipboard(); u.SetClipboardData(13, h); u.CloseClipboard()
    return "ok"


def open_path(path):
    if IS_WIN:
        os.startfile(path)
    elif IS_MAC:
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def _as(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def notify(app_name, title, body, url=None):
    if IS_WIN:
        from win11toast import notify as _n
        _n(title, body[:250], app_id=app_name, on_click=url) if url else _n(title, body[:250], app_id=app_name)
    elif IS_MAC:
        subprocess.run(["osascript", "-e", f"display notification {_as(body[:250])} with title {_as(title)} "
                                          f"subtitle {_as(app_name)}"], check=False, capture_output=True)
    else:
        subprocess.run(["notify-send", title, body[:250]], check=False)


def open_terminal(folder, prompt_file="START.md"):
    """Open a terminal in folder running Claude Code with the kickoff prompt."""
    if IS_WIN:
        subprocess.Popen(["wt", "-d", str(folder), "powershell", "-NoExit", "-Command",
                          f"claude (Get-Content -Raw -Encoding UTF8 .\\{prompt_file})"])
    elif IS_MAC:
        sh = f"cd {_q(str(folder))} && claude \"$(cat {prompt_file})\""
        subprocess.Popen(["osascript", "-e", f'tell application "Terminal" to do script {_as(sh)}',
                          "-e", 'tell application "Terminal" to activate'])
    else:
        subprocess.Popen(["x-terminal-emulator", "-e", "bash", "-lc", f"cd {_q(str(folder))} && claude \"$(cat {prompt_file})\"; exec bash"])


def _q(s):
    return "'" + s.replace("'", "'\\''") + "'"


# ---------------------------------------------------------------- background jobs
LA = Path.home() / "Library" / "LaunchAgents"
PREFIX = "ir.vctracker."
# config "days" use Windows names; launchd wants 0=Sunday .. 6=Saturday
DAYNUM = {"Sunday": 0, "Monday": 1, "Tuesday": 2, "Wednesday": 3, "Thursday": 4, "Friday": 5, "Saturday": 6}


def _launchctl(*args):
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def _uid_domain():
    return f"gui/{os.getuid()}"


def _load(plist):
    r = _launchctl("bootstrap", _uid_domain(), str(plist))
    if r.returncode not in (0, 17, 37):  # 17/37: already loaded
        _launchctl("load", "-w", str(plist))


def _unload(plist):
    r = _launchctl("bootout", _uid_domain(), str(plist))
    if r.returncode != 0:
        _launchctl("unload", str(plist))


def _mac_install(cfg):
    LA.mkdir(parents=True, exist_ok=True)
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    disabled = set(cfg.get("autojoin_off", []))
    for p in LA.glob(PREFIX + "*.plist"):
        _unload(p)
        p.unlink()
    out = []
    for key, c in (cfg.get("classes") or {}).items():
        if not c.get("days") or not c.get("start"):
            continue
        h, m = map(int, c["start"].split(":"))
        t = h * 60 + m - 5  # fire 5 minutes early; vc_join waits for join_early_min
        cal = [{"Weekday": DAYNUM[d], "Hour": t // 60 % 24, "Minute": t % 60} for d in c["days"] if d in DAYNUM]
        plist = LA / f"{PREFIX}{key}.plist"
        plistlib.dump({"Label": PREFIX + key, "ProgramArguments": self_cmd("join", key),
                       "WorkingDirectory": str(ROOT), "StartCalendarInterval": cal, "Disabled": key in disabled,
                       "StandardOutPath": str(logs / f"join_{key}.log"), "StandardErrorPath": str(logs / f"join_{key}.log")},
                      open(plist, "wb"))
        if key not in disabled:
            _load(plist)
        out.append(f"{key:15} {','.join(c['days']):28} {t // 60 % 24:02d}:{t % 60:02d}")
    plist = LA / f"{PREFIX}sync.plist"
    # every 30 minutes 07:00-24:00 (launchd has no window, so list the half hours)
    cal = [{"Hour": h, "Minute": m} for h in range(7, 24) for m in (0, 30)]
    plistlib.dump({"Label": PREFIX + "sync", "ProgramArguments": self_cmd("sync"),
                   "WorkingDirectory": str(ROOT), "StartCalendarInterval": cal, "RunAtLoad": False,
                   "StandardOutPath": str(logs / "sync_launchd.log"), "StandardErrorPath": str(logs / "sync_launchd.log")},
                  open(plist, "wb"))
    _load(plist)
    out.append("sync            every 30 min, 07:00-24:00")
    return "\n".join(out)


def install_tasks(cfg=None):
    """(Re)register background sync + one auto-join job per class. Returns 'ok' or an error."""
    if os.environ.get("HAMKELASI_NO_TASKS"):          # test runs must never touch the real scheduled tasks
        return "skipped"
    if IS_WIN:
        extra = ["-Exe", sys.executable, "-DataDir", str(ROOT)] if FROZEN else []
        r = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(RES / "install_tasks.ps1"),
                 "-NoShortcut", *extra], capture_output=True, text=True, cwd=ROOT)
        return "ok" if r.returncode == 0 else (r.stderr or r.stdout)[:300]
    if IS_MAC:
        if cfg is None:
            cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        try:
            _mac_install(cfg)
            return "ok"
        except Exception as e:
            return str(e)[:300]
    return "background jobs are only set up on Windows and macOS"


def get_autojoin():
    if IS_WIN:
        out = ps(f"Get-ScheduledTask -TaskName '{TASK_PREFIX}*' | ForEach-Object {{ $_.TaskName + '=' + $_.State }}")
        return {l.split("=")[0].replace(TASK_PREFIX, ""): l.split("=")[1] != "Disabled"
                for l in out.splitlines() if "=" in l}
    if IS_MAC:
        res = {}
        for p in LA.glob(PREFIX + "*.plist"):
            key = p.stem[len(PREFIX):]
            if key == "sync":
                continue
            try:
                res[key] = not plistlib.load(open(p, "rb")).get("Disabled", False)
            except Exception:
                pass
        return res
    return {}


def set_autojoin(key, on):
    if IS_WIN:
        ps(f"{'Enable' if on else 'Disable'}-ScheduledTask -TaskName '{TASK_PREFIX}{key}' | Out-Null")
    elif IS_MAC:
        p = LA / f"{PREFIX}{key}.plist"
        if p.exists():
            d = plistlib.load(open(p, "rb"))
            d["Disabled"] = not on
            plistlib.dump(d, open(p, "wb"))
            _unload(p)
            if on:
                _load(p)
        from kntu import common
        cfg = dict(common.fresh())
        off = set(cfg.get("autojoin_off", []))
        off.discard(key) if on else off.add(key)
        cfg["autojoin_off"] = sorted(off)
        common.save_config(cfg)
    return get_autojoin()


if __name__ == "__main__":  # python -m kntu.osutil install|remove
    if sys.argv[1:] == ["remove"] and IS_MAC:
        for p in LA.glob(PREFIX + "*.plist"):
            _unload(p); p.unlink()
        print("Removed all VC Tracker jobs.")
    else:
        print(install_tasks())
