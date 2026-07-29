import { execSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

/** Versionsstämpel: byggnumret räknas upp automatiskt av git-historiken. */
function buildInfo() {
  const git = (cmd: string) => {
    try {
      return execSync(cmd, { stdio: ['ignore', 'pipe', 'ignore'] }).toString().trim()
    } catch {
      return '' // inget git (t.ex. nedladdad zip) — då identifieras bygget av tiden
    }
  }
  const pkg = JSON.parse(
    readFileSync(fileURLToPath(new URL('./package.json', import.meta.url)), 'utf8'),
  )
  const count = git('git rev-list --count HEAD')
  return {
    version: pkg.version as string,
    build: count ? Number(count) : 0,
    commit: git('git rev-parse --short HEAD') || 'okänd',
    dirty: git('git status --porcelain') !== '',
    built_at: new Date().toISOString(),
  }
}

const info = buildInfo()

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    {
      // Samma stämpel skrivs till dist/ så att backend kan svara på vad som
      // faktiskt är byggt — och jämföras med vad webbläsaren faktiskt kör.
      name: 'kassaboken-build-info',
      generateBundle() {
        this.emitFile({
          type: 'asset',
          fileName: 'build-info.json',
          source: JSON.stringify(info, null, 2),
        })
      },
    },
  ],
  define: {
    __BUILD_INFO__: JSON.stringify(info),
  },
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8014',
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          echarts: ['echarts'],
          vendor: ['react', 'react-dom', 'react-router-dom', '@tanstack/react-query'],
        },
      },
    },
  },
})
