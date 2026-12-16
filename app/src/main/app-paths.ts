import path from 'path'
import type { App } from 'electron'

export function configureDevUserData(
  electronApp: Pick<App, 'isPackaged' | 'setPath'>,
  env: NodeJS.ProcessEnv = process.env
): string | null {
  if (electronApp.isPackaged) {
    return null
  }

  const rawDevData = env.SKALD_DEV_DATA?.trim()
  if (!rawDevData) {
    return null
  }

  const resolvedPath = path.resolve(rawDevData)
  electronApp.setPath('userData', resolvedPath)
  return resolvedPath
}
