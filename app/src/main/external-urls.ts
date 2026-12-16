export const ALLOWED_EXTERNAL_HOSTS: ReadonlySet<string> = new Set(['github.com'])

export function parseAllowedExternalUrl(rawUrl: string): URL | null {
  let parsed: URL
  try {
    parsed = new URL(rawUrl)
  } catch {
    return null
  }

  if (parsed.protocol !== 'https:') {
    return null
  }

  if (parsed.username !== '' || parsed.password !== '') {
    return null
  }

  // Node leaves port empty for default :443 on https:, rejecting non-standard ports.
  if (parsed.port !== '') {
    return null
  }

  if (!ALLOWED_EXTERNAL_HOSTS.has(parsed.hostname.toLowerCase())) {
    return null
  }

  return parsed
}

export function isAllowedExternalUrl(rawUrl: string): boolean {
  return parseAllowedExternalUrl(rawUrl) !== null
}

export async function openAllowedExternalUrl(
  rawUrl: string,
  openExternal: (url: string) => Promise<void>
): Promise<boolean> {
  const parsed = parseAllowedExternalUrl(rawUrl)
  if (!parsed) {
    return false
  }
  await openExternal(parsed.toString())
  return true
}
