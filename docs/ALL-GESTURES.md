# Control and gesture reference

Scripts live under the default layout or under `profiles/<name>/`. Numbering
starts at 1. The Stream Deck+ has eight keys, four dials and four touch zones.

| Control | Gesture | File |
| --- | --- | --- |
| Key | Press | `buttons/button-N.sh` |
| Key | Hold | `buttons/button-N-longpress.sh` |
| Dial | Turn | `dials/dial-N-cw.sh` or `dials/dial-N-ccw.sh` |
| Dial | Press or hold | `dials/dial-N-press.sh` or `dials/dial-N-longpress.sh` |
| Touch zone | Tap or hold | `touchscreen/touch-N.sh` or `touchscreen/touch-N-longpress.sh` |
| Touch zone | Swipe | `touchscreen/touch-N-swipe-DIRECTION.sh` |
| Strip | Custom page swipe | `touchscreen/longswipe-left.sh` or `touchscreen/longswipe-right.sh` |

Use `up`, `down`, `left` or `right` for DIRECTION. With multiple pages,
horizontal swipes starting at the outside zones and moving inward take
priority for page navigation. See [pages and swipe settings](PROFILES.md).
Notification overlays leave all controls active.
