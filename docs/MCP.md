# MCP Server

StreamDeckPro ships an MCP (Model Context Protocol) server so any MCP-capable AI
client can configure your deck by calling tools instead of guessing file paths.
Ask your assistant things like "make button 3 launch Firefox with a label" or
"create a `work` profile and put volume control on dial 1" and it drives the repo.

## Install

The server needs the `mcp` Python SDK (the daemon itself does not):

```bash
./install.sh mcp                 # installs mcp for user site-packages
# or into the project venv:
./.venv/bin/pip install mcp
# or manually:
python3 -m pip install --user mcp
```

Run it standalone to sanity-check (it speaks stdio and waits for a client):

```bash
python3 -m streamdeckpro.mcp
```

## Wire it into a client

### Claude Code

A project config already exists at `.mcp.json`, so Claude Code auto-discovers the
server when you open this repo (approve it on first use). To register globally
instead:

```bash
claude mcp add streamdeckpro -- python3 -m streamdeckpro.mcp
```

### Claude Desktop / Cursor / other clients

Add to the client's MCP config (`claude_desktop_config.json`, Cursor settings,
etc.). Use an absolute path to this repo as `cwd`:

```json
{
  "mcpServers": {
    "streamdeckpro": {
      "command": "python3",
      "args": ["-m", "streamdeckpro.mcp"],
      "cwd": "/absolute/path/to/StreamDeckPro"
    }
  }
}
```

If `mcp` is only in the project venv, set `"command"` to
`"/absolute/path/to/StreamDeckPro/.venv/bin/python"`.

## Tools

| Tool | What it does |
|------|--------------|
| `list_devices` | Supported models + the detected device |
| `list_targets` | Every valid control target name |
| `list_templates` | Action templates you can pass to `create_action` |
| `list_actions` | Configured actions in a profile (default: active) |
| `read_action` | Show a control's script |
| `create_action` | Create/replace an action (raw `script` or `template`, optional `label`) |
| `delete_action` | Remove a control's script + sidecars |
| `set_label` | Set a button/zone text label |
| `set_image` | Set a button/zone image from a file path |
| `set_icon` | Set a button/zone image from a named icon in an installed pack |
| `set_text_position` | Label position: top/middle/bottom |
| `set_font_size` | Label font size (10-60) |
| `list_profiles` | All profiles + which is active |
| `create_profile` | Scaffold `profiles/<name>/` |
| `switch_profile` | Set the active profile (hot-reloads) |
| `export_profile` | Export a profile to a `.sdpack` |
| `import_profile` | Import a `.sdpack` into `profiles/` |
| `list_icon_packs` | Installed icon packs |
| `search_icons` | Search icon names across packs |
| `daemon_status` | Is the daemon running? |
| `doctor` | Run `./install.sh doctor` diagnostics |

Writes target the **active** profile unless you pass `profile=<name>`. Changes are
live immediately - the daemon hot-reloads on the next trigger.

## Example prompts

- "List my Stream Deck's controls and what's on them right now."
- "Put a screenshot-to-clipboard action on button 5 with an SVG camera icon."
- "Create a `coding` profile: dial 1 = volume, button 1 = open terminal, button 2
  = git status notification."
- "Export my `work` profile so I can share it."
- "Run doctor - my deck isn't responding."
