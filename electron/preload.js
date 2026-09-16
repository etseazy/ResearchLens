const { contextBridge, ipcMain } = require('electron');

// Expose API to React app via window object
contextBridge.exposeInMainWorld('electronAPI', {
  // File operations
  selectFile: () => {
    return new Promise((resolve) => {
      const { dialog } = require('electron');
      dialog.showOpenDialog({
        properties: ['openFile'],
        filters: [{ name: 'PDF Files', extensions: ['pdf'] }],
      }).then(result => {
        resolve(result.filePaths[0] || null);
      });
    });
  },
  
  // Get app version
  getVersion: () => require('../package.json').version,
});
