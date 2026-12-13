# Apex Frontend

Minimal React client built with Vite, TypeScript, and Tailwind CSS v4.

## Stack

- **Core:** React 19, Vite 8, TypeScript
- **Styling:** Tailwind CSS v4 (`@tailwindcss/vite`, configured in `src/global.css`)
- **Routing & data (installed):** React Router, TanStack Query
- **Lint & tests:** oxlint, Vitest, Testing Library

## Getting Started

With Node.js and `pnpm` installed, run from `frontend/`:

```bash
pnpm install
pnpm dev
```

## Scripts

| Command | Description |
|---------|-------------|
| `pnpm dev` | Start the Vite dev server |
| `pnpm build` | Type-check (`tsc -b`) and build for production |
| `pnpm lint` | Run `oxlint` |
| `pnpm preview` | Preview the production build locally |

## Structure

```text
frontend/
├── index.html
├── vite.config.ts
└── src/
    ├── App.tsx
    ├── global.css
    └── main.tsx
```
