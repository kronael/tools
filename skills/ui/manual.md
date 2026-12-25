# The manual inside the app

ALWAYS give an app a manual when its screens use a term, a sign or a computed
number that a new user cannot explain. It is a page inside the app. A small app
has one page. A larger one has a page per topic, each with its own URL.

- ALWAYS use this order:
  1. what the app does, and what it never does for the user;
  2. the main task as numbered steps, with the names on the buttons;
  3. one section per column, label and card, in screen order;
  4. every sign with its meaning;
  5. how old each kind of data can be, and where the raw data is.
- ALWAYS title a section with the exact label on the screen, an exception to
  the heading rule of `writing`: the user searches for the word they saw.
- For a computed number, ALWAYS say in plain words what goes in, what stays out,
  which part is an estimate and why it can be missing.
- ALWAYS explain at three depths. The help beside a label holds one or two
  sentences. Its link opens the manual at that section. The manual links to the
  full specification when one exists.
- ALWAYS use one help element in the whole app, opened from the label or from a
  small mark beside a label that is itself a control. It opens by pointer, keyboard and
  touch. Help that holds a link stays open until the user closes it.
- ALWAYS give each section a short fixed `id`. Column heads and help link to it.
- ALWAYS print constants, thresholds and signs from the code and configuration
  that the app runs. A feature that is off has no section.
- NEVER put a source file, a function or a code identifier in the manual.
  ALWAYS use the words on the screen. A section on the app's API is the
  exception.

[Help](https://www.nngroup.com/articles/help-and-documentation/) ·
[Same place on every page](https://www.w3.org/WAI/WCAG22/Understanding/consistent-help.html) ·
[Hover and focus](https://www.w3.org/WAI/WCAG22/Understanding/content-on-hover-or-focus.html) ·
[Help that holds a link](https://www.carbondesignsystem.com/building-blocks/core/components/toggletip/guidelines) ·
[Reference pages](https://diataxis.fr/reference/)
