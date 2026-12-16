// @vitest-environment node
import fs from 'fs'
import path from 'path'
import { describe, expect, it, vi } from 'vitest'
import { configureDevUserData } from './app-paths'
import { createMainWindowOptions } from './window-options'

interface PackageManifest {
  name: string
  productName?: string
  version: string
  dependencies?: Record<string, string>
  devDependencies?: Record<string, string>
}

describe('app package manifest and security defaults', () => {
  it('uses package name skald, productName Skald, and exact dependency pins', () => {
    const manifestPath = path.resolve(__dirname, '../../package.json')
    const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8')) as PackageManifest

    expect(manifest.name).toBe('skald')
    expect(manifest.productName).toBe('Skald')
    expect(manifest.version).toBe('0.1.0')

    for (const group of [manifest.dependencies, manifest.devDependencies]) {
      for (const [dep, version] of Object.entries(group ?? {})) {
        expect(version, `${dep} must be pinned to an exact version`).not.toMatch(/[\^~><*]/)
      }
    }
  })

  it('redirects userData to SKALD_DEV_DATA only when unpackaged', () => {
    const setPath = vi.fn()
    const targetDir = path.join('tmp', 'skald-devdata')

    expect(
      configureDevUserData({ isPackaged: false, setPath }, { SKALD_DEV_DATA: targetDir })
    ).toBe(path.resolve(targetDir))
    expect(setPath).toHaveBeenCalledWith('userData', path.resolve(targetDir))

    setPath.mockClear()
    expect(
      configureDevUserData({ isPackaged: true, setPath }, { SKALD_DEV_DATA: targetDir })
    ).toBeNull()
    expect(
      configureDevUserData({ isPackaged: false, setPath }, { SKALD_DEV_DATA: '   ' })
    ).toBeNull()
    expect(configureDevUserData({ isPackaged: false, setPath }, {})).toBeNull()
    expect(setPath).not.toHaveBeenCalled()
  })

  it('enables all required BrowserWindow security webPreferences', () => {
    const preloadPath = path.resolve(__dirname, '../preload/index.js')
    const options = createMainWindowOptions(preloadPath)

    expect(options.title).toBe('Skald')
    expect(options.webPreferences).toMatchObject({
      preload: preloadPath,
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
      webSecurity: true
    })
  })
})
