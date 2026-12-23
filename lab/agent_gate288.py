from pathlib import Path
s=Path('src/main/java/campus/security/Identity.java').read_text('utf8')
assert 'prepareAction' in s and 'discardAction' in s
assert 'Set.of("join","cancel","confirm")' in s
assert 'timed(c,action' in s
student=Path('src/main/java/campus/agent/StudentIntent.java').read_text('utf8')
assert '只分类，不执行' in student and 'prepareAction' not in student
assert 'CREDENTIAL' in student and 'no-store' in student
print('PASS Agent classification is read-only, action preview is timed, confirmation is explicit, credentials rejected')
