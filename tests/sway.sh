#!/bin/bash
# Purpose: run desktop.sh in Sway, which needs no screen for that.
cd "$(dirname "${BASH_SOURCE[0]}")/.."
unset DISPLAY WAYLAND_DISPLAY
XDG_RUNTIME_DIR=$(mktemp -d)
export XDG_RUNTIME_DIR XDG_CURRENT_DESKTOP=sway XDG_SESSION_TYPE=wayland
echo 'output HEADLESS-1 resolution 1600x900' >"$XDG_RUNTIME_DIR/config"
WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman \
   sway -c "$XDG_RUNTIME_DIR/config" &
sway=$!
for _ in {1..50}; do
   SWAYSOCK=$(compgen -G "$XDG_RUNTIME_DIR/sway-ipc.*") && break
   sleep 0.2
done
WAYLAND_DISPLAY=$(basename "$(compgen -G "$XDG_RUNTIME_DIR/wayland-?")")
export SWAYSOCK WAYLAND_DISPLAY DISPLAY=:0
dbus-update-activation-environment --all
# ----- The keyboard that a real PC has; without one nothing takes letters
.venv/bin/python -c 'import sys, time; sys.path.insert(0, "cosmo")
from on_linux.wlroots import Devices
devices = Devices(); time.sleep(3600)' &
keyboard=$!
sleep 2
bash tests/desktop.sh "$@"
result=$?
kill "$keyboard" "$sway"
exit "$result"
