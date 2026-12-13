import path from 'path'
import { app, BrowserWindow, ipcMain, session, shell } from 'electron'
import { IPC_APP_VERSION } from '@shared/skald-api'
import { configureDevUserData } from './app-paths'
import { applyCspHeader, buildContentSecurityPolicy } from './csp'
import { applyNavigationGuards, type NavigationScope } from './navigation'
import { createMainWindowOptions } from './window-options'

// Redirect userData to SKALD_DEV_DATA synchronously before app ready in dev runs.
configureDevUserData(app)

const devRendererUrl = !app.isPackaged ? process.env.ELECTRON_RENDERER_URL : undefined
const isDev = Boolean(devRendererUrl)
const rendererEntryPath = path.join(__dirname, '../renderer/index.html')

const navigationScope: NavigationScope = devRendererUrl
  ? { kind: 'dev', origin: new URL(devRendererUrl).origin }
  : { kind: 'prod', rendererEntryPath }

const cspPolicy = buildContentSecurityPolicy({
  isDev,
  devOrigin: devRendererUrl,
  forHttpHeader: true
})

function createMainWindow(): BrowserWindow {
  const preloadPath = path.join(__dirname, '../preload/index.js')
  const mainWindow = new BrowserWindow(createMainWindowOptions(preloadPath))

  mainWindow.once('ready-to-show', () => {
    mainWindow.show()
  })

  if (devRendererUrl) {
    void mainWindow.loadURL(devRendererUrl)
  } else {
    void mainWindow.loadFile(rendererEntryPath)
  }

  return mainWindow
}

app.on('web-contents-created', (_event, contents) => {
  applyNavigationGuards(contents, navigationScope, (url) => shell.openExternal(url))
})

void app.whenReady().then(() => {
  session.defaultSession.webRequest.onHeadersReceived((details, callback) => {
    callback({
      responseHeaders: applyCspHeader(details.responseHeaders, cspPolicy)
    })
  })

  ipcMain.handle(IPC_APP_VERSION, () => app.getVersion())

  createMainWindow()

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createMainWindow()
    }
  })
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit()
  }
})
