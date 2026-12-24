#!/usr/bin/env bash
# Build the Bluetooth helper next to its source (macOS). PyInstaller picks it up from there.
set -euo pipefail
cd "$(dirname "$0")"
plist=$(mktemp)
trap 'rm -f "$plist"' EXIT
cat > "$plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>org.artisan-scope.sfbluetooth</string>
  <key>CFBundleName</key><string>sfbluetooth</string>
  <key>NSBluetoothAlwaysUsageDescription</key>
  <string>Artisan reads the Sonofresco roaster over Bluetooth.</string>
</dict></plist>
PLIST
# universal binary: the macOS builds target x86_64 and arm64
for arch in arm64 x86_64; do
  swiftc -O -framework IOBluetooth -target "$arch-apple-macos${MACOSX_DEPLOYMENT_TARGET:-11.0}" \
    -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker "$plist" \
    sfbluetooth.swift -o "sfbluetooth.$arch"
done
lipo -create sfbluetooth.arm64 sfbluetooth.x86_64 -output sfbluetooth
rm sfbluetooth.arm64 sfbluetooth.x86_64
codesign --force --sign - sfbluetooth
