const {execFileSync:run}=require('node:child_process')
const opts={stdio:'inherit'}
for(const cmd of ['verify','browser','study','live']) run(process.execPath,['competition/planner/'+cmd+'.cjs'],opts)
run('python',['lab/regressions/health134.py'],opts)
run('python',['-B','competition/audit/test_check.py'],opts)
run('python',['-B','competition/audit/check.py','outputs/contest173/CampusMind.html','--report','work/contest173/standalone.json'],opts)
