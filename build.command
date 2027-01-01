#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -c 'import sys; assert sys.version_info >= (3,9)'
python3 -m unittest -v
app="$PWD/MacLocal.app"
res="$app/Contents/Resources"
mkdir -p "$res" "$app/Contents/MacOS"
archflags=()
build_swift() {
    if [[ "${UNIVERSAL:-0}" == 1 ]]; then
        for arch in arm64 x86_64; do
            xcrun swiftc -swift-version 5 -O -target "$arch-apple-macos14.0" "$1" -o "$scratch/$arch"
        done
        xcrun lipo -create "$scratch/arm64" "$scratch/x86_64" -output "$2"
    else
        xcrun swiftc -swift-version 5 -O "$1" -o "$2"
    fi
}
if [[ "${UNIVERSAL:-0}" == 1 ]]; then
    scratch=$(mktemp -d)
    archflags=(-arch arm64 -arch x86_64)
else
    archflags=(-arch "$(uname -m)")
fi
build_swift reader.swift reader
build_swift Menu.swift "$app/Contents/MacOS/MacLocal"
build_swift Access.swift access-helper
build_swift CheckControls.swift check-controls
build_swift Brain.swift brain
xcrun clang "${archflags[@]}" -fobjc-arc -fblocks -O2 -mmacosx-version-min=14.0 MacControl.m -o mac-control \
    -framework AppKit -framework CoreAudio -framework ApplicationServices -framework CoreWLAN \
    -framework IOBluetooth -framework CoreGraphics -framework Foundation \
    -Wl,-sectcreate,__TEXT,__info_plist,Helper.plist
cp observation.py execution.py direct.py controls.py mac-control check-controls invoices.py workflows.py access.py access-helper apple.py brain assistant.py server.py desktop.py chrome.js reader "$res/"
python3 - "$res/launch" <<'PY'
import os, sys, shlex
with open(sys.argv[1], 'w') as script:
    print('#!/bin/bash', file=script)
    print('cd "$(dirname "$0")" || exit 1', file=script)
    for key in ('MACLOCAL_MODEL','MACLOCAL_ROOT','MACLOCAL_MUTE','MACLOCAL_VISION'):
        if key in os.environ:
            print('export '+key+'='+shlex.quote(os.environ[key]), file=script)
    if os.getenv("UNIVERSAL") != "1":
        print('if [[ -x '+shlex.quote(sys.executable)+' ]]; then exec '+shlex.quote(sys.executable)+' -B assistant.py --stdin; fi',file=script)
    print('''for py in /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
    if [[ -x "$py" ]] && "$py" -c "import sys; sys.exit(sys.version_info < (3,9))" 2>/dev/null; then
        exec "$py" -B assistant.py --stdin
    fi
done
echo "Install Python 3.9 or newer from python.org."
exit 1''',file=script)
PY
chmod +x "$res/launch"
cat > "$app/Contents/Info.plist" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>MacLocal</string>
<key>CFBundleIdentifier</key><string>local.maclocal.assistant</string>
<key>CFBundleName</key><string>MacLocal</string>
<key>CFBundleVersion</key><string>7</string>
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
codesign --force --sign - "$res/brain"
codesign --force --sign - "$res/access-helper"
codesign --force --sign - "$app"
codesign --verify --deep "$app"
echo "Built $app"
