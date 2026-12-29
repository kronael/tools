#!/usr/bin/env python3
"""Measure one rendered HTML page against the numeric limits of writing/page.md."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from dataclasses import field
from pathlib import Path
from urllib.parse import unquote
from urllib.parse import urlsplit

BROWSER = 'agent-browser'
VIEWS = ((375, 812, 'light'), (375, 812, 'dark'), (1440, 900, 'light'), (1440, 900, 'dark'))
PHONE = 375
MIN_CONTRAST = 4.5
MAX_FAMILIES = 1
MAX_SIZES = 5
MIN_BODY_PX = 16
ONEPAGER_WORDS = 500
SHOWN = 5
WHITE = (255.0, 255.0, 255.0)

# Runs in the page. Returns raw facts only: colours stay as layers and the
# limits live in Python, where the tests reach them.
COLLECT = r"""
(() => {
  const root = document.documentElement;
  if (!(root instanceof HTMLHtmlElement) || !document.body) return {error: 'not an HTML page'};
  const SKIP = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE']);
  const MONO = new Set(['PRE', 'CODE', 'KBD', 'SAMP']);
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 1;
  const ctx = canvas.getContext('2d', {willReadFrequently: true});
  const colours = new Map();
  const rgba = (text) => {
    if (!colours.has(text)) {
      ctx.clearRect(0, 0, 1, 1);
      ctx.fillStyle = '#000';
      ctx.fillStyle = text;
      ctx.fillRect(0, 0, 1, 1);
      colours.set(text, Array.from(ctx.getImageData(0, 0, 1, 1).data));
    }
    return colours.get(text);
  };
  const name = (el) => {
    const id = el.id ? '#' + el.id : '';
    const cls = typeof el.className === 'string' && el.className.trim()
      ? '.' + el.className.trim().split(/\s+/).join('.') : '';
    return el.tagName.toLowerCase() + id + cls;
  };
  const cached = (compute) => {
    const seen = new WeakMap();
    const get = (el) => {
      if (!el || el === document) return compute(null, get);
      if (!seen.has(el)) seen.set(el, compute(el, get));
      return seen.get(el);
    };
    return get;
  };
  const displayed = cached((el, up) => !el
    || (getComputedStyle(el).display !== 'none' && up(el.parentNode)));
  const block = cached((el, up) => !el ? null
    : (getComputedStyle(el).display.startsWith('inline') ? up(el.parentNode) : el));
  const inside = (el, tags) => {
    for (let a = el; a && a !== document; a = a.parentNode) {
      if (tags.has(a.tagName)) return true;
    }
    return false;
  };
  const layers = (el) => {
    const out = [];
    let image = false;
    for (let a = el; a && a !== document; a = a.parentNode) {
      const style = getComputedStyle(a);
      if (style.backgroundImage !== 'none') image = true;
      const colour = rgba(style.backgroundColor);
      if (colour[3] > 0) out.push(colour);
      if (colour[3] === 255) return {layers: out, image, opaque: true};
    }
    return {layers: out, image, opaque: false};
  };
  const count = (text) => text.split(/\s+/).filter((w) => /[\p{L}\p{N}]/u.test(w)).length;

  let prose = '';
  let last = null;
  const first = [];
  const pairs = new Map();
  const families = new Set();
  const sizes = new Map();
  const wide = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const el = node.parentElement;
    if (!node.nodeValue.trim()) prose += ' ';
    if (!node.nodeValue.trim() || !el || inside(el, SKIP) || el.closest('svg')) continue;
    if (!displayed(el)) continue;
    const style = getComputedStyle(el);
    const range = document.createRange();
    range.selectNodeContents(node);
    const box = range.getBoundingClientRect();
    if (style.visibility !== 'visible' || (box.width > 0 && box.right < 0)) continue;
    prose += (block(el) === last ? '' : ' ') + node.nodeValue;
    last = block(el);
    if (box.width === 0 || box.height === 0 || !el.checkVisibility()) continue;
    const text = node.nodeValue.trim();
    if (box.top < innerHeight && box.bottom > 0) first.push(text);
    if (box.left < root.clientWidth && box.right > root.clientWidth + 0.5) wide.add(name(el));
    if (!inside(el, MONO)) families.add(style.fontFamily.replace(/["']/g, ''));
    const size = Math.round(parseFloat(style.fontSize) * 10) / 10;
    sizes.set(size, (sizes.get(size) || 0) + count(text));
    const back = layers(el);
    const key = JSON.stringify([rgba(style.color), back.layers, back.image]);
    const pair = pairs.get(key) || {
      colour: rgba(style.color), layers: back.layers, image: back.image,
      opaque: back.opaque, nodes: 0, sample: text.slice(0, 40), where: name(el),
    };
    pair.nodes += 1;
    pairs.set(key, pair);
  }

  const over = (el) => {
    const box = el.getBoundingClientRect();
    return box.width > 0 && box.left < root.clientWidth && box.right > root.clientWidth + 0.5;
  };
  const scrollers = [];
  for (const el of document.body.querySelectorAll('*')) {
    if (over(el) && !Array.from(el.children).some(over)) wide.add(name(el));
    const flow = getComputedStyle(el).overflowX;
    if ((flow === 'auto' || flow === 'scroll') && el.scrollWidth > el.clientWidth + 1) {
      scrollers.push(name(el));
    }
  }

  const external = new Set();
  const here = location.href.split('#')[0];
  for (const entry of performance.getEntriesByType('resource')) {
    if (!entry.name.startsWith('data:') && entry.name !== here) external.add(entry.name);
  }
  const loaded = 'link[rel~="stylesheet"],link[rel~="icon"],link[rel~="preload"],'
    + 'link[rel~="modulepreload"],link[rel~="manifest"],link[rel~="apple-touch-icon"],'
    + 'script[src],iframe[src],img[src],img[srcset],source[src],source[srcset],video[src],'
    + 'video[poster],audio[src],track[src],embed[src],object[data],input[type="image"][src],'
    + 'image[href]';
  for (const el of document.querySelectorAll(loaded)) {
    for (const attr of ['href', 'src', 'srcset', 'poster', 'data']) {
      const url = el.getAttribute(attr);
      if (url && !url.trim().startsWith('data:')) external.add(new URL(url.split(/\s/)[0], here).href);
    }
  }
  const sheets = Array.from(document.querySelectorAll('style'), (el) => el.textContent);
  for (const el of document.querySelectorAll('[style]')) sheets.push(el.getAttribute('style'));
  for (const sheet of sheets) {
    const found = sheet.match(/@import[^;]+|url\(\s*(?!["']?(?:data:|#))[^)]+\)/g) || [];
    for (const hit of found) external.add('style ' + hit.trim());
  }

  const missing = [];
  const relative = [];
  for (const el of document.querySelectorAll('a[href]')) {
    const href = el.getAttribute('href').trim();
    if (href.startsWith('#')) {
      let id = href.slice(1);
      try { id = decodeURIComponent(id); } catch (error) { /* keep the raw id */ }
      const named = id && document.querySelector('a[name="' + CSS.escape(id) + '"]');
      if (id && id.toLowerCase() !== 'top' && !document.getElementById(id) && !named) {
        missing.push(href);
      }
    } else if (href && !href.includes('{{') && !/^[a-z][a-z0-9+.-]*:/i.test(href)
        && !href.startsWith('//')) {
      relative.push(href);
    }
  }

  const slots = [];
  const every = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = every.nextNode(); node; node = every.nextNode()) {
    if (inside(node.parentElement, SKIP) || inside(node.parentElement, MONO)) continue;
    for (const hit of node.nodeValue.match(/(?<!\$)\{\{[^}]*\}\}/g) || []) slots.push(hit);
  }
  for (const el of root.querySelectorAll('*')) {
    for (const attr of el.attributes) {
      if (attr.name !== 'style' && /\{\{[^}]*\}\}/.test(attr.value)) {
        slots.push(attr.name + '="' + attr.value + '"');
      }
    }
  }

  const unlabelled = [];
  for (const el of document.querySelectorAll('svg')) {
    const role = el.getAttribute('role');
    if (el.parentElement.closest('svg') || el.getAttribute('aria-hidden') === 'true'
        || role === 'presentation' || role === 'none' || !displayed(el)) continue;
    const title = el.querySelector(':scope > title');
    const label = el.getAttribute('aria-labelledby');
    if (!(title && title.id && title.textContent.trim() && label
        && label.split(/\s+/).includes(title.id))) {
      unlabelled.push(name(el));
    }
  }

  const port = document.querySelector('meta[name="viewport"]');
  const main = Array.from(sizes).sort((a, b) => b[1] - a[1])[0];
  return {
    client: root.clientWidth, scroll: root.scrollWidth,
    dark: matchMedia('(prefers-color-scheme: dark)').matches,
    phone: Boolean(port && /width\s*=\s*device-width/.test(port.content)),
    words: count(prose), first: first.join(' ').split(/\s+/).slice(0, 60).join(' '),
    pairs: Array.from(pairs.values()),
    families: Array.from(families),
    sizes: Array.from(sizes.keys()).sort((a, b) => a - b),
    body: main ? main[0] : 0,
    wide: Array.from(wide), scrollers, external: Array.from(external),
    missing, relative, unlabelled, slots,
  };
})()
"""


class MeasureError(Exception):
    pass


@dataclass
class Report:
    rows: list[str] = field(default_factory=list)
    findings: dict[str, list[str]] = field(default_factory=dict)
    notes: dict[str, list[str]] = field(default_factory=dict)
    shots: list[str] = field(default_factory=list)
    first: str = ''

    def add(self, finding, view=''):
        views = self.findings.setdefault(finding, [])
        if view and view not in views:
            views.append(view)

    def note(self, text, view=''):
        views = self.notes.setdefault(text, [])
        if view and view not in views:
            views.append(view)


def over(top, under):
    alpha = top[3] / 255
    return tuple(top[i] * alpha + under[i] * (1 - alpha) for i in range(3))


def luminance(colour):
    channels = []
    for value in colour:
        part = value / 255
        channels.append(part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(colour, layers):
    back = WHITE
    for layer in reversed(layers):
        back = over(layer, back)
    light, dark = sorted((luminance(over(colour, back)), luminance(back)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def as_hex(colour):
    return '#' + ''.join(f'{round(value):02x}' for value in colour[:3])


def listed(items):
    more = f' and {len(items) - SHOWN} more' if len(items) > SHOWN else ''
    return ', '.join(items[:SHOWN]) + more


def scope(views):
    if not views:
        return ''
    return 'every view: ' if len(views) == len(VIEWS) else ', '.join(views) + ': '


def judge_view(report, label, facts, budget):
    low = 0
    for pair in facts['pairs']:
        if pair['image']:
            report.note(f'text on a background image, contrast: {pair["where"]}', label)
            continue
        if not pair['opaque']:
            report.add('text sits on no opaque background; set one on body', label)
            continue
        ratio = contrast(pair['colour'], pair['layers'])
        if ratio < MIN_CONTRAST:
            low += 1
            back = WHITE
            for layer in reversed(pair['layers']):
                back = over(layer, back)
            report.add(
                f'contrast {ratio:.1f}:1 is below {MIN_CONTRAST}:1, '
                f'{as_hex(pair["colour"])} on {as_hex(back)}, {pair["nodes"]} text nodes, '
                f'first "{pair["sample"]}" in {pair["where"]}',
                label,
            )
    is_wide = facts['scroll'] > facts['client']
    if is_wide:
        report.add(
            f'page scrolls sideways, {facts["scroll"]}px in a {facts["client"]}px '
            f'viewport: {listed(facts["wide"]) or "no element found"}',
            label,
        )
    elif facts['wide']:
        report.add(f'content is cut at the right edge: {listed(facts["wide"])}', label)
    if facts['scrollers']:
        report.add(f'inner horizontal scroller: {listed(facts["scrollers"])}', label)
    if len(facts['families']) > MAX_FAMILIES:
        families = listed(sorted(facts['families']))
        report.add(f'{len(facts["families"])} font families outside code: {families}', label)
    if len(facts['sizes']) > MAX_SIZES:
        sizes = ', '.join(f'{size:g}px' for size in facts['sizes'])
        report.add(f'{len(facts["sizes"])} font sizes, at most {MAX_SIZES}: {sizes}', label)
    if 0 < facts['body'] < MIN_BODY_PX:
        report.add(f'most text is {facts["body"]:g}px, at least {MIN_BODY_PX}px', label)
    if not facts['words']:
        report.add('no visible text', label)
    if facts['unlabelled']:
        report.add(
            f'{len(facts["unlabelled"])} figures have no <title> linked by aria-labelledby: '
            f'{listed(facts["unlabelled"])}',
            label,
        )
    if facts['words'] > budget:
        report.add(f'{facts["words"]} visible words, budget {budget}', label)
    report.rows.append(
        f'{label:<11}{facts["words"]:>6}{len(facts["families"]):>7}{len(facts["sizes"]):>6}'
        f'{facts["body"]:>6g}  {"yes" if is_wide else "no":<9}{low:>4}'
    )


def judge_page(report, facts, page_dir):
    if not facts['phone']:
        report.add('no viewport meta with width=device-width: a phone lays the page out wide')
    for item in facts['external']:
        report.add(f'page loads a separate file: {item}')
    for href in facts['missing']:
        report.add(f'link target is absent from the page: {href}')
    for href in facts['relative']:
        if page_dir is None or href.startswith('/'):
            report.note(f'link target, needs the web root: {href}')
        elif not (page_dir / unquote(urlsplit(href).path)).exists():
            report.add(f'relative link names no file: {href}')
    if facts['slots']:
        report.add(f'{len(facts["slots"])} unfilled slots: {listed(facts["slots"])}')


def run_browser(session, *args, stdin=None):
    try:
        done = subprocess.run(
            [BROWSER, '--session', session, *args],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise MeasureError(f'{BROWSER} {args[0]} timed out') from error
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip().splitlines()
        raise MeasureError(f'{BROWSER} {args[0]} failed: {detail[-1] if detail else "no output"}')
    return done.stdout


def collect(session):
    reply = run_browser(session, 'eval', '--stdin', '--json', stdin=COLLECT)
    try:
        facts = json.loads(reply)['data']['result']
    except (ValueError, KeyError, TypeError) as error:
        raise MeasureError(f'{BROWSER} eval returned no result') from error
    if 'error' in facts:
        raise MeasureError(facts['error'])
    return facts


def measure(url, page_dir, out, budget, session):
    report = Report()
    facts = {}
    run_browser(session, 'open', url)
    try:
        for width, height, theme in VIEWS:
            label = f'{width} {theme}'
            run_browser(session, 'set', 'viewport', str(width), str(height))
            run_browser(session, 'set', 'media', theme)
            run_browser(session, 'wait', '200')
            facts = collect(session)
            if facts['dark'] != (theme == 'dark'):
                raise MeasureError(f'{label}: the browser did not switch the colour scheme')
            judge_view(report, label, facts, budget)
            shot = out / f'{width}-{theme}.png'
            run_browser(session, 'screenshot', str(shot))
            report.shots.append(str(shot))
            if (width, theme) == (PHONE, 'light'):
                report.first = facts['first']
        judge_page(report, facts, page_dir)
    finally:
        subprocess.run(
            [BROWSER, '--session', session, 'close'], capture_output=True, timeout=60, check=False
        )
    return report


def render(page, report, budget):
    lines = [page, 'view        words  fonts sizes  text  sideways  low-contrast', *report.rows]
    lines.append(f'limits: {budget} words, {MAX_FAMILIES} font family outside code, ')
    lines[-1] += f'{MAX_SIZES} sizes, text {MIN_BODY_PX}px, contrast {MIN_CONTRAST}:1'
    lines.append(f'first screen at {PHONE}px: {report.first}')
    lines.append('screenshots, read each one:')
    lines.extend(f'  {shot}' for shot in report.shots)
    if report.notes:
        lines.append('not measured:')
        lines.extend(f'  {scope(views)}{note}' for note, views in report.notes.items())
    lines.append(f'findings: {len(report.findings)}')
    lines.extend(f'  {scope(views)}{finding}' for finding, views in report.findings.items())
    return '\n'.join(lines)


def resolve(page):
    if shutil.which(BROWSER) is None:
        raise MeasureError(f'{BROWSER} is not on PATH (see the browse skill)')
    if urlsplit(page).scheme in ('http', 'https'):
        return page, None
    path = Path(page).resolve()
    if not path.is_file():
        raise MeasureError(f'no such file: {page}')
    return path.as_uri(), path.parent


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Render one HTML page at 375 and 1440 px, light and dark, and measure it.',
        epilog='exit codes: 0 no findings, 1 findings, 2 bad input or no browser. '
        'Not measured: text inside an SVG, generated ::before and ::after text, text that its '
        'own box clips, opacity, '
        'a background that a positioned sibling draws, external links. The word count is '
        'per width, not the union of both widths.',
    )
    parser.add_argument('page', help='an HTML file or an http(s) URL')
    parser.add_argument(
        '--budget',
        type=int,
        default=ONEPAGER_WORDS,
        help=f'visible word budget (default {ONEPAGER_WORDS}, a onepager)',
    )
    parser.add_argument('--out', help='directory for the four screenshots (default: a temp dir)')
    args = parser.parse_args(argv)
    try:
        url, page_dir = resolve(args.page)
        out = Path(args.out).resolve() if args.out else Path(tempfile.mkdtemp(prefix='measure-'))
        out.mkdir(parents=True, exist_ok=True)
        report = measure(url, page_dir, out, args.budget, f'measure-{os.getpid()}')
    except MeasureError as error:
        print(f'page_measure: {error}', file=sys.stderr)
        return 2
    print(render(args.page, report, args.budget))
    return 1 if report.findings else 0


if __name__ == '__main__':
    sys.exit(main())
