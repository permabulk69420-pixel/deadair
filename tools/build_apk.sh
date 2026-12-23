#!/usr/bin/env bash
# Build a signed arm64 APK for Meta Quest.
#
#   DEADAIR_KEYSTORE=/path/to.keystore tools/build_apk.sh [release|debug]
#
# Optional environment:
#   DEADAIR_KEY_ALIAS  (androiddebugkey)    DEADAIR_KEY_PASS  (the Android debug default)
#   GODOT (godot)      ANDROID_SDK_ROOT     JAVA_HOME
#   OUT   (build/deadair.apk)               GRADLE_XMX (2g)   ATTEMPTS (4)
set -euo pipefail

MODE="${1:-release}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
GODOT="${GODOT:-godot}"
SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-/home/claude/tools/sdk}}"
if [ -z "${JAVA_HOME:-}" ]; then
	JAVA_HOME="$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")"
fi
OUT="${OUT:-$ROOT/build/deadair.apk}"
KEYSTORE="${DEADAIR_KEYSTORE:?set DEADAIR_KEYSTORE to the signing keystore}"
ALIAS="${DEADAIR_KEY_ALIAS:-androiddebugkey}"
PASS="${DEADAIR_KEY_PASS:-android}"
[ -f "$KEYSTORE" ] || { echo "no keystore at $KEYSTORE" >&2; exit 1; }
[ "$MODE" = release ] || [ "$MODE" = debug ] || { echo "usage: $0 [release|debug]" >&2; exit 1; }
KEYSTORE="$(readlink -f "$KEYSTORE")"
mkdir -p "$(dirname "$OUT")" "$ROOT/build"
OUT="$(cd "$(dirname "$OUT")" && pwd)/$(basename "$OUT")"
touch "$ROOT/build/.gdignore"

# Private editor settings, so the user's own Godot configuration is left alone.
export XDG_CONFIG_HOME="$ROOT/build/.config"
mkdir -p "$XDG_CONFIG_HOME/godot"
VER="$("$GODOT" --headless --version 2>/dev/null | tail -1)"
MM="$(echo "$VER" | cut -d. -f1,2)"
cat > "$XDG_CONFIG_HOME/godot/editor_settings-$MM.tres" <<CFG
[gd_resource type="EditorSettings" format=3]

[resource]
export/android/android_sdk_path = "$SDK"
export/android/java_sdk_path = "$JAVA_HOME"
export/android/debug_keystore = "$KEYSTORE"
export/android/debug_keystore_user = "$ALIAS"
export/android/debug_keystore_pass = "$PASS"
CFG

export JAVA_HOME ANDROID_HOME="$SDK" ANDROID_SDK_ROOT="$SDK"
export GODOT_ANDROID_KEYSTORE_RELEASE_PATH="$KEYSTORE" GODOT_ANDROID_KEYSTORE_RELEASE_USER="$ALIAS" GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD="$PASS"
export GODOT_ANDROID_KEYSTORE_DEBUG_PATH="$KEYSTORE" GODOT_ANDROID_KEYSTORE_DEBUG_USER="$ALIAS" GODOT_ANDROID_KEYSTORE_DEBUG_PASSWORD="$PASS"
export GRADLE_OPTS="${GRADLE_OPTS:-} -Dorg.gradle.daemon=false -Dorg.gradle.workers.max=2 -Dorg.gradle.jvmargs=-Xmx${GRADLE_XMX:-2g}"

cd "$ROOT"
[ -d addons/godotopenxrvendors ] || bash tools/vendors.sh
INSTALL=()
if [ "$(cat android/.build_version 2>/dev/null | cut -d. -f1-3)" != "$(echo "$VER" | cut -d. -f1-3)" ] || [ ! -f android/build/build.gradle ]; then
	rm -rf android
	INSTALL=(--install-android-build-template)
fi

"$GODOT" --headless --xr-mode off --path . --import >/dev/null 2>&1 || true

for i in $(seq 1 "${ATTEMPTS:-4}"); do
	rm -f "$OUT"
	if "$GODOT" --headless --xr-mode off --path . "${INSTALL[@]}" "--export-$MODE" Quest "$OUT" && [ -s "$OUT" ]; then
		ls -l "$OUT"
		exit 0
	fi
	# Package repositories sometimes answer 429; wait and go again.
	echo "export attempt $i failed" >&2
	[ -f android/build/build.gradle ] && INSTALL=()
	[ "$i" -lt "${ATTEMPTS:-4}" ] && sleep $((i * 30))
done
exit 1
