# Setup — a React app with Tailwind 4

Use Vite with a router for a static app over an API. Use Next.js when the app
needs its own server for sign-in, secrets or first-load data. The rest of this
file holds for both. The `ui` skill owns what the pages show.

## Files

| File | Holds |
|---|---|
| `src/index.css` | every colour, type, radius and shadow role, in both themes |
| `src/lib/cn.ts` | `twMerge(clsx(inputs))`, the one class helper |
| `src/components/ui/` | one file per element of the closed set in `ui` → `visuals.md` |
| `src/components/layout/` | the shell, the page frame, the error boundary |
| `src/pages/` or `app/` | one file per route |
| `src/data/` | requests, their schemas and the query hooks |
| `src/fixtures/` | typed data for tests and for the fixture routes |

- ALWAYS take a dialog, select, menu or popover from a headless library such as
  Radix, styled with the roles. Help is a popover: a tooltip closes on touch and
  cannot hold a link. A button and a table are plain elements.
- ALWAYS give a component with several looks one `cva` table. Its default is the
  quiet look. Delete a variant with no caller.

## Roles once, utilities from them

```css
@import 'tailwindcss';

@theme {
  --color-*: initial;
  --text-*: initial;
  --radius-*: initial;
  --shadow-*: initial;
  --text-small: 0.8125rem;
  --text-body: 1rem;
  --text-title: 1.375rem;
  --text-main: 2rem;
  --radius-control: 6px;
}
@theme inline {
  --color-page: var(--page);
  --color-panel: var(--panel);
  --color-line: var(--line);
  --color-control: var(--control);
  --color-ink: var(--ink);
  --color-muted: var(--muted);
  --color-accent: var(--accent);
  --color-on-accent: var(--on-accent);
  --color-bad: var(--bad);
}
:root {
  color-scheme: light dark;
  --page: light-dark(#fff, #0d1117);
  --panel: light-dark(#f5f6f8, #161b22);
  --line: light-dark(#dfe3ea, #29313d);
  --control: light-dark(#7d8898, #697587);
  --ink: light-dark(#11161f, #edf2f7);
  --muted: light-dark(#525c6b, #b4bdcb);
  --accent: light-dark(#1d5fd6, #85b6ff);
  --on-accent: light-dark(#fff, #0d1117);
  --bad: light-dark(#a61b1b, #ffa3a3);
}
[data-theme='light'] { color-scheme: light; }
[data-theme='dark'] { color-scheme: dark; }
```

- ALWAYS keep the four `initial` lines: they remove Tailwind's own palette, sizes,
  radii and shadows, so `bg-red-500` or `rounded-lg` gives no style.
- ALWAYS write `bg-page text-ink border-line`. `ui` → `web.md` holds the theme rules,
  the switch between themes and the search that rejects a literal value.
- On Tailwind 3, ALWAYS put those scales directly under `theme` in
  `tailwind.config.ts`, NEVER under `theme.extend`, so they replace Tailwind's
  defaults.
- The device setting picks the theme. An app with a theme switch sets `data-theme` on
  the root from the saved choice, in a small script file in `head`. A file lets the
  security policy forbid inline scripts. Without a switch, leave out both rules.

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

- ALWAYS make every state visible for review: a route that wraps the real page in a
  query client seeded from `src/fixtures/`. NEVER list it in the navigation.
- A journey test runs against the app's own API, as `../software/testing.md` § Kinds
  says. Only an app without its own API answers the requests in the test.

## Hosting a static app

- ALWAYS rewrite the known routes to `index.html` and answer a missing asset with
  404. A host that answers every path with `index.html` and 200 can cache HTML
  under a script's URL, and the app stays blank.

[Theme variables](https://tailwindcss.com/docs/theme) ·
[Own theme only](https://tailwindcss.com/docs/theme#using-a-custom-theme) ·
[Query states](https://tanstack.com/query/latest/docs/framework/react/guides/queries) ·
[Radix](https://www.radix-ui.com/primitives/docs/overview/accessibility)
