import type { BrowserWindowConstructorOptions } from 'electron'

// Keep all BrowserWindow options in one object so later Liquid Glass options
// (transparent, backgroundMaterial, frame, vibrancy) can be adjusted in one place.
export const MAIN_WINDOW_BASE_OPTIONS: BrowserWindowConstructorOptions = {
  width: 1120,
  height: 760,
  minWidth: 960,
  minHeight: 640,
  title: 'Skald',
  show: false,
  autoHideMenuBar: true
}

export function createMainWindowOptions(preloadPath: string): BrowserWindowConstructorOptions {
  return {
    ...MAIN_WINDOW_BASE_OPTIONS,
    webPreferences: {
      preload: preloadPath,
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
      webSecurity: true
    }
  }
}
