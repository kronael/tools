---
name: grill-me
description: Interview the user until they settle the assumptions in a plan, decision or idea. NOT for arguing against building it or writing the spec (use specs).
when_to_use: "grill me, grill this plan, stress-test my plan, interview me about this, poke holes in my design, question my assumptions, what have I not decided, design tree"
user-invocable: true
argument-hint: "<plan, decision or idea>"
metadata:
  upstream: "mattpocock/skills grilling + grill-me, (c) 2026 Matt Pocock, MIT"
---

# Grill me

## Start at the top of the design tree

> but also care about the high level stuff, these are very low level you are asking

- ALWAYS start with the goal, why the approach wins, and the main risks
  and bets. Settle these before asking about thresholds, limits or other details.
- ALWAYS ask only open decisions whose prerequisites are settled. Recompute
  which decisions are ready after each round. When an answer changes an
  earlier decision, reopen its branch.

## Ask each round through the question tool

> please through the poll tool

- ALWAYS use `AskUserQuestion` in Claude Code or the equivalent question tool
  when available. Ask at most four questions per call and respect any lower
  tool limit. Wait for the answers before sending the next batch.
- ALWAYS number and title each question and give a recommended answer. Put
  the recommendation first when the tool presents options. If no question
  tool is available, ask in chat with the recommendation on its own line.
  The questions are outside the `caveman` reply budget.
- ALWAYS ask one question at a time when the user requests it.

## Resolve facts and decisions

- ALWAYS look facts up in files, tools, docs or earlier sessions
  (`recall-memories`). If the lookup exceeds a few direct reads, use `dispatch`.
- ALWAYS ask the user to settle each decision. If a conversation cannot settle
  a branch, name the gap and propose the smallest test or prototype.
- ALWAYS work through every branch before closing. Give one numbered list of
  settled decisions and mark any that need a test or prototype. Wait for the
  user to confirm the shared understanding before editing, drafting a spec
  or making a plan.
