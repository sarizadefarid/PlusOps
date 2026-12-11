export type TokenPair = { access: string; refresh: string }
export interface TokenStore { read(): TokenPair | null; write(tokens: TokenPair): void; clear(): void }

// Implement with HttpOnly cookies when the backend contract is established; avoid browser localStorage for production tokens.
export const tokenStore: TokenStore = {
  read: () => null,
  write: () => undefined,
  clear: () => undefined,
}
