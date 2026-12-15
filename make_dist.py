"""Build dist/VC-Tracker.zip: the app without any personal data (no config, logins, database, assignments)."""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = ["app.py", "sync.py", "vc_join.py", "install_tasks.ps1", "setup.ps1", "requirements.txt",
         "config.example.json", "release_config.json", "README.md", "LICENSE", "ui/index.html"] + [f"kntu/{p.name}" for p in (ROOT / "kntu").glob("*.py")]
CLAUDE_MD = """# VC Tracker

Course tracker for a university student (Moodle VC + Telegram/Bale groups).

- `assignments/<Course>/<Assignment>/` holds one folder per VC assignment: `ASSIGNMENT.md` (brief, due date, VC link; rewritten by sync, so never edit it) and `files/` (attachments).
- When working on an assignment: read `ASSIGNMENT.md` and `files/` first, summarise what is asked and agree a plan with the student, put working material in `work/` and the final deliverable in `submit/`.
- The student submits on VC themselves. Explain the steps so they understand the work.
"""

def main():
    out = ROOT / "dist" / "VC-Tracker.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in FILES:
            z.write(ROOT / f, f"VC-Tracker/{f}")
        z.writestr("VC-Tracker/CLAUDE.md", CLAUDE_MD)
        z.writestr("VC-Tracker/AGENTS.md", CLAUDE_MD)
        z.writestr("VC-Tracker/groups.json", "[]")
    print(out, len(zipfile.ZipFile(out).namelist()), "files")


if __name__ == "__main__":
    main()
