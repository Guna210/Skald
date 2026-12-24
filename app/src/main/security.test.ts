// @vitest-environment node
import path from 'path'
import { pathToFileURL } from 'url'
import react from '@vitejs/plugin-react'
import type {
  Event,
  HandlerDetails,
  WebContentsWillFrameNavigateEventParams,
  WebContentsWillNavigateEventParams,
  WebContentsWillRedirectEventParams
} from 'electron'
import { build, type Rollup } from 'vite'
import { describe, expect, it, vi } from 'vitest'
import { productionCspMetaPlugin } from '../../electron.vite.config'
import { applyCspHeader, buildContentSecurityPolicy } from './csp'
import {
  applyNavigationGuards,
  isAllowedNavigationUrl,
  type GuardedWebContents
} from './navigation'
import { applySessionPermissionHandlers, type PermissionSession } from './permissions'

describe('Content-Security-Policy', () => {
  it('builds a strict self policy in production with documented exceptions', () => {
    const headerCsp = buildContentSecurityPolicy({ isDev: false, forHttpHeader: true })
    expect(headerCsp).toContain("default-src 'self'")
    expect(headerCsp).toContain("script-src 'self'")
    expect(headerCsp).toContain("style-src 'self'")
    expect(headerCsp).toContain("img-src 'self' data: blob:")
    expect(headerCsp).toContain("media-src 'self' blob:")
    expect(headerCsp).toContain("connect-src 'self'")
    expect(headerCsp).toContain("object-src 'none'")
    expect(headerCsp).toContain("frame-ancestors 'none'")
    expect(headerCsp).not.toContain("'unsafe-inline'")
    expect(headerCsp).not.toContain("'unsafe-eval'")
    expect(headerCsp).not.toContain('ws:')

    const metaCsp = buildContentSecurityPolicy({ isDev: false, forHttpHeader: false })
    expect(metaCsp).not.toContain('frame-ancestors')
    expect(metaCsp).not.toMatch(/["<>]/)
  })

  it('prepends the strict CSP meta first in <head> before all scripts and stylesheets in Vite build output', async () => {
    const result = await build({
      configFile: false,
      logLevel: 'silent',
      root: path.resolve(__dirname, '../renderer'),
      resolve: {
        alias: {
          '@renderer': path.resolve(__dirname, '../renderer'),
          '@shared': path.resolve(__dirname, '../shared')
        }
      },
      plugins: [react(), productionCspMetaPlugin()],
      build: {
        write: false
      }
    })

    const outputs = Array.isArray(result) ? result : [result]
    let builtHtml: string | undefined
    for (const chunkOrAsset of outputs) {
      if ('output' in chunkOrAsset) {
        const htmlAsset = chunkOrAsset.output.find(
          (entry): entry is Rollup.OutputAsset =>
            entry.type === 'asset' && entry.fileName === 'index.html'
        )
        if (htmlAsset && typeof htmlAsset.source === 'string') {
          builtHtml = htmlAsset.source
          break
        }
      }
    }

    expect(builtHtml).toBeDefined()
    const html = builtHtml as string
    const headMatch = /<head>([\s\S]*?)<\/head>/i.exec(html)
    expect(headMatch).not.toBeNull()
    const head = headMatch![1]

    const expectedCsp = buildContentSecurityPolicy({ isDev: false, forHttpHeader: false })
    const cspMetaMatch =
      /<meta\s+http-equiv="Content-Security-Policy"\s+content="([^"]+)"\s*\/?>/i.exec(head)
    expect(cspMetaMatch).not.toBeNull()
    // Vite's HtmlTagDescriptor serializer escapes single quotes as &#39;; HTML5 decodes them before CSP parsing.
    const decodedCsp = cspMetaMatch![1]
      .replace(/&#39;/g, "'")
      .replace(/&quot;/g, '"')
      .replace(/&lt;/g, '<')
      .replace(/&gt;/g, '>')
      .replace(/&amp;/g, '&')
    expect(decodedCsp).toBe(expectedCsp)

    // Must be the very first element inside <head> (only whitespace precedes it).
    expect(head.slice(0, cspMetaMatch!.index).trim()).toBe('')

    // Bundled script and stylesheet tags must exist in <head> and appear after the CSP meta.
    const scriptMatches = [...head.matchAll(/<script\b/gi)]
    const linkMatches = [...head.matchAll(/<link\b/gi)]
    expect(scriptMatches.length).toBeGreaterThan(0)
    expect(linkMatches.length).toBeGreaterThan(0)
    for (const match of [...scriptMatches, ...linkMatches]) {
      expect(cspMetaMatch!.index).toBeLessThan(match.index)
    }

    // HTML5 requires <meta charset> within the first 1024 bytes of the document.
    const charsetMatch = /<meta\s+charset="UTF-8"\s*\/?>/i.exec(html)
    expect(charsetMatch).not.toBeNull()
    const charsetEndBytes = Buffer.byteLength(
      html.slice(0, charsetMatch!.index + charsetMatch![0].length),
      'utf8'
    )
    expect(charsetEndBytes).toBeLessThanOrEqual(1024)
  })

  it('scopes unsafe-inline and HMR websocket relaxations to dev only', () => {
    const devCsp = buildContentSecurityPolicy({
      isDev: true,
      devOrigin: 'http://localhost:5173/index.html',
      forHttpHeader: true
    })
    expect(devCsp).toContain("script-src 'self' 'unsafe-inline'")
    expect(devCsp).toContain("style-src 'self' 'unsafe-inline'")
    expect(devCsp).toContain("connect-src 'self' http://localhost:5173 ws://localhost:5173")

    expect(() => buildContentSecurityPolicy({ isDev: true })).toThrow()
    expect(() =>
      buildContentSecurityPolicy({ isDev: true, devOrigin: 'file:///tmp/index.html' })
    ).toThrow()
  })

  it('replaces any existing CSP header case-insensitively', () => {
    const updated = applyCspHeader(
      {
        'content-security-policy': ["default-src 'none'"],
        'X-Other': ['keep']
      },
      "default-src 'self'"
    )
    expect(updated).toEqual({
      'X-Other': ['keep'],
      'Content-Security-Policy': ["default-src 'self'"]
    })
  })
})

describe('navigation and new-window guards', () => {
  it('allows only the active dev server origin in dev mode', () => {
    const scope = { kind: 'dev', origin: 'http://localhost:5173' } as const
    expect(isAllowedNavigationUrl('http://localhost:5173/', scope)).toBe(true)
    expect(isAllowedNavigationUrl('http://localhost:5173/index.html#home', scope)).toBe(true)
    expect(isAllowedNavigationUrl('http://localhost:5174/', scope)).toBe(false)
    expect(isAllowedNavigationUrl('https://github.com/Guna210/Skald', scope)).toBe(false)
    expect(isAllowedNavigationUrl('file:///etc/passwd', scope)).toBe(false)
  })

  it('allows only the bundled renderer entry file in production', () => {
    const entryPath = path.resolve('/tmp/skald/out/renderer/index.html')
    const entryHref = pathToFileURL(entryPath).href
    const scope = { kind: 'prod', rendererEntryPath: entryPath } as const

    expect(isAllowedNavigationUrl(entryHref, scope)).toBe(true)
    expect(isAllowedNavigationUrl(`${entryHref}#chapter-1`, scope)).toBe(true)
    expect(
      isAllowedNavigationUrl(
        pathToFileURL(path.resolve('/tmp/skald/out/renderer/other.html')).href,
        scope
      )
    ).toBe(false)
    expect(isAllowedNavigationUrl('file://server/share/index.html', scope)).toBe(false)
    expect(isAllowedNavigationUrl('https://github.com/Guna210/Skald', scope)).toBe(false)
    expect(isAllowedNavigationUrl('data:text/html,hi', scope)).toBe(false)
  })

  it('blocks all in-window navigations (modeling Electron 45 ordering) and opens external URLs only via window.open', async () => {
    let windowOpenHandler: ((details: HandlerDetails) => { action: 'deny' | 'allow' }) | undefined
    const listeners: {
      'will-navigate'?: (details: Event<WebContentsWillNavigateEventParams>) => void
      'will-frame-navigate'?: (details: Event<WebContentsWillFrameNavigateEventParams>) => void
      'will-redirect'?: (details: Event<WebContentsWillRedirectEventParams>) => void
      'will-attach-webview'?: (event: Event) => void
    } = {}

    const fakeContents: GuardedWebContents = {
      setWindowOpenHandler(handler) {
        windowOpenHandler = handler as typeof windowOpenHandler
      },
      on(event, listener) {
        listeners[event] = listener as never
        return this
      }
    }

    const openExternal = vi.fn().mockResolvedValue(undefined)
    applyNavigationGuards(
      fakeContents,
      { kind: 'dev', origin: 'http://localhost:5173' },
      openExternal
    )

    // window.open / target="_blank": allowlisted https opens once (still returning deny).
    expect(
      windowOpenHandler?.({ url: 'https://github.com/Guna210/Skald' } as HandlerDetails)
    ).toEqual({ action: 'deny' })
    await vi.waitFor(() => {
      expect(openExternal).toHaveBeenCalledTimes(1)
    })
    expect(openExternal).toHaveBeenLastCalledWith('https://github.com/Guna210/Skald')
    openExternal.mockClear()

    // Non-allowlisted, http, and look-alike URLs return deny and never call openExternal.
    for (const badUrl of [
      'https://example.com',
      'http://github.com/Guna210/Skald',
      'https://github.com.evil.example/Skald',
      'https://evil-github.com/Skald',
      'https://github.com@evil.example'
    ]) {
      expect(windowOpenHandler?.({ url: badUrl } as HandlerDetails)).toEqual({ action: 'deny' })
    }
    await Promise.resolve()
    expect(openExternal).not.toHaveBeenCalled()

    // Electron 45 ordering: will-frame-navigate fires before will-navigate; preventing it
    // suppresses will-navigate for the main frame.
    const dispatchNavigation = (
      url: string,
      isMainFrame: boolean
    ): {
      framePrevented: boolean
      navFired: boolean
      navPrevented: boolean
    } => {
      let framePrevented = false
      listeners['will-frame-navigate']?.({
        url,
        isSameDocument: false,
        isMainFrame,
        frame: null,
        initiator: null,
        preventDefault: () => {
          framePrevented = true
        },
        get defaultPrevented() {
          return framePrevented
        }
      } as never)

      let navFired = false
      let navPrevented = false
      if (isMainFrame && !framePrevented) {
        navFired = true
        listeners['will-navigate']?.({
          url,
          isSameDocument: false,
          isMainFrame: true,
          frame: null,
          initiator: null,
          preventDefault: () => {
            navPrevented = true
          },
          get defaultPrevented() {
            return navPrevented
          }
        } as never)
      }
      return { framePrevented, navFired, navPrevented }
    }

    // In-scope main-frame navigation is allowed through both events without opening browser.
    expect(dispatchNavigation('http://localhost:5173/page', true)).toEqual({
      framePrevented: false,
      navFired: true,
      navPrevented: false
    })

    // External main-frame and subframe navigations are stopped at will-frame-navigate
    // (suppressing will-navigate) and never call openExternal.
    for (const url of ['https://github.com/Guna210/Skald', 'http://github.com/Guna210/Skald']) {
      for (const isMainFrame of [true, false]) {
        expect(dispatchNavigation(url, isMainFrame)).toEqual({
          framePrevented: true,
          navFired: false,
          navPrevented: false
        })
      }
    }

    // Even if will-navigate or will-redirect fires directly, external URLs are block-only.
    for (const eventName of ['will-navigate', 'will-redirect'] as const) {
      const ownPrevent = vi.fn()
      listeners[eventName]?.({
        url: 'http://localhost:5173/page',
        isSameDocument: false,
        isMainFrame: true,
        frame: null,
        initiator: null,
        preventDefault: ownPrevent,
        defaultPrevented: false
      } as never)
      expect(ownPrevent).not.toHaveBeenCalled()

      for (const url of ['https://github.com/Guna210/Skald', 'http://github.com/Guna210/Skald']) {
        const extPrevent = vi.fn()
        listeners[eventName]?.({
          url,
          isSameDocument: false,
          isMainFrame: true,
          frame: null,
          initiator: null,
          preventDefault: extPrevent,
          defaultPrevented: false
        } as never)
        expect(extPrevent).toHaveBeenCalledTimes(1)
      }
    }

    await Promise.resolve()
    expect(openExternal).not.toHaveBeenCalled()

    // will-attach-webview must unconditionally preventDefault().
    const webviewPrevent = vi.fn()
    expect(listeners['will-attach-webview']).toBeDefined()
    listeners['will-attach-webview']?.({ preventDefault: webviewPrevent } as never)
    expect(webviewPrevent).toHaveBeenCalledTimes(1)
  })
})

describe('session permission handlers', () => {
  it('denies all permission requests and permission checks by default', () => {
    const setPermissionRequestHandler = vi.fn<PermissionSession['setPermissionRequestHandler']>()
    const setPermissionCheckHandler = vi.fn<PermissionSession['setPermissionCheckHandler']>()

    const fakeSession: PermissionSession = {
      setPermissionRequestHandler,
      setPermissionCheckHandler
    }

    applySessionPermissionHandlers(fakeSession)

    expect(setPermissionRequestHandler).toHaveBeenCalledTimes(1)
    expect(setPermissionCheckHandler).toHaveBeenCalledTimes(1)

    const requestHandler = setPermissionRequestHandler.mock.calls[0]?.[0]
    const checkHandler = setPermissionCheckHandler.mock.calls[0]?.[0]
    expect(requestHandler).toBeTypeOf('function')
    expect(checkHandler).toBeTypeOf('function')

    const permissions = [
      'media',
      'geolocation',
      'notifications',
      'clipboard-read',
      'openExternal'
    ] as const

    for (const permission of permissions) {
      const callback = vi.fn()
      requestHandler?.({} as never, permission, callback, {} as never)
      expect(callback).toHaveBeenCalledTimes(1)
      expect(callback).toHaveBeenCalledWith(false)

      expect(checkHandler?.(null, permission, 'https://example.com', {} as never)).toBe(false)
    }
  })
})
