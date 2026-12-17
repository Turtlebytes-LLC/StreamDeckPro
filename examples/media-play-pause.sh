#!/bin/bash
# Media Play/Pause
if command -v playerctl >/dev/null && [[ -f "${SDP_HOME:-}/lib/sdp-media.sh" ]]; then
    exec bash "$SDP_HOME/lib/sdp-media.sh" play-pause
fi
xdotool key XF86AudioPlay
