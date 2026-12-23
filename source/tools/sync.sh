#!/bin/bash
D=/home/claude/work/deep/int; mkdir -p $D
(cd /home/claude/deep && tar cf - --exclude=./.godot --exclude=./.git --exclude=./android --exclude=./build .) | (cd $D && find . -mindepth 1 -maxdepth 1 ! -name .godot -exec rm -rf {} + ; tar xf -)
cd $D; find . -path ./.godot -prune -o -name '*.png.import' -print | xargs -r sed -i 's#^compress/mode=.*#compress/mode=0#; s#^mipmaps/generate=.*#mipmaps/generate=true#; s#^compress/high_quality=.*#compress/high_quality=false#; s#^detect_3d/compress_to=.*#detect_3d/compress_to=0#'
