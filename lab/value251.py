"""Offline, aggregate-only three-arm pilot. No network or identity fields."""
import argparse
import json
import re
from pathlib import Path

ARMS=('group_sheet','calendar_vote','campus')
COUNTS=('assigned','scheduled','attended','helped','withdrawn','lost','assistant_minutes',
        'total_cents','elapsed_seconds','overbooked','duplicate','disclosed')


def template():
    return dict(kind='NO_DATA',authorized=False,closed=False,reviewed=False,
                protocol_sha256='',arms={a:dict.fromkeys(COUNTS,None) for a in ARMS})


def check(ok):
    if not ok:
        raise ValueError('invalid, unreviewed or inconsistent pilot record')


def analyze(data):
    if data==template():
        return {'status':'NO_DATA'}
    check(type(data) is dict and set(data)==set(template()))
    check(data['kind'] in ('SYNTHETIC','PILOT'))
    check(all(data[k] is True for k in ('authorized','closed','reviewed')))
    check(isinstance(data['protocol_sha256'],str) and re.fullmatch('[a-f0-9]{64}',data['protocol_sha256']))
    check(isinstance(data['arms'],dict) and set(data['arms'])==set(ARMS))
    visible=True
    out={}
    risks=False
    for arm in ARMS:
        r=data['arms'][arm]
        check(type(r) is dict and set(r)==set(COUNTS))
        check(all(type(v) is int and 0<=v<=10**12 for v in r.values()))
        n=r['assigned']
        check(n>0 and n>=r['scheduled']>=r['attended']>=r['helped'])
        check(r['withdrawn']+r['lost']+r['helped']<=n)
        check(r['assistant_minutes']>0 and (r['elapsed_seconds']>0)==(r['scheduled']>0))
        risks |= bool(r['overbooked'] or r['duplicate'] or r['disclosed'])
        # Suppress the whole report, including differences that allow reconstruction.
        visible &= n>=10 and all(not v or v>=5 for v in
            [r['withdrawn'],r['lost'],r['scheduled'],r['attended'],r['helped'],
             n-r['scheduled'],r['scheduled']-r['attended'],r['attended']-r['helped'],
             n-r['withdrawn']-r['lost']-r['helped']])
        out[arm]=dict(n=n,scheduled=r['scheduled'],attended=r['attended'],helped=r['helped'],
                      withdrawal=r['withdrawn']/n,lost=r['lost']/n,
                      effective_rate=r['helped']/n,attendance_rate=r['attended']/n,
                      mean_seconds_to_schedule=r['elapsed_seconds']/r['scheduled'] if r['scheduled'] else None,
                      helped_per_hour=60*r['helped']/r['assistant_minutes'],
                      cny_per_help=r['total_cents']/100/r['helped'] if r['helped'] else None)
    status='STOP' if risks else 'SUPPRESSED' if not visible else data['kind']
    if risks or not visible:
        return dict(status=status)
    return dict(status=status,protocol=data['protocol_sha256'],arms=out,
                effective_delta_pp={a:100*(out['campus']['effective_rate']-out[a]['effective_rate']) for a in ARMS[:2]})


def strict(pairs):
    check(len(dict(pairs))==len(pairs))
    return dict(pairs)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('file',nargs='?',type=Path)
    parser.add_argument('--template',action='store_true')
    args=parser.parse_args()
    data=json.loads(args.file.read_text('utf-8-sig'),object_pairs_hook=strict) if args.file else template()
    report=template() if args.template else analyze(data)
    print(json.dumps(report,indent=2))
    if report.get('status')=='STOP':
        raise SystemExit(2)
