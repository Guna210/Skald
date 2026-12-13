/// <reference types="vite/client" />

import type { SkaldApi } from '@shared/skald-api'

declare global {
  interface Window {
    skald?: SkaldApi
  }
}
