#!/bin/bash
# VC Tracker - one-time setup for macOS.
# Open Terminal in this folder and run:   bash setup.sh
set -e
cd "$(dirname "$0")"
HERE="$(pwd)"

PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY="$(command -v "$c")"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/macos/ and run this again."
  exit 1
fi
if [ ! -d "/Applications/Google Chrome.app" ] && [ ! -d "$HOME/Applications/Google Chrome.app" ]; then
  echo "Note: Google Chrome is needed for class auto-join and Telegram/Bale reading. Get it from https://www.google.com/chrome/"
fi

echo "Setting up Python ($PY)..."
"$PY" -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt

[ -f config.json ] || cp config.example.json config.json
[ -f groups.json ] || echo "[]" > groups.json

echo "Registering background sync..."
.venv/bin/python -m kntu.osutil install

# a small app in ~/Applications so VC Tracker opens from Launchpad / Spotlight / the Dock
APP="$HOME/Applications/VC Tracker.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cat > "$APP/Contents/MacOS/VC Tracker" <<EOF
#!/bin/bash
cd "$HERE"
exec "$HERE/.venv/bin/python" "$HERE/app.py"
EOF
chmod +x "$APP/Contents/MacOS/VC Tracker"
cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>VC Tracker</string>
  <key>CFBundleDisplayName</key><string>VC Tracker</string>
  <key>CFBundleIdentifier</key><string>ir.vctracker.desktop</string>
  <key>CFBundleExecutable</key><string>VC Tracker</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
EOF
[ -f ui/icon.icns ] && cp ui/icon.icns "$APP/Contents/Resources/AppIcon.icns" && \
  /usr/libexec/PlistBuddy -c "Add :CFBundleIconFile string AppIcon" "$APP/Contents/Info.plist" >/dev/null 2>&1 || true

echo ""
echo "Done. Open \"VC Tracker\" from Launchpad or Spotlight (it is in ~/Applications) and fill in Settings."
echo "To remove the background jobs later:  .venv/bin/python -m kntu.osutil remove"
