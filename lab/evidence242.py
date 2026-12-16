"""Produce artifact identities; validate separately collected rehearsal evidence."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = {'war','apk','web','frontend','ai','model','prompt','commit'}
TESTS = {'checks','integration','emulator','device','models'}


def sha(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def identify():
    commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    result = {'commit': commit}
    for key,rel in [('war','target/ROOT.war'),('apk','android/CampusMind.apk')]:
        if (ROOT/rel).is_file():
            result[key] = sha(ROOT/rel)
    return result


def assess(expected, receipts):
    """Trust boundary: receipts must come from the protected lab, never client input."""
    if not isinstance(expected,dict) or set(expected) != FIELDS:
        raise ValueError('missing or unexpected identity')
    for k,v in expected.items():
        pattern = {'commit':'[a-f0-9]{40}', 'model':'[A-Za-z0-9._/-]{1,100}'}.get(k,'[a-f0-9]{64}')
        if not isinstance(v,str) or not re.fullmatch(pattern,v) or v.lower() in ('unknown','latest','none'):
            raise ValueError('invalid '+k)
    if not isinstance(receipts,dict) or set(receipts)!=TESTS:
        raise ValueError('incomplete test set')
    for name,record in receipts.items():
        if not isinstance(record,dict) or record.get('result') != 'passed' or record.get('identity') != expected:
            raise ValueError('missing or mismatched '+name)
        h=record.get('report_sha256')
        if not isinstance(h,str) or not re.fullmatch('[a-f0-9]{64}',h):
            raise ValueError('missing report digest')


def verify(folder):
    expected=json.loads((folder/'identity.json').read_text('utf8'))
    records=json.loads((folder/'receipts.json').read_text('utf8'))
    assess(expected,records)
    if expected['commit'] != identify()['commit']:
        raise ValueError('wrong checkout')
    for key,rel in [('war','ROOT.war'),('apk','CampusMind.apk')]:
        if sha(folder/rel)!=expected[key]:
            raise ValueError('different '+key)
    for name in TESTS:
        path=folder/(name+'.report')
        if not path.stat().st_size or sha(path)!=records[name]['report_sha256']:
            raise ValueError('report mismatch '+name)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--verify',type=Path)
    args=cli.parse_args()
    if args.verify:
        verify(args.verify)
        print('PASS artifact and receipt consistency only')
    else:
        print(json.dumps(identify(),sort_keys=True))
