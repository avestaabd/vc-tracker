"""Copy the public source (whitelist only) into ../vc-tracker-oss for the GitHub repo. No data, logins or signing key."""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "vc-tracker-oss"
FILES = ["app.py", "sync.py", "vc_join.py", "install_tasks.ps1", "setup.ps1", "setup.sh", "requirements.txt", "config.example.json",
         "release_config.json", "README.md", "docs/ADD_UNIVERSITY.md", "make_dist.py", "release.py", "export_source.py", "ui/index.html", "kntu/ai_providers.json", ".github/ISSUE_TEMPLATE/bug.md", ".github/ISSUE_TEMPLATE/idea.md", ".github/workflows/mac-test.yml", ".github/workflows/build-desktop.yml", ".github/workflows/web-app.yml", "hamkelasi.py", "make_web.py",
         "android/settings.gradle.kts", "android/build.gradle.kts", "android/gradle.properties", "android/app/build.gradle.kts"]
FILES += [str(p.relative_to(ROOT)) for p in (ROOT / "kntu").glob("*.py")]
FILES += [str(p.relative_to(ROOT)) for p in (ROOT / "kntu").glob("*.json")]
FILES += [str(p.relative_to(ROOT)) for p in (ROOT / "ui").rglob("*") if p.is_file()]
FILES += [str(p.relative_to(ROOT)) for p in (ROOT / "brand").glob("shared_*.js")]
FILES += [str(p.relative_to(ROOT)) for p in (ROOT / "packaging").glob("*") if p.is_file()]
FILES += [str(p.relative_to(ROOT)) for p in (ROOT / "web").glob("*") if p.is_file()]
FILES += [str(p.relative_to(ROOT)) for p in (ROOT / "docs" / "img").glob("*") if p.is_file()]
FILES += [str(p.relative_to(ROOT)) for p in (ROOT / "android/app/src").rglob("*") if p.is_file()]
FILES = [f for f in FILES if f.replace("\\", "/") != "android/app/src/main/assets/sites.json"]   # copied from kntu/sites.json by the build
FILES += [str(p.relative_to(ROOT)) for p in (ROOT / "tests").rglob("*") if p.is_file() and "__pycache__" not in p.parts]
NEVER = ("vctracker.jks", "keystore.properties", "local.properties", "config.json", "groups.json", "tracker.db")

GITIGNORE = """# private / per-user
config.json
groups.json
schedule.json
data/
logs/
.venv/
assignments/
dist/
android/local.properties
android/keystore.properties
android/app/*.jks
# build output
__pycache__/
android/.gradle/
android/build/
android/app/build/
# copied from kntu/sites.json by the build (single source)
android/app/src/main/assets/sites.json
"""


def main():
    keep_git = OUT / ".git"
    if OUT.exists():
        for p in OUT.iterdir():
            if p != keep_git:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
    for f in FILES:
        f = f.replace("\\", "/")
        if Path(f).name in NEVER:
            continue
        dst = OUT / f
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, dst)
    from make_dist import CLAUDE_MD
    (OUT / "CLAUDE.md").write_text(CLAUDE_MD, encoding="utf-8")
    (OUT / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    (OUT / "LICENSE").write_text(LICENSE, encoding="utf-8")
    print(OUT, sum(1 for p in OUT.rglob("*") if p.is_file() and ".git" not in p.parts), "files")


LICENSE = """MIT License

Copyright (c) 2026 VC Tracker contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

if __name__ == "__main__":
    main()
