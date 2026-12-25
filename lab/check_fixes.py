"""Check that every indexed correction has a note and a runnable CI entry."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
docs = ROOT / 'docs'
ci = (ROOT / '.github/workflows/ci.yml').read_text('utf-8')
# Only count direct invocations in the normal checks job. A path in
# a comment or a manual model job must not satisfy a regression link.
def routine_commands(ci):
    checks = re.split(r'(?m)^  [\w-]+:', ci.split("\n  checks:\n", 1)[1], maxsplit=1)[0]
    checks = re.sub(r'(?m)^ *#.*$', '', checks)
    return set(re.findall(r'(?m)(?:^ +(?:- run: )?|&& +)(?:[A-Z_]+="[^"\n]*" +)*(?:node|python3?)(?: -B)? +([\w./-]+)(?=\s|$)', checks))

commands = routine_commands(ci)
probe = """
  checks:
      - run: python -B lab/ok.py
      # && node lab/disabled.cjs
      - run: echo lab/not_a_command.py
  models:
      - run: node lab/manual.cjs
"""
if routine_commands(probe) != {"lab/ok.py"}:
    raise ValueError("routine command detection failed")
notes = set()
for row in (docs / 'FIXES.md').read_text('utf-8').splitlines():
    if not row.startswith('|') or row.startswith(('|出现的问题|', '|---')):
        continue
    symptom, link, impl, test = [s.strip() for s in row.strip('|').split('|')]
    name = re.fullmatch(r'\[[^\]]+\]\((fixes/FIX[0-9]+-[a-z0-9-]+\.md)\)', link)
    if not symptom or not name or name[1] in notes:
        raise ValueError('invalid or duplicate correction: '+row)
    notes.add(name[1])
    for f in (docs / name[1], ROOT / impl, ROOT / test):
        if not f.resolve().is_relative_to(ROOT) or not f.is_file() or not f.stat().st_size:
            raise ValueError('missing file: '+str(f))
    if test not in commands:
        raise ValueError('missing CI command: '+test)
actual = {f'fixes/{f.name}' for f in (docs / 'fixes').glob('FIX[0-9]*-*.md')}
if not notes or notes != actual:
    raise ValueError('index mismatch: '+str(notes ^ actual))
print('PASS',len(notes),'corrections linked to notes, implementation and CI entries')
