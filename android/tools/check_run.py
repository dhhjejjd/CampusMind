"""Validate one offline Instrumentation result, without trusting a success substring."""
from pathlib import Path
import sys

STATUS = ('INSTRUMENTATION_RESULT: status=PASS login, registration, return, empty form, secure window, '
          'synthetic next card, 30 learning paths, account switch and return')
CODE = 'INSTRUMENTATION_CODE: -1'


def passed(raw):
    lines = raw.decode('utf-8').replace('\r\n', '\n').removesuffix('\n').split('\n')
    if any('\r' in line or '\x00' in line for line in lines):
        return False
    # Reject additional result codes and unrelated diagnostics, even alongside a valid summary.
    return lines == [STATUS, CODE]


def self_test():
    valid = STATUS + '\n' + CODE
    cases = [(valid, True), (valid + '\n', True), (valid.replace('\n', '\r\n') + '\r\n', True)]
    for bad in ('', STATUS, CODE, valid + '0', valid + '1', valid + 'x', valid[:-2] + '0',
                valid.replace('-1', '-\r1'), valid + '\n' + CODE, valid.replace('login', 'login_FAILED'),
                'INSTRUMENTATION_FAILED: abort\n' + valid, valid + '\nFAILED', STATUS + '\n' + valid):
        cases.append((bad, False))
    for i, (text, expected) in enumerate(cases):
        if passed(text.encode('utf-8')) != expected:
            raise AssertionError(i)
    print('PASS', len(cases), 'synthetic instrumentation log cases')


if __name__ == '__main__':
    self_test()
    if sys.argv[1:] != ['--self-test']:
        if len(sys.argv) != 2 or not passed(Path(sys.argv[1]).read_bytes()):
            raise SystemExit('Expected one successful Android learning and navigation run')
