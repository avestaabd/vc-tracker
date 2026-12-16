"""Publish a new VC Tracker version; installed apps then ping their users to update.

  python release.py 1.2 --fa "رفع مشکل ورود" --en "Fixed login"          # build + publish
  python release.py 1.2 --fa "..." --en "..." --no-publish                # build only (files in dist/)
  python release.py 1.1 --repo yourname/vc-tracker --fa "..." --en "..."  # first time: set the GitHub repo

What it does:
  1. sets the version in kntu/update.py and android/app/build.gradle.kts (versionCode + 1)
  2. builds dist/VC-Tracker.apk and dist/VC-Tracker.zip
  3. writes dist/latest.json  {"version", "apk", "zip", "notes_fa", "notes_en"}
  4. creates GitHub release v<version> with those three files (needs `gh auth login` once)
  5. starts the GitHub build that adds Hamkelasi-Setup.exe, the Mac .dmg files and the Linux .AppImage
Apps check https://github.com/<repo>/releases/latest/download/latest.json every ~6 hours.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
GRADLE_FILE = ROOT / "android/app/build.gradle.kts"
JAVA_HOME = r"C:\Program Files\Microsoft\jdk-17.0.21.103-hotspot"
GRADLE = str(Path.home() / ".gradle-dist/gradle-8.11.1/bin/gradle.bat")


def set_repo(repo):
    f = ROOT / "release_config.json"
    cfg = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    cfg["repo"] = repo
    f.write_text(json.dumps(cfg) + "\n", encoding="utf-8")
    (ROOT / "android/app/src/main/assets/update_repo.txt").write_text(repo, encoding="utf-8")


def set_version(v):
    p = ROOT / "kntu/update.py"
    p.write_text(re.sub(r'VERSION = "[^"]*"', f'VERSION = "{v}"', p.read_text(encoding="utf-8")), encoding="utf-8")
    g = GRADLE_FILE.read_text(encoding="utf-8")
    code = int(re.search(r"versionCode = (\d+)", g).group(1))
    old = re.search(r'versionName = "([^"]*)"', g).group(1)
    if old != v:
        code += 1
    g = re.sub(r"versionCode = \d+", f"versionCode = {code}", g)
    g = re.sub(r'versionName = "[^"]*"', f'versionName = "{v}"', g)
    GRADLE_FILE.write_text(g, encoding="utf-8")
    return code


def build_apk():
    env = {**os.environ, "JAVA_HOME": JAVA_HOME}
    subprocess.run([GRADLE, "--no-daemon", "--console=plain", ":app:assembleRelease"], cwd=ROOT / "android", env=env, check=True)
    shutil.copy(ROOT / "android/app/build/outputs/apk/release/app-release.apk", DIST / "VC-Tracker.apk")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("version")
    ap.add_argument("--fa", default="", help="what changed, in Farsi")
    ap.add_argument("--en", default="", help="what changed, in English")
    ap.add_argument("--repo", help="GitHub repo owner/name (saved for next time)")
    ap.add_argument("--no-publish", action="store_true")
    a = ap.parse_args()

    if a.repo:
        set_repo(a.repo)
    repo = json.loads((ROOT / "release_config.json").read_text(encoding="utf-8")).get("repo", "")
    if not repo:
        sys.exit("No GitHub repo set. Run once with --repo owner/name.")
    DIST.mkdir(exist_ok=True)
    code = set_version(a.version)
    print(f"version {a.version} (Android versionCode {code}), repo {repo}")

    # the phone reads the same AI service list as the desktop app
    shutil.copy(ROOT / "kntu/ai_providers.json", ROOT / "android/app/src/main/assets/ai_providers.json")
    build_apk()
    subprocess.run([sys.executable, str(ROOT / "make_dist.py")], check=True)
    # new names; the old names are uploaded too so earlier download links keep working
    shutil.copy(DIST / "VC-Tracker.apk", DIST / "Hamkelasi.apk")
    shutil.copy(DIST / "VC-Tracker.zip", DIST / "Hamkelasi-Windows.zip")
    dl = f"https://github.com/{repo}/releases/download/v{a.version}"
    manifest = {"version": a.version, "apk": f"{dl}/Hamkelasi.apk", "zip": f"{dl}/Hamkelasi-Windows.zip",
                "notes_fa": a.fa, "notes_en": a.en}
    (DIST / "latest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("built:", ", ".join(str(DIST / f) for f in ("VC-Tracker.apk", "VC-Tracker.zip", "latest.json")))

    if a.no_publish:
        return
    notes = "\n\n".join(x for x in (a.fa, a.en) if x) or f"VC Tracker {a.version}"
    nf = DIST / "notes.md"
    nf.write_text(notes, encoding="utf-8")       # a file, so Farsi survives the Windows console
    files = [str(DIST / f) for f in ("Hamkelasi.apk", "Hamkelasi-Windows.zip", "VC-Tracker.apk", "VC-Tracker.zip", "latest.json", "VC-Tracker-Guide-FA.pdf") if (DIST / f).exists()]
    subprocess.run(["gh", "release", "create", f"v{a.version}", "--repo", repo, "--title", f"هم‌کلاسی {a.version} (Hamkelasi)",
                    "--notes-file", str(nf), *files], check=True)
    print(f"published https://github.com/{repo}/releases/tag/v{a.version} — apps will ping users within ~6 hours")
    # the installers (Windows .exe, Mac .dmg, Linux .AppImage) are built on GitHub and attached to this release
    r = subprocess.run(["gh", "workflow", "run", "build-desktop.yml", "--repo", repo, "--ref", "main", "-f", f"release_tag=v{a.version}"])
    print("desktop installers: building on GitHub, they appear on the release in ~15 minutes" if r.returncode == 0
          else "could not start the desktop build; run 'Build desktop downloads' from the repo's Actions tab")


if __name__ == "__main__":
    main()
