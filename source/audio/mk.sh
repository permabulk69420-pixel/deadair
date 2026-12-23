#!/bin/sh
cd /home/claude/work/deep/audio && nice -n 10 g++ -std=c++17 -O3 -ffast-math -fno-finite-math-only -I/home/claude/deep/native/abyss/core harness.cpp -o harness
