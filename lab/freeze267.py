"""Build a deterministic, local release-freeze manifest."""
import hashlib
from pathlib import Path

def freeze(root, commit, paths):
    if not isinstance(commit,str) or len(commit)!=40 or any(c not in '0123456789abcdef' for c in commit.lower()): raise ValueError('commit must be a SHA-1')
    entries=[]
    for name in sorted(set(paths)):
        p=(Path(root)/name).resolve()
        if not p.is_file() or not p.is_relative_to(Path(root).resolve()): raise ValueError('path is outside freeze root')
        data=p.read_bytes(); entries.append({'path':name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)})
    return {'commit':commit,'entries':entries,'status':'pending_manual_clearance','required_review':['source provenance','third-party licenses','team consent','runtime assets','real device']}
