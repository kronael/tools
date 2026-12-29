#!/usr/bin/env python3
"""Render the entries of `BUGS.md` queues as one HTML page.

    python3 board.py --title 'acme — open bugs' BUGS.md api/BUGS.md > "$page"

An entry is `- **ID** (tag, tag) — text`, or a `## ` heading that has an ID, with a digit
or in hyphenated capitals, `## ID — title (tag, tag)`, or a date, `## title (YYYY-MM-DD,
tag)`. It ends at the next entry or `## ` heading; text in a code fence starts none. A
heading that opens with a mark such as a check is history and is left out, and so is what
stands under a "not a defect", "design invariants" or "technical debt" heading. Prints
nothing and exits 1 when no file holds an entry.
"""

import argparse
import html
import re
import sys
import textwrap
from datetime import datetime
from datetime import timezone
from pathlib import Path

BULLET = re.compile(r'- \*\*(?P<id>[^*\s]+)\*\* \((?P<tag>[^)]*)\) — (?P<text>.*)', re.DOTALL)
HEADING = re.compile(
    r'## (?:(?P<id>[\w./-]*\d[\w./-]*|[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+) — (?P<text>.*?)'
    r'(?: \((?P<tag>[^()]*)\))?|(?P<plain>\w.*) \((?P<dated>\d{4}-\d\d-\d\d[^()]*)\))'
)
RULED = re.compile(r'not a defect|design invariants|technical debt', re.IGNORECASE)
STANDING = re.compile(
    r'(?:needs sign-off|owner decision|confirmed|found \d|'
    r'open(?=[.,;]|\s*[(—])|propos|deferred|no test)[^.]*\.(?:\s+|$)',
    re.IGNORECASE,
)
STATES = (
    ('fixed', re.compile(r'(?:^|, |✅ )(?:fixed|resolved|closed)\b', re.IGNORECASE)),
    ('decision', re.compile(r'needs sign-off|owner decision', re.IGNORECASE)),
    ('request', re.compile(r'\brequest\b')),
)
FENCE = re.compile(r'^ *```.*?\n(.*?)^ *```[ ]*$', re.DOTALL | re.MULTILINE)
MARKUP = re.compile(r'`([^`]+)`|\*\*(.+?)\*\*', re.DOTALL)
MAX_TITLE = 160
STYLE = """
body{font:16px/1.45 system-ui,sans-serif;margin:0 auto;max-width:760px;padding:16px;
color:#1b1b1b;background:#fafafa}
h1{font-size:20px;margin:0 0 4px}
h2{font-size:16px;margin:24px 0 8px;border-bottom:1px solid #ddd}
hr{border:0;border-top:1px solid #ddd;margin:24px 0 8px}
details{background:#fff;border:1px solid #ddd;border-radius:6px;margin:6px 0;padding:8px 10px}
summary{cursor:pointer;font-weight:600;overflow-wrap:anywhere}
p{margin:6px 0;overflow-wrap:anywhere}
code,pre{font-family:ui-monospace,monospace;font-size:14px}pre{overflow-x:auto}
.meta,.id{color:#5a5a5a;font-weight:400}
.tag{display:inline-block;white-space:nowrap;font-size:13px;font-weight:500;
border-radius:10px;padding:1px 8px;margin-right:6px;background:#fde2e1;color:#8a1c1c}
.request{background:#dcecff;color:#174a85}.fixed{background:#dff3e3;color:#1d6b2f}
.decision{background:#fff1cc;color:#6b4f00}
@media(prefers-color-scheme:dark){body{background:#151515;color:#e6e6e6}
details{background:#1e1e1e;border-color:#333}.meta,.id{color:#aaa}h2,hr{border-color:#333}}
"""


def starts_bullet(line, block):
    if block and block[0].startswith('## '):
        return re.match(r'- \*\*[^*\s]+\*\* \(', line)
    return line.startswith('- **')


def blocks(text):
    found = []
    section = ''
    block = None
    fenced = False
    for line in text.splitlines():
        fenced ^= line.lstrip().startswith('```')
        heading = line.startswith('## ') and not fenced
        if heading and not HEADING.fullmatch(line):
            block = None
            section = line[3:] if re.match(r'## \w', line) else ''
        elif heading or (not fenced and starts_bullet(line, block)):
            block = [line]
            if heading:
                section = ''
            if not RULED.search(section):
                found.append((section, block))
        elif block is not None:
            block.append(line)
    return found


def entries(text):
    for section, (first, *rest) in blocks(text):
        heading = HEADING.fullmatch(first)
        if heading:
            tag = heading['tag'] or heading['dated'] or ''
            title = heading['text'] or heading['plain']
            yield section, heading['id'] or '', tag, title, '\n'.join(rest)
            continue
        lead, gap, more = textwrap.dedent('\n'.join([f'  {first}', *rest])).partition('\n\n')
        bullet = BULLET.fullmatch(' '.join(lead.split()))
        if not bullet:
            continue
        tag = bullet['tag']
        body = bullet['text']
        while (standing := STANDING.match(body)) and body[standing.end() :]:
            tag += ', ' + standing[0].strip(' .')
            body = body[standing.end() :]
        title, _, body = body.partition('. ')
        if len(title) > MAX_TITLE:
            cut = len(title[:MAX_TITLE].rsplit(' ', 1)[0])
            for m in MARKUP.finditer(title):
                if m.start() < cut < m.end():
                    cut = m.start()
                    break
            short = title[:cut].rstrip()
            body = f'{title}. {body}'
            title = f'{short} …' if short else '…'
        yield section, bullet['id'], tag, title.rstrip('.'), body + gap + more


def state(tag, body):
    for name, pattern in STATES:
        if pattern.search(tag) or (name == 'decision' and pattern.search(body)):
            return name
    return 'open'


def inline(text):
    parts = []
    last = 0
    for m in MARKUP.finditer(text):
        parts.append(html.escape(text[last : m.start()]))
        parts.append(f'<code>{html.escape(m[1])}</code>' if m[1] else f'<b>{inline(m[2])}</b>')
        last = m.end()
    return ''.join(parts) + html.escape(text[last:])


def render(body):
    out = []
    for n, part in enumerate(FENCE.split(body)):
        if n % 2:
            out.append(f'<pre>{html.escape(part)}</pre>')
            continue
        spaced = re.sub(r'(?<!-) (?=\*\*[A-Z][^*]*:\*\*)', '\n\n', part)
        for paragraph in filter(str.strip, re.split(r'\n\s*\n|\n(?=- )', spaced)):
            text = paragraph.strip()
            if text.startswith('|'):
                out.append(f'<pre>{html.escape(text)}</pre>')
            else:
                out.append(f'<p>{inline(text.lstrip("# ").removeprefix("- "))}</p>')
    return ''.join(out)


def page(title, texts):
    parts = []
    counts = {}
    last = ''
    for section, ident, tag, name, body in (e for text in texts for e in entries(text)):
        if section != last:
            parts.append(f'<h2>{inline(section)}</h2>' if section else '<hr>')
            last = section
        kind = state(tag, f'{name}\n{body}')
        counts[kind] = counts.get(kind, 0) + 1
        parts.append(
            f'<details><summary><span class="tag {kind}">{kind}</span>{inline(name)} '
            f'<span class=id>{html.escape(ident)}</span>'
            f'</summary><p class=meta>{html.escape(tag)}</p>{render(body)}</details>'
        )
    if not parts:
        return None
    total = ' '.join(f'<span class="tag {k}">{k} {n}</span>' for k, n in counts.items())
    return (
        '<!doctype html><html lang=en><head><meta charset=utf-8>'
        '<meta name=viewport content="width=device-width,initial-scale=1">'
        '<meta name=robots content="noindex,nofollow">'
        f'<title>{html.escape(title)}</title><style>{STYLE}</style>'
        f'</head><body><h1>{html.escape(title)}</h1>'
        f'<p class=meta>updated {datetime.now(timezone.utc):%Y-%m-%d}</p><p>{total}</p>'
        + '\n'.join(parts)
        + '</body></html>'
    )


def main():
    parser = argparse.ArgumentParser(description='Render BUGS.md queues as one HTML page')
    parser.add_argument('--title', required=True)
    parser.add_argument('files', nargs='+')
    args = parser.parse_args()
    out = page(args.title, [Path(f).read_text(encoding='utf-8') for f in args.files])
    if out is None:
        sys.exit(f'No entry found in {", ".join(args.files)}')
    print(out)


if __name__ == '__main__':
    main()
