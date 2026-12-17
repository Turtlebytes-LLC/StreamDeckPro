// Keep classic scripts in their original order, as loaded by Electron.
const fs = require('node:fs');
const path = require('node:path');

for (const entry of ['index-v2.html', 'src', 'vendor', 'assets']) {
  fs.cpSync(path.join(__dirname, entry), path.join(__dirname, 'dist', entry), {
    recursive: true,
    filter: source => path.basename(source) !== '@eaDir'
  });
}
