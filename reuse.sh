set -eu
repo="$(cd "$(dirname "$0")" && pwd)"
src="${2:-$repo/../GlidePilot/GlidePilot.app}"
test -d "$src"
mkdir -p "${1:?Pass a fresh staging folder}"
dst="$(cd "$1" && pwd)/GlidePilot.app"
cd "$repo/GlidePilot"

# The bundled helper can only be reused if its source is unchanged.
echo "96167f625bda177e3925bbc72d762ce09ea3f7a5a289e4a8ed1fcd35b2dec52d  macos/pad.c" | shasum -a 256 -c -
if [ -e "$dst" ]; then echo "Use a fresh staging directory" >&2; exit 1; fi
cp -cR "$src" "$dst"
d="$dst/Contents"
pilot="$d/Resources/pilot"
# Only the staging copy needs to accept new modules and replacement wheels.
"${PYTHON312:-python3.12}" -I -B macos/bundle_cache.py --prepare-copy "$d/Resources"
/Library/Developer/CommandLineTools/usr/bin/clang -isysroot /Library/Developer/CommandLineTools/SDKs/MacOSX.sdk -Os -arch arm64 -mmacosx-version-min=14.0 macos/main.c macos/keychain.m -fobjc-arc -framework Foundation -framework Security -o "$d/MacOS/GlidePilot"
# Install the pinned Mac SDK wheels into the staged private runtime only.
site="$d/Resources/runtime/lib/python3.12/site-packages"
"${PYTHON312:-python3.12}" -m pip install --disable-pip-version-check --no-compile --only-binary=:all: --require-hashes --upgrade --target "$site" -r macos/claude-requirements.txt
# pip creates CLI entry points with absolute paths to the build machine.
# The bundled app imports the libraries and does not use those commands.
"${PYTHON312:-python3.12}" - "$site" <<'PY'
from pathlib import Path
import sys

site = Path(sys.argv[1])
for name in ("httpx2", "idna"):
    wrapper = site / "bin" / name
    if wrapper.exists():
        record, = site.glob(f"{name}-*.dist-info/RECORD")
        lines = record.read_bytes().splitlines(keepends=True)
        prefix = f"../../bin/{name},".encode()
        record.write_bytes(b"".join(line for line in lines if not line.startswith(prefix)))
        wrapper.unlink()
PY
for lib in "$site"/jiter/*.so "$site"/pydantic_core/*.so; do
    codesign --force --sign - "$lib"
done
"$d/Resources/runtime/bin/python3.12" -I -B -c 'import anthropic; assert anthropic.__version__=="2.25.0"'
# Reusing the runtime must not re-sign retired modules from a previous build.
for module in "$pilot"/*.py; do
    [ -f "$module" ] || continue
    rm -f "$module"
done
cp tests/voice_smoke.py "$pilot/"
cp *.py "$pilot/"
cp tests/gui_smoke.py "$pilot/"
cp tests/make_fixtures.py "$pilot/"
cp README.md "$d/Resources/README.md"
build=$(awk '$1=="MAC_BUILD" {print $3}' app_version.py)
test -n "$build"
/usr/libexec/PlistBuddy -c "Set CFBundleIdentifier local.glidepilot.optic" -c "Set NSScreenCaptureUsageDescription Capture windows or displays for user-approved agent access, Live sharing and local recordings." -c "Set CFBundleVersion $build" -c "Set CFBundleShortVersionString $build" -c "Set CFBundleDisplayName GlidePilot Build $build" "$d/Info.plist"
plutil -replace LSUIElement -bool YES "$d/Info.plist"
"${PYTHON312:-python3.12}" -I -B macos/bundle_cache.py "$d/Resources"
codesign --force --sign - "$dst"
codesign --verify --strict "$dst"
"$d/MacOS/GlidePilot" --smoke-test
codesign --verify --strict "$dst"
