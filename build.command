#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -c 'import sys; assert sys.version_info >= (3,9)'
python3 -m unittest -v
app="$PWD/MacLocal.app"
res="$app/Contents/Resources"
mkdir -p "$res" "$app/Contents/MacOS"
xcrun swiftc -swift-version 5 -O reader.swift -o reader
xcrun swiftc -swift-version 5 -O Menu.swift -o "$app/Contents/MacOS/MacLocal"
xcrun swiftc -swift-version 5 -O Access.swift -o access-helper
xcrun swiftc -swift-version 5 -O CheckControls.swift -o check-controls
xcrun clang -fobjc-arc -fblocks -O2 -mmacosx-version-min=14.0 MacControl.m -o mac-control \
    -framework AppKit -framework CoreAudio -framework ApplicationServices -framework CoreWLAN \
    -framework IOBluetooth -framework CoreGraphics -framework Foundation \
    -Wl,-sectcreate,__TEXT,__info_plist,Helper.plist
cp direct.py controls.py mac-control check-controls invoices.py workflows.py access.py access-helper assistant.py server.py desktop.py chrome.js reader "$res/"
python3 - "$res/launch" <<'PY'
import os, sys, shlex
with open(sys.argv[1], 'w') as script:
    print('#!/bin/bash', file=script)
    print('cd "$(dirname "$0")" || exit 1', file=script)
    for key in ('MACLOCAL_MODEL','MACLOCAL_ROOT','MACLOCAL_MUTE','MACLOCAL_VISION'):
        if key in os.environ:
            print('export '+key+'='+shlex.quote(os.environ[key]), file=script)
    print('exec '+shlex.quote(sys.executable)+' -B assistant.py --stdin', file=script)
PY
chmod +x "$res/launch"
cat > "$app/Contents/Info.plist" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>MacLocal</string>
<key>CFBundleIdentifier</key><string>local.maclocal.assistant</string>
<key>CFBundleName</key><string>MacLocal</string>
<key>CFBundleVersion</key><string>6</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>LSUIElement</key><true/>
<key>NSBluetoothAlwaysUsageDescription</key><string>Inspect and connect paired devices on request.</string>
<key>NSMicrophoneUsageDescription</key><string>Record your spoken request when you select Start speaking.</string>
<key>NSSpeechRecognitionUsageDescription</key><string>Transcribe requests using on-device recognition.</string>
<key>NSAppleEventsUsageDescription</key><string>Inspect and operate applications through System Events.</string>
</dict></plist>
XML
codesign --force --sign - "$res/mac-control"
codesign --force --sign - "$res/check-controls"
codesign --force --sign - "$res/reader"
codesign --force --sign - "$res/access-helper"
codesign --force --sign - "$app"
codesign --verify --deep "$app"
echo "Built $app"
