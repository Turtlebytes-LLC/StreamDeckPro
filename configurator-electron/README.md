# StreamDeckPro configurator

From the repository root, run `./configure` on Linux. To start Electron
directly from this directory with Node.js and npm installed, run
`npm ci` followed by `npm start`. Start the daemon separately for hardware
updates. The window loads `index-v2.html` directly.

## Editing a layout

- Drag a script onto a key, dial or zone. Select its gesture and edit the
  label, artwork and action from the element panel.
- Right-click a control to edit its primary script. Use Ctrl+F to search.
- Drag page tabs to reorder them. Use **Copy & sync** to duplicate a slot
  or follow a group on another page. Unlock to restore local mappings.
- Open **Settings** for brightness and Linux service controls.
- Open **Deck Studio** for backgrounds, frame rate, message placement and
  per-key badges. Use **Test connection** before saving a service token.
  Previews can expose private messages to anyone near your deck.

Read the [pages and hardware guide](../docs/PROFILES.md) for setup and
platform requirements. Linux is the primary platform.

## Development

Electron IPC lives in `main.js` and `preload.js`. The interface uses
`src/renderer-v2.js` and `src/styles-v2.css`. The bundled editor and
styles include [CodeMirror](vendor/CodeMirror-LICENSE.md) and
[Tailwind CSS](vendor/Tailwind-LICENSE.md).

Use `npm run build` to copy the static renderer and its local assets to
`dist/`. This is a renderer build, not a standalone desktop installer.

After changes, run `node --check` on the three JavaScript entry points and
restart Electron. Test with a spare page before changing a live layout.
