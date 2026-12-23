#!/bin/bash
# waits for the running import, sets headset import flags, builds the signed APK
cd /home/claude/deep
python3 /home/claude/work/deep/imports.py | wc -l
DEADAIR_KEYSTORE=/home/claude/work/deadair-debug.keystore tools/build_apk.sh release
echo "BUILD EXIT $?"; ls -la build/*.apk
