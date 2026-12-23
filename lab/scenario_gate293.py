import json
from pathlib import Path
cfg=json.loads(Path('src/main/webapp/assets/campus-config.json').read_text('utf8'))
venues={v.get('name') for v in cfg.get('venues',[])}
assert {'体育馆','田径场','图书馆总馆','图书馆东馆','讲堂群','南教楼'} <= venues
text=Path('ui/src/views/Chat.vue').read_text('utf8')
assert '无障碍' in text or 'avoidSteps' in text
assert '转场时间不足' in text
print('PASS real venue scenario and accessibility/travel constraints are represented')
