"""Build the web app (iPhone / any browser) from the Android app's UI into web_dist/.

The phone UI runs unchanged; web/shim.js stands in for the Android bridge and talks to Moodle's
mobile-app web service. GitHub Pages serves web_dist/ (see .github/workflows/web-app.yml).
    python make_web.py            # then open web_dist/index.html through any static server
"""
import shutil
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "android" / "app" / "src" / "main" / "assets"
WEB = ROOT / "web"
OUT = ROOT / "web_dist"

HEAD = """<link rel="manifest" href="manifest.webmanifest">
<link rel="apple-touch-icon" href="apple-touch-icon.png">
<link rel="icon" href="icon-192.png">
<meta name="theme-color" content="#0b0e1d">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Hamkelasi">
<script src="shim.js"></script>
"""


def main():
    OUT.mkdir(exist_ok=True)
    for f in OUT.iterdir():                      # empty it (the folder itself may be open in a test server)
        shutil.rmtree(f) if f.is_dir() else f.unlink()
    for f in SRC.iterdir():
        if f.suffix in (".js",) or f.name == "fonts":
            (shutil.copytree if f.is_dir() else shutil.copy2)(f, OUT / f.name)
    html = (SRC / "index.html").read_text(encoding="utf-8")
    html = html.replace("</title>", "</title>\n" + HEAD, 1)
    assert "shim.js" in html
    (OUT / "index.html").write_text(html, encoding="utf-8")
    for f in WEB.iterdir():
        if f.is_file() and f.suffix != ".py":
            shutil.copy2(f, OUT / f.name)
    sw = (OUT / "sw.js").read_text(encoding="utf-8").replace("BUILD", time.strftime("%Y%m%d%H%M%S"))
    (OUT / "sw.js").write_text(sw, encoding="utf-8")
    (OUT / ".nojekyll").write_text("")
    print(OUT, sorted(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
