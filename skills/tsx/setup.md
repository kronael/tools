# Setup — a React app with Tailwind 4

Use Vite with a router for a static app over an API. Use Next.js when the app
needs its own server for sign-in, secrets or first-load data. The rest of this
file holds for both. The `ui` skill owns what the pages show.

## Files

| File | Holds |
|---|---|
| `src/index.css` | every colour, type, radius and shadow role, in both themes |
| `src/lib/cn.ts` | `twMerge(clsx(inputs))`, the one class helper |
| `src/components/ui/` | one file per element of the closed set (`ui` → `visuals.md`) |
| `src/components/layout/` | the shell, the page frame, the error boundary |
| `src/pages/` or `app/` | one file per route |
| `src/data/` | requests, their schemas and the query hooks |
| `src/fixtures/` | typed data for tests and for the fixture routes |

- ALWAYS take a dialog, select, menu or tooltip with focus rules from a headless
  library such as Radix, styled with the roles. A button, a table and a badge
  are plain elements. ALWAYS use one icon package.
- ALWAYS give a component with several looks one `cva` table. Its default is the
  quiet look. Delete a variant with no caller.

## Roles once, utilities from them

```css
@import 'tailwindcss';
@custom-variant dark (&:where(.dark, .dark *));

@theme inline {
  --color-page: var(--page);
  --color-ink: var(--ink);
  --color-muted: var(--muted);
  --color-line: var(--line);
  --color-accent: var(--accent);
}
@theme {
  --text-small: 0.8125rem;
  --radius-control: 6px;
}
:root { color-scheme: light; --page: #fff; --ink: #11161f; --muted: #525c6b; --line: #dfe3ea; --accent: #1d5fd6; }
.dark { color-scheme: dark; --page: #0d1117; --ink: #edf2f7; --muted: #96a1b2; --line: #29313d; --accent: #68a3ff; }
```

- ALWAYS write `bg-page text-ink border-line`. A component needs no `dark:` class,
  because `.dark` rebinds the variables. `ui` → `web.md` holds the theme rules and
  the search that rejects a literal value.
- On Tailwind 3, ALWAYS map the same variables in `theme.extend` of
  `tailwind.config.ts`.
- ALWAYS set the theme before the first paint: a small script file in `head`
  reads the saved choice, then the device setting, and toggles `.dark`. A file
  lets the security policy forbid inline scripts.

## One frame for every page

- ALWAYS render each page through one frame component. It shows the title, the
  age of the data, the first load and the failure, so no page forgets one.
- ALWAYS render the page while data exists. After a failed refetch React Query
  keeps the last data, so `isRefetchError` adds a line and NEVER replaces the page.
  Only a first load that failed shows the error page.
- ALWAYS set the query defaults once. Data that changes every few minutes or
  slower needs a `staleTime` of minutes, `retry: 1` and no refetch on focus.
- ALWAYS put one error boundary around the routes, keyed on the path, so that
  navigation clears it. The shell and its navigation stay outside it.

## Fixture routes and tests

- ALWAYS make every state reachable without the live API: a route that wraps the
  real page in a query client seeded from `src/fixtures/`, or a browser test that
  answers each request itself. NEVER list a fixture route in the navigation.
- ALWAYS run the browser tests against the production build, not the dev server.

## Hosting a static app

- ALWAYS rewrite the known routes to `index.html` and answer a missing asset with
  404. A host that answers every path with `index.html` and 200 can cache HTML
  under a script's URL, and the app stays blank.

[Theme variables](https://tailwindcss.com/docs/theme) ·
[Dark mode](https://tailwindcss.com/docs/dark-mode) ·
[Query states](https://tanstack.com/query/latest/docs/framework/react/guides/queries) ·
[Radix](https://www.radix-ui.com/primitives/docs/overview/accessibility)
