"""JVM Android transport and Web Vue component share offline server responses. Run after mvn package."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from frozen244 import cases, digest

ROOT = Path(__file__).resolve().parents[1]


def check(value, message):
    if not value:
        raise ValueError(message)


def run(*cmd, input_data=b''):
    return subprocess.run(cmd, cwd=ROOT, input=input_data, check=True, timeout=110,
                          stdout=subprocess.PIPE).stdout


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':'))


def compare(native, web):
    check(len(native) == len(web) == 120, 'missing cases')
    for number, (a, b) in enumerate(zip(native, web)):
        check(canonical(a) == canonical(b), f'semantic mismatch at {number}')
    check(sum(x['mode'] == 'rule' for x in web) == 12 and
          sum(x['mode'] == 'manual' for x in web) == 108, 'shared classifier regression')
    for case, response in zip(cases(), web, strict=True):
        if response["mode"] == "rule":
            check(response["candidates"][0]["key"] == case["gold"],
                  "wrong first candidate at " + case["id"])
    # Frozen semantic output on the synthetic 244 corpus. This is not a correctness score.
    digest = hashlib.sha256(canonical(web).encode()).hexdigest()
    check(digest == '595f81851fa10aa3b19ecf6cfd6beb1f592aadae20fb7ec886b996aa1eccbf56',
          'shared response drift: review both clients against the frozen cases')


def regression_checks(rows):
    # Deliberate negative controls: loss, type coercion and shared client regressions.
    from copy import deepcopy
    coerced = deepcopy(rows)
    candidate = next(row for row in coerced if row['mode'] == 'rule')
    check(type(candidate['clarify']) is bool, 'clarification flag must be boolean')
    candidate['clarify'] = int(candidate['clarify'])
    wrong = deepcopy(rows)
    first = next(row for row in wrong if row['mode'] == 'rule')
    first['candidates'].reverse()
    changed = deepcopy(rows)
    changed[-1]['question'] += '!'
    abstain = [{'mode': 'manual'}] * 120
    for a, b, reason in ((rows, rows[:-1], 'missing cases'),
                         (rows, coerced, 'semantic mismatch'),
                         (abstain, abstain, 'shared classifier regression'),
                         (wrong, wrong, 'wrong first candidate'),
                         (changed, changed, 'shared response drift')):
        try:
            compare(a, b)
        except ValueError as error:
            if str(error).startswith(reason):
                continue
            raise
        raise AssertionError('negative control accepted: ' + reason)
    print('PASS gates reject missing cases, bool-as-int, shared abstention and shared drift')


def main():
    jar = Path(os.getenv("CAMPUS_ANDROID_TOOLS", ".runtime/android-tools")).resolve()/"json.jar"
    check(hashlib.sha256(jar.read_bytes()).hexdigest() ==
          '3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed', "verified org.json required")
    rows = cases()
    check(digest() == (ROOT/'lab/frozen244.sha256').read_text().strip() and len(rows) == 120, 'fixed corpus')
    with tempfile.TemporaryDirectory() as tmp:
        cp = os.pathsep.join([tmp, 'target/classes', 'target/ROOT/WEB-INF/lib/*'])
        options = ['javac', '--release', '17', '-encoding', 'UTF-8', '-proc:none', '-d', tmp, '-cp']
        run(*options, cp, 'lab/Practice253.java', 'lab/Mobile255.java')
        raw = ''.join(row['text']+'\n' for row in rows).encode()
        corpus = json.loads(run('java', '-cp', cp, 'campus.Mobile255', input_data=raw))
        check([r['text'] for r in corpus] == [r['text'] for r in rows], 'response order')
        practice = json.loads(run('java', '-cp', cp, 'campus.Practice253'))
        check(canonical(practice) == canonical(json.loads((ROOT/'android/device/lesson255.json').read_text(encoding='utf-8'))),
              'Android instrumentation fixtures drifted from the current classifier or exercise bank')
        payload = json.dumps({'corpus': corpus, 'practice': practice}, ensure_ascii=False).encode()
        run(*options, jar, 'android/src/Api.java', 'android/src/ChatTurn.java', 'android/src/HelpApi.java',
            'android/tests/HelpApiTest.java', 'android/tests/Lesson255Test.java')
        cp = os.pathsep.join([tmp, str(jar)])
        prefix = 'app.campusmind.mobile.'
        print(run('java', '-cp', cp, prefix+'HelpApiTest').decode().strip())
        native = json.loads(run('java', '-cp', cp, prefix+'Lesson255Test', input_data=payload))
        web = json.loads(run('node', 'lab/mobile255.cjs', input_data=payload))
        compare(native, web)
        regression_checks(web)
        print('PASS Android JVM + Vue browser: 120 shared responses,',
              sum(x['mode'] == 'rule' for x in web), 'pairs, remaining manual')
        print('PASS Android JVM: 30 practice paths, forms, stale state, identity changes, legacy')
        print('PASS local before optional supplement, single-use supplement state, full-width whitespace rejected')
        print('PASS 400/404/405/501 manual fallback, no automatic retries, 429 keeps selection')
        print('PASS 6 synthetic chat roles: read-only form, status/stream, role switch, reply binding')
        print('PASS streamed chat: cumulative limit, incomplete, error, duplicate and malformed final frames')
        print('PASS edit in flight: 401/403 still deny, 400/404/405/429/501 cannot clear new selection')
        print('Offline only. Not device, model accuracy or educational outcomes.')


if __name__ == '__main__':
    main()
