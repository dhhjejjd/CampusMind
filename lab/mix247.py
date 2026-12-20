"""Exercise the existing owner preview, under explicit demo and privacy defaults."""
import os
import subprocess
import secrets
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
    require('change' not in data, 'ordinary preview cannot authorize equivalent explanations')
    goal = dict(sameGoal=1, topic='boundary', slotA=wish.a, starts=wish.b, snapshot=data['snapshot'])
    for user in ('club2', *mix.VOTERS):
        wish.post(user, 'mix', 403, place=mix.PLACE, **goal)
    for code, fields in [(400, {'sameGoal': 0}), (400, {'priorLosses': 2}), (409, {'topic': 'travel'}),
                         (409, {'slotA': wish.a + 1}), (409, {'starts': wish.b + 1})]:
        wish.post('club', 'mix', code, place=mix.PLACE, **(goal | fields))
    wish.post('club', 'mix', 409, place=mix.PLACE, **{k: v for k, v in goal.items() if k != 'snapshot'})
    compared = mix.preview(wish, **goal)['change']
    require(set(compared) == {'remaining', 'extended', 'budget', 'protectedCount', 'missingTime',
                              'noShortSeat', 'belowMinimum', 'full', 'historyKnown', 'exact'}, 'only aggregate preview')
    require(compared['historyKnown'] is False and compared['budget'] == 60, 'real history cannot be assumed')
    for key, expected in [('remaining', (4, 60, 3, 1, 2)), ('extended', (6, 75, 3, 3, 0))]:
        result = compared[key]
        require((result['plan']['covered'], result['minutes'], result['changed'], result['moved'],
                 result['lost']) == expected and result['added'] == 0, 'cover, minutes and changes')
    require(data == mix.preview(wish), 'goal attestation cannot carry over')
    if browser:
        env = {k: v for k, v in os.environ.items() if k.upper() == 'CAMPUS_BROWSER'
               or not k.upper().startswith(('CAMPUS_', 'AI_', 'DASHSCOPE', 'DEEPSEEK', 'OPENAI', 'OLLAMA', 'DIFY', 'CM_'))}
        env.update(CAMPUS_FIXTURE_PORT=str(site.port), CAMPUS_UI_ACCOUNTS=str(site.vault), CM_WISH_ID=wish.id)
        subprocess.run(['node', 'lab/mix247.cjs'], cwd=mix.fixture.ROOT, check=True, timeout=120, env=env)
    for uid in mix.ONLY_B:
        mix.decide(wish, uid, False)
    mix.stale(wish, data['snapshot'])
    wish.post('club', 'mix', 409, place=mix.PLACE, **goal)
    next_goal = goal | {'snapshot': mix.preview(wish)['snapshot']}
    refreshed = mix.preview(wish, **next_goal)['change']
    require(refreshed['missingTime'] == 2 and refreshed['extended']['plan']['covered'] == 4,
            'withdrawn consent must remove both short choices')
    print('PASS explicit same-goal preview, both budgets, stale refusal, no history or assignment disclosure')
    update = mix.preview(wish)['outage']
    require(update['extraCovered'] == update['extraMinutes'] == 0 and update['noMatchingTime'] == 2,
            'withdrawal changes both feasibility and cost')
    mix.unchanged(site, slot)
    for uid in mix.ONLY_B:
        mix.decide(wish, uid, True)
    before_outsider = mix.preview(wish)
    require(before_outsider['withPeer']['peer'] == 2, 'restore two allowed short seats')
    # A synthetic participant outside the declared fixture disables disclosure.
    user = 'trial259_outside'
    form = dict(user=user, password=secrets.token_urlsafe(24))
    mix.fixture.call(site.port, '/api/auth/register', form=form)
    site.tokens[user] = mix.fixture.call(site.port, '/api/auth/login', form=form)[1]['token']
    wish.vote(user, 1)
    mix.stale(wish, before_outsider['snapshot'])
    default = mix.preview(wish, **{k: v for k, v in next_goal.items() if k != 'snapshot'})
    require(default['demo'] is False and default['snapshot'] == '' and set(default) == {
        'demo', 'snapshot', 'summary', 'aOpen', 'bOpen', 'overlap', 'changeNote'
    }, 'mixed fixture exposed participant counts')
    print('PASS outside synthetic roster disables detailed preview')
    print('PASS loss of room: 60 min/4, separately 75 min/6; revocation removes added seats', flush=True)


if __name__ == '__main__':
    mix.isolated(False, False)
    with patch.object(mix, 'check_demo', outage_case):
        mix.isolated(True, True)
