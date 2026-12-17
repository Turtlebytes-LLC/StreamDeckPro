# StreamDeckPro

Turn an Elgato Stream Deck into a programmable control surface for Linux.
Drag actions onto a virtual deck, or write a shell script for each control.
Run a command with a key, step through a macro with a dial, and switch pages
when you focus a different application.

![Aurora moving across eight keys and a notification fading into one touch zone](docs/deck-studio.webp)

*Simulated Stream Deck+ layout rendered with Deck Studio. The notification uses sample data.*

## New in [v2.2.0](docs/WHATS-NEW.md)

- **Deck Studio** spans a panorama across the displays. Choose Aurora, Sunset
  or a local image. Adjust animation speed and frame rate independently.
- **Notifications** can fade into one zone, a single key, all keys, the strip
  or the whole deck. Previews are opt-in on Linux.
- **Live badges** show a Home Assistant entity, a Todizzle checklist count
  or a local JSON value while keeping the key's normal action.
- **Pages** follow application focus. Drag to reorder, swipe to navigate,
  copy one control or keep a group linked across pages.
- **Macro dial** records in a visible capture window. Press to replay, turn
  to step and turn back to reverse supported steps.

## Get started on Linux

You need Python 3, the StreamDeck Python library, Pillow, a working HID
backend and USB permissions. The Electron configurator needs Node.js and npm.
Review the [installation guide](docs/INSTALL.md) before running setup.

```bash
git clone https://github.com/Turtlebytes-LLC/StreamDeckPro.git
cd StreamDeckPro
./install.sh
./install.sh doctor
./configure
```

The installer guides you through dependencies, USB access and startup.
The configurator installs its local npm dependencies on first launch.
You can also run the daemon directly with `python3 -m streamdeckpro`.
Use only one daemon at a time.

**Upgrading from v2.1?** Back up your layouts, recordings and brightness
before updating. Restart the daemon and reopen the configurator. See the
[upgrade notes](docs/WHATS-NEW.md) for files that are now local only.

## Your first layout

1. Drag an action onto a button and choose a gesture. The action name
   supplies the initial label. Drop an image to customize the key.
2. Create a page for your terminal. Use **Detect app** and focus the
   terminal, then save the rule. Return to another app to restore your page.
3. Open **Copy & sync**. Select Default as the source and the terminal page
   as the destination. Lock the dials to keep the same volume controls.
4. Open **Deck Studio** and try Aurora at 12 FPS. For a quieter layout,
   route notifications to one touch zone and turn on fading.

The Stream Deck+ has eight buttons, four dials and four touch zones.
Device profiles also cover Mini, Original, MK.2, XL and Neo. Available
controls vary by model. Windows and macOS support is experimental. The
installer, desktop previews and many example scripts are Linux-specific.

## Write an action

A button press runs `buttons/button-1.sh`. Its label and image can live
beside it as `button-1.txt` and `button-1.png`. For example, on Linux
with `notify-send` installed, this script shows a desktop notification.

```bash
#!/usr/bin/env bash
notify-send "StreamDeckPro" "Button pressed"
```

Use an unused slot, make the script executable and press the key. The daemon
watches for changes. Named layouts live under `profiles/<name>/`. Actions
run with your user permissions. Review scripts and imported profiles first.

## Guides

- [Configurator and editor](configurator-electron/README.md)
- [Pages, gestures, macros, notifications and badges](docs/PROFILES.md)
- [Writing actions](docs/WRITING-ACTIONS.md) and [plugins](docs/PLUGINS.md)
- [Profile import and export](docs/SHARING.md)
- [Optional MCP server](docs/MCP.md)
- [Documentation index](docs/README.md) and [USB access](docs/USB-PERMISSIONS.md)

## Contributing

Run `python3 -m pytest -q` from the repository root. Include your deck model,
OS and desktop session when [reporting an issue](https://github.com/Turtlebytes-LLC/StreamDeckPro/issues).
Remove tokens, recorded input and personal messages from logs and screenshots.
See [CONTRIBUTING.md](docs/CONTRIBUTING.md).

StreamDeckPro is an independent [MIT-licensed](LICENSE) project built with
[python-elgato-streamdeck](https://github.com/abcminiuser/python-elgato-streamdeck).
