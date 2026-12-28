import re

import board

QUEUE = """# acme

- a plain bullet is no entry

## Gateway

- **GW-REPLY** (MED, correctness, 2026-08-14) — A reply lands in `the **thread`. The
  handler takes the `**` topic. **Expected:** the answer stands <here>.

  ```
  # not a heading
  a < b
  ```
- **GW-MEDIA** (LOW, request, 2026-09-01) —
  Fetch media on demand.
- **GW-SPLIT** (LOW, design,
  2026-09-02) — owner decision. No test — design. One package or two.

## L12 — the rename has no trigger (2026-12-25, open — needs sign-off)

Only the host command renames.

### Measured

- **Severity:** low.

- **GW-UNDER** (LOW, docs) — An entry after a heading entry.

## GW-NO-DIGIT — an ID in capitals (MED, 2026-12-27)

```
## L13 — an example in a fence
```

## \u2705 FIXED L11 — history (2026-12-24)

## two reads survive the rule (2026-06-16, one of two fixed)

## L10 — the port is taken (2026-06-15, fixed)

## Not a defect

- **GW-CAP** (LOW, design) — The cap is on purpose.

## \u2705 FIXED L9 — more history (2026-06-14)

- **GW-LATE** (LOW, ops) — A live entry after history.
- **GW-VANISH** (LOW, docs) — Open files vanish. No test.

## Long-term technical debt

- **GW-DEBT** (LOW, design) — Two type sets. **Trigger:** a third one.
"""


def test_page_shows_each_open_entry_with_its_state():
    out = board.page('acme <issues>', [QUEUE])
    shown = re.findall(
        r'<summary><span class="tag (\w+)">\1</span>.*? <span class=id>([^<]*)</span>', out
    )
    assert [(ident, state) for state, ident in shown] == [
        ('GW-REPLY', 'open'),
        ('GW-MEDIA', 'request'),
        ('GW-SPLIT', 'decision'),
        ('L12', 'decision'),
        ('GW-UNDER', 'open'),
        ('GW-NO-DIGIT', 'open'),
        ('', 'open'),
        ('L10', 'fixed'),
        ('GW-LATE', 'open'),
        ('GW-VANISH', 'open'),
    ]
    assert out.count('<h2>') == 2  # Gateway, then the headings that are entries
    assert '</span>One package or two <span class=id>GW-SPLIT' in out
    assert 'LOW, design, 2026-09-02, owner decision, No test — design<' in out
    assert '<p>Measured</p><p><b>Severity:</b> low.</p>' in out


def test_page_escapes_text_and_leaves_code_alone():
    out = board.page('acme <issues>', [QUEUE])
    assert '<title>acme &lt;issues&gt;</title>' in out
    assert 'A reply lands in <code>the **thread</code> <span' in out
    assert (
        '<p>The handler takes the <code>**</code> topic.</p><p><b>Expected:</b> the answer stands &lt;here&gt;.</p>'
        in out
    )
    assert '<pre># not a heading\na &lt; b\n</pre>' in out


def test_a_queue_with_no_entry_has_no_page():
    assert board.page('acme', ['# empty\n']) is None
