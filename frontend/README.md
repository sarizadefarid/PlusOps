# PlusOps frontend

Standalone React + TypeScript application for the PlusOps observability product. It is intentionally separate from the Django backend and is prepared to integrate through `VITE_API_BASE_URL`.

## Development

```sh
npm install
npm run dev
```

Authentication talks to the real Django API. The browser calls `/api/...` on the Vite dev server, which proxies to `DEV_API_PROXY_TARGET` (default `http://localhost:8000`), so no CORS is needed. See `.env.example`. In deployment, serve the frontend on the same origin as the API with `/api` routed to Django; the backend has no CORS configuration. The dashboard, projects, issues, events and alerts still use illustrative preview data.

### Auth token lifecycle

- Login stores the access token in memory and the refresh token in `localStorage` (`src/services/api/token-store.ts`). The backend returns tokens in the response body and sets no cookies, so HttpOnly cookies need backend support first.
- `apiRequest` attaches the access token, refreshes it shortly before expiry or after a 401, and retries once. Refreshes are single-flight and serialized across tabs (Web Locks) because refresh tokens rotate and are blacklisted after use.
- If the refresh token is rejected, the session is cleared and protected routes redirect to `/login`. Signing out in one tab signs out the others.

## Architecture

- `src/app`: app entry and application composition
- `src/components/ui`: shared, accessible UI primitives
- `src/features`: feature areas added in subsequent phases
- `src/services`: API client and adapters added in the integration phase
- `src/lib`: shared utilities
- `src/styles`: design tokens and global styles
