#!/bin/bash
# Build "Gesture Control.app" (and optionally a .dmg installer).
#   ./build_app.sh          -> dist/Gesture Control.app
#   ./build_app.sh --dmg    -> also dist/GestureControl.dmg
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
APP="dist/Gesture Control.app"

if ! "$PY" -c "import PyInstaller, mediapipe, AVFoundation, HIServices, ServiceManagement" 2>/dev/null; then
  echo "Some packages are missing. Set up the project first:"
  echo "  python3.12 -m venv .venv"
  echo "  .venv/bin/pip install -r requirements.txt"
  exit 1
fi

[ -f models/hand_landmarker.task ] || $PY -c "from app import ensure_model; ensure_model()"
[ -f resources/AppIcon.icns ] || $PY tools/make_icon.py

echo "==> Running tests"
$PY test_gestures.py > /dev/null
$PY test_app_logic.py > /dev/null

echo "==> Building app (takes a minute or two)"
$PY -m PyInstaller --noconfirm --clean --log-level WARN GestureControl.spec

echo "==> Signing (ad-hoc, for this Mac)"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

if [[ "${1:-}" == "--dmg" ]]; then
  echo "==> Creating DMG"
  STAGE=$(mktemp -d)
  cp -R "$APP" "$STAGE/"
  ln -s /Applications "$STAGE/Applications"
  rm -f dist/GestureControl.dmg
  hdiutil create -volname "Gesture Control" -srcfolder "$STAGE" -ov -format UDZO dist/GestureControl.dmg > /dev/null
  rm -rf "$STAGE"
  echo "Built: dist/GestureControl.dmg"
fi

echo "Built: $APP ($(du -sh "$APP" | cut -f1))"
