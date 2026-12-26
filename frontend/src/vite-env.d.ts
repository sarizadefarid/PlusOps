/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** API root, e.g. "/api" (default, same-origin) or "https://plusops.example.com/api". */
  readonly VITE_API_BASE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
