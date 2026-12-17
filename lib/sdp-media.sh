#!/bin/bash
# Prefer active local playback. KDE Connect proxies can sort before Spotify.
set -u
fail() {
    printf 'Media: %s\n' "$1" >&2
    if command -v notify-send >/dev/null; then notify-send -t 2500 "Stream Deck media" "$1"; fi
    exit 1
}
case "${1:-}" in
    play-pause|next|previous|stop) ;;
    *) fail "Unknown playback action" ;;
esac
command -v playerctl >/dev/null || fail "playerctl is unavailable"
selected=""
best=0
while IFS= read -r player; do
    case "$player" in ''|kdeconnect*|playerctld) continue ;; esac
    status=$(playerctl --player "$player" status 2>/dev/null) || continue
    case "$status" in
        Playing) rank=4 ;;
        Paused) rank=2 ;;
        Stopped) rank=1 ;;
        *) continue ;;
    esac
    [[ "$player" == spotify* ]] && ((rank+=1))
    if ((rank > best)); then selected=$player; best=$rank; fi
done < <(playerctl --list-all 2>/dev/null)
[[ -n "$selected" ]] || fail "No local media player found. Open Spotify or a media app."
playerctl --player "$selected" "$1" || fail "Could not control $selected"
