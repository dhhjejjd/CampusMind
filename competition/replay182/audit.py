"""Offline observer audit. Inputs are unquoted, fixed-schema bridge179 exports."""
import argparse
import json
import re
from itertools import combinations
from pathlib import Path
from statistics import median

HEADER = ("schema,source,id,group,sequence,round,method,scene,firstSeconds,reviewSeconds,seconds,"
          "before,after,beforeFeasible,afterFeasible,beforeReason,afterReason,beforeOptimal,"
          "afterOptimal,beforePoints,afterPoints,beforeWalk,afterWalk,affected,changed,maintained,"
          "recovered,clicks,errors,hints,accept,rating")
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"
ORDERS = ("AX_BY_BX_AY", "AY_BX_BY_AX", "BX_AY_AX_BY", "BY_AX_AY_BX")
METRES = {(0,1):(497,497),(0,2):(848,1583),(0,3):(977,1100),
          (1,2):(801,1086),(1,3):(603,603),(2,3):(483,483)}


class Invalid(ValueError):
    pass


def check(ok, label):
    if not ok:
        raise Invalid(label)


def evaluate(scene, closed, ids):
    # Independent task sheet transcription. 1.2 m/s = 6/5 m/s.
    sheet = {1:(1,855,900,4), 2:(3,860,918,1), 3:(2,920,970,1),
             4:(1,987 if scene == 'Y' else 985,1030,4), 5:(3,935,990,1), 6:(2,1045,1110,1)}
    if not ids:
        return 'unfinished', 0, 0
    place, end, score, walk = 0, 840, 0, 0
    for i in ids:
        to, start, finish, points = sheet[i]
        m = METRES[tuple(sorted((place,to)))][closed] if to != place else 0
        seconds = (5*m+5)//6
        if end > start:
            return 'overlap_or_order', 0, 0
        if (start-end)*60 < seconds+300:
            return 'transfer', 0, 0
        place, end, score, walk = to, finish, score+points, walk+seconds
    return 'ok', score, walk


def ranked(scene, closed):
    choices = []
    for length in range(1,4):
        for ids in combinations(range(1,7), length):
            reason, score, walk = evaluate(scene, closed, ids)
            if reason == 'ok':
                choices.append((score, -walk, ids))
    return sorted(choices, reverse=True)


BEST = {(s,c): ranked(s,c)[0][:2] for s in 'XY' for c in (False,True)}


def grade(r):
    scene = r['scene']
    derived = {}
    for key, closed in [('before',False), ('after',True)]:
        raw = r[key]
        check(re.fullmatch(r'0|[1-6](?:\|[1-6]){0,2}', raw), 'selection')
        ids = [] if raw == '0' else list(map(int,raw.split('|')))
        check(len(set(ids)) == len(ids), 'duplicate_stop')
        reason, score, walk = evaluate(scene,closed,ids)
        derived.update({key+'Reason':reason, key+'Feasible':reason == 'ok',
                        key+'Points':score, key+'Walk':walk,
                        key+'Optimal':(score,-walk) == BEST[(scene,closed)]})
        if not closed:
            valid = evaluate(scene,True,ids)[0] == 'ok'
    ok = derived['beforeFeasible']
    same = r['before'] == r['after']
    derived.update(affected=not valid if ok else 'NA',
                   changed=not same if '0' not in (r['before'],r['after']) else 'NA',
                   maintained=int(same) if ok and valid else 'NA',
                   recovered=int(derived['afterFeasible']) if ok and not valid else 'NA')
    for key, value in derived.items():
        check(r[key] == (str(value).lower() if isinstance(value,bool) else str(value)), 'grade_'+key)


def millis(value):
    check(re.fullmatch(r'(?:0|[1-9][0-9]{0,8})\.[0-9]{3}',value), 'seconds')
    return int(value.replace('.',''))


def lines(path):
    with path.open('rb') as f:
        data = f.read(65537)
    check(len(data) <= 65536, 'size')
    return data.decode('utf-8-sig').replace('\r\n','\n').removesuffix('\n').split('\n')


def read_pair(path, source, withdrawn, seen):
    header, *records = lines(path)
    check(header == HEADER, 'schema')
    check(len(records) == 4, 'missing_or_extra_round')
    rows = []
    for record in records:
        cells = record.split(',')
        check(len(cells) == len(HEADER.split(',')), 'columns')
        r = dict(zip(HEADER.split(','), cells))
        check(r['source'] == source and r['schema'] == 'bridge179', 'source_or_schema')
        check(re.fullmatch(UUID,r['id']), 'random_code')
        check(r['sequence'] in ORDERS and r['group'] in ('学生','学生干部','社团负责人','志愿者','管理人员'), 'group_or_order')
        if rows:
            check(all(r[k] == rows[0][k] for k in ('id','sequence','group')), 'pair_mismatch')
        expected = r['sequence'].split('_')[len(rows)]
        check(r['round'] == str(len(rows)+1) and (r['method'],r['scene']) == tuple(expected), 'order')
        rows.append(r)
    code = rows[0]['id']
    if code in withdrawn:
        return None
    check(code not in seen, 'duplicate_export')
    seen.add(code)
    for r in rows:
        check(abs(millis(r['seconds'])-millis(r['firstSeconds'])-millis(r['reviewSeconds'])) <= 1, 'timer')
        for key in ('clicks','errors','hints'):
            check(re.fullmatch(r'0|[1-9][0-9]{0,3}',r[key]), 'metrics')
        check(r['rating'] in ('','1','2','3','4','5'), 'rating')
        check(r['accept'] == '不适用' or r['method'] == 'B' and r['accept'] in ('是','否'), 'accept')
        grade(r)
    return {r['method']+r['scene']:r for r in rows}


def ratio(rows, key):
    eligible = [r[key] for r in rows if r[key] != 'NA']
    count = eligible.count('1')
    return {'yes':count, 'eligible':len(eligible), 'rate':count/len(eligible) if eligible else None}


def summary(pairs):
    result = {}
    for scene in 'XY':
        cell = {}
        for m in 'AB':
            rows = [p[m+scene] for p in pairs]
            cell[m] = {'n':len(rows), 'recovered':ratio(rows,'recovered'), 'maintained':ratio(rows,'maintained'),
                       'after':{reason:sum(r['afterReason'] == reason for r in rows)
                                for reason in ('ok','unfinished','overlap_or_order','transfer')},
                       **{k:sum(int(r[k]) for r in rows) for k in ('clicks','errors','hints')}}
        for key in ('seconds','firstSeconds','reviewSeconds'):
            delta = [millis(p['B'+scene][key]) - millis(p['A'+scene][key]) for p in pairs]
            cell[key+'_median_B_minus_A'] = median(delta) / 1000
        result[scene] = cell
    return result


def audit(paths, source='synthetic', withdrawal=None):
    check(source in ('synthetic','consented'), 'source')
    check(source != 'consented' or withdrawal is not None, 'withdrawal_file_required')
    removed = set()
    if withdrawal is not None:
        for code in lines(withdrawal):
            if code:
                check(re.fullmatch(UUID,code), 'withdrawal_file')
                removed.add(code)
    check(paths, 'no_files')
    pairs, seen = [], set()
    for index,path in enumerate(paths,1):
        try:
            pair = read_pair(path,source,removed,seen)
        except Invalid as exc:
            raise Invalid('file_'+str(index)+'_'+str(exc)) from None
        if pair:
            pairs.append(pair)
    n = len(pairs)
    result = {'source':source, 'pairs':n, 'excluded_files':len(paths)-n}
    if not n or source == 'consented' and n < 5:
        return dict(result,status='suppressed' if n else 'no_pairs')
    result.update(status='reviewed',aggregate=summary(pairs))
    if source == 'synthetic':
        result['by_sequence'] = {s:summary(group) for s in ORDERS
                                 if (group := [p for p in pairs if p['AX']['sequence'] == s])}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', type=Path, nargs='+')
    parser.add_argument('--source', choices=('synthetic','consented'), default='synthetic')
    parser.add_argument('--withdrawn', type=Path)
    args = parser.parse_args()
    try:
        result = audit(args.files, args.source, args.withdrawn)
    except (Invalid,OSError,UnicodeError) as exc:
        result = {'status':'rejected','reason':str(exc) if isinstance(exc,Invalid) else 'file_or_encoding'}
    print(json.dumps(result,indent=2))
    return 0 if result['status'] == 'reviewed' else 2


if __name__ == '__main__':
    raise SystemExit(main())
