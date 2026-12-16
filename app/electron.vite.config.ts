import { resolve } from 'path'
import { defineConfig } from 'electron-vite'
import type { Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import { buildContentSecurityPolicy } from './src/main/csp'

// Production builds inject a strict <meta> CSP fallback without frame-ancestors
// (which Chromium ignores with a console warning inside <meta>). Dev builds rely on
// the session.webRequest header in main so Vite HMR / React Fast Refresh remain dev-only.
export function productionCspMetaPlugin(): Plugin {
  return {
    name: 'skald-production-csp-meta',
    apply: 'build',
    transformIndexHtml: {
      order: 'post',
      handler() {
        const csp = buildContentSecurityPolicy({ isDev: false, forHttpHeader: false })
        return [
          {
            tag: 'meta',
            attrs: {
              'http-equiv': 'Content-Security-Policy',
              content: csp
            },
            injectTo: 'head-prepend'
          }
        ]
      }
    }
  }
}

const sharedAlias = resolve(__dirname, 'src/shared')

export default defineConfig({
  main: {
    resolve: {
      alias: {
        '@shared': sharedAlias
      }
    }
  },
  preload: {
    resolve: {
      alias: {
        '@shared': sharedAlias
      }
    }
  },
  renderer: {
    resolve: {
      alias: {
        '@renderer': resolve(__dirname, 'src/renderer'),
        '@shared': sharedAlias
      }
    },
    plugins: [react(), productionCspMetaPlugin()]
  }
})
