# UI in a browser

`SKILL.md` and `visuals.md` hold the rules for every app. A browser adds these.

## Semantics, addresses and history

- In the menu, ALWAYS use links in `nav` and mark the current page with
  `aria-current="page"`. For a collapsible list, ALWAYS use a button with
  `aria-expanded`. ALWAYS keep visible links in the Tab order. Escape closes
  a dropdown and returns focus to its button. NEVER use `role="menu"` for
  ordinary navigation. ALWAYS keep the native list and link semantics.
- ALWAYS put shareable context in the URL, the filters included. A direct visit, a
  reload, Back and Forward open the same view with its controls filled in.

[Disclosure navigation](https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/examples/disclosure-navigation/) ·
[History](https://developer.mozilla.org/en-US/docs/Web/API/History_API/Working_with_the_History_API)

## Phone widths

- When space runs out, ALWAYS wrap controls before moving secondary details
  into a view the user can open. ALWAYS keep row names, key values and actions
  together. Text records can stack under their labels.
- When comparison needs aligned columns, ALWAYS keep the table. ALWAYS allow
  cell text to wrap and keep horizontal scrolling inside a focusable wrapper.
- A field uses at least 16px text on a phone, so that the browser does not zoom,
  and a control is about 44px high.

[Tables](https://designsystem.digital.gov/components/table/) ·
[Reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html)

## Semantic themes

- ALWAYS map the project's existing colours to shared roles by use.
  ALWAYS preserve the palette unless the task changes it.
  ALWAYS pair surfaces with foregrounds and name border, focus and status
  roles. ALWAYS use the shared type, spacing and radius scales.
- ALWAYS load one set of roles on every page, the sign-in, error and
  server-rendered pages included. NEVER copy the values into a second stylesheet.
- ALWAYS use the roles in components, templates, scoped CSS and charts.
  NEVER patch a colour with a literal, a palette utility or a `dark:` class. ALWAYS fix the shared role or select the correct one.
- For light and dark modes, ALWAYS rebind the same CSS variables on the root.
  For a new app, ALWAYS support both unless the brief fixes one mode.
  For an existing app, ALWAYS keep its modes unless asked to change them.
  ALWAYS match `color-scheme` to the active mode for native controls.
  In a dual-mode app, ALWAYS follow `prefers-color-scheme` by default.
- The device setting is enough for most apps. When users need a choice, ALWAYS make
  it one quiet button in the shell or an entry in the settings. NEVER show all
  its options in the shell.
- When users can choose, ALWAYS apply the saved choice before first paint.
  ALWAYS use one root selector and one preference store. An explicit choice
  overrides device changes. Selecting System clears that override.
- In Tailwind 4, ALWAYS declare utility tokens in a top-level `@theme`.
  ALWAYS use `@theme inline` for aliases such as `--color-card: var(--card)`.
  This exposes `bg-card` while the root supplies `--card`. If the app uses
  manual selection and `dark:`, ALWAYS align `@custom-variant dark` with
  the same selector.

[Design tokens](https://designsystem.digital.gov/design-tokens/) ·
[Surface pairs](https://ui.shadcn.com/docs/theming) ·
[Tailwind theme](https://tailwindcss.com/docs/theme) ·
[Dark mode](https://tailwindcss.com/docs/dark-mode) ·
[Device preference](https://web.dev/articles/prefers-color-scheme) ·
[Native controls](https://tailwindcss.com/docs/color-scheme)

## Pin the set in a check

A written limit drifts without a check. ALWAYS add one search to the app's lint
target that fails on a colour, text size, radius or shadow outside the file that
defines the roles. `tsx` → `setup.md` removes Tailwind's own palette, so the search
looks for literal values:

```bash
! grep -rniE '\b(bg|text|border|ring|fill|stroke|rounded|shadow)(-[a-z]+)*-\[|\b(rgb|hsl|oklch)a?\(|(color|background|fill|stroke|border)[a-z]*=?["'"'"': {]+#[0-9a-f]{3,8}' src --include='*.ts' --include='*.tsx'
```

For plain CSS, ALWAYS search the templates and every rule below the roles in the
same way. In an app that already breaks the limits, ALWAYS compare the number of
matches with a stored maximum, and lower the maximum with each cleanup.
