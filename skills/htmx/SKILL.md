---
name: htmx
description: Server-rendered HTML with htmx attributes — .html templates with hx-* or htmx in deps. NOT for React/JSX (use tsx) or plain TypeScript (use ts).
when_to_use: "htmx, hx-get, hx-post, hx-swap, hx-target, server-rendered HTML, HTML over the wire, partial templates, htmx app setup, failed refresh, Pico.css"
user-invocable: false
---

# htmx (server-rendered HTML)

ALWAYS Read `../software/code.md` before the first edit — it owns naming,
comments, design and the boring-code rules.

State lives on the server; DOM is a projection. For React, use `tsx`.

## Stack
- For a new app or page shell, ALWAYS read `setup.md`: files, page or fragment from one URL, failed refresh, tests
- ALWAYS no client build step — `<script src="/static/htmx.min.js">` from the repository, nothing to bundle
- Server: any language (Go/Python/Rust/Bun/etc.); template engine renders HTML fragments
- CSS: plain CSS or Pico.css from the repository — no PostCSS pipeline by default
- NEVER reach for vite/webpack/JSX — if you find yourself wanting them, you're building React, use `tsx`

## Server
- ALWAYS detect `HX-Request: true` header — fragment if present, full page otherwise (every endpoint works as nav fallback)

## DOM & swapping
- Swapped fragments are auto-processed for `hx-*`; no rebinding needed
- `hx-preserve="true"` keeps an element across swaps (open details panel)

## Forms
- `hx-post` sends `application/x-www-form-urlencoded` (or multipart) — NEVER JSON
- ALWAYS `hx-disabled-elt="this"` (or selector) to disable submit while in flight

## Progressive enhancement
- Every interactive element falls back to nav if JS disabled — `<a href>` or `<form action method>`; htmx hijacks when available
- `hx-boost="true"` on parent makes child `<a>`/`<form>` use AJAX swaps with `hx-push-url`

## Accessibility
- ALWAYS announce a result count or an error in an element with `role="status"`. NEVER put `aria-live` on a swapped table: a screen reader then reads every row
- `hx-confirm` uses native `confirm()` (accessible); custom dialogs use `<dialog>` opened via `HX-Trigger`

## Performance
- Cache fragment GETs with normal HTTP cache headers — htmx respects them
- Lazy-load: `hx-trigger="revealed"`; polling: `hx-trigger="every 10s"` (prefer SSE/WebSocket for real-time)

## Web UI
ALWAYS load the `ui` skill before building or changing a screen: it owns
journeys, screens, visual elements, help and the manual, and themes in `web.md`.
