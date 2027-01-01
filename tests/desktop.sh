#!/bin/bash
# Purpose: run every check that needs a desktop, but no person and no AI.
# On Linux it starts a small desktop on the current, empty X11 screen, or
# uses the Wayland desktop it is in. usage: desktop.sh [picture to save]
cd "$(dirname "${BASH_SOURCE[0]}")/.."
if [[ $(uname) == Linux ]]; then
   if [[ -z ${WAYLAND_DISPLAY:-} ]]; then
      openbox & picom --backend xrender &
   fi
   pulseaudio --start --exit-idle-time=-1
   pactl load-module module-null-sink sink_name=out
   sleep 2
fi
failed=
for test in test_safety test_audio test_echo test_ui "test_send --windows" \
      test_tools "test_look ${1:-look.png}"; do
   read -r name option <<<"$test"
   echo "=== $name"
   .venv/bin/python "tests/$name.py" $option || failed+=" $name"
done
echo "FAILED:${failed:- none}"
[[ -z $failed ]]
