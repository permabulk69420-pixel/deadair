#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
curl -fsSL --retry 3 https://github.com/GodotVR/godot_openxr_vendors/releases/download/5.2.1-stable/godotopenxrvendorsaddon.zip -o "$tmp/vendors.zip"
echo "feeac18cae3274b007607ddd032bdf4aaf3f1f60cba13619b7d7e02019dee2f8  $tmp/vendors.zip" | sha256sum -c -
unzip -q "$tmp/vendors.zip" -d "$tmp"
mkdir -p addons
test ! -e addons/godotopenxrvendors
mv "$tmp/asset/addons/godotopenxrvendors" addons/
