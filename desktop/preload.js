const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('desktopBridge', {
  getBackendUrl: () => ipcRenderer.invoke('workspace:getBackendUrl'),
  triggerEmergencyStop: () => ipcRenderer.invoke('workspace:emergencyStop')
});
