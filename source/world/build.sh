#!/bin/sh
# Full rebuild (about 8 min on 2 cores; textures are fetched once into dl/). Order matters.
set -e
cd "$(dirname "$0")"
export NUMBA_NUM_THREADS=2
nice python3 layout.py
nice python3 textures.py
nice python3 terrain.py --force     # terrain.glb, height.bin, height.json
nice python3 wreck.py               # wreck.glb
nice python3 props.py               # props.glb
nice python3 place.py               # placement.json, colliders.json (needs the three above)
nice python3 seams.py
nice python3 clear.py
