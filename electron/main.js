const { app, BrowserWindow } = require('electron');
const path = require('path');
const { spawn } = require('child_process');
const fs = require('fs');

let mainWindow;
let pythonProcess;

const isDev = process.env.NODE_ENV === 'development' || !fs.existsSync(path.join(__dirname, '../build'));

const createWindow = () => {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js'),
    },
  });

  const startUrl = isDev
    ? 'http://localhost:3000'
    : `file://${path.join(__dirname, '../build/index.html')}`;

  mainWindow.loadURL(startUrl);

  if (isDev) {
    mainWindow.webContents.openDevTools();
  }

  mainWindow.on('closed', () => {
    mainWindow = null;
    if (pythonProcess) {
      pythonProcess.kill();
    }
  });
};

const startPythonServer = () => {
  // Find the Python executable
  const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';
  
  // Get the ResearchLens root directory (parent of electron/)
  const researchLensDir = path.join(__dirname, '..');
  
  // Start the API server
  pythonProcess = spawn(pythonCmd, ['api.py'], {
    cwd: researchLensDir,
    stdio: 'pipe',
  });

  pythonProcess.stdout.on('data', (data) => {
    console.log(`[Python] ${data}`);
  });

  pythonProcess.stderr.on('data', (data) => {
    console.error(`[Python Error] ${data}`);
  });

  pythonProcess.on('error', (err) => {
    console.error('Failed to start Python server:', err);
  });

  // Give server time to start
  return new Promise((resolve) => {
    setTimeout(resolve, 2000);
  });
};

app.on('ready', async () => {
  try {
    await startPythonServer();
    createWindow();
  } catch (err) {
    console.error('Error starting app:', err);
    app.quit();
  }
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

app.on('activate', () => {
  if (mainWindow === null) {
    createWindow();
  }
});

// Handle app termination
process.on('exit', () => {
  if (pythonProcess) {
    pythonProcess.kill();
  }
});
