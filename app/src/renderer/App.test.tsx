import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '@renderer/App'
import type { SkaldApi } from '@shared/skald-api'

describe('App', () => {
  afterEach(() => {
    delete window.skald
  })

  it('renders Skald and the app version from preload', async () => {
    const mockApi: SkaldApi = {
      getAppVersion: vi.fn().mockResolvedValue('0.1.0')
    }
    window.skald = mockApi

    render(<App />)

    expect(screen.getByRole('heading', { name: 'Skald' })).toBeInTheDocument()
    expect(await screen.findByText('Version 0.1.0')).toBeInTheDocument()
  })
})
