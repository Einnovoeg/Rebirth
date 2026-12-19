#!/bin/sh
# Build Rebirth.app and RebirthCLI on macOS (version 1.0.0).
#
# Run this on a Mac or in the GitHub Actions macOS job. PyInstaller cannot
# cross-build a macOS app from Windows, so Windows users get macOS artifacts
# from the workflow in .github/workflows/build.yml.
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
    --icon "$PWD/build/icon.icns" \
    --add-data "$PWD/rebirth/assets/icon.png:rebirth/assets" \
    --add-data "$PWD/rebirth/assets/devices:rebirth/assets/devices" \
    --name Rebirth --distpath dist --specpath build/spec --paths . Rebirth.pyw

echo
echo "Building dist/RebirthCLI..."
.venv/bin/python -m PyInstaller --noconfirm --clean --onefile --console --noupx \
    --icon "$PWD/build/icon.icns" \
    --name RebirthCLI --distpath dist --specpath build/spec --paths . RebirthCLI.py

echo
echo "Packaging..."
ditto -c -k --keepParent dist/Rebirth.app dist/Rebirth-macOS.zip
zip -j -q dist/RebirthCLI-macOS.zip dist/RebirthCLI

echo
echo "Built:"
echo "  dist/Rebirth.app"
echo "  dist/RebirthCLI"
echo "  dist/Rebirth-macOS.zip"
echo "  dist/RebirthCLI-macOS.zip"
