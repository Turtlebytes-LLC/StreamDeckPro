# Installing StreamDeckPro on Linux

Use a regular desktop account with access to a USB Stream Deck. The daemon
uses Python 3, Pillow, the StreamDeck library and a HID backend. Install Node.js
and npm for the optional Electron configurator. The Linux startup and listener
units require a systemd user session.

```bash
git clone https://github.com/Turtlebytes-LLC/StreamDeckPro.git
cd StreamDeckPro
./install.sh
./install.sh doctor
./configure
```

The guided installer asks before each setup step. Keep the checkout in a
permanent location because the service runs from it. USB rules require sudo.
Unplug and reconnect the device after setting permissions. Close other
applications using the deck before starting the daemon.

## Individual setup steps

| Command | Purpose |
| --- | --- |
| `./install.sh deps` | Install the Python libraries for the daemon |
| `./install.sh udev` | Configure Linux USB access |
| `./install.sh autostart` | Install the user service |
| `./install.sh listeners` | Enable optional status listeners |
| `./install.sh doctor` | Check dependencies, USB access and daemon status |
| `./install.sh uninstall` | Remove user services and listeners, retaining USB rules |

If your distribution manages Python packages, use its package manager or
an isolated environment. The generated service uses `/usr/bin/python3`.
If you install into a virtual environment, use that interpreter to run
`python -m streamdeckpro` manually or configure the service accordingly.
Avoid running a second daemon while the user service owns the deck.

## Optional features

- Install CairoSVG to render SVG icons. PNG and JPEG use Pillow.
- Linux media actions can use playerctl. Individual scripts may require
  other programs. Inspect the script before assigning it.
- Desktop notifications use busctl. Storing tokens in the Linux desktop
  keyring requires Python GI, Secret bindings and an unlocked Secret Service.
- Read [the profile guide](PROFILES.md) for application switching, macro
  playback, badges and animation settings.

## Troubleshooting

Run `systemctl --user status streamdeck.service` and
`journalctl --user -u streamdeck.service -n 50` for startup errors.
Check [USB permissions](USB-PERMISSIONS.md) if the deck is detected
but cannot be opened. Redact personal data before sharing diagnostics.
