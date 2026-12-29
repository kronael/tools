import json
import os
import shutil
import subprocess
import sys

import pytest
from page_measure import contrast

FAKE = """\
import json, os, sys
state = os.environ['FAKE_STATE']
args = sys.argv[3:]
with open(os.path.join(state, 'calls'), 'a') as log:
    log.write(' '.join(args) + '\\n')
if args[0] == os.environ.get('FAKE_FAIL'):
    print('fake failure', file=sys.stderr)
    sys.exit(1)
if args[0] == 'eval':
    sys.stdin.read()
    with open(os.path.join(state, 'facts.json')) as handle:
        views = json.load(handle)
    counter = os.path.join(state, 'count')
    index = int(open(counter).read()) if os.path.exists(counter) else 0
    open(counter, 'w').write(str(index + 1))
    print(json.dumps({'success': True, 'data': {'result': views[index]}}))
"""
BLACK = [0, 0, 0, 255]
WHITE = [255, 255, 255, 255]
GREY = [119, 119, 119, 255]


def pair(colour=None, layers=None, **changes):
    made = {
        'colour': colour or BLACK,
        'layers': [WHITE] if layers is None else layers,
        'image': False,
        'opaque': True,
        'nodes': 3,
        'sample': 'Costs 2 units',
        'where': 'p.lead',
    }
    made.update(changes)
    return made


def view(dark, **changes):
    facts = {
        'client': 375,
        'scroll': 375,
        'dark': dark,
        'phone': True,
        'words': 420,
        'first': 'Name does one thing.',
        'pairs': [pair()],
        'families': ['system-ui, sans-serif'],
        'sizes': [14, 17, 20, 32],
        'body': 17,
        'wide': [],
        'scrollers': [],
        'external': [],
        'missing': [],
        'relative': [],
        'unlabelled': [],
        'slots': [],
    }
    facts.update(changes)
    return facts


def views(**changes):
    return [view(dark, **changes) for dark in (False, True, False, True)]


@pytest.fixture
def measure(pytestconfig, tmp_path):
    script = pytestconfig.rootpath / 'skills' / 'readme' / 'page_measure.py'
    fake_dir = tmp_path / 'bin'
    fake_dir.mkdir()
    fake = fake_dir / 'agent-browser'
    fake.write_text(f'#!{sys.executable}\n{FAKE}')
    fake.chmod(0o755)
    state = tmp_path / 'state'
    state.mkdir()
    page = tmp_path / 'site' / 'page.html'
    page.parent.mkdir()
    page.write_text('<!doctype html><title>t</title>')

    def run(facts, *args, target=None, path=None, fail=''):
        (state / 'facts.json').write_text(json.dumps(facts))
        env = {
            **os.environ,
            'PATH': str(fake_dir) if path is None else path,
            'FAKE_STATE': str(state),
            'FAKE_FAIL': fail,
        }
        done = subprocess.run(
            [
                sys.executable,
                str(script),
                target or str(page),
                '--out',
                str(tmp_path / 'out'),
                *args,
            ],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        calls = (state / 'calls').read_text().splitlines() if (state / 'calls').exists() else []
        return done, calls

    run.page = page
    return run


def test_contrast_matches_wcag_reference_values():
    assert contrast(BLACK, [WHITE]) == pytest.approx(21.0)
    assert contrast(GREY, [WHITE]) == pytest.approx(4.48, abs=0.01)
    assert contrast(WHITE, []) == pytest.approx(1.0)


def test_contrast_composes_translucent_layers_over_the_opaque_one():
    half_black = [0, 0, 0, 128]
    assert contrast(BLACK, [half_black, WHITE]) == pytest.approx(
        contrast(BLACK, [[127, 127, 127, 255]]), abs=0.05
    )
    assert contrast([0, 0, 0, 128], [WHITE]) == pytest.approx(
        contrast([127, 127, 127, 255], [WHITE]), abs=0.05
    )


def test_clean_page_exits_zero_and_renders_each_view_in_order(measure):
    done, calls = measure(views())
    assert done.returncode == 0, done.stdout + done.stderr
    assert 'findings: 0' in done.stdout
    assert calls[0].startswith('open file://')
    assert calls[1:6] == [
        'set viewport 375 812',
        'set media light',
        'wait 200',
        'eval --stdin --json',
        calls[5],
    ]
    assert calls[5].startswith('screenshot ')
    assert calls[5].endswith('375-light.png')
    assert [call for call in calls if call.startswith('set media')] == [
        'set media light',
        'set media dark',
        'set media light',
        'set media dark',
    ]
    assert calls[-1] == 'close'
    assert done.stdout.count('.png') == 4


def test_finding_in_every_view_prints_once(measure):
    done, _ = measure(views(pairs=[pair(colour=GREY)]))
    assert done.returncode == 1
    assert done.stdout.count('contrast 4.5:1 is below') == 1
    assert 'every view: contrast 4.5:1 is below 4.5:1, #777777 on #ffffff' in done.stdout


def test_sideways_scroll_names_the_views_and_elements(measure):
    facts = views()
    for index in (0, 1):
        facts[index].update(scroll=577, wide=['td', 'th'])
    done, _ = measure(facts)
    assert done.returncode == 1
    assert '375 light, 375 dark: page scrolls sideways, 577px in a 375px viewport: td, th' in (
        done.stdout
    )


def test_each_numeric_limit_is_a_finding(measure):
    done, _ = measure(
        views(
            words=501,
            families=['Serif A', 'Sans B'],
            sizes=[12, 13, 14, 16, 20, 32],
            body=15,
            scrollers=['div.table'],
        )
    )
    assert done.returncode == 1
    assert 'every view: 501 visible words, budget 500' in done.stdout
    assert '2 font families outside code: Sans B, Serif A' in done.stdout
    assert '6 font sizes, at most 5' in done.stdout
    assert 'most text is 15px, at least 16px' in done.stdout
    assert 'inner horizontal scroller: div.table' in done.stdout


def test_limits_hold_at_their_boundary(measure):
    done, _ = measure(views(words=500, sizes=[12, 14, 16, 20, 32], body=16))
    assert done.returncode == 0, done.stdout


def test_budget_flag_replaces_the_onepager_budget(measure):
    done, _ = measure(views(words=5000), '--budget', '5500')
    assert done.returncode == 0, done.stdout


def test_page_wide_findings_print_without_a_view(measure):
    done, _ = measure(
        views(
            external=['link https://fonts.example/css'],
            missing=['#cost'],
            unlabelled=['svg'],
            slots=['{{ name }}', '{{ value }}'],
        )
    )
    assert done.returncode == 1
    assert '  page loads a separate file: link https://fonts.example/css' in done.stdout
    assert '  link target is absent from the page: #cost' in done.stdout
    assert '  every view: 1 figures have no <title> linked by aria-labelledby: svg' in done.stdout
    assert '  2 unfilled slots: {{ name }}, {{ value }}' in done.stdout


def test_relative_link_is_checked_against_the_page_directory(measure):
    (measure.page.parent / 'guide.html').write_text('x')
    done, _ = measure(views(relative=['guide.html#run', 'absent.html', '/pub/site/']))
    assert done.returncode == 1
    assert 'relative link names no file: absent.html' in done.stdout
    assert 'guide.html' not in done.stdout.split('findings:')[1]
    assert 'link target, needs the web root: /pub/site/' in done.stdout


def test_text_without_an_opaque_background_is_a_finding(measure):
    done, _ = measure(views(pairs=[pair(layers=[], opaque=False)]))
    assert done.returncode == 1
    assert 'text sits on no opaque background; set one on body' in done.stdout


def test_unknown_background_gives_no_contrast_finding(measure):
    done, _ = measure(views(pairs=[pair(colour=WHITE, layers=[], opaque=False)]))
    assert 'contrast' not in done.stdout.split('findings:')[1]


def test_content_cut_by_a_clipping_parent_is_a_finding(measure):
    facts = views()
    facts[0].update(wide=['table'])
    done, _ = measure(facts)
    assert done.returncode == 1
    assert '375 light: content is cut at the right edge: table' in done.stdout


def test_long_string_without_an_element_still_reports_the_scroll(measure):
    done, _ = measure(views(scroll=1527))
    assert done.returncode == 1
    assert 'page scrolls sideways, 1527px in a 375px viewport: no element found' in done.stdout


def test_page_without_phone_viewport_or_text_is_a_finding(measure):
    done, _ = measure(views(phone=False, words=0))
    assert done.returncode == 1
    assert '  no viewport meta with width=device-width' in done.stdout
    assert '  every view: no visible text' in done.stdout


def test_a_phone_page_without_text_is_a_finding_though_the_desktop_has_some(measure):
    facts = views()
    facts[0].update(words=0, unlabelled=['svg'])
    done, _ = measure(facts)
    assert done.returncode == 1
    assert '  375 light: no visible text' in done.stdout
    assert '  375 light: 1 figures have no <title>' in done.stdout


def test_input_that_is_not_html_exits_two(measure):
    done, calls = measure([{'error': 'not an HTML page'}])
    assert done.returncode == 2
    assert 'page_measure: not an HTML page' in done.stderr
    assert calls[-1] == 'close'


def test_background_image_is_reported_as_not_measured(measure):
    done, _ = measure(views(pairs=[pair(colour=GREY, image=True)]))
    assert done.returncode == 0, done.stdout
    assert 'every view: text on a background image, contrast: p.lead' in done.stdout


def test_unswitched_colour_scheme_is_an_error_not_a_pass(measure):
    done, calls = measure([view(False) for _ in range(4)])
    assert done.returncode == 2
    assert 'did not switch the colour scheme' in done.stderr
    assert calls[-1] == 'close'


def test_browser_failure_exits_two_and_closes_the_session(measure):
    done, calls = measure(views(), fail='screenshot')
    assert done.returncode == 2
    assert 'agent-browser screenshot failed: fake failure' in done.stderr
    assert calls[-1] == 'close'


def test_missing_file_and_missing_browser_exit_two(measure, tmp_path):
    done, calls = measure(views(), target=str(tmp_path / 'absent.html'))
    assert done.returncode == 2
    assert 'no such file' in done.stderr
    assert calls == []
    done, _ = measure(views(), path=str(tmp_path / 'empty'))
    assert done.returncode == 2
    assert 'agent-browser is not on PATH' in done.stderr


BAD_PAGE = """\
<!doctype html><html><head><meta name="viewport" content="width=device-width">
<style>
body { background: #fff; color: #111; font: 15px serif; }
h1 { font-family: sans-serif; }
.dim { color: #999; }
table { width: 700px; }
</style></head><body>
<h1>Name</h1><p class="dim">Grey words here</p><a href="#gone">[gone]</a>
<table><tr><td>one</td><td>two</td></tr></table>
<svg viewBox="0 0 10 10"><rect width="10" height="10"/></svg>
</body></html>
"""


EDGE_PAGE = """\
<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body { background: #fff; color: #111; font: 16px system-ui; }
main { font-size: 11px; overflow: hidden; }
table { width: 700px; }
.gone { visibility: hidden; }
.mark { fill: url("#g"); background: url('data:image/gif;base64,R0lGODlhAQABAAAAACw='); }
</style></head><body><main>
<p title="{{ tip }}">un<em>believ</em>able words: <code>${{ secrets.TOKEN }}</code></p><p>Next
block.</p><p class="gone">hidden words do not count</p>
<a href="#top">[top]</a> <a href="#viewport">[dead]</a>
<table><tr><td>one</td><td>two</td></tr></table>
<svg viewBox="0 0 10 10" role="img" aria-labelledby="t"><title id="t">A square.</title>
<svg viewBox="0 0 5 5"><rect class="mark" width="5" height="5"/></svg></svg>
</main></body></html>
"""


# CI has no browser, so these run only where agent-browser is installed.
@pytest.mark.skipif(shutil.which('agent-browser') is None, reason='agent-browser not installed')
class TestRealBrowser:
    def run(self, pytestconfig, page, out):
        script = pytestconfig.rootpath / 'skills' / 'readme' / 'page_measure.py'
        return subprocess.run(
            [sys.executable, str(script), str(page), '--out', str(out)],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_skeleton_has_no_finding_but_its_slots(self, pytestconfig, tmp_path):
        page = pytestconfig.rootpath / 'skills' / 'readme' / 'onepager.html'
        done = self.run(pytestconfig, page, tmp_path)
        assert 'findings: 1\n' in done.stdout, done.stdout + done.stderr
        assert 'unfilled slots' in done.stdout
        assert sorted(path.name for path in tmp_path.iterdir()) == [
            '1440-dark.png',
            '1440-light.png',
            '375-dark.png',
            '375-light.png',
        ]

    def test_collector_edge_cases(self, pytestconfig, tmp_path):
        page = tmp_path / 'edge.html'
        page.write_text(EDGE_PAGE)
        done = self.run(pytestconfig, page, tmp_path / 'out')
        assert done.returncode == 1, done.stdout + done.stderr
        findings = done.stdout.split('findings:')[1]
        assert 'every view: most text is 11px' in findings
        assert '375 light, 375 dark: content is cut at the right edge: td' in findings
        assert 'link target is absent from the page: #viewport' in findings
        assert '#top' not in findings
        assert '1 unfilled slots: title="{{ tip }}"' in findings
        assert 'secrets.TOKEN' not in findings
        assert 'separate file' not in findings
        assert 'figures have no' not in findings
        assert done.stdout.splitlines()[2].split()[:3] == ['375', 'light', '9'], done.stdout

    def test_bad_page_shows_each_defect(self, pytestconfig, tmp_path):
        page = tmp_path / 'bad.html'
        page.write_text(BAD_PAGE)
        done = self.run(pytestconfig, page, tmp_path / 'out')
        assert done.returncode == 1, done.stdout + done.stderr
        assert '375 light, 375 dark: page scrolls sideways' in done.stdout
        assert 'every view: contrast 2.8:1 is below 4.5:1, #999999 on #ffffff' in done.stdout
        assert 'every view: 2 font families outside code' in done.stdout
        assert 'every view: most text is 15px' in done.stdout
        assert 'link target is absent from the page: #gone' in done.stdout
        assert '1 figures have no <title> linked by aria-labelledby: svg' in done.stdout
