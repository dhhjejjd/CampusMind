"""Internal, offline custody checks. A digest cannot grant distribution rights."""
import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path
from . import candidate206 as source

ROOT = source.ROOT
MEDIA = {'.png','.jpg','.jpeg','.webp','.svg','.glb','.ttf','.woff2','.mp3','.mp4','.wasm','.gz','.geojson'}
RESERVED = {'con','prn','aux','nul',*(f'{p}{i}' for p in ('com','lpt') for i in range(1,10))}


def digest(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def safe(name):
    return (re.fullmatch(r'[\w./ -]+', name) and
            all(x and not x.endswith(('.', ' ')) and x.split('.')[0].lower() not in RESERVED
                for x in name.split('/')))


def verify_runtime(path, expected):
    if not re.fullmatch('[0-9a-f]{64}', expected) or digest(path) != expected:
        raise ValueError('archive identity changed')
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if (len(set(n.casefold() for n in names)) != len(names) or
                not all(safe(n) for n in names) or
                sum(i.file_size for i in z.infolist()) > 600_000_000 or
                any((i.external_attr >> 28) == 10 for i in z.infolist())):
            raise ValueError('unsafe entries')
        records = {}
        for line in z.read('SHA256.txt').decode().splitlines():
            h, name = line.split('  ', 1)
            if name in records or name == 'SHA256.txt':
                raise ValueError('duplicate digest')
            records[name] = h
        if set(records) | {'SHA256.txt'} != set(names) or not {'ROOT.war','CampusMind.apk'} <= records.keys():
            raise ValueError('incomplete manifest')
        for name, h in records.items():
            with z.open(name) as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != h:
                    raise ValueError('payload changed')
        return {k: records[k] for k in ('ROOT.war','CampusMind.apk')}


def inventory():
    files = []
    for folder in ['src/main/webapp/assets','android/res','ui/public']:
        for p in sorted((ROOT/folder).rglob('*')):
            if p.suffix.lower() not in MEDIA or not p.is_file():
                continue
            if p.is_symlink() or not p.resolve().is_relative_to(ROOT):
                raise ValueError('linked media')
            files.append(dict(path=p.relative_to(ROOT).as_posix(), sha256=digest(p),
                              provenance=None, redistribution='UNREVIEWED'))
    return files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--runtime', type=Path)
    parser.add_argument('--sha256')
    args = parser.parse_args()
    if bool(args.runtime) != bool(args.sha256):
        parser.error('runtime and externally recorded SHA-256 must be supplied together')
    parts = source.collect(ROOT)
    blob = source.pack(parts)
    source.verify(blob,parts)
    report = dict(source_candidate=hashlib.sha256(blob).hexdigest(),
                  runtime=verify_runtime(args.runtime,args.sha256) if args.runtime else 'NOT_CHECKED',
                  media=inventory(), blockers=source.BLOCKERS, public_submission='BLOCKED')
    dest = ROOT/'outputs/contest252/internal'
    dest.mkdir(parents=True,exist_ok=True)
    (dest/'review241.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
    (dest/source.ARCHIVE).write_bytes(blob)
    print('verified source',report['source_candidate'],'media',len(report['media']),
          'runtime',bool(args.runtime),'public submission BLOCKED')


if __name__ == '__main__':
    main()
