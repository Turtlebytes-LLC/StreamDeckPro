const { app, BrowserWindow, ipcMain, dialog, Tray, Menu, nativeImage } = require('electron');
const path = require('path');
const fs = require('fs').promises;
const fsSync = require('fs');
const { exec, spawn, execFile } = require('child_process');
const { promisify } = require('util');
const execAsync = promisify(exec);
const os = require('os');

// Use the parent directory of configurator-electron (the project root)
const STREAMDECK_DIR = path.join(__dirname, '..');
const EXAMPLES_DIR = path.join(STREAMDECK_DIR, 'examples');
const ICONS_DIR = path.join(STREAMDECK_DIR, 'icons');
const PROFILES_DIR = path.join(STREAMDECK_DIR, 'profiles');
const PROFILE_FILE = path.join(STREAMDECK_DIR, '.profile');
const BASH = process.platform === 'win32'
  ? (process.env.SDP_BASH || path.join(process.env.ProgramFiles || 'C:/Program Files', 'Git', 'bin', 'bash.exe'))
  : '/bin/bash';
const LOG_FILE = path.join(STREAMDECK_DIR, 'logs', 'daemon.log');

let mainWindow;
let tray = null;
let isQuiting = false;
let trayTimer = null;

const gotTheLock = app.requestSingleInstanceLock();

if (!gotTheLock) {
  app.quit();
} else {
  app.on('second-instance', (event, commandLine, workingDirectory) => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
      mainWindow.show();
    }
  });

  function createWindow() {
    mainWindow = new BrowserWindow({
      width: 1400,
      height: 900,
      webPreferences: {
        preload: path.join(__dirname, 'preload.js'),
        contextIsolation: true,
        nodeIntegration: false
      },
      backgroundColor: '#2b2b2b',
      title: 'Stream Deck Configurator',
      frame: true,            // native OS window borders + title bar
      autoHideMenuBar: true   // hide the menu strip without going frameless
    });

    mainWindow.setMenu(null);
    mainWindow.loadFile('index-v2.html');

    // Closing the window hides it to the tray; quit only via the tray menu.
    mainWindow.on('close', (event) => {
      if (!isQuiting) {
        event.preventDefault();
        mainWindow.hide();
      }
    });
  }

  function showWindow() {
    if (!mainWindow || mainWindow.isDestroyed()) {
      createWindow();
      return;
    }
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.show();
    mainWindow.focus();
  }

  app.whenReady().then(() => {
    createWindow();
    createTray();
  });

  // Keep running in the tray when the window is closed.
  app.on('window-all-closed', () => {});

  app.on('before-quit', () => { isQuiting = true; });

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
}

// --- System tray ------------------------------------------------------------
// A resident tray: quick access to the configurator, a live list of the last
// actions the daemon fired (parsed from its log), a profile switcher, and quit.

function prettifyAction(scriptName) {
  return scriptName
    .replace(/\.sh$/, '')
    .split('-')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}

async function readRecentActions(limit = 8) {
  try {
    const stat = await fs.stat(LOG_FILE);
    const readBytes = Math.min(stat.size, 65536);
    const fh = await fs.open(LOG_FILE, 'r');
    const buf = Buffer.alloc(readBytes);
    await fh.read(buf, 0, readBytes, stat.size - readBytes);
    await fh.close();

    const actions = [];
    for (const line of buf.toString('utf8').split('\n')) {
      // e.g. "2026-07-13 14:10:07,628 INFO root: ACTION: button-2.sh"
      const m = line.match(/^\d{4}-\d\d-\d\d (\d\d:\d\d:\d\d),\d+ .*ACTION: (\S+\.sh)/);
      if (m) actions.push({ time: m[1], name: prettifyAction(m[2]) });
    }
    return actions.slice(-limit).reverse();
  } catch {
    return [];
  }
}

async function buildTrayMenu() {
  const [actions, profiles, active] = await Promise.all([
    readRecentActions(),
    listProfileNames(),
    readActiveProfile()
  ]);

  const actionItems = actions.length
    ? actions.map((a) => ({ label: `${a.time}  ${a.name}`, enabled: false }))
    : [{ label: 'No recent actions', enabled: false }];

  const profileItems = profiles.map((name) => ({
    label: name,
    type: 'radio',
    checked: name === active,
    click: () => setActiveProfileFromTray(name)
  }));

  return Menu.buildFromTemplate([
    { label: 'Stream Deck Pro', enabled: false },
    { type: 'separator' },
    { label: 'Open Configurator', click: showWindow },
    { type: 'separator' },
    { label: 'Recent Actions', enabled: false },
    ...actionItems,
    { type: 'separator' },
    { label: 'Profile', submenu: profileItems },
    { label: 'Restart Daemon', visible: process.platform === 'linux', click: () => execAsync('systemctl --user restart streamdeck').catch(() => {}) },
    { type: 'separator' },
    { label: 'Quit', click: () => { isQuiting = true; app.quit(); } }
  ]);
}

async function updateTray() {
  if (!tray || tray.isDestroyed()) return;
  try {
    tray.setContextMenu(await buildTrayMenu());
  } catch { /* transient fs/log read errors are non-fatal */ }
}

async function setActiveProfileFromTray(name) {
  try {
    await fs.writeFile(PROFILE_FILE, name);  // daemon hot-reloads on .profile change
  } catch { /* ignore */ }
  updateTray();
}

function createTray() {
  const iconPath = path.join(__dirname, 'assets', 'tray-icon.png');
  const image = nativeImage.createFromPath(iconPath);
  tray = new Tray(image.isEmpty() ? nativeImage.createEmpty() : image);
  tray.setToolTip('Stream Deck Pro');
  tray.on('click', showWindow);
  updateTray();

  // Refresh the recent-actions list + active profile while resident.
  trayTimer = setInterval(updateTray, 4000);
  app.on('before-quit', () => { if (trayTimer) clearInterval(trayTimer); });
}

// IPC Handlers

// Read file
ipcMain.handle('read-file', async (event, filePath) => {
  try {
    const content = await fs.readFile(filePath, 'utf-8');
    return { success: true, content };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Write file
ipcMain.handle('write-file', async (event, filePath, content) => {
  try {
    await fs.writeFile(filePath, content, 'utf-8');
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Delete file
ipcMain.handle('delete-file', async (event, filePath) => {
  try {
    await fs.unlink(filePath);
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Check if file exists
ipcMain.handle('file-exists', async (event, filePath) => {
  try {
    await fs.access(filePath);
    return true;
  } catch {
    return false;
  }
});

// List directory
ipcMain.handle('list-directory', async (event, dirPath) => {
  try {
    const files = await fs.readdir(dirPath);
    return { success: true, files };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// List directory recursively
ipcMain.handle('list-directory-recursive', async (event, dirPath) => {
  try {
    const files = [];

    async function walkDir(currentPath, relativePath = '') {
      const entries = await fs.readdir(currentPath, { withFileTypes: true });

      for (const entry of entries) {
        const fullPath = path.join(currentPath, entry.name);
        const relPath = relativePath ? path.join(relativePath, entry.name) : entry.name;

        if (entry.isDirectory()) {
          await walkDir(fullPath, relPath);
        } else {
          files.push(relPath);
        }
      }
    }

    await walkDir(dirPath);
    return { success: true, files };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Only return the focused application identifier. Never expose window titles.
ipcMain.handle('focused-app', async () => {
  const python = process.platform === 'win32' ? 'python' : 'python3';
  try {
    const { stdout } = await promisify(execFile)(python, [
      '-c', 'from streamdeckpro.appswitch import detect_window_class; print(detect_window_class() or "")'
    ], { cwd: STREAMDECK_DIR, timeout: 10000 });
    return stdout.trim();
  } catch (error) {
    console.warn('App detection failed', error.message);
    return '';
  }
});

ipcMain.handle('badge-auth', (event, request) => new Promise(resolve => {
  if (event.senderFrame !== mainWindow.webContents.mainFrame || process.platform !== 'linux') {
    return resolve({ success: false, message: 'Keyring' });
  }
  const child = execFile('python3', ['-c', 'from streamdeckpro.badge_auth import main; main()'],
    { cwd: STREAMDECK_DIR, timeout: 30000 }, (error, stdout) => {
      try {
        if (error) throw error;
        resolve(JSON.parse(stdout));
      } catch {
        resolve({ success: false, message: 'Keyring' });
      }
    });
  child.stdin.on('error', () => resolve({ success: false, message: 'Keyring' }));
  child.stdin.end(JSON.stringify(request));
}));

async function pageControls(request) {
  const python = process.platform === 'win32' ? 'python' : 'python3';
  try {
    const { stdout } = await promisify(execFile)(python, [
      '-m', 'streamdeckpro.page_controls', JSON.stringify(request)
    ], { cwd: STREAMDECK_DIR, timeout: 30000 });
    return JSON.parse(stdout);
  } catch (error) {
    return { success: false, error: error.message };
  }
}

ipcMain.handle('page-controls', (_, request) => pageControls(request));

// Get directories
ipcMain.handle('get-directories', async () => {
  // Element dirs follow the active profile so the configurator always edits
  // whatever the deck is showing. 'default' = the top-level layout.
  const active = await readActiveProfile();
  const root = active === 'default' ? STREAMDECK_DIR : path.join(PROFILES_DIR, active);
  const useRoot = fsSync.existsSync(root) ? root : STREAMDECK_DIR;
  return {
    platform: process.platform,
    home: os.homedir(),
    streamdeck: STREAMDECK_DIR,
    buttons: path.join(useRoot, 'buttons'),
    dials: path.join(useRoot, 'dials'),
    touch: path.join(useRoot, 'touchscreen'),
    examples: EXAMPLES_DIR,
    icons: ICONS_DIR,
    ...(active === "default" ? {} : await pageControls({ page: active })),
    profile: active
  };
});

// --- Profiles ---------------------------------------------------------------
// The 'default' profile is the top-level buttons/dials/touchscreen dirs; named
// profiles live under profiles/<name>/. The active profile is named in
// .profile; the daemon hot-reloads on change. Filesystem is the only contract.

const PROFILE_NAME_RE = /^(?!\.{1,2}$)[A-Za-z0-9._-]+$/;

async function readActiveProfile() {
  try {
    const name = (await fs.readFile(PROFILE_FILE, 'utf8')).trim();
    return name || 'default';
  } catch {
    return 'default';
  }
}

// ['default', ...named profiles...] sorted, default always first.
async function listProfileNames() {
  const names = ['default'];
  try {
    const entries = await fs.readdir(PROFILES_DIR, { withFileTypes: true });
    for (const e of entries) if (e.isDirectory()) names.push(e.name);
  } catch { /* profiles/ may not exist yet */ }
  names.sort((a, b) => (a === 'default' ? -1 : b === 'default' ? 1 : a.localeCompare(b)));
  return names;
}

ipcMain.handle('list-profiles', async () => {
  try {
    return { success: true, active: await readActiveProfile(), profiles: await listProfileNames() };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

ipcMain.handle('create-profile', async (event, name) => {
  if (!PROFILE_NAME_RE.test(name || '')) return { success: false, error: 'Invalid name (use letters, numbers, . _ -)' };
  if (name === 'default') return { success: false, error: "'default' is the top-level layout" };
  try {
    for (const sub of ['buttons', 'dials', 'touchscreen']) {
      await fs.mkdir(path.join(PROFILES_DIR, name, sub), { recursive: true });
    }
    updateTray();
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

ipcMain.handle('switch-profile', async (event, name) => {
  if (!PROFILE_NAME_RE.test(name || '')) return { success: false, error: 'Invalid name' };
  if (name !== 'default' && !fsSync.existsSync(path.join(PROFILES_DIR, name))) {
    return { success: false, error: `No such profile: ${name}` };
  }
  try {
    await fs.writeFile(PROFILE_FILE, name);
    updateTray();
    return { success: true, active: name };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

ipcMain.handle('delete-profile', async (event, name) => {
  if (!PROFILE_NAME_RE.test(name || '')) return { success: false, error: 'Invalid name' };
  if (name === 'default') return { success: false, error: "Cannot delete the default layout" };
  try {
    for (const page of await listProfileNames()) {
      if (page === name || page === 'default') continue;
      for (const group of ['buttons', 'touchscreen', 'dials']) {
        const marker = path.join(PROFILES_DIR, page, '.link-' + group);
        if (fsSync.existsSync(marker) && (await fs.readFile(marker, 'utf8')).trim() === name)
          return { success: false, error: 'Unlock ' + group + ' on ' + page + ' first.' };
      }
    }
    await fs.rm(path.join(PROFILES_DIR, name), { recursive: true, force: true });
    // If the deleted profile was active, fall back to default.
    if (await readActiveProfile() === name) await fs.writeFile(PROFILE_FILE, 'default');
    updateTray();
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Browse for file
ipcMain.handle('browse-file', async (event, options) => {
  const result = await dialog.showOpenDialog(mainWindow, options);
  return result;
});

// Browse for save file
ipcMain.handle('browse-save-file', async (event, options) => {
  const result = await dialog.showSaveDialog(mainWindow, options);
  return result;
});

// Execute command
ipcMain.handle('exec-command', async (event, command) => {
  try {
    const { stdout, stderr } = await execAsync(command);
    return { success: true, stdout, stderr };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// --- Script editor: lint + run ----------------------------------------------
// Syntax detection uses `bash -n` (always available) and layers shellcheck
// diagnostics on top when it's installed. Run streams stdout/stderr live.

function spawnWithStdin(cmd, args, input) {
  return new Promise((resolve) => {
    let stdout = '';
    let stderr = '';
    let proc;
    try {
      proc = spawn(cmd, args);
    } catch (e) {
      resolve({ code: -1, stdout, stderr: String(e), failed: true });
      return;
    }
    proc.on('error', (e) => resolve({ code: -1, stdout, stderr: String(e), failed: true }));
    proc.stdout.on('data', (d) => { stdout += d; });
    proc.stderr.on('data', (d) => { stderr += d; });
    proc.on('close', (code) => resolve({ code, stdout, stderr }));
    proc.stdin.on('error', () => {}); // guard EPIPE if the tool exits early
    proc.stdin.write(input);
    proc.stdin.end();
  });
}

let shellcheckAvailable = null;
async function hasShellcheck() {
  if (shellcheckAvailable === null) {
    try { await execAsync('command -v shellcheck'); shellcheckAvailable = true; }
    catch { shellcheckAvailable = false; }
  }
  return shellcheckAvailable;
}

ipcMain.handle('lint-script', async (event, content) => {
  const diagnostics = [];

  // 1. Real syntax errors via bash -n (parse-only, no execution).
  const bn = await spawnWithStdin(BASH, ['-n'], content);
  if (bn.code !== 0 && bn.stderr) {
    for (const line of bn.stderr.split('\n')) {
      const m = line.match(/line (\d+):\s*(.*)/);
      if (m) diagnostics.push({ line: +m[1], col: 1, severity: 'error', message: m[2].trim(), source: 'bash' });
    }
  }

  // 2. Deeper linting via shellcheck when present.
  const shellcheck = await hasShellcheck();
  if (shellcheck) {
    const sc = await spawnWithStdin('shellcheck', ['-f', 'json', '-s', 'bash', '-'], content);
    try {
      for (const c of JSON.parse(sc.stdout || '[]')) {
        diagnostics.push({
          line: c.line, col: c.column, endLine: c.endLine, endCol: c.endColumn,
          severity: c.level === 'error' ? 'error' : 'warning',
          message: `${c.message} (SC${c.code})`, source: 'shellcheck'
        });
      }
    } catch { /* malformed json - ignore */ }
  }

  return { success: true, shellcheck, diagnostics };
});

let runningScript = null;

ipcMain.handle('run-script', async (event, scriptPath) => {
  if (runningScript) {
    try { process.kill(process.platform === 'win32' ? runningScript.pid : -runningScript.pid, 'SIGTERM'); } catch { /* already gone */ }
    runningScript = null;
  }

  const send = (stream, payload) => {
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send('script-output', { stream, ...payload });
    }
  };

  return new Promise((resolve) => {
    let proc;
    try {
      proc = spawn(BASH, [scriptPath], {
        cwd: path.dirname(scriptPath),
        detached: true, // own process group so Stop kills backgrounded children too
        env: { ...process.env, SDP_HOME: STREAMDECK_DIR }
      });
    } catch (e) {
      resolve({ success: false, error: String(e) });
      return;
    }
    runningScript = proc;
    proc.stdout.on('data', (d) => send('stdout', { data: d.toString() }));
    proc.stderr.on('data', (d) => send('stderr', { data: d.toString() }));
    proc.on('error', (e) => send('stderr', { data: `Failed to run: ${e.message}\n` }));
    proc.on('close', (code) => {
      runningScript = null;
      send('exit', { code });
      resolve({ success: true, code });
    });
  });
});

ipcMain.handle('stop-script', async () => {
  if (!runningScript) return { success: false };
  try { process.kill(process.platform === 'win32' ? runningScript.pid : -runningScript.pid, 'SIGTERM'); } catch { /* already gone */ }
  runningScript = null;
  return { success: true };
});

// Make file executable
ipcMain.handle('make-executable', async (event, filePath) => {
  try {
    await fs.chmod(filePath, 0o755);
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Copy file
ipcMain.handle('copy-file', async (event, source, destination) => {
  try {
    await fs.copyFile(source, destination);
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Read image as base64
ipcMain.handle('read-image-base64', async (event, filePath) => {
  try {
    const buffer = await fs.readFile(filePath);
    const base64 = buffer.toString('base64');
    const ext = path.extname(filePath).toLowerCase();
    const mimeType = ext === '.png' ? 'image/png' : 'image/jpeg';
    return { success: true, data: `data:${mimeType};base64,${base64}` };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Get file stats
ipcMain.handle('get-file-stats', async (event, filePath) => {
  try {
    const stats = await fs.stat(filePath);
    return { success: true, stats: { size: stats.size, mtime: stats.mtime } };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Restart daemon
ipcMain.handle('restart-daemon', async () => {
  try {
    await execAsync('systemctl --user restart streamdeck');
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Check autostart status
ipcMain.handle('check-autostart', async () => {
  try {
    const { stdout } = await execAsync('systemctl --user is-enabled streamdeck 2>/dev/null || echo disabled');
    return { success: true, enabled: stdout.trim() === 'enabled' };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Toggle autostart
ipcMain.handle('toggle-autostart', async (event, enable) => {
  try {
    const command = enable
      ? 'systemctl --user enable streamdeck'
      : 'systemctl --user disable streamdeck';
    await execAsync(command);
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Close window
ipcMain.handle('close-window', async () => {
  if (mainWindow) {
    mainWindow.close();
  }
});

// Select file dialog
ipcMain.handle('select-file', async (event, extensions) => {
  try {
    const result = await dialog.showOpenDialog(mainWindow, {
      properties: ['openFile'],
      filters: [
        { name: 'Supported Files', extensions: extensions || ['*'] }
      ]
    });

    if (result.canceled || result.filePaths.length === 0) {
      return { success: false, canceled: true };
    }

    return { success: true, filePath: result.filePaths[0] };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// List Chrome profiles
ipcMain.handle('list-chrome-profiles', async () => {
  try {
    const chromeConfigPath = path.join(os.homedir(), '.config', 'google-chrome');

    // Check if Chrome config directory exists
    try {
      await fs.access(chromeConfigPath);
    } catch {
      return { success: true, profiles: [] };
    }

    const entries = await fs.readdir(chromeConfigPath, { withFileTypes: true });
    const profiles = [];

    for (const entry of entries) {
      if (entry.isDirectory()) {
        const name = entry.name;
        // Check for profile directories (Default, Profile 1, Profile 2, etc.)
        if (name === 'Default' || name.startsWith('Profile ')) {
          // Try to read profile name from Preferences file
          const prefsPath = path.join(chromeConfigPath, name, 'Preferences');
          try {
            const prefsContent = await fs.readFile(prefsPath, 'utf-8');
            const prefs = JSON.parse(prefsContent);
            const profileName = prefs.profile?.name || name;
            profiles.push({
              directory: name,
              displayName: `${profileName} (${name})`
            });
          } catch {
            // If we can't read preferences, just use the directory name
            profiles.push({
              directory: name,
              displayName: name
            });
          }
        }
      }
    }

    return { success: true, profiles };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// CPU usage tracking
let previousCpuUsage = null;

function getCpuUsage() {
  const cpus = os.cpus();

  let totalIdle = 0;
  let totalTick = 0;

  cpus.forEach(cpu => {
    for (const type in cpu.times) {
      totalTick += cpu.times[type];
    }
    totalIdle += cpu.times.idle;
  });

  const idle = totalIdle / cpus.length;
  const total = totalTick / cpus.length;

  if (!previousCpuUsage) {
    previousCpuUsage = { idle, total };
    return 0;
  }

  const idleDifference = idle - previousCpuUsage.idle;
  const totalDifference = total - previousCpuUsage.total;
  const percentageCPU = 100 - ~~(100 * idleDifference / totalDifference);

  previousCpuUsage = { idle, total };

  return percentageCPU;
}

// Get CPU usage
ipcMain.handle('get-cpu-usage', async () => {
  try {
    const usage = getCpuUsage();
    return { success: true, usage };
  } catch (error) {
    return { success: false, error: error.message };
  }
});

// Record macro
ipcMain.handle('record-macro', async (event, buttonNum, elementType = 'button') => {
  try {
    const macroFile = path.join(STREAMDECK_DIR, 'macros', `${elementType}-${buttonNum}.json`);
    const recorderScript = path.join(STREAMDECK_DIR, 'utils', 'macro-recorder.py');

    // Ensure macros directory exists
    const macrosDir = path.join(STREAMDECK_DIR, 'macros');
    try {
      await fs.mkdir(macrosDir, { recursive: true });
    } catch (err) {
      // Directory may already exist
    }

    // Detect available terminal emulator
    let terminal = null;
    const terminals = [
      { cmd: 'konsole', args: '-e' },
      { cmd: 'gnome-terminal', args: '--' },
      { cmd: 'xfce4-terminal', args: '-e' },
      { cmd: 'xterm', args: '-e' },
      { cmd: 'alacritty', args: '-e' },
      { cmd: 'kitty', args: '-e' },
      { cmd: 'terminator', args: '-e' }
    ];

    for (const term of terminals) {
      try {
        await execAsync(`which ${term.cmd}`);
        terminal = term;
        break;
      } catch {
        // Terminal not found, try next
      }
    }

    if (!terminal) {
      return { success: false, error: 'No terminal emulator found. Please install konsole, gnome-terminal, or xterm.' };
    }

    // Run the recorder in a new terminal window
    const command = `${terminal.cmd} ${terminal.args} bash -c "python3 '${recorderScript}' '${macroFile}'; echo ''; echo 'Press ENTER to close...'; read"`;

    await execAsync(command);

    // Wait a moment and check if file was created
    await new Promise(resolve => setTimeout(resolve, 500));

    try {
      await fs.access(macroFile);
      return { success: true, macroFile };
    } catch {
      return { success: false, error: 'Macro recording cancelled or failed' };
    }
  } catch (error) {
    return { success: false, error: error.message };
  }
});
