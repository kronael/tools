# Design Eval

Judge a UI's DESIGN CRAFT the way a design-system owner reviews a screen —
evidence-based, not taste. Read `design/rubric.md` for the ten dimensions + the
verdict template; `design/dogfood-glass.md` (a GPU renderer) and
`design/dogfood-term.md` (a TUI) are two finished reports in that shape. Grounded in the methodology in the `go` skill's `gl/design-systems-research.md`
(Material 3 / Fluent / Carbon / DTCG tokens, WCAG + APCA, Cleveland-McGill,
Okabe-Ito) and NN/g's heuristics.

## Dispatch

- **Design review** (default): score the UI against the rubric's ten dimensions;
  produce ranked findings + a per-dimension verdict.
- **Design-system audit** (on request): deeper — the token structure, the full
  contrast matrix (WCAG + APCA over every ink×bg pair), consistency across screens.
- For interactive web pages, ALWAYS apply `design/web.md` for evidence,
  route-level findings and functional play-tests.

## Rules

- **ALWAYS look at the RENDERED output, not just code.** A design eval that never
  sees pixels is invalid — read the rendered goldens/screenshots (rsx-glass
  `soft/testdata/*.png`, rsx-term DOM goldens or a captured screen). If you cannot
  see the pixels, that inability IS a finding, not an excuse to eyeball the code.
- **ALWAYS ground colour findings in a MEASURED number** — WCAG 1.4.3 (4.5:1
  text; 3:1 large) / 1.4.11 (3:1 non-text) AND **APCA Lc** (WCAG's symmetric
  ratio overestimates contrast on near-black bases; APCA is polarity-aware).
  State both values and label APCA as supplementary. WCAG owns the
  conformance verdict.
- **ALWAYS apply the redundant-channel test.** Any meaning carried by hue MUST
  have a second non-colour channel (shape / position / text / sign). Hue-alone is
  a finding (deuteranopia), even if the palette is pretty.
- **ALWAYS separate the visual LANGUAGE from this SCREEN's use of it.** Two
  distinct verdicts: is the design *system* sound (tokens, hierarchy, honesty,
  colour=meaning), vs does this screen *apply* it correctly? A screen bug and a
  system gap get fixed in different places.
- **ALWAYS end with the rubric verdict template** — per-dimension score, the top
  ranked findings (most-damaging first), and a KEEP vs SHARPEN split. Rank by
  reader impact: a misread magnitude or an invisible-in-colourblind meaning beats
  a spacing nit.
- **NEVER give a "looks nice / clean" verdict.** Every claim maps to a rubric
  dimension + concrete evidence (a pixel, a token name, a contrast number).
- **ALWAYS ground every design recommendation — UX, visual, typography, layout,
  colour, microcopy — in a real published source and name it, source + URL,
  next to the claim.** NEVER invent a guideline, a statistic, a study, a "users
  prefer X", or an authority — a fabricated design authority is worse than an
  admitted opinion: it cannot be checked and it ends the argument. When no
  source turns up, ALWAYS label the recommendation as your own opinion,
  explicitly and apart from the sourced ones. A dead or unread link is not a
  citation — ALWAYS open the page before citing it.
- **NEVER blur the lenses.** This lens owns visual + interaction *craft*; the
  novice lens (`novice.md`) owns novice *comprehension*; the CTO lens
  (`cto.md`) owns *code/production*. If a finding is really "a novice can't
  tell what this is", route it to the novice lens.
- **ALWAYS reserve scope honestly for a pixels-only surface** (raw GL / canvas):
  it exposes no accessibility tree, focus order, screen-reader text, or IME —
  contrast + redundant channel is the *ceiling* of what you can claim, not "a11y
  covered". State that boundary.

## Output

ALWAYS give each subject its own report. Use the rubric's verdict template,
with the page records in `design/web.md` for interactive web pages. When fixes
are in scope, pass the findings and baseline evidence to `visual`.
