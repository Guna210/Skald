export const IPC_APP_VERSION = 'skald:app-version'

export interface SkaldApi {
  getAppVersion(): Promise<string>
}
