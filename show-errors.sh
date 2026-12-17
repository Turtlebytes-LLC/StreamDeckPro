#!/bin/bash
# Show recent Stream Deck daemon + ydotool logs. Run BEFORE restarting anything.
# Usage: ./show-errors.sh [window]   e.g. ./show-errors.sh 3h   (default 1h)
#        ./show-errors.sh 1h all     include INFO lines, not just problems
since="-${1:-1h}"
units=(-u streamdeck.service -u ydotool.service)

systemctl --user --no-pager status streamdeck.service ydotool.service | grep -E '●|Active:'
echo

if [ "${2:-}" = all ]; then
    journalctl --user "${units[@]}" --since "$since" --no-pager
else
    # INFO lines are the daemon's own chatter; everything else is a problem or script output
    journalctl --user "${units[@]}" --since "$since" --no-pager -q | grep -v ' INFO root:' \
        || echo "No problems logged in the last ${1:-1h}."
fi
