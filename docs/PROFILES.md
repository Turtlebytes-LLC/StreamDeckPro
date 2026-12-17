# Profiles

A profile is a full layout - its own buttons, dials, and touchscreen zones.
Switch profiles to reshape the whole deck for what you are doing (work, gaming,
a specific app) without touching the daemon.

## How it works

- The **default** profile is the top-level `buttons/`, `dials/`, `touchscreen/`
  dirs. If you never make another profile, nothing changes from phase 1.
- **Named** profiles live under `profiles/<name>/{buttons,dials,touchscreen}/`.
- The active profile is the name in the `.profile` file at the repo root.
  Absent, empty, or `default` -> the top-level layout.
- Changing `.profile` hot-reloads the deck within ~0.5s. A named profile whose
  directory is missing safely falls back to the default layout.

## Set up pages in the configurator

1. Click **+** beside Pages and give the new page a name, such as Terminal.
   Each page has its own keys, dials, artwork and touch actions.
2. Drag a script from the action list onto a key. Drop it on **Press** or
   **Hold**. The app copies the script, so later edits stay on that control.
   You can also drop a local PNG, JPEG or SVG to change the artwork.
3. Drag page tabs into order. With keyboard focus on a tab, use Alt+Left
   or Alt+Right. The tabs and full-strip navigation share this order.
4. On a Plus, swipe left for **Previous page** or right for **Next page**
   by default. Navigation wraps and applies across pages. To use a script
   instead, drop a ready-to-run action on a full-swipe control. This selects
   script mode for that direction across pages. Each page uses its own
   `longswipe-left.sh` or `longswipe-right.sh`. Selecting navigation keeps
   these scripts intact.
5. For automatic switching, expand **Open this page when an app is focused**.
   Click **Detect app**, focus your terminal within four seconds, then return
   and review the detected name. Click **Save**. You can enter multiple
   names separated by commas, or clear the field and save to remove the rule.

With multiple pages and navigation enabled, swipe inward from anywhere
in the first or last zone. The Plus reports some full sweeps after only
70 pixels. These gestures take priority over local actions in those two
directions. In script mode, a full swipe requires one zone width of travel.
Other swipes use the starting zone. Near-diagonal drags are ignored. Click
a zone to edit its four captions. Clearing a caption restores automatic
naming. For scripts you maintain by hand, add `# Swipe: Music` before the
first command. A sibling `touch-1-swipe-left.txt` takes precedence. Keep
captions short so they fit the strip.

The daemon reads order, navigation and focus rules from the local
`.deck-pages.json`. Focus matching ignores case. Leaving mapped apps restores the page
you were using before the automatic switch. Moving directly between mapped
apps retains that original page. A manual page selection cancels the return.
The configurator pauses page following while editing rules or a modal.

On Linux, detection uses xprop on X11, hyprctl on Hyprland and kdotool on
Plasma Wayland. A local `~/scripts/kwin-window` Python helper supporting
`active` and `list` is also recognized on Plasma. If the desktop cannot
report the foreground app, you can still switch pages manually.

## Editing controls

Drag an action onto a blank key to use its name as the label. Custom labels
are preserved. Right-click a control to edit its primary action. For another
gesture, click the control and choose Edit or Create beside the gesture.
Ctrl+F searches, Enter finds the next match and Shift+Enter goes back.
Ctrl+S saves in place. Ctrl+Enter saves and runs the script.

## Macro dial

Select a dial and choose **Set up macro dial** to assign all four gestures
on that page. This replaces its actions after confirmation. Pages using
the same macro dial number share its recording.

- Press an empty dial to open the translucent rehearsal surface. Only input
  on that surface is recorded. It does not pass through to other apps.
  Avoid typing passwords. Press again to save. Hold to cancel or clear.
  Ctrl+Shift+Esc cancels a recording from the keyboard.
- Press a saved macro to play from the start. Turn clockwise for one chord,
  pointer move, click, drag or scroll. The cursor stays put during pauses.
- Turn back to send Backspace for a printable character, the opposite arrow
  for a single arrow or the inverse scroll. Other steps only move the cursor.
  This is a best effort. Keep focus in the same document and check the cursor
  before reversing. The dial cannot undo a submitted command or a selection
  replacement. Full playback leaves the cursor at the end.
- Recording stops without saving after five minutes. Pointer positions use
  screen coordinates. Rehearse on the same display at the same scale. Drag
  paths use start and end points. Playback uses a fixed pause between steps.

The dial uses Python with PyQt6. On Linux, Wayland playback uses evdev key
names and ydotool with an accessible daemon socket. X11 uses xdotool.
Windows and macOS playback are experimental and use native APIs. Windows
needs Git Bash for dial scripts. macOS needs Accessibility permission for
input playback. System shortcuts intercepted by the desktop may never reach
the recorder. Non-US layouts and unusual keys can differ between backends.

Recordings stay local under `$XDG_STATE_HOME/streamdeckpro/macro-dial`
(default `~/.local/state/streamdeckpro/macro-dial`). Other dials append
their number to the directory name. Legacy `macro.txt` remains readable.
The new format is `steps.json`.

## Managing profiles

```bash
./install.sh profile list            # show profiles, * marks the active one
./install.sh profile create work     # scaffold profiles/work/{buttons,dials,touchscreen}
./install.sh profile use work        # make 'work' active (daemon reloads)
./install.sh profile use default     # back to the top-level layout
```

## Switching from an action (button/dial/touch)

Source the helpers and call a switch function:

```bash
source "$SDP_HOME/lib/sdp-helpers.sh"
sdp_switch_profile work      # jump to a named profile
sdp_cycle_profile next       # cycle default -> gaming -> work -> default
sdp_cycle_profile prev       # cycle the other way
sdp_active_profile           # echo the current profile name
```

Ready-made templates: `templates/switch-profile.sh`, `templates/cycle-profile.sh`.

## App-aware auto-switching (optional)

For CLI-only setups, use this separate mapping file instead of the UI rules. Avoid running both switchers at once.

```bash
cp app-profiles.conf.example app-profiles.conf   # edit: window_class = profile
python -m streamdeckpro.appswitch                # run the poller (or add a systemd unit)
```

It runs as a standalone sidecar - if the window-manager query hiccups, the deck
is never affected. Find a window's class with `hyprctl activewindow` (Hyprland)
or `xdotool getactivewindow getwindowclassname` (X11).

## Copy and sync

Open **Copy & sync** beside the page tabs. Choose the source and destination.
**Copy once** replaces the same slot (including gestures, labels and images)
or an entire group. A whole touch group includes full-swipe scripts. Backups
of replaced files go under `.control-backups/`. Restore by copying those
files back into the destination group. External dependencies of custom scripts
are separate. Use `$SDP_HOME` to locate shared helpers.

**Lock all** follows a group on another page live. The destination's original
files stay in place. Edit on the source page or unlock to restore local files.
Default can be a source or receive a copy. It cannot follow another page.
A named page stores its source in `.link-buttons`, `.link-touchscreen` or
`.link-dials`. The daemon exports the effective directories to actions as
`SDP_BUTTONS_DIR`, `SDP_TOUCH_DIR` and `SDP_DIALS_DIR`.

## Deck studio

Choose **Deck studio** in the header. Apply saves `.deck-effects.json` and
the daemon reloads it automatically. Original restores the normal artwork.
Aurora and Sunset support independent drift speed and target frame rate.
Choose 2, 6, 12 (default) or 20 FPS. Actual throughput depends on USB and CPU.
Reduce the frame rate if input starts to lag.
Custom images are center-cropped to the deck, up to 25 megapixels. Keep the
file in place. Effects are shared across pages and disabled by default.

Linux desktop previews require a user session with busctl and permission to
monitor org.freedesktop.Notifications.Notify. Anyone near the deck can read
previews, potentially including sensitive messages even while the desktop is
locked. Disable previews on shared desks. The latest message appears for four
seconds. Choose the entire deck (strip with highlighted keys), the strip alone,
one zone, all keys or one key. Fade uses 400 ms at each end. No message
history is saved. The underlying keys and gestures remain active.

Each key can display a short status while retaining its press actions.

* **Local JSON** reads a field from `.deck-status.json` in the project root.
  For example, write `{"tasks":"3 left"}` and enter `tasks`.
* **Home Assistant** reads an entity like `light.office` from the REST API.
  Set `SDP_HA_URL` to the server origin and `SDP_HA_TOKEN` to a bearer token.
* **Todizzle** takes a numeric checklist ID and displays the unchecked count
  from the checklist index at todizzle.life. Set `SDP_TODIZZLE_TOKEN` to a
  bearer token with access to that list.

Set the Home Assistant and Todizzle server URLs under **Live badges**.
Use a trusted HTTPS origin with optional port, without an API path or credentials.
Home Assistant also accepts HTTP on trusted networks for localhost, private
IPv4 addresses and names ending in .lan, .local or .home.arpa that resolve to
private or loopback IPv4. HTTP sends the token unencrypted.
The daemon sends each service's bearer token to its configured server.
These overrides apply across keys and pages and stay on this computer in
`~/.streamdeckpro-urls.json`. Clear a field to restore the defaults above.

On Linux with Secret Service and the Python GI Secret bindings, enter a
long-lived Home Assistant access token or a Todizzle API token under **Live
badges**. **Test connection** checks the selected entity or checklist without
saving. **Apply to deck** stores the token in the desktop keyring, scoped to
the server and provider. A blank field keeps the existing token. Use **Remove
token** to forget the selected server's credential before changing its URL.
Environment tokens take precedence in the daemon. Other platforms can use
the environment settings above.

**Token** means no token is set, **Auth** means access was denied, **Keyring**
means the desktop secret store was unavailable and **Missing** means the
entity or list was unavailable.

Network badges issue read-only requests every 30 seconds. Keep tokens outside
the checkout. On Linux use a private environment file with mode 0600 outside
Nextcloud and reference it via `EnvironmentFile=` in a user service override.
Restart the daemon after changing its environment. Offline means the request failed or
the service returned an unexpected response. Select None to remove a badge.
