/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API?: 'http' | 'msw'
  readonly VITE_API_BASE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
