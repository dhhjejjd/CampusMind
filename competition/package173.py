"""Internal patch only. Never use the dev archive as an anonymous submission."""
import zipfile,hashlib,re
from pathlib import Path
paths = [
 'competition/package173.py','competition/HANDOFF.md','competition/rules.md','competition/study.html',
 'competition/audit/README.md','competition/audit/test_check.py','competition/audit/check.py',
 'competition/planner/Studio.vue','competition/planner/entry.ts','competition/planner/build.mjs',
 'competition/planner/verify.cjs','competition/planner/browser.cjs','competition/planner/check.cjs',
 'competition/planner/study.cjs','competition/planner/live.cjs','competition/planner/cloud.cjs',
 'ui/src/services/geo.ts','ui/src/services/journey.ts','ui/src/components/Itinerary.vue','ui/src/components/JourneyChoices.vue',
 'ui/src/components/RoadPlans.vue','ui/src/services/noticeLedger.ts','ui/src/components/TodoPanel.vue',
 'package.json','package-lock.json','.github/workflows/ci.yml','lab/daily171.cjs','lab/notify172.cjs','lab/regressions/health134.py',
 'android/src/Api.java','android/src/Main.java','android/tools/bootstrap.py','android/tools/Probe.java',
 'android/tools/Sign.java','android/res/xml/network.xml','android/AndroidManifest.xml','android/README.md','android/build.py',
]
paths+=['work/contest173/'+p for p in ['benchmark.json','roles.log','notify.log','cloud.log','plan1366.png','plan390.png','androidscan.json','standalone.json','finalscan.json']]
folder=Path('outputs/contest173')
files={}
for f in paths:
 b=Path(f).read_bytes()
 if not f.endswith('.png') and re.search(rb'(?i)(sk-[a-z0-9]{20,}|-----BEGIN (?:RSA |EC )?PRIVATE KEY|C:[/\\]+Users[/\\]+[0-9]+|https://[^/@\s]+:[^/@\s]+@)',b):
  raise ValueError(f)
 files[f]=b
with zipfile.ZipFile(folder/'CampusMind-dev.zip','w',zipfile.ZIP_DEFLATED) as z:
 for f,b in files.items():z.writestr(f,b)
 z.writestr('SHA256.txt',''.join(hashlib.sha256(b).hexdigest()+'  '+p+'\n' for p,b in files.items()))
with zipfile.ZipFile(folder/'CampusMind-dev.zip') as z:
 assert z.testzip() is None
 assert len(z.namelist())==len(paths)+1
print('verified',len(paths),'internal files')
