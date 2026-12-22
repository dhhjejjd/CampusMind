from pathlib import Path
s=Path('android/src/PlanPage.java').read_text('utf8')
assert 'journeyHint' in s
assert '我的计划' in s or '计划' in s
print('PASS Android exposes journey handoff and plan status hooks')
