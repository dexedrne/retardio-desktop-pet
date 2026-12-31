#!/bin/sh
set -eu
if [ "$(uname -s)" = Darwin ]; then
    cc -O3 -arch arm64 -arch x86_64 -dynamiclib model.c -o model.so
elif pkg-config --exists gl egl 2>/dev/null; then
    cc -O3 -shared -fPIC -DRETARDIO_GL model.c -lEGL -lGL -o model.so
else
    cc -O3 -shared -fPIC model.c -o model.so
fi
