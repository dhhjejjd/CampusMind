"""Independent AI comparison protocol. Cloud output is supplied separately and is never generated here."""
import json, argparse
from pathlib import Path
from ai_gate287 import cases,score,digest

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--responses',type=Path,required=True);a=ap.parse_args()
 data=json.loads(a.responses.read_text('utf8'))
 if data.get('corpus')!=digest():raise ValueError('holdout digest mismatch')
 result=score(data['rows'])
 for arm in ('ai','hybrid'):
  if result[arm]['misroute_rate']>0.03: result[arm]['gate']='fail'
  elif result[arm]['accuracy']<.90: result[arm]['gate']='fail'
  else: result[arm]['gate']='pass'
 result['status']='measured';print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
