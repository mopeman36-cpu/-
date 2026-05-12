const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('electronAPI', {
  // Config
  onConfigLoaded: (callback) => {
    ipcRenderer.on('config-loaded', (_, config) => callback(config));
  },
  saveConfig: (config) => ipcRenderer.send('save-config', config),

  // Stats
  onStatsLoaded: (callback) => {
    ipcRenderer.on('stats-loaded', (_, stats) => callback(stats));
  },
  saveStats: (stats) => ipcRenderer.send('save-stats', stats),

  // Tasks
  onTasksLoaded: (callback) => {
    ipcRenderer.on('tasks-loaded', (_, tasks) => callback(tasks));
  },
  saveTasks: (tasks) => ipcRenderer.send('save-tasks', tasks),

  // Window controls
  minimizeWindow: () => ipcRenderer.send('hide-window'),
  toggleAlwaysOnTop: (val) => ipcRenderer.send('toggle-always-on-top', val),

  // Notification
  showNotification: (title, body) => ipcRenderer.send('show-notification', { title, body }),
});
