---
name: tsx
description: Frontend React/Next.js. NOT for plain TypeScript without JSX (use ts).
when_to_use: "editing .tsx files or writing React components with JSX; web app security, CSP, response headers, Trusted Types, dangerouslySetInnerHTML, cookie flags, SES lockdown, harden, LavaMoat, supply chain"
---

# Frontend (React / Next.js)

ALWAYS Read `../software/code.md` before the first edit — it owns naming,
comments, design and the boring-code rules.
Requires `ts` skill for base TypeScript rules. Its Tooling section governs
here too: a new project runs on Bun with Biome, an existing one keeps its
tooling — scaffold with `bunx create-next-app@latest --biome`, never `npx`.

NEVER read `refine.md` before an edit — ALWAYS leave it to the `refine` skill,
whose React lens it is.

## Components
- One component per file, filename matches export
- Colocate with route (`app/dashboard/components/`), shared at root `components/`

## Props & State
- Props as `interface` above component, destructured in signature
- `useState` only for UI state (open/closed, selected tab)
- ALWAYS derive prop types from live (non-story/non-test/non-mock) call
  sites — that's the contract's source of truth, not what Storybook/tests
  find convenient
- NEVER keep a prop optional just to ease Storybook/test/mock setup — ALWAYS
  narrow the type and let the support code adapt to it
- NEVER guard an always-rendered affordance with `onX?.()` or `?? []`
  fallbacks for a value every live call site supplies — ALWAYS require it
- Nullable is not optional: prefer `x: T | null` over `x?: T | null` when
  every live call site passes the prop but the value can be empty

## Data & Forms
- Fetch in server components, pass down as props
- NEVER fetch in `useEffect` — use server components or React Query/SWR
- ALWAYS forms work without JS (progressive enhancement)

## Testing
- `../software/testing.md` § Kinds: a hook and the request layer have no
  vitest test, the play journeys drive them.

## Styling
- ALWAYS use theme variables, NEVER hardcoded colours — not HEX, not a Tailwind
  palette entry, not an arbitrary value: `bg-card text-foreground border-border`,
  never `bg-[#1C1C1C] text-gray-50 border-gray-800`
- Theme variables live in `globals.css` under `@theme` (Tailwind 4 has no
  `tailwind.config.ts`)
- When a colour looks wrong, ALWAYS fix the theme — NEVER reach for a hardcoded
  workaround at the call site

## Accessibility
- Semantic HTML (`button` not `div onClick`)
- NEVER suppress focus outlines without replacement

## Security

ALWAYS read `security.md` before work on auth, a session, a secret, response
headers, raw HTML, a dependency install, a third-party script, `postMessage`,
minifier options or plugin code, on a localhost prototype too: it holds the
rules, the header values and the lockdown script order.
