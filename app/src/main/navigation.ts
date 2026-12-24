import path from 'path'
import { fileURLToPath } from 'url'
import type {
  Event,
  WebContents,
  WebContentsWillFrameNavigateEventParams,
  WebContentsWillNavigateEventParams,
  WebContentsWillRedirectEventParams
} from 'electron'
import { openAllowedExternalUrl } from './external-urls'

export type NavigationScope =
  | { readonly kind: 'dev'; readonly origin: string }
  | { readonly kind: 'prod'; readonly rendererEntryPath: string }

function normalizeFsPath(fsPath: string, platform: NodeJS.Platform = process.platform): string {
  const resolved = path.resolve(fsPath)
  return platform === 'win32' ? resolved.toLowerCase() : resolved
}

export function isAllowedNavigationUrl(
  targetUrl: string,
  scope: NavigationScope,
  platform: NodeJS.Platform = process.platform
): boolean {
  let parsed: URL
  try {
    parsed = new URL(targetUrl)
  } catch {
    return false
  }

  if (scope.kind === 'dev') {
    return (
      (parsed.protocol === 'http:' || parsed.protocol === 'https:') &&
      parsed.origin === scope.origin
    )
  }

  if (parsed.protocol !== 'file:' || parsed.hostname !== '') {
    return false
  }

  try {
    const targetPath = fileURLToPath(parsed)
    return (
      normalizeFsPath(targetPath, platform) === normalizeFsPath(scope.rendererEntryPath, platform)
    )
  } catch {
    return false
  }
}

export type GuardedWebContents = Pick<WebContents, 'setWindowOpenHandler'> & {
  on(
    event: 'will-navigate',
    listener: (details: Event<WebContentsWillNavigateEventParams>) => void
  ): unknown
  on(
    event: 'will-frame-navigate',
    listener: (details: Event<WebContentsWillFrameNavigateEventParams>) => void
  ): unknown
  on(
    event: 'will-redirect',
    listener: (details: Event<WebContentsWillRedirectEventParams>) => void
  ): unknown
  on(event: 'will-attach-webview', listener: (event: Event) => void): unknown
}

export function applyNavigationGuards(
  webContents: GuardedWebContents,
  scope: NavigationScope,
  openExternal: (url: string) => Promise<void>
): void {
  webContents.setWindowOpenHandler(({ url }) => {
    void openAllowedExternalUrl(url, openExternal).catch(() => {})
    return { action: 'deny' }
  })

  webContents.on('will-attach-webview', (event) => {
    event.preventDefault()
  })

  // All in-window navigation is block-only; external links must use target="_blank" or window.open.
  const blockExternalNavigation = (details: Event<{ url: string }>): void => {
    if (!isAllowedNavigationUrl(details.url, scope)) {
      details.preventDefault()
    }
  }

  webContents.on('will-navigate', blockExternalNavigation)
  webContents.on('will-frame-navigate', blockExternalNavigation)
  webContents.on('will-redirect', blockExternalNavigation)
}
