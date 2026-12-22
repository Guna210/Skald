import path from 'path'
import { app, BrowserWindow, ipcMain, powerSaveBlocker, session, shell } from 'electron'
import { IPC_APP_VERSION } from '@shared/skald-api'
import { configureDevUserData } from './app-paths'
import { CoreProcessManager, RotatingLogWriter, type CoreCrashEvent, type LogLevel } from './core'
import { applyCspHeader, buildContentSecurityPolicy } from './csp'
import { applyNavigationGuards, type NavigationScope } from './navigation'
import { applySessionPermissionHandlers } from './permissions'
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

let coreManager: CoreProcessManager | null = null
let appLog: RotatingLogWriter | null = null
let isQuitting = false

function writeAppLog(level: LogLevel, message: string): void {
  const line = `[${level.toUpperCase()}] ${message}`
  process.stderr.write(`${new Date().toISOString()} ${line}\n`)
  appLog?.writeLine(line)
}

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

app.on('before-quit', (event) => {
  if (isQuitting || !coreManager) {
    return
  }
  event.preventDefault()
  isQuitting = true
  void coreManager.shutdown().finally(() => {
    app.quit()
  })
})

void app.whenReady().then(() => {
  const userDataDir = app.getPath('userData')
  appLog = new RotatingLogWriter(path.join(userDataDir, 'logs', 'app.log'))

  applySessionPermissionHandlers(session.defaultSession)

  session.defaultSession.webRequest.onHeadersReceived((details, callback) => {
    callback({
      responseHeaders: applyCspHeader(details.responseHeaders, cspPolicy)
    })
  })

  ipcMain.handle(IPC_APP_VERSION, () => app.getVersion())

  coreManager = new CoreProcessManager({
    userDataDir,
    isPackaged: app.isPackaged,
    powerSaveBlocker,
    log: writeAppLog
  })

  coreManager.onNotification((method, params) => {
    if (method === 'core.crashed') {
      const details = params as CoreCrashEvent
      const suffix = details.restarting ? 'restarting once' : 'staying down'
      writeAppLog('error', `core.crashed: ${details.message} (${suffix})`)
    }
  })

  coreManager.start()
  void coreManager
    .request('system.info')
    .then((info) => {
      writeAppLog('info', `core system.info: ${JSON.stringify(info)}`)
    })
    .catch((err: unknown) => {
      const msg = err instanceof Error ? err.message : String(err)
      writeAppLog('error', `core system.info failed: ${msg}`)
    })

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
