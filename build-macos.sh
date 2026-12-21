#!/bin/sh
# Build Rebirth.app and RebirthCLI on macOS (version read from rebirth/__init__.py).
#
# Run this on a Mac or in the GitHub Actions macOS job. PyInstaller cannot
# cross-build a macOS app from Windows, so Windows users get macOS artifacts
# from the workflow in .github/workflows/build.yml.
#
# Use a universal2 Python (the python.org macOS installer) to build an app that
# runs on both Intel and Apple Silicon Macs. A Homebrew Python builds for one CPU.
set -eu
cd "$(dirname "$0")"

# Pin the builder and fix timestamps so repeated builds are stable.
PYTHONHASHSEED=0
SOURCE_DATE_EPOCH=315532800
export PYTHONHASHSEED SOURCE_DATE_EPOCH

PYTHON="${PYTHON:-python3}"
if [ ! -x ".venv/bin/python" ]; then
    echo "Creating the build environment..."
    "$PYTHON" -m venv .venv
fi

echo "Preparing PyInstaller..."
.venv/bin/python -m pip install --disable-pip-version-check --quiet \
    "pyinstaller==6.22.3" "pyinstaller-hooks-contrib==2026.10"

if ! command -v sips >/dev/null 2>&1 || ! command -v iconutil >/dev/null 2>&1; then
    echo "build-macos.sh needs sips and iconutil from macOS." >&2
    exit 1
fi

# Build one universal2 app for Intel and Apple Silicon when the Python supports it.
ARCH_ARGS=""
if command -v lipo >/dev/null 2>&1; then
    PY_BIN="$("$PYTHON" -c 'import sys; print(sys.executable)')"
    PY_ARCHES="$(lipo -archs "$PY_BIN" 2>/dev/null || true)"
    case "$PY_ARCHES" in
        *x86_64*)
            case "$PY_ARCHES" in
                *arm64*)
                    ARCH_ARGS="--target-arch universal2"
                    echo "Universal2 Python found: building for Intel and Apple Silicon."
                    ;;
            esac
            ;;
    esac
    if [ -z "$ARCH_ARGS" ]; then
        echo "This Python builds for $(uname -m) only."
        echo "Use the python.org macOS installer for a universal2 app."
    fi
fi

rm -rf build dist
mkdir -p build/spec build/icon.iconset

echo "Making build/icon.icns from rebirth/assets/icon.png..."
for size in 16 32 128 256 512; do
    sips -z "$size" "$size" rebirth/assets/icon.png \
        --out "build/icon.iconset/icon_${size}x${size}.png" >/dev/null
    double=$((size * 2))
    sips -z "$double" "$double" rebirth/assets/icon.png \
        --out "build/icon.iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns build/icon.iconset -o build/icon.icns

echo
echo "Building dist/Rebirth.app..."
.venv/bin/python -m PyInstaller --noconfirm --clean --onefile --windowed --noupx \
    $ARCH_ARGS \
    --osx-bundle-identifier com.einnovoeg.rebirth \
    --icon "$PWD/build/icon.icns" \
    --add-data "$PWD/rebirth/assets/icon.png:rebirth/assets" \
    --add-data "$PWD/rebirth/assets/devices:rebirth/assets/devices" \
    --name Rebirth --distpath dist --specpath build/spec --paths . Rebirth.pyw

echo
echo "Building dist/RebirthCLI..."
.venv/bin/python -m PyInstaller --noconfirm --clean --onefile --console --noupx \
    $ARCH_ARGS \
    --icon "$PWD/build/icon.icns" \
    --name RebirthCLI --distpath dist --specpath build/spec --paths . RebirthCLI.py

echo
echo "Writing app version and bundle details..."
VERSION="$(.venv/bin/python -c 'import rebirth; print(rebirth.__version__)')"
PLIST="dist/Rebirth.app/Contents/Info.plist"
.venv/bin/python - "$PLIST" "$VERSION" <<'PY'
import plistlib
import sys

path, version = sys.argv[1], sys.argv[2]
with open(path, "rb") as handle:
    info = plistlib.load(handle)
info.update(
    {
        "CFBundleIdentifier": "com.einnovoeg.rebirth",
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "LSMinimumSystemVersion": "10.15",
        "LSApplicationCategoryType": "public.app-category.utilities",
        "NSHumanReadableCopyright": "MIT License. Rebirth contributors.",
    }
)
with open(path, "wb") as handle:
    plistlib.dump(info, handle)
PY
# Editing Info.plist breaks PyInstaller's ad-hoc signature; sign it again.
codesign --force --deep --sign - dist/Rebirth.app

echo
echo "Packaging..."
ditto -c -k --keepParent dist/Rebirth.app dist/Rebirth-macOS.zip
zip -j -q dist/RebirthCLI-macOS.zip dist/RebirthCLI

echo
echo "Checking the built files..."
lipo -archs dist/Rebirth.app/Contents/MacOS/Rebirth
lipo -archs dist/RebirthCLI
dist/RebirthCLI --version

echo
echo "Built:"
echo "  dist/Rebirth.app"
echo "  dist/RebirthCLI"
echo "  dist/Rebirth-macOS.zip"
echo "  dist/RebirthCLI-macOS.zip"
