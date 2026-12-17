#!/bin/bash
# Previous Track
if command -v playerctl >/dev/null && [[ -f "${SDP_HOME:-}/lib/sdp-media.sh" ]]; then
    exec bash "$SDP_HOME/lib/sdp-media.sh" previous
fi
xdotool key XF86AudioPrev
