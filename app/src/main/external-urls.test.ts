// @vitest-environment node
import { describe, expect, it, vi } from 'vitest'
import {
  ALLOWED_EXTERNAL_HOSTS,
  isAllowedExternalUrl,
  openAllowedExternalUrl,
  parseAllowedExternalUrl
} from './external-urls'

describe('external URL allowlist', () => {
  it('starts with github.com', () => {
    expect(ALLOWED_EXTERNAL_HOSTS.has('github.com')).toBe(true)
  })

  it('allows https URLs for allowlisted hosts', () => {
    expect(isAllowedExternalUrl('https://github.com')).toBe(true)
    expect(isAllowedExternalUrl('https://github.com/Guna210/Skald')).toBe(true)
    expect(isAllowedExternalUrl('https://GITHUB.COM/Guna210/Skald')).toBe(true)
    expect(isAllowedExternalUrl('https://github.com:443/Guna210/Skald')).toBe(true)
    expect(parseAllowedExternalUrl('https://github.com/Guna210/Skald')?.hostname).toBe('github.com')
  })

  it.each([
    'http://github.com/Guna210/Skald',
    'HTTP://github.com/x',
    'https://example.com',
    'https://github.com./x',
    'https://github.com.evil.example/Skald',
    'https://evil-github.com/Skald',
    'https://notgithub.com/Skald',
    'https://sub.github.com/Skald',
    'https://user:pass@github.com/Skald',
    'https://github.com@evil.example',
    'https://github.com:8443/Skald',
    'file:///etc/passwd',
    'javascript:alert(1)',
    'data:text/html,hi',
    'not a url'
  ])('rejects disallowed URL: %s', (candidate) => {
    expect(isAllowedExternalUrl(candidate)).toBe(false)
    expect(parseAllowedExternalUrl(candidate)).toBeNull()
  })

  it('calls openExternal only for allowlisted URLs', async () => {
    const openExternal = vi.fn().mockResolvedValue(undefined)

    expect(await openAllowedExternalUrl('https://github.com/Guna210/Skald', openExternal)).toBe(
      true
    )
    expect(openExternal).toHaveBeenCalledTimes(1)
    expect(openExternal).toHaveBeenCalledWith('https://github.com/Guna210/Skald')

    openExternal.mockClear()
    expect(
      await openAllowedExternalUrl('https://github.com.evil.example/Skald', openExternal)
    ).toBe(false)
    expect(await openAllowedExternalUrl('http://github.com/Guna210/Skald', openExternal)).toBe(
      false
    )
    expect(openExternal).not.toHaveBeenCalled()
  })
})
