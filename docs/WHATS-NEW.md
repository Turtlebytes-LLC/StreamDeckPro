# StreamDeckPro v2.2.0

## Deck Studio

- Animate Aurora or Sunset across the keys and display strip, or choose a
  custom image. Set drift speed separately from the 2, 6, 12 or 20 FPS target.
- Route Linux notification previews to one key, all keys, one touch zone,
  the full strip or the whole deck. Optional fades take 400 ms at each end.
- Display Home Assistant states, Todizzle unchecked counts and local JSON
  values on keys. Test access and save service tokens in the Linux desktop
  keyring. New display features are opt-in.

## Controls and pages

- Drag actions onto controls, edit scripts in place and see directional
  gesture labels on the strip. New button assignments inherit action names.
- Reorder pages, bind them to applications and return to the previous layout
  when focus changes. Inward swipes from the outer zones navigate by default.
- Copy a slot or group once, or link a group across pages. Unlocking
  restores the destination's original mappings.
- Record macros in a visible capture window. Replay or step through inputs.
  Rewinding skips actions that cannot be reliably undone.
- Media examples prefer local players over KDE Connect proxies. The daemon
  caches rendered controls and skips identical display writes.

## Upgrading

Back up your local buttons, dials, touchscreen, profiles, macros and
`.brightness` before updating. Git no longer tracks `.brightness`,
`macros/button-1.json` or `macros/button-2.json`. An update can remove the
old tracked copies. Restore your personal copies from backup if needed.

Restart the daemon and reopen the configurator. On Linux with the user
service installed, run `systemctl --user restart streamdeck.service`.
Use `./install.sh doctor` to check your installation.

Linux desktop previews require busctl and session bus monitoring permission.
Keyring support uses Python GI and Secret Service. Environment tokens remain
available. HTTP on trusted local Home Assistant networks sends credentials
unencrypted. Prefer HTTPS. Windows and macOS remain experimental.

See [the setup guide](https://github.com/Turtlebytes-LLC/StreamDeckPro/blob/v2.2.0/docs/PROFILES.md)
for detailed configuration and limitations.
