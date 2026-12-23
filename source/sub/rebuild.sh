#!/bin/bash
# everything, in order; the bake skips channels already done for the same geometry
set -e
cd "$(dirname "$0")"
nice -n 10 python3 tex_sub.py
nice -n 10 python3 atlas_sub.py
nice -n 10 python3 build_sub.py     # sub.glb
./bake_all.sh                       # textures/sub_lightmap.png
nice -n 10 python3 items.py         # items.glb
nice -n 10 python3 machine.py       # machine.glb
nice -n 10 python3 meta.py          # sub_meta.json
