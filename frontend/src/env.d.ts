/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** 可选：后端启用 APP_API_KEY 时，前端请求携带的 X-API-Key（写在 frontend/.env.local，不提交） */
  readonly VITE_API_KEY?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
