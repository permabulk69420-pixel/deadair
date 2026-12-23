#!/bin/bash
# resumable: each channel is skipped if already baked for this geometry
cd "$(dirname "$0")"
for c in R G B; do nice -n 10 python3 bake.py $c 2>&1 | grep -E "baked|up to date|Error|error|Trace" ; done
nice -n 10 python3 bake.py finish 2>&1 | grep -E "denoised|saved|Error|error|Trace|assert"
