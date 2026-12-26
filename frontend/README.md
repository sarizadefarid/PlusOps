# PlusOps frontend

Standalone React + TypeScript application for the PlusOps observability product. It is intentionally separate from the Django backend and is prepared to integrate through `VITE_API_BASE_URL`.

## Development

```sh
npm install
npm run dev
```

Authentication talks to the real Django API. The browser calls `/api/...` on the Vite dev server, which proxies to `DEV_API_PROXY_TARGET` (default `http://localhost:8000`), so no CORS is needed. See `.env.example`. In deployment, serve the frontend on the same origin as the API with `/api` routed to Django; the backend has no CORS configuration. Every screen uses live data from the API; there is no mock or preview data.

### Auth token lifecycle

- Login stores the access token in memory and the refresh token in `localStorage` (`src/services/api/token-store.ts`). The backend returns tokens in the response body and sets no cookies, so HttpOnly cookies need backend support first.
- `apiRequest` attaches the access token, refreshes it shortly before expiry or after a 401, and retries once. Refreshes are single-flight and serialized across tabs (Web Locks) because refresh tokens rotate and are blacklisted after use.
- If the refresh token is rejected, the session is cleared and protected routes redirect to `/login` with a "session ended" notice. Signing out in one tab signs out the others; signing in as another user in one tab reloads the other tabs as that user.
- If the server cannot be reached while a stored session is restored, the app offers a retry instead of signing the user out.
- Requests time out after 30 seconds, and a successful response that is not JSON is treated as an error, never as success.

### Permissions in the UI

`useWorkspaceAccess().can()` reads the caller's effective permissions from `GET /v1/workspaces/{id}/access/` and fails closed while they are unknown. It only decides which controls are shown or enabled: the backend checks every request.

## Architecture

- `src/app`: app entry and application composition
- `src/components/ui`: shared, accessible UI primitives
- `src/features`: feature areas added in subsequent phases
- `src/services`: API client and adapters added in the integration phase
- `src/lib`: shared utilities
- `src/styles`: design tokens and global styles
