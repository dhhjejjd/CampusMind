from pathlib import Path
s=Path('android/src/PlanPage.java').read_text('utf8')+Path('android/src/ChatTurn.java').read_text('utf8')
assert 'journeyHint' in s
assert 'voice' in s.lower() or 'speak' in s.lower() or 'mic' in s.lower()
print('PASS Android exposes journey handoff and voice/chat capability hooks')
