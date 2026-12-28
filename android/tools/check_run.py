"""Require complete device evidence for one isolated Android API 34 run."""
from pathlib import Path
import re
import sys

STATUS = ('INSTRUMENTATION_RESULT: status=PASS login, registration, return, empty form, secure window, '
          'synthetic next card, 30 learning paths, account switch and return')
REVIEW_STATUS = 'INSTRUMENTATION_RESULT: status=PASS review login, isolated origin, offline retry, venue task'
CODE = 'INSTRUMENTATION_CODE: -1'
LAYOUT = re.compile(r'INSTRUMENTATION_RESULT: layout=widthDp=([1-9][0-9]*) fontScale=([0-9]+\.[0-9]+) ime=(true|false)')
TIME = re.compile(r'INSTRUMENTATION_RESULT: fixtureDurationMs=([1-9][0-9]*)')


def measurement(raw, target):
    decoded = raw.decode('utf-8', 'replace')
    if 'FAILED' in decoded:
        return None
    # API 34 runner images may add diagnostics to stdout. Only consume the
    # four controlled instrumentation result records.
    lines = [line for line in map(str.strip, decoded.split('\n'))
             if line.startswith('INSTRUMENTATION_RESULT:') or line.startswith('INSTRUMENTATION_CODE:')]
    if len(lines) != 4 or lines[-1] != CODE or lines.count(STATUS) != 1:
        return None
    # Android's result Bundle may enumerate the three keys in any order.
    layouts = [m for line in lines if (m := LAYOUT.fullmatch(line))]
    times = [m.group(1) for line in lines if (m := TIME.fullmatch(line))]
    if len(layouts) != 1 or len(times) != 1:
        return None
    width, scale, keyboard = layouts[0].groups()
    if target != 'base' and (target not in ('320', '390') or
                             (width, scale, keyboard) != (target, '2.0', 'true')):
        return None
    return width, scale, keyboard, times[0]


def passed(raw, target):
    if target == 'review':
        decoded = raw.decode('utf-8', 'replace')
        lines = [line.strip() for line in decoded.splitlines() if line.startswith('INSTRUMENTATION_')]
        return ('FAILED' not in decoded and len(lines) == 3 and lines[-1] == CODE
                and lines.count(REVIEW_STATUS) == 1 and sum(bool(TIME.fullmatch(line)) for line in lines) == 1)
    return measurement(raw, target) is not None


def summary(directory):
    rows = ['### Android API 34 emulator - synthetic navigation',
            '', 'Run | Width (dp) | Font scale | IME visible | Fixture duration (ms)',
            '--- | ---: | ---: | --- | ---:']
    for target in ('base', '320', '390'):
        name = 'navigation.log' if target == 'base' else f'navigation-{target}.log'
        path = directory / name
        if not path.is_file():
            raise SystemExit(f'Missing Android evidence for {target}')
        values = measurement(path.read_bytes(), target)
        if values is None:
            raise SystemExit(f'Invalid Android evidence for {target}')
        rows.append(' | '.join((target, *values)))
    rows.extend(['', 'Fixture duration includes the scripted flow and waits. '
                 'It does not measure cold start or human task time.'])
    return '\n'.join(rows)


def self_test():
    layout = 'INSTRUMENTATION_RESULT: layout=widthDp=320 fontScale=2.0 ime=true'
    timer = 'INSTRUMENTATION_RESULT: fixtureDurationMs=7000'
    valid = '\n'.join([STATUS, timer, layout, CODE])
    cases = [(valid, '320', True), (valid + '\n', 'base', True),
             (valid.replace('\n', '\r\n') + '\r\n', '320', True),
             ('\n'.join([layout, timer, STATUS, CODE]), '320', True),
             (valid.replace('320', '390'), '390', True),
             (valid, '390', False), (valid, 'invalid', False)]
    for bad in ('', STATUS, CODE, valid + '0', valid + '1', valid + 'x', valid[:-2] + '0',
                valid.replace('-1', '-\r1'), valid + '\n' + CODE, valid.replace('login', 'login_FAILED'),
                'INSTRUMENTATION_FAILED: abort\n' + valid, valid + '\nFAILED', STATUS + '\n' + valid,
                valid.replace('true', 'false'), valid.replace('2.0', '1.0'), valid.replace(timer, layout),
                valid.replace('320', '321'), valid.replace('7000', '0'), valid.replace('7000', '7０００'), valid.replace(timer, '')):
        cases.append((bad, '320', False))
    for i, (text, target, expected) in enumerate(cases):
        if passed(text.encode('utf-8'), target) != expected:
            raise AssertionError(i)
    if measurement(valid.encode(), '320') != ('320', '2.0', 'true', '7000'):
        raise AssertionError('measurement fields')
    review = '\n'.join([REVIEW_STATUS, timer, CODE])
    if not passed(review.encode(), 'review') or passed(valid.encode(), 'review'):
        raise AssertionError('review status')
    for bad in (review.replace(timer, ''), review.replace('-1', '0'), review + '\n' + CODE,
                'INSTRUMENTATION_FAILED: abort\n' + review):
        if passed(bad.encode(), 'review'):
            raise AssertionError('incomplete review evidence')
    if passed((valid + '\n  ' + CODE).encode(), '320'):
        raise AssertionError('duplicate exit code')
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / 'navigation.log').write_bytes(valid.replace('true', 'false').encode())
        (folder / 'navigation-320.log').write_bytes(valid.encode())
        wide = folder / 'navigation-390.log'
        for bad in (None, valid, valid.replace('320', '390').replace('true', 'false')):
            if bad is not None:
                wide.write_bytes(bad.encode())
            try:
                summary(folder)
            except SystemExit:
                continue
            raise AssertionError('accepted incomplete or mismatched matrix')
        wide.write_bytes(valid.replace('320', '390').replace('7000', '8000').encode())
        if '390 | 390 | 2.0 | true | 8000' not in summary(folder):
            raise AssertionError('incorrect summary')
    print('PASS', len(cases), 'synthetic instrumentation log cases', file=sys.stderr)


if __name__ == '__main__':
    self_test()
    if len(sys.argv) == 3 and sys.argv[1] == '--summary':
        print(summary(Path(sys.argv[2])))
    elif sys.argv[1:] != ['--self-test']:
        if len(sys.argv) != 3 or not passed(Path(sys.argv[1]).read_bytes(), sys.argv[2]):
            raise SystemExit('Missing or mismatched Android navigation, keyboard or layout evidence')
