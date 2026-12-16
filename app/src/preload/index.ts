import { contextBridge, ipcRenderer } from 'electron'
import { IPC_APP_VERSION, type SkaldApi } from '@shared/skald-api'

const skaldApi: SkaldApi = {
  getAppVersion: () => ipcRenderer.invoke(IPC_APP_VERSION)
}

contextBridge.exposeInMainWorld('skald', skaldApi)
