from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).parent))
from ai_gate287 import cases,digest,score
assert len(cases())==100 and len(digest())==64
try:score([{'rules':'other','ai':'boundary','hybrid':'other'}])
except ValueError: print('PASS independent protocol refuses incomplete holdout')
else:raise SystemExit('negative control accepted')
print('PASS independent protocol has 100 frozen semantic cases and three explicit arms')
