#!/usr/bin/env bash
# Test, build and verify the sideloadable ARM64 Quest APK (what CI runs).
set -euo pipefail
cd "$(dirname "$0")/.."
: "${ANDROID_HOME:?Set ANDROID_HOME to the Android SDK}"
: "${JAVA_HOME:?Set JAVA_HOME to a JDK 17 or later installation}"
test -d addons/godotopenxrvendors || bash tools/vendors.sh
mkdir -p build
touch build/.gdignore
godot --headless --xr-mode off --import
for t in tests/test_*.gd; do
    godot --headless --xr-mode off --path . -s "$t" -- --sim --no-save
done

# Signing: a supplied keystore, else a development key kept between builds.
if [[ -z "${DEADAIR_KEYSTORE:-}" ]]; then
    export DEADAIR_KEYSTORE="${GODOT_ANDROID_KEYSTORE_RELEASE_PATH:-$HOME/.deadair/debug.keystore}"
    if [[ ! -f "$DEADAIR_KEYSTORE" ]]; then
        mkdir -p "$(dirname "$DEADAIR_KEYSTORE")"
        keytool -genkeypair -keystore "$DEADAIR_KEYSTORE" -storepass android -keypass android \
            -alias androiddebugkey -dname "CN=Android Debug,O=Android,C=US" \
            -keyalg RSA -keysize 2048 -validity 10000
    fi
fi
apk=build/deadair.apk
OUT="$apk" bash tools/build_apk.sh release

sdk="$ANDROID_HOME/build-tools/36.1.0"
"$sdk/apksigner" verify --verbose "$apk"
"$sdk/aapt" dump xmltree "$apk" AndroidManifest.xml > build/manifest.txt
for tag in android.hardware.vr.headtracking com.oculus.intent.category.VR com.oculus.supportedDevices quest3; do
    grep -qF "$tag" build/manifest.txt
done
if grep -Fq 'EYE_TRACKING' build/manifest.txt; then
    echo 'Unexpected eye-tracking permission' >&2
    exit 1
fi
unzip -Z1 "$apk" >build/contents.txt
for asset in lib/arm64-v8a/libopenxr_loader.so lib/arm64-v8a/libgodotopenxrvendors.so \
    assets/notices/hand_skin/LICENSE-CC0.txt; do
    grep -Fxq "$asset" build/contents.txt
done
for resource in LeftHand.glb RightHand.glb left_albedo.png right_albedo.png; do
    grep -Fq "assets/.godot/imported/$resource-" build/contents.txt
done
# The sound library is committed prebuilt; a build without it would be silent.
if grep -q '^android\.' addons/abyss/abyss.gdextension 2>/dev/null; then
    grep -q '^lib/arm64-v8a/.*abyss.*\.so$' build/contents.txt
fi
sha256sum "$apk"
