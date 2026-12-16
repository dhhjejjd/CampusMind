"""Exercise the existing owner preview, under explicit demo and privacy defaults."""
import os
import subprocess
from unittest.mock import patch
import mix196 as mix
from plan_save175 import require


def outage_case(site, browser):
    wish = mix.seed(site, 6)
    slot = mix.offer(wish)
    for uid in mix.ONLY_B:
        mix.decide(wish, uid, True)
    data = mix.preview(wish)
    outage = data['outage']
    require(data['equalBudget']['limitMinutes'] == 120, 'initial time')
    require(outage['fixed']['limitMinutes'] == 60 and outage['fixed']['plan']['covered'] == 4,
            'do not count the closed room or add a free short session')
    require(outage['extraMinutes'] == 15 and outage['extraCovered'] == 2 and outage['unmet'] == 0,
            'short session must have a separate cost')
    if browser:
        env = {k: v for k, v in os.environ.items() if k.upper() == 'CAMPUS_BROWSER'
               or not k.upper().startswith(('CAMPUS_', 'AI_', 'DASHSCOPE', 'DEEPSEEK', 'OPENAI', 'OLLAMA', 'DIFY', 'CM_'))}
        env.update(CAMPUS_FIXTURE_PORT=str(site.port), CAMPUS_UI_ACCOUNTS=str(site.vault), CM_WISH_ID=wish.id)
        subprocess.run(['node', 'lab/mix247.cjs'], cwd=mix.fixture.ROOT, check=True, timeout=120, env=env)
    for uid in mix.ONLY_B:
        mix.decide(wish, uid, False)
    mix.stale(wish, data['snapshot'])
    update = mix.preview(wish)['outage']
    require(update['extraCovered'] == update['extraMinutes'] == 0 and update['noMatchingTime'] == 2,
            'withdrawal changes both feasibility and cost')
    mix.unchanged(site, slot)
    print('PASS loss of room: 60 min/4, separately 75 min/6; revocation removes added seats', flush=True)


if __name__ == '__main__':
    mix.isolated(False, False)
    with patch.object(mix, 'check_demo', outage_case):
        mix.isolated(True, True)
