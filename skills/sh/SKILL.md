---
name: sh
description: Bash/shell scripting. NOT for Python utilities (use py) or persistent CLI tools (use software).
when_to_use: editing .sh files or writing shell scripts
---

# Bash Style

ALWAYS Read `../software/code.md` before the first edit — naming, comments,
design and the boring-code rules live there. Below are shell-specific additions.

## Structure
- ALWAYS `set -Eeuo pipefail` at top
- ALWAYS `tmp=$(mktemp -d)` + `trap 'rm -rf -- "$tmp"' EXIT` for transient files; NEVER hand-roll `/tmp/script-$$`
- `do`/`then`/`else` on own line, NEVER after `;` or `&&`
- Functions for repeated logic, plain sequence otherwise
- Script location: `../software/code.md` § Layout and formatting (fixed
  working directory, NEVER `basename $0`)

## Variables
- ALWAYS quote: `"$VAR"` not `$VAR`
- Uppercase for env/config, lowercase for locals

## Conditionals
- `[[ ]]` not `[ ]` (bash scripts)
- Booleans: `flag=false` then `if $flag; then` (not string comparison)
- NEVER forget closing `]` when `then` is on next line

## Loops
- ALWAYS `shopt -s globstar` + `**/*.ext` over `find` for simple recursion

## Process
- `trap 'cleanup' INT TERM` for graceful shutdown
- `wait` after backgrounding

## Anti-patterns
- NEVER invoke `sudo` in committed scripts; ALWAYS parameterize privilege.
  `sh-no-sudo` checks direct command names in `.sh`/`.bash`; ALWAYS review wrappers and other script paths.
  Ad-hoc commands follow WISDOM § Environment.
