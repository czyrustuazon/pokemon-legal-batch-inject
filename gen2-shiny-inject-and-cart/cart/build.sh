#!/bin/sh
# Builds tpak.exe with MinGW gcc (llvm-mingw or MSYS2). Run from Git Bash:  sh build.sh
set -e
cd "$(dirname "$0")"
R=raphnet/rntlib
gcc -O2 -w -DWINDOWS -include "$R/strcasestr.h" -I"$R" -Iraphnet -o tpak.exe tpak.c \
    $R/raphnetadapter.c $R/gcn64lib.c $R/xferpak.c $R/gbcart.c $R/uiio.c $R/delay.c $R/timer.c \
    $R/hexdump.c $R/mempak.c $R/mempak_fs.c $R/mempak_gcn64usb.c $R/sleep.c $R/memmem.c \
    $R/strcasestr.c raphnet/hid.c -lsetupapi -lhid
echo "built $(pwd)/tpak.exe"
