---
name: writing
description: Router for how prose reads and how a page looks — copy rules and the owner's page rules. NOT for PR descriptions (use pr-draft), tweets (use tweet), diary (use diary), AI-tells (use humanize) or doc placement (use readme).
when_to_use: "write a doc, doc prose, headers as claims, tooltip, help text, label, caption, microcopy, UI string, error message, empty-state text, make this clearer, simpler wording, 13yo style, rewrite this copy; AI slop, card header, box title, accent stripe, status pill, all-caps labels, em-dash chain, wall of text, nav label, sources note, full address, glossary, word budget, app page copy, plain English, ASD-STE100; isolated document, reader does not understand, reader test"
---

# Writing — prose and page router

Only this file preloads. Its rules apply to every piece of prose. For a
document or HTML page with any layout, ALSO read exactly ONE matched file
below. Paths are relative to this directory.

| If you need | Read |
|---|---|
| document and app page rules — box and card headers, shared app shell and action labels, stable names and anchors, in-page navigation, word budget, exact-line source links, faithful diagrams, contrast and standalone page handover | `page.md` |

The owner's name for a violation of any rule here is "AI slop"; "fix the slop"
routes here. Prose tells with worked fixes are the `humanize` catalogue.

## Language — ASD-STE100 Simplified Technical English

These rules apply to every informational or technical document, page, README
and description. For creative work, ALWAYS follow an explicitly requested voice
or style. ASD-STE100 is guidance here: NEVER claim compliance without checking
the standard and its approved dictionary (53 writing rules and a ~900-word
dictionary, Issue 9, 2025, asd-ste100.org).

- One word, one meaning: pick the familiar word and use it every time. "Start" stays "start", never "kick off", "spin up" or "fire".
- Every term a project's docs use comes from its Glossary, the project's dictionary. A needed technical term stays, with its meaning stated at first use.
- No metaphor, idiom, slang or drama: "the test failed", not "the test blew up".
- Active voice with a named actor: "the router drops the field", not "the field is dropped". Subject, verb, object, or a direct imperative.
- Simple tenses only: present, past, future. NEVER "has been", "would have", "is being".
- One main clause per sentence, plus at most one short if, when or because clause. NEVER nest clauses or insert asides: split them into sentences.
- A warning or a condition comes before the action it controls, NEVER after it.
- One instruction per sentence: at most 20 words in a step, 25 in a description.
- Noun stacks of at most 3 words: "container spawn timeout" is the limit.
- ALWAYS keep articles and full grammar: "run the test", not "run test".
- ALWAYS repeat the noun where "it", "this" or "they" could point at more than one thing.
- ALWAYS keep technical names, code and quotations as written, and keep the technical meaning and every stated uncertainty when you split or rewrite a sentence.

## A text read alone carries its own context

A registered result, a report page or a component README stays after the work
and is opened by someone who did not see it. The writer cannot see what is
missing, because the writer knows it. ALWAYS test such a document, and any
other the owner names, on a reader when it is new or rewritten. NEVER start a
reader for another text: a chat reply, a commit message, a worker brief or
one corrected fact. NEVER start one for GitHub text: `pr-draft`, `gh-comment`
and `gh-issue` own its shape and checks.

1. Write a prompt file. It opens with four requests:
   - explain the text in your own words;
   - list every word you had to guess;
   - list the questions you need answered before you can act;
   - say what you would do now.

   Add the document as its reader gets it: a page as its visible text, of a
   long file the opening and the part under test. Add each document that it
   tells the reader to read first. NEVER explain the text or name what you think is
   unclear.
2. ALWAYS give the file to a fresh Sonnet, or to a fresh Opus when the reader
   is an expert. With a token exported, use the clean room of `wisdom` →
   `subtraction.md`: a full model ID and a prompt under 128 KiB. Without a
   token, launch the reader through `dispatch`. A worker also gets the
   project's instruction files and memory. Tell it to read the prompt file
   only and to name each answer that came from elsewhere. Drop those answers,
   and say in the reply that the reader was not isolated.
3. Compare the answers with the source records. A wrong explanation, a wrong
   guess, or a question whose answer changes what the reader does is missing
   context. ALWAYS add that fact from the record, NEVER from memory. Leave out
   what only the linked detail needs.
4. Repeat with a NEW reader until the explanation matches the record, at most
   three rounds. Then name in the reply what is still unclear.

- ALWAYS replace a name the work coined, such as a model code, a run tag or a
  group name, with what it is, or define it at first use.
- ALWAYS say what a number measures, what it is compared with and whether
  higher is better.

## Rules

- ALWAYS make a heading, a box or card header and a figure title state the most
  important fact under it as a short claim ("One program per deployment", "Only
  the owner can collect") — NEVER a generic label ("Overview", "Details",
  "Notes"), a vague directive ("Change something"), an "X: Y" colon title
  ("The program: one per deployment") or a bold lead-in label (humanize #31).
  In a doc set with navigation, a heading may instead be the reader's
  question ("What it costs", "Run it") when its first sentence answers it,
  and pages of one repeated shape, such as every example page, reuse the
  same section names.
- ALWAYS introduce a program, account, role or term before the prose uses it —
  a plain definition at first use in a doc, its own box on a page.
- ALWAYS order a list the way the reader meets its items — by index, in the
  user's flow — and keep one order for the same items, the roles or the steps,
  in every doc.
- NEVER use jargon when a 13yo could read the plain version. ALWAYS test: would
  a smart non-expert understand this in one read?
- NEVER preamble ("It is important to note that…", "This section shows…") —
  ALWAYS start with the noun or verb the reader cares about.
- NEVER write "this X" referring to the page, card or section you are on — the
  reader knows where they are. ALWAYS name what the thing does.
- ALWAYS prefer plain verbs ("keep stake", "grow stake") over Latinate nouns
  ("retention", "expansion").
- NEVER stack qualifying nouns ("bond coverage reserve guarantee") — ALWAYS pick
  the one noun that does the work.
- Parentheses are a style smell in ALL writing. Strength of the rule by genre:
  - Prose, sentences, help text, tooltips, captions, titles — NEVER. ALWAYS
    replace with a comma, two sentences, or at most one em-dash. Parens here
    signal a draft that was not edited down.
  - Deeply technical docs (ARCHITECTURE, SPEC, reference tables) — TOLERATED
    for dense asides, but still prefer the comma rewrite when it reads cleanly.
  - EXCEPTION — leave untouched: compact data tokens and inline UI annotations
    where the parens ARE the formatting, not a sentence aside — `(5ep)` runway,
    `(capped)` tag, `(+2)` rank delta, `(N)` counts.
- NEVER chain em-dashes — at most one in a sentence (humanize #14). NEVER chain
  clauses with semicolons, stand a symbol in for a word ("+" for "and"), or mix
  curly quotes into source — ALWAYS separate sentences, the plain word,
  straight quotes (humanize #19, #32, #33).
- A link is not an aside. NEVER a parenthesised link after a sentence,
  "(queue test)", "(SDK README)". ALWAYS give a link short visible text in
  square brackets, "[queue test]" as the reader sees it, so adjacent links
  read as separate items, and put the full path or test name in the href or
  title. In a document, citations go in the section's one sources note
  (`page.md` § Sources and links), NEVER inside the explanation.
- ALWAYS finish longer prose with the `humanize` pass: it strips AI-isms and
  restores voice. For informational and technical prose, ALWAYS keep the
  shared language rules when that pass suggests fragments, idioms, or slang.
- Three WISDOM § Documentation rules apply to every surface, code comments
  included — point at them, NEVER restate: no history or counterfactual
  framing, no marketing language, every address, signature and hash in full.
