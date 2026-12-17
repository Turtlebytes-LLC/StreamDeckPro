"""Focus-based page switching, on a daemon worker or via standalone CLI.

The configurator stores rules in .deck-pages.json. The optional CLI reads
window_class = profile lines from app-profiles.conf.
"""

import argparse
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

from . import config


def load_mapping(path):
    """Parse `window_class = profile` lines into a dict. Ignores blanks/#."""
    mapping = {}
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                cls, profile = line.split("=", 1)
                cls, profile = cls.strip(), profile.strip()
                if cls and profile:
                    mapping[cls] = profile
    except FileNotFoundError:
        logging.warning(f"App-profile mapping not found: {path}")
    return mapping


def _run(argv):
    """Run a command, return stripped stdout or None on any failure."""
    try:
        out = subprocess.run(argv, capture_output=True, text=True, timeout=4.0 if argv[0] == "/usr/bin/python3" else 1.0)
        if out.returncode == 0:
            return out.stdout.strip()
    except Exception as e:
        logging.debug(f"{argv[0]} failed: {e}")
    return None


def detect_window_class():
    """Return the focused application identifier, or None when unavailable."""
    if sys.platform == "darwin":
        return _run(["osascript", "-e", 'tell application "System Events" to get name of '
                     'first application process whose frontmost is true'])
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        user = ctypes.WinDLL("user32")
        kernel = ctypes.WinDLL("kernel32")
        user.GetForegroundWindow.restype = wintypes.HWND
        kernel.OpenProcess.restype = wintypes.HANDLE
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(wintypes.HWND(user.GetForegroundWindow()), ctypes.byref(pid))
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return None
        try:
            size = wintypes.DWORD(32768)
            buf = ctypes.create_unicode_buffer(size.value)
            if kernel.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, buf, ctypes.byref(size)):
                return Path(buf.value).stem
        finally:
            kernel.CloseHandle(wintypes.HANDLE(handle))
        return None
    # Plasma Wayland cannot see native windows through X11.
    helper = Path.home() / "scripts" / "kwin-window"
    if os.getenv("WAYLAND_DISPLAY") and "KDE" in os.getenv("XDG_CURRENT_DESKTOP", ""):
        cls = _run(["kdotool", "getactivewindow", "getwindowclassname"])
        if cls or not helper.is_file():
            return cls
        command = ["/usr/bin/python3", str(helper)]
        active = _run(command + ["active"])
        if active:
            for row in (_run(command + ["list"]) or "").splitlines():
                fields = row.split("\t", 2)
                if len(fields) >= 2 and fields[0] == active:
                    return fields[1]
        return None
    # Hyprland: "class: firefox" line from `hyprctl activewindow`
    hypr = _run(["hyprctl", "activewindow"])
    if hypr:
        for line in hypr.splitlines():
            line = line.strip()
            if line.startswith("class:"):
                cls = line.split(":", 1)[1].strip()
                if cls:
                    return cls
    # Some xdotool builds lack getwindowclassname.
    root = _run(["xprop", "-root", "_NET_ACTIVE_WINDOW"])
    if root and "0x" in root:
        window = root.split()[-1]
        props = _run(["xprop", "-id", window, "WM_CLASS"])
        if props and '"' in props:
            return props.split('"')[-2]
    x11 = _run(["xdotool", "getactivewindow", "getwindowclassname"])
    if x11:
        return x11.strip()
    return None


def resolve_profile(window_class, mapping):
    """Profile mapped to this window class (case-insensitive), or None."""
    if not window_class:
        return None
    if window_class in mapping:
        return mapping[window_class]
    wl = window_class.lower()
    for cls, profile in mapping.items():
        if cls.lower() == wl:
            return profile
    return None


def decide_switch(window_class, mapping, current_profile):
    """Target profile to switch to, or None if no change is warranted."""
    target = resolve_profile(window_class, mapping)
    if target is None or target == current_profile:
        return None
    return target


class FocusTracker:
    def __init__(self):
        self.last = None
        self.origin = None
        self.automatic = None

    def poll(self, mapping, current, manual=False):
        if manual or current != self.automatic:
            self.origin = self.automatic = None
        window = detect_window_class()
        if not window or window.lower() == 'streamdeckpro-macro':
            return None
        target = resolve_profile(window, mapping)
        state = (window.lower(), target)
        if self.last == state:
            return None
        self.last = state
        if not target:
            target = self.origin
            self.origin = self.automatic = None
        elif target != current:
            self.origin = self.origin or current
            self.automatic = target
        return target if target != current else None


def watch_pages(paths, running):
    """Poll off the input thread, and only query the desktop with rules enabled."""
    tracker = FocusTracker()
    stamp = None

    def revision():
        try:
            return paths.PROFILE_FILE.stat().st_mtime_ns
        except FileNotFoundError:
            return None

    while running():
        try:
            mapping = paths.page_settings().get('apps') or {}
            if mapping or tracker.origin:
                before = revision()
                target = tracker.poll(mapping, paths.active_profile_name(), manual=stamp != before)
                if before != revision():
                    # A manual selection made during a slow desktop query wins.
                    tracker.origin = tracker.automatic = None
                elif target and target in paths.list_profiles():
                    paths.PROFILE_FILE.write_text(target)
                stamp = revision()
            else:
                tracker.last = None
        except Exception as exc:
            logging.debug("Page switching unavailable: %s", exc)
        time.sleep(1)


def _write_profile(name):
    config.PROFILE_FILE.write_text(name)


def _current_profile():
    f = config.PROFILE_FILE
    if f.exists():
        name = f.read_text().strip()
        if name:
            return name
    return "default"


def run(config_path, interval):
    mapping = load_mapping(config_path)
    if not mapping:
        logging.error(f"No mappings loaded from {config_path}; nothing to do.")
        return 1
    logging.info(f"App-switcher watching {len(mapping)} rules every {interval}s")
    tracker = FocusTracker()
    while True:
        try:
            target = tracker.poll(mapping, _current_profile())
            if target:
                logging.info(f"Focus -> profile '{target}'")
                _write_profile(target)
        except Exception as e:
            logging.debug(f"poll error: {e}")
        time.sleep(interval)


def main(argv=None):
    parser = argparse.ArgumentParser(description="StreamDeckPro app-aware profile switcher")
    parser.add_argument("--config", default=str(config.SDP_HOME / "app-profiles.conf"))
    parser.add_argument("--interval", type=float, default=1.0)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    try:
        return run(args.config, args.interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
