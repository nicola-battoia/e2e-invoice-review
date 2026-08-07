# Frontend agent instructions

Read [../AGENTS.md](../AGENTS.md) first. This file adds frontend-specific conventions.

## Stack and layout

- Vite with a plain React single-page application.
- Strict TypeScript, Tailwind CSS, native browser APIs, and `fetch`.
- pnpm with exact direct versions and dependency cooldown policy.

```text
frontend/src/
├── App.tsx              Session gate and review-workspace orchestration
├── main.tsx             Browser entry point
├── index.css            Tailwind import, tokens, and shared controls
├── components/          Login, upload, processing, review, history, and dialogs
└── lib/                 API client, environment, types, files, and form helpers
```

Do not introduce Next.js, SSR, server components, file-based routing, or a Node application server.

## Code style and behavior

- Keep TypeScript strict. Prefer `unknown` plus narrowing over `any`.
- Keep components focused and manually inspectable; one component per file is the default.
- Prefer React state/reducer primitives and derived values before adding a state library.
- Keep HTTP behind `src/lib/api.ts`; use native `fetch` with credentials.
- Keep API response shapes behind application types in `src/lib`.
- Keep session user, expiry, and CSRF values in memory only.
- Every mutation must use the current CSRF token; a later `401` returns the UI to the login gate.
- Use Tailwind classes and shared global styles rather than another styling system.
- Make loading, provider failures, validation issues, review state, and destructive actions visible.

## Configuration and security

- `src/lib/env.ts` is the only frontend environment boundary.
- Validate `VITE_API_BASE_URL` at application startup.
- Never read `import.meta.env` directly from components.
- Only `VITE_` values reach browser code; never put secrets or Microsoft tokens in frontend files or
  storage.

## Dependencies

- Use pnpm only; do not create npm or Yarn lockfiles.
- Never add a dependency without explicit repository-owner approval.
- Pin direct versions and commit `pnpm-lock.yaml` with an approved dependency change.
- Keep `savePrefix: ""`, `minimumReleaseAge: 10080`, and `minimumReleaseAgeStrict: true`.
- Install with `pnpm install --frozen-lockfile`.

## Verification

```bash
pnpm install --frozen-lockfile
pnpm exec tsc -b --pretty false
pnpm lint
pnpm build
```

Complete verification includes the relevant Microsoft login, upload, processing, review,
correction, decision, history, ownership, and logout flows. Focused automated tests may be added with
explicit framework and dependency approval.
