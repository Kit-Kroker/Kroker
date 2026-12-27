# SDLC Factory Console — frontend (P7 v14)

Vue 3 SPA for the Kroker P7 Console (`027-p7-console`), built over `@kroker/ui`
and generated OpenAPI clients (`openapi-fetch` + `openapi-typescript`).

## Run

```bash
npm install
npm run dev        # Vite dev server (http://localhost:5173)
VITE_API=msw npm run dev   # Run backed by generated MSW handlers from api-v1.0.0
```

## Scripts

| Script               | Purpose                               |
| -------------------- | ------------------------------------- |
| `npm run dev`        | Vite dev server                       |
| `npm run build`      | `vue-tsc --noEmit` + production build |
| `npm run preview`    | serve the production build            |
| `npm run test`       | Vitest (single run)                   |
| `npm run test:watch` | Vitest watch                          |
| `npm run typecheck`  | `vue-tsc --noEmit`                    |

## Data source

The UI talks only through `src/api/clients.ts` (`controlPlane` and `dataPlane`),
backed by generated schemas and MSW handlers under `src/api/generated/`:

- `http` (default) — live control-plane and data-plane APIs.
- `VITE_API=msw` — MSW browser service worker (`src/api/msw.browser.ts`)
  generated from `api-v1.0.0` OpenAPI specs.
