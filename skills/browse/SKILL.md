---
name: browse
description: Browser automation with agent-browser. NOT for judging UI design (use eval design) or plain HTTP fetches (use an HTTP client).
when_to_use: "agent-browser, DOM extraction, capture a viewport screenshot, fill or click in the browser, browser automation, console errors, network capture, UI freeze, heap growth"
allowed-tools: Bash(agent-browser:*)
---

# Browser Automation with agent-browser

ALWAYS run `agent-browser` through Bash — NEVER launch `browse` as an Agent
subagent type.

## Core workflow

1. ALWAYS use a named session when browser runs must stay independent. Set
   `--headed` on first launch when inspecting a visible browser.
2. ALWAYS open the URL and wait for a route-specific element, text or URL.
3. ALWAYS use semantic locators or take an interactive snapshot for refs.
4. ALWAYS wait for the expected result and take a fresh snapshot after
   navigation or a significant DOM change.

## Commands

```bash
# Navigation
agent-browser open <url> | back | forward | reload | close

# Snapshot
agent-browser snapshot [-i interactive] [-c compact] [-d depth] [-s selector]

# Interact (use @refs from snapshot)
agent-browser click|dblclick|hover @e1
agent-browser fill @e2 "text"          # Clear and type
agent-browser type @e2 "text"          # Type without clearing
agent-browser press Enter
agent-browser check|uncheck @e1
agent-browser select @e1 "value"
agent-browser scroll down 500
agent-browser upload @e1 file.pdf

# Get info
agent-browser get text|html|value @e1
agent-browser get attr @e1 href
agent-browser get title|url
agent-browser get count ".item"

# Screenshot/PDF
agent-browser set viewport 375 812
agent-browser set media dark
agent-browser screenshot [path.png] [--full]
agent-browser pdf output.pdf

# Wait
agent-browser wait "main"
agent-browser wait --text "Success"
agent-browser wait --url "pattern"

# Semantic locators (alternative to refs)
agent-browser find role button click --name "Submit"
agent-browser find text "Sign In" click
agent-browser find label "Email" fill "user@test.com"

# Auth state
agent-browser state save|load auth.json

# Storage
agent-browser cookies [set name value | clear]
agent-browser storage local [set k v]
agent-browser eval "document.title"
```

## Rules

- ALWAYS wait for the specific state before capturing or asserting. NEVER
  use network idle as the result signal for polling or streaming pages.
- ALWAYS prefer `find role --name`, `find text` or `find label`. ALWAYS refresh
  numbered refs after a swap or navigation.
- ALWAYS check the applied viewport (`innerWidth`, `innerHeight`) after resize.
  When testing reflow, compare `document.documentElement.scrollWidth` with its
  `clientWidth` and inspect actual content for clipping. Use `eval --stdin`
  for multiline probes where supported by your installed CLI.
- ALWAYS use `press Tab` or `press Shift+Tab` to test keyboard order. Inspect
  `document.activeElement` for focus and the screenshot for its indicator.
- ALWAYS capture the failure state before reporting it when it is safe to
  record. Keep session state files and evidence with credentials out of
  the repository and reports.

## Coordinate clicks (canvas, maps, custom renderers)

ALWAYS use `mouse` for coordinate-based clicks. JS `MouseEvent` has
`isTrusted=false` and is blocked by security-conscious apps; `mouse` sends
real CDP input events with `isTrusted=true`.

```bash
agent-browser mouse move 930 120
agent-browser mouse down
agent-browser mouse up
```

## Debugging: console, page errors, network, perf, memory

ALWAYS check the installed CLI's help for `console`, `errors` and
`network requests`. For event capture and timed or heap measurements,
ALWAYS read `debug.md` before using its Playwright script.
