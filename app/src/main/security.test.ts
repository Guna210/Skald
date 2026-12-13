// @vitest-environment node
import path from 'path'
import { pathToFileURL } from 'url'
import type { Event, HandlerDetails, WebContentsWillNavigateEventParams } from 'electron'
import { describe, expect, it, vi } from 'vitest'
import { applyCspHeader, buildContentSecurityPolicy } from './csp'
import {
  applyNavigationGuards,
  isAllowedNavigationUrl,
  type GuardedWebContents
} from './navigation'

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

  it('denies all new windows and prevents external navigation while opening allowlisted links', async () => {
    let windowOpenHandler: ((details: HandlerDetails) => { action: 'deny' | 'allow' }) | undefined
    let willNavigateHandler:
      ((details: Event<WebContentsWillNavigateEventParams>) => void) | undefined

    const fakeContents: GuardedWebContents = {
      setWindowOpenHandler(handler) {
        windowOpenHandler = handler as typeof windowOpenHandler
      },
      on(_event, listener) {
        willNavigateHandler = listener
        return this
      }
    }

    const openExternal = vi.fn().mockResolvedValue(undefined)
    applyNavigationGuards(
      fakeContents,
      { kind: 'dev', origin: 'http://localhost:5173' },
      openExternal
    )

    expect(
      windowOpenHandler?.({ url: 'https://github.com/Guna210/Skald' } as HandlerDetails)
    ).toEqual({ action: 'deny' })
    expect(
      windowOpenHandler?.({ url: 'https://github.com.evil.example' } as HandlerDetails)
    ).toEqual({ action: 'deny' })

    const ownPrevent = vi.fn()
    willNavigateHandler?.({
      url: 'http://localhost:5173/page',
      isSameDocument: false,
      isMainFrame: true,
      frame: null,
      initiator: null,
      preventDefault: ownPrevent,
      defaultPrevented: false
    } as unknown as Event<WebContentsWillNavigateEventParams>)
    expect(ownPrevent).not.toHaveBeenCalled()

    const allowedExtPrevent = vi.fn()
    willNavigateHandler?.({
      url: 'https://github.com/Guna210/Skald',
      isSameDocument: false,
      isMainFrame: true,
      frame: null,
      initiator: null,
      preventDefault: allowedExtPrevent,
      defaultPrevented: false
    } as unknown as Event<WebContentsWillNavigateEventParams>)
    expect(allowedExtPrevent).toHaveBeenCalledTimes(1)

    const blockedExtPrevent = vi.fn()
    willNavigateHandler?.({
      url: 'http://github.com/Guna210/Skald',
      isSameDocument: false,
      isMainFrame: true,
      frame: null,
      initiator: null,
      preventDefault: blockedExtPrevent,
      defaultPrevented: false
    } as unknown as Event<WebContentsWillNavigateEventParams>)
    expect(blockedExtPrevent).toHaveBeenCalledTimes(1)

    await vi.waitFor(() => {
      expect(openExternal).toHaveBeenCalledTimes(2)
    })
    expect(openExternal).toHaveBeenNthCalledWith(1, 'https://github.com/Guna210/Skald')
    expect(openExternal).toHaveBeenNthCalledWith(2, 'https://github.com/Guna210/Skald')
  })
})
