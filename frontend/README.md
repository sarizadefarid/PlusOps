# PlusOps frontend

Standalone React + TypeScript application for the PlusOps observability product. It is intentionally separate from the Django backend and is prepared to integrate through `VITE_API_BASE_URL`.

## Development

```sh
npm install
npm run dev
```

Set `VITE_API_BASE_URL` in `.env.local` when wiring the DRF API. The initial dashboard uses illustrative preview values; they are not production telemetry.

## Architecture

- `src/app`: app entry and application composition
- `src/components/ui`: shared, accessible UI primitives
- `src/features`: feature areas added in subsequent phases
- `src/services`: API client and adapters added in the integration phase
- `src/lib`: shared utilities
- `src/styles`: design tokens and global styles
