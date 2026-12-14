const { app, BrowserWindow, ipcMain, Menu, dialog } = require('electron');
const path = require('path');
const fs = require('fs');
const http = require('http');
const { spawn } = require('child_process');

const BACKEND_PORT = 8780;
const BACKEND_URL = `http://127.0.0.1:${BACKEND_PORT}`;
let backendProc = null;
let mainWindow = null;

function isBackendAlive() {
  return new Promise((resolve) => {
    const req = http.get(`${BACKEND_URL}/api/system/status`, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.setTimeout(1000, () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function ensureBackendRunning() {
  if (await isBackendAlive()) {
    return true;
  }

  const env = { ...process.env, WORKSPACE_PORT: String(BACKEND_PORT) };

  if (app.isPackaged) {
    const exeName = process.platform === 'win32' ? 'backend-server.exe' : 'backend-server';
    const backendExe = path.join(process.resourcesPath, exeName);
    const uiDir = path.join(process.resourcesPath, 'frontend_dist');
    env.WORKSPACE_UI_DIR = uiDir;

    if (!fs.existsSync(backendExe)) {
      dialog.showErrorBox(
        'Backend Missing',
        `Could not find bundled backend executable at:\n${backendExe}`
      );
      return false;
    }

    backendProc = spawn(backendExe, [], {
      cwd: process.resourcesPath,
      env,
      stdio: 'ignore',
      windowsHide: true,
    });
  } else {
    const rootDir = path.resolve(__dirname, '..');
    const pyBin = process.platform === 'win32' ? 'python' : 'python3';
    backendProc = spawn(
      pyBin,
      ['-m', 'uvicorn', 'backend.api.server:app', '--host', '127.0.0.1', '--port', String(BACKEND_PORT)],
      {
        cwd: rootDir,
        env,
        stdio: 'ignore',
        windowsHide: true,
      }
    );
  }

  for (let i = 0; i < 40; i++) {
    if (await isBackendAlive()) return true;
    await new Promise((r) => setTimeout(r, 500));
  }
  return false;
}

function createWindow() {
  const iconPath = app.isPackaged
    ? path.join(process.resourcesPath, 'app_icon.ico')
    : path.join(__dirname, 'assets', 'app_icon.ico');

  const winOpts = {
    width: 1440,
    height: 920,
    minWidth: 1024,
    minHeight: 700,
    title: 'Universal Autonomous AI Workspace',
    backgroundColor: '#07090d',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  };
  if (fs.existsSync(iconPath)) {
    winOpts.icon = iconPath;
  }

  mainWindow = new BrowserWindow(winOpts);

  let targetUrl = `${BACKEND_URL}/`;
  if (!app.isPackaged) {
    const rootDir = path.resolve(__dirname, '..');
    const builtIndex = path.join(rootDir, 'frontend', 'dist', 'index.html');
    targetUrl =
      process.env.WORKSPACE_UI_URL ||
      (fs.existsSync(builtIndex) ? `${BACKEND_URL}/` : 'http://127.0.0.1:5173');
  }

  mainWindow.loadURL(targetUrl).catch(() => {
    mainWindow.loadURL(`${BACKEND_URL}/docs`);
  });

  const menu = Menu.buildFromTemplate([
    {
      label: 'Workspace',
      submenu: [
        {
          label: 'Reload Workspace',
          accelerator: 'CmdOrCtrl+R',
          click: () => mainWindow && mainWindow.reload(),
        },
        {
          label: 'Emergency Stop All Automation',
          accelerator: 'CmdOrCtrl+Shift+X',
          click: async () => {
            try { await fetch(`${BACKEND_URL}/api/emergency-stop`, { method: 'POST' }); } catch {}
          },
        },
        { type: 'separator' },
        { role: 'quit' },
      ],
    },
    { role: 'editMenu' },
    { role: 'viewMenu' },
  ]);
  Menu.setApplicationMenu(menu);
}

ipcMain.handle('workspace:getBackendUrl', () => BACKEND_URL);
ipcMain.handle('workspace:emergencyStop', async () => {
  const res = await fetch(`${BACKEND_URL}/api/emergency-stop`, { method: 'POST' });
  return res.json();
});

app.whenReady().then(async () => {
  await ensureBackendRunning();
  createWindow();
});

app.on('before-quit', async () => {
  try { await fetch(`${BACKEND_URL}/api/emergency-stop`, { method: 'POST' }); } catch {}
  if (backendProc && !backendProc.killed) {
    backendProc.kill();
  }
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
