"""MCP server for StreamDeckPro.

Exposes the filesystem-as-config model over the Model Context Protocol so any
MCP-capable agent (Claude Desktop, Claude Code, Cursor, opencode, ...) can drive
the deck: list/create actions, set labels and images, manage profiles, browse
icon packs, and run health checks.

Run it:

    python3 -m streamdeckpro.mcp        # stdio transport (default)

Requires the `mcp` SDK (optional, not needed by the daemon):

    python3 -m pip install --user mcp

Every write targets the active profile by default; pass `profile=` to target a
specific one. The daemon hot-reloads, so changes take effect on next trigger -
no restart.
"""

import os
import json
import shutil
import subprocess
from pathlib import Path

from . import config
from . import sharing
from .actions import create_script_template
from .iconpacks import list_packs, pack_icons, resolve_icon
from .profiles import ProfileManager

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as e:  # pragma: no cover - clear message beats a stack trace
    raise SystemExit(
        "The 'mcp' package is required for the StreamDeckPro MCP server.\n"
        "Install it with: python3 -m pip install --user mcp"
    ) from e

mcp = FastMCP("streamdeckpro")

# Valid control targets (mirrors ./create-action's TARGET_RE).
_TARGET_PARTS = {
    "button": [f"button-{n}" for n in range(1, 33)]
    + [f"button-{n}-longpress" for n in range(1, 33)],
    "dial": [
        f"dial-{n}-{g}"
        for n in range(1, 5)
        for g in ("cw", "ccw", "press", "longpress")
    ],
    "touch": [f"touch-{n}" for n in range(1, 5)]
    + [f"touch-{n}-longpress" for n in range(1, 5)]
    + [
        f"touch-{n}-swipe-{d}"
        for n in range(1, 5)
        for d in ("up", "down", "left", "right")
    ]
    + ["longswipe-left", "longswipe-right"],
}
_VALID_TARGETS = set(sum(_TARGET_PARTS.values(), []))


def _pm():
    return ProfileManager(config)


def _profile_root(profile=None):
    """Directory holding a profile's element dirs ('default' -> repo root)."""
    name = profile or _pm().active_profile_name()
    if name == "default":
        return Path(config.SDP_HOME)
    return Path(config.PROFILES_DIR) / name


def _subdir_for(target):
    if target.startswith("button-"):
        return "buttons"
    if target.startswith("dial-"):
        return "dials"
    if target.startswith("touch-") or target.startswith("longswipe-"):
        return "touchscreen"
    return None


def _script_path(target, profile=None):
    sub = _subdir_for(target)
    if sub is None:
        raise ValueError(f"cannot resolve directory for target: {target}")
    return _profile_root(profile) / sub / f"{target}.sh"


def _element_dir(element, profile=None):
    """Directory for a base element like button-3 / touch-2 / dial-1."""
    sub = _subdir_for(element)
    if sub is None:
        raise ValueError(f"unknown element: {element}")
    return _profile_root(profile) / sub


# --- discovery ---------------------------------------------------------------


@mcp.tool()
def list_devices() -> str:
    """List every supported Stream Deck model with its layout, plus the
    currently detected device (from .device-info.json) if present."""
    detected = None
    if config.DEVICE_INFO_FILE.exists():
        try:
            detected = json.loads(config.DEVICE_INFO_FILE.read_text())
        except Exception:
            detected = None
    return json.dumps(
        {"detected": detected, "supported": config.DEVICE_PROFILES}, indent=2
    )


@mcp.tool()
def list_targets() -> str:
    """List every valid control target name (button-N, dial-N-cw, touch-N-swipe-up,
    longswipe-left, ...). Use these as the `target` for create_action."""
    return json.dumps(
        {
            "buttons": _TARGET_PARTS["button"],
            "dials": _TARGET_PARTS["dial"],
            "touchscreen": _TARGET_PARTS["touch"],
        },
        indent=2,
    )


@mcp.tool()
def list_templates() -> str:
    """List available action templates (from templates/*.sh) usable by create_action."""
    tdir = Path(config.SDP_HOME) / "templates"
    names = sorted(p.stem for p in tdir.glob("*.sh")) if tdir.is_dir() else []
    return json.dumps(names, indent=2)


# --- profiles ----------------------------------------------------------------


@mcp.tool()
def list_profiles() -> str:
    """List all layout profiles; 'default' is the top-level buttons/dials/touchscreen
    tree. Also reports which profile is active."""
    pm = _pm()
    return json.dumps(
        {"active": pm.active_profile_name(), "profiles": pm.list_profiles()},
        indent=2,
    )


@mcp.tool()
def create_profile(name: str) -> str:
    """Scaffold a new profile at profiles/<name>/{buttons,dials,touchscreen}/."""
    if name == "default":
        return "error: 'default' is the built-in top-level profile; pick another name"
    root = Path(config.PROFILES_DIR) / name
    for sub in ("buttons", "dials", "touchscreen"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return f"created profile '{name}' at {root}. Switch with switch_profile('{name}')."


@mcp.tool()
def switch_profile(name: str) -> str:
    """Set the active profile by writing .profile. The daemon hot-reloads."""
    if name != "default" and not (Path(config.PROFILES_DIR) / name).is_dir():
        return f"error: no such profile '{name}' (create it first)"
    config.PROFILE_FILE.write_text(name)
    return f"active profile is now '{name}' (daemon hot-reloads)"


@mcp.tool()
def export_profile(name: str, dest: str = "") -> str:
    """Export a profile to a portable .sdpack (gzipped tar). Defaults to <name>.sdpack."""
    dest_path = dest or f"{name}.sdpack"
    out = sharing.export_profile(name, config, dest_path)
    return f"exported '{name}' -> {out}"


@mcp.tool()
def import_profile(pack_path: str, as_name: str = "") -> str:
    """Import a .sdpack into profiles/. Optionally rename via as_name."""
    dest = sharing.import_pack(pack_path, config, as_name=as_name or None)
    return f"imported -> {dest}"


# --- actions -----------------------------------------------------------------


@mcp.tool()
def list_actions(profile: str = "") -> str:
    """List configured actions for a profile (default: active). Returns each
    control's script path, whether it exists, and its label if any."""
    root = _profile_root(profile or None)
    out = {}
    for sub in ("buttons", "dials", "touchscreen"):
        d = root / sub
        if not d.is_dir():
            continue
        for script in sorted(d.glob("*.sh")):
            target = script.stem
            label_file = d / f"{target}.txt"
            out[target] = {
                "script": str(script),
                "label": label_file.read_text().strip()
                if label_file.exists()
                else None,
            }
    return json.dumps(out, indent=2)


@mcp.tool()
def read_action(target: str, profile: str = "") -> str:
    """Return the script contents for a control target, or a not-found note."""
    if target not in _VALID_TARGETS:
        return f"error: invalid target '{target}'. Call list_targets."
    path = _script_path(target, profile or None)
    if not path.exists():
        return f"(no script at {path})"
    return path.read_text()


@mcp.tool()
def create_action(
    target: str,
    script: str = "",
    template: str = "",
    label: str = "",
    profile: str = "",
    force: bool = False,
) -> str:
    """Create or replace an action script for a control target.

    Provide either `script` (raw bash contents) or `template` (a name from
    list_templates). If neither is given, a notification stub is generated.
    `label` sets the on-screen text (buttons/touch zones). Refuses to overwrite
    unless force=True. The daemon hot-reloads.
    """
    if target not in _VALID_TARGETS:
        return f"error: invalid target '{target}'. Call list_targets for valid names."

    path = _script_path(target, profile or None)
    if path.exists() and not force:
        return f"error: {path} exists. Pass force=true to overwrite."

    path.parent.mkdir(parents=True, exist_ok=True)

    if script:
        body = script if script.startswith("#!") else "#!/bin/bash\n" + script
        path.write_text(body)
        os.chmod(path, 0o755)
    elif template:
        tfile = Path(config.SDP_HOME) / "templates" / f"{template}.sh"
        if not tfile.exists():
            return f"error: unknown template '{template}'. Call list_templates."
        shutil.copyfile(tfile, path)
        os.chmod(path, 0o755)
    else:
        create_script_template(path, target.replace("-", " ").title())

    if label:
        (path.parent / f"{target}.txt").write_text(label)

    return f"wrote {path}" + (f" (label: {label})" if label else "")


@mcp.tool()
def delete_action(target: str, profile: str = "") -> str:
    """Delete an action script and its label/appearance sidecars for a target."""
    if target not in _VALID_TARGETS:
        return f"error: invalid target '{target}'."
    path = _script_path(target, profile or None)
    removed = []
    for p in (
        path,
        path.with_suffix(".txt"),
        path.parent / f"{target}-position.txt",
        path.parent / f"{target}-fontsize.txt",
    ):
        if p.exists():
            p.unlink()
            removed.append(p.name)
    return f"removed: {', '.join(removed)}" if removed else f"nothing to remove at {path}"


# --- appearance --------------------------------------------------------------


@mcp.tool()
def set_label(element: str, text: str, profile: str = "") -> str:
    """Set the on-screen text label for a button or touch zone (e.g. button-3)."""
    d = _element_dir(element, profile or None)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{element}.txt").write_text(text)
    return f"label for {element} set to '{text}'"


@mcp.tool()
def set_image(element: str, image_path: str, profile: str = "") -> str:
    """Set a button/zone image by copying image_path to <element>.<ext>.
    SVG wins over PNG/JPG at render time; the daemon renders and hot-reloads."""
    src = Path(image_path).expanduser()
    if not src.exists():
        return f"error: image not found: {src}"
    if src.suffix.lower() not in (".png", ".jpg", ".jpeg", ".svg", ".gif"):
        return f"error: unsupported image type: {src.suffix}"
    d = _element_dir(element, profile or None)
    d.mkdir(parents=True, exist_ok=True)
    dest = d / f"{element}{src.suffix.lower()}"
    shutil.copyfile(src, dest)
    return f"image for {element} set from {src} -> {dest}"


@mcp.tool()
def set_icon(element: str, icon_name: str, pack: str = "builtin", profile: str = "") -> str:
    """Set a button/zone image from a named icon in an installed icon pack."""
    packs = {p["name"]: p for p in list_packs(Path(config.SDP_HOME) / "icons")}
    if pack not in packs:
        return f"error: no icon pack '{pack}'. Available: {sorted(packs)}"
    icon = resolve_icon(packs[pack]["path"], icon_name)
    if icon is None:
        return f"error: icon '{icon_name}' not found in pack '{pack}'"
    return set_image(element, str(icon), profile)


@mcp.tool()
def set_text_position(element: str, position: str, profile: str = "") -> str:
    """Set label vertical position for a button/zone: top, middle, or bottom."""
    if position not in ("top", "middle", "bottom"):
        return "error: position must be top, middle, or bottom"
    d = _element_dir(element, profile or None)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{element}-position.txt").write_text(position)
    return f"{element} text position set to {position}"


@mcp.tool()
def set_font_size(element: str, size: int, profile: str = "") -> str:
    """Set label font size (10-60) for a button/zone."""
    if not 10 <= size <= 60:
        return "error: font size must be between 10 and 60"
    d = _element_dir(element, profile or None)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{element}-fontsize.txt").write_text(str(size))
    return f"{element} font size set to {size}"


# --- icons -------------------------------------------------------------------


@mcp.tool()
def list_icon_packs() -> str:
    """List installed icon packs (name, display_name, version, path)."""
    packs = list_packs(Path(config.SDP_HOME) / "icons")
    return json.dumps(
        [
            {k: p.get(k) for k in ("name", "display_name", "version", "path")}
            for p in packs
        ],
        indent=2,
    )


@mcp.tool()
def search_icons(query: str, pack: str = "", limit: int = 40) -> str:
    """Search icon names across packs (or one pack). Returns matching icon stems."""
    packs = list_packs(Path(config.SDP_HOME) / "icons")
    if pack:
        packs = [p for p in packs if p["name"] == pack]
    q = query.lower()
    hits = []
    for p in packs:
        for icon in pack_icons(p["path"]):
            if q in icon.stem.lower():
                hits.append({"pack": p["name"], "icon": icon.stem})
                if len(hits) >= limit:
                    return json.dumps(hits, indent=2)
    return json.dumps(hits, indent=2)


# --- health ------------------------------------------------------------------


@mcp.tool()
def daemon_status() -> str:
    """Report whether the StreamDeckPro daemon is running."""
    r = subprocess.run(
        ["pgrep", "-f", "streamdeckpro|streamdeck-daemon.py"],
        capture_output=True,
        text=True,
    )
    pids = r.stdout.split()
    return f"running (pids: {', '.join(pids)})" if pids else "not running"


@mcp.tool()
def doctor() -> str:
    """Run './install.sh doctor' and return its diagnostics output."""
    r = subprocess.run(
        ["bash", str(Path(config.SDP_HOME) / "install.sh"), "doctor"],
        capture_output=True,
        text=True,
        cwd=str(config.SDP_HOME),
    )
    return (r.stdout + r.stderr).strip() or "(no output)"


def main():
    mcp.run()


if __name__ == "__main__":
    main()
