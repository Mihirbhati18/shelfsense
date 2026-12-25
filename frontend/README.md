# ShelfSense web app

The phone app for shopkeepers: a progressive web app (installable from the browser) in the "Signboard" design direction (see `docs/decisions.md`, D-017).

## Run

```bash
npm install
VITE_API_URL=http://localhost:8000 npm run dev   # the API must allow this origin (SHELFSENSE_CORS_ORIGINS)
```

## Check

```bash
npm run lint
npm run typecheck
npm test
npm run build
```

## Structure

| Path | What it holds |
| --- | --- |
| `src/styles/tokens.css` | Colours, type scale, borders, shadows, spacing |
| `src/components/` | Button, Level badge, Stepper, tab bar, and the surfaces: header, panel, order slip, glass, empty state |
| `src/screens/` | Today, Scan, Review (with Teach, opened from a packet), Orders, Stock and Shop (setup, distributors, CSV import) |
| `src/api/client.ts` | Typed client for the REST API |
