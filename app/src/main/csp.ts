export interface CspOptions {
  readonly isDev: boolean
  readonly devOrigin?: string
  readonly forHttpHeader?: boolean
}

function getDevOrigins(devOrigin: string | undefined): {
  readonly httpOrigin: string
  readonly wsOrigin: string
} {
  if (!devOrigin) {
    throw new Error('devOrigin is required when building the dev Content-Security-Policy')
  }
  const parsed = new URL(devOrigin)
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error(`Unsupported dev server protocol: ${parsed.protocol}`)
  }
  const wsProtocol = parsed.protocol === 'https:' ? 'wss:' : 'ws:'
  return {
    httpOrigin: parsed.origin,
    wsOrigin: `${wsProtocol}//${parsed.host}`
  }
}

export function buildContentSecurityPolicy(options: CspOptions): string {
  const { isDev, devOrigin, forHttpHeader = true } = options

  // Exceptions from strict 'self':
  // - img-src allows data: (inline SVG/data icons, cover thumbnails) and blob: (image previews).
  // - media-src allows blob: (in-memory audio previews; T06.5 will add skald-media:).
  // Dev-only relaxations (never emitted in packaged/production builds):
  // - script-src adds 'unsafe-inline' for Vite's @vitejs/plugin-react Fast Refresh preamble.
  // - style-src adds 'unsafe-inline' for Vite CSS HMR style injection.
  // - connect-src adds the active Vite dev server HTTP/WebSocket origin for HMR.
  let scriptSrc = "script-src 'self'"
  let styleSrc = "style-src 'self'"
  let connectSrc = "connect-src 'self'"

  if (isDev) {
    const { httpOrigin, wsOrigin } = getDevOrigins(devOrigin)
    scriptSrc = "script-src 'self' 'unsafe-inline'"
    styleSrc = "style-src 'self' 'unsafe-inline'"
    connectSrc = `connect-src 'self' ${httpOrigin} ${wsOrigin}`
  }

  const directives = [
    "default-src 'self'",
    scriptSrc,
    styleSrc,
    "img-src 'self' data: blob:",
    "media-src 'self' blob:",
    "font-src 'self'",
    connectSrc,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'"
  ]

  // frame-ancestors is valid only in HTTP response headers, not <meta> tags.
  if (forHttpHeader) {
    directives.push("frame-ancestors 'none'")
  }

  return directives.join('; ')
}

export function applyCspHeader(
  responseHeaders: Record<string, string | string[]> | undefined,
  csp: string
): Record<string, string | string[]> {
  const updated: Record<string, string | string[]> = {}
  if (responseHeaders) {
    for (const [key, value] of Object.entries(responseHeaders)) {
      if (key.toLowerCase() !== 'content-security-policy') {
        updated[key] = value
      }
    }
  }
  updated['Content-Security-Policy'] = [csp]
  return updated
}
