#!/bin/bash
rm -rf /tmp/exp && mkdir /tmp/exp && cd /tmp/exp && unzip -q /home/claude/deep/build/hadal.apk 'assets/*' && mkdir -p assets/tests && cp /home/claude/deep/tests/test_dive.gd assets/tests/ && cd assets
timeout 300 godot --headless --xr-mode off --path . -s tests/test_dive.gd -- --sim 2>&1 | grep -E "SCRIPT|FAIL|GOOD|ok  |longest"
/home/claude/tools/sdk/build-tools/36.1.0/apksigner verify /home/claude/deep/build/hadal.apk 2>/dev/null; echo "signature $?"
