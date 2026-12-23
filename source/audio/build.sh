#!/bin/sh
set -e
export GODOT_CPP=/home/claude/tools/godot-cpp ANDROID_HOME=/home/claude/tools/sdk ABYSS_BUILD_DIR=/home/claude/work/deep/audio/obj/scons
cd /home/claude/deep/native/abyss
for t in template_debug template_release; do
  nice -n 10 scons -j2 -Q platform=linux arch=x86_64 target=$t
  nice -n 10 scons -j2 -Q platform=android arch=arm64 target=$t ndk_version=28.1.13356709
done
