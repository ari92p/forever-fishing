#!/bin/zsh
set -eu
cd "${0:A:h:h}"
export PYINSTALLER_CONFIG_DIR="$PWD/build/pyinstaller-cache"
.venv312/bin/python -m PyInstaller --noconfirm --clean --windowed \
  --name ForeverFishing --osx-bundle-identifier de.foreverfishing.mac \
  --add-data scripts/poc-fish.py:scripts \
  --add-data artifacts/live/poc-state:seed-profile mac_launcher.py
dist/ForeverFishing.app/Contents/MacOS/ForeverFishing --self-test /private/tmp/forever-fishing-build-check.json
cat /private/tmp/forever-fishing-build-check.json
