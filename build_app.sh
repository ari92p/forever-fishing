#!/bin/zsh
# Builds the helper tools and "Forever Fishing.app" (double-click to start, no terminal needed).
# Requirements: macOS 14.2+, Xcode Command Line Tools, Python venv with numpy (see README).
set -e
cd "$(dirname "$0")"
APP="Forever Fishing.app"

echo "Building helper tools ..."
swiftc -O audiotap.swift -o audiotap
swiftc -O keypress.swift -o keypress

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
swiftc -O FishingPanel.swift -o "$APP/Contents/MacOS/FishingPanel"
pwd > "$APP/Contents/Resources/project_path"

# Icon (optional): assets/icon_source.png -> AppIcon.icns. Without the file the default icon stays.
ICON_KEY=""
if [ -f assets/icon_source.png ]; then
  [ -x ./make_icon ] || swiftc -O make_icon.swift -o make_icon
  ICONSET="$(mktemp -d)/AppIcon.iconset"; mkdir -p "$ICONSET"
  for s in 16 32 128 256 512; do
    ./make_icon assets/icon_source.png "$ICONSET/icon_${s}x${s}.png" $s
    ./make_icon assets/icon_source.png "$ICONSET/icon_${s}x${s}@2x.png" $((s*2))
  done
  iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
  ICON_KEY="<key>CFBundleIconFile</key><string>AppIcon</string>"
fi

cat > "$APP/Contents/Info.plist" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Forever Fishing</string>
<key>CFBundleDisplayName</key><string>Forever Fishing</string>
<key>CFBundleIdentifier</key><string>dev.local.foreverfishing</string>
$ICON_KEY
<key>CFBundleExecutable</key><string>FishingPanel</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSMinimumSystemVersion</key><string>14.2</string>
<key>NSAudioCaptureUsageDescription</key><string>Reads WoW audio to detect fishing bites.</string>
</dict></plist>
P

# Fixed code requirement (identifier only instead of file hash): permissions stay valid after a rebuild
codesign --force --sign - --identifier dev.local.foreverfishing -r='designated => identifier "dev.local.foreverfishing"' "$APP"
echo "Done: $APP"
