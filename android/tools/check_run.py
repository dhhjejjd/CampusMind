"""Require complete device evidence for one isolated Android API 34 run."""
from pathlib import Path
import re
import sys

STATUS = ('INSTRUMENTATION_RESULT: status=PASS login, registration, return, empty form, secure window, '
          'synthetic next card, 30 learning paths, account switch and return')
CODE = 'INSTRUMENTATION_CODE: -1'
LAYOUT = re.compile(r'INSTRUMENTATION_RESULT: layout=widthDp=([1-9][0-9]*) fontScale=([0-9]+\.[0-9]+) ime=(true|false)')
TIME = re.compile(r'INSTRUMENTATION_RESULT: fixtureDurationMs=[1-9][0-9]*')


def passed(raw, target):
    decoded = raw.decode('utf-8', 'replace')
    if 'FAILED' in decoded:
        return False
    # API 34 runner images may add diagnostics to stdout. Only consume the
    # four controlled instrumentation result records.
    lines = [line.strip() for line in decoded.replace('\r\n', '\n').split('\n')
             if line.startswith('INSTRUMENTATION_RESULT:') or line.startswith('INSTRUMENTATION_CODE:')]
    if len(lines) != 4 or lines[-1] != CODE or lines.count(STATUS) != 1:
        return False
    # Android's result Bundle may enumerate the three keys in any order.
    layouts = [m for line in lines if (m := LAYOUT.fullmatch(line))]
    if len(layouts) != 1 or sum(bool(TIME.fullmatch(line)) for line in lines) != 1:
        return False
    width, scale, keyboard = layouts[0].groups()
    if target == 'base':
        return True
    return target in ('320', '390') and (width, scale, keyboard) == (target, '2.0', 'true')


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
    print('PASS', len(cases), 'synthetic instrumentation log cases')


if __name__ == '__main__':
    self_test()
    if sys.argv[1:] != ['--self-test']:
        if len(sys.argv) != 3 or not passed(Path(sys.argv[1]).read_bytes(), sys.argv[2]):
            raise SystemExit('Missing or mismatched Android navigation, keyboard or layout evidence')
