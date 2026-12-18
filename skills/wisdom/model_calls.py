#!/usr/bin/env python3
import dataclasses
import json
import re
import sys
from collections.abc import Iterator

SKILL = re.compile(r'(?<![\w-])skills/([a-z-]+)/([A-Za-z0-9_.-]+\.md)')
TOOLS = ('Write', 'Edit', 'MultiEdit', 'Bash')
READERS = {'cat', 'head', 'tail', 'sed', 'less', 'more', 'bat', 'nl'}
LOADED = re.compile(r'Base directory for this skill: (\S+)')
PIPELINE = re.compile(r'[|;&\n]+')
TEXT_CAP = 20000


@dataclasses.dataclass(frozen=True, slots=True)
class Call:
    transcript: str
    line: int
    day: str
    tool: str
    path: str
    text: str
    skills: list[str]


def reads(part: str) -> bool:
    words = part.split()
    return bool(words) and words[0] in READERS


def note_skills(tool: str, inp: dict[str, object]) -> set[str]:
    seen: set[str] = set()
    if tool == 'Skill':
        seen.add(str(inp.get('skill', '')).split(':')[-1])
    command = str(inp.get('command', ''))[:400]
    if tool == 'Read':
        where = str(inp.get('file_path', ''))
    elif tool == 'Bash':
        where = ' '.join(part for part in PIPELINE.split(command) if reads(part))
    else:
        return seen
    for skill, leaf in SKILL.findall(where):
        seen.add(skill)
        if leaf == 'code.md':
            seen.add('code')
    return seen


def injected_skill(record: dict[str, object]) -> str:
    message = record.get('message')
    content = message.get('content') if isinstance(message, dict) else None
    if isinstance(content, str):
        content = [{'type': 'text', 'text': content}]
    for block in content if isinstance(content, list) else []:
        if isinstance(block, dict) and block.get('type') == 'text':
            found = LOADED.match(str(block.get('text', '')))
            if found:
                return found[1].rstrip('/').rsplit('/', 1)[-1]
    return ''


def written_text(tool: str, inp: dict[str, object]) -> str:
    if tool == 'Write':
        return str(inp.get('content', ''))
    if tool == 'Edit':
        return str(inp.get('new_string', ''))
    if tool == 'Bash':
        return str(inp.get('command', ''))
    edits = inp.get('edits')
    if not isinstance(edits, list):
        return ''
    return '\n'.join(str(e.get('new_string', '')) for e in edits if isinstance(e, dict))


def tool_outcomes(transcript: str) -> dict[str, tuple[int, bool]]:
    errors: dict[str, tuple[int, bool]] = {}
    with open(transcript, errors='replace') as lines:
        for n, raw in enumerate(lines, 1):
            if '"tool_result"' not in raw:
                continue
            try:
                content = json.loads(raw).get('message', {}).get('content')
            except (ValueError, AttributeError):
                continue
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get('type') == 'tool_result':
                    errors[str(block.get('tool_use_id', ''))] = (n, bool(block.get('is_error')))
    return errors


def iter_calls(transcript: str, model: str) -> Iterator[Call]:
    loads: list[tuple[int, set[str]]] = []
    outcomes = tool_outcomes(transcript)
    with open(transcript, errors='replace') as lines:
        for n, raw in enumerate(lines, 1):
            if '"assistant"' not in raw and 'Base directory for this skill' not in raw:
                continue
            try:
                record = json.loads(raw)
            except ValueError:
                continue
            if record.get('type') == 'user':
                if skill := injected_skill(record):
                    loads.append((n, {skill}))
                continue
            message = record.get('message')
            if record.get('type') != 'assistant' or not isinstance(message, dict):
                continue
            content = message.get('content')
            if not isinstance(content, list):
                continue
            wanted = model in str(message.get('model', ''))
            for block in content:
                if not isinstance(block, dict) or block.get('type') != 'tool_use':
                    continue
                tool, inp = str(block.get('name', '')), block.get('input')
                outcome = outcomes.get(str(block.get('id', '')))
                if not isinstance(inp, dict) or outcome is None or outcome[1]:
                    continue
                if wanted and tool in TOOLS:
                    yield Call(
                        transcript,
                        n,
                        str(record.get('timestamp', ''))[:10],
                        tool,
                        str(inp.get('file_path', '')),
                        written_text(tool, inp)[:TEXT_CAP],
                        sorted(set().union(*(s for at, s in loads if at < n))),
                    )
                loads.append((outcome[0], note_skills(tool, inp)))


def main() -> int:
    if len(sys.argv) != 2:
        print(
            'usage: model_calls.py <model-substring> < transcript-paths > calls.jl', file=sys.stderr
        )
        return 2
    for path in sys.stdin:
        for call in iter_calls(path.strip(), sys.argv[1]):
            print(json.dumps(dataclasses.asdict(call)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
