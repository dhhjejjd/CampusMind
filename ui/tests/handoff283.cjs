const assert=require('node:assert/strict')
const {outputFiles}=require('esbuild').buildSync({entryPoints:['ui/src/services/agentJourney.ts'],bundle:true,platform:'node',format:'cjs',write:false})
const api={}
new Function('module',outputFiles[0].text)(api)
const event={id:1,revision:3,starts:2000,ends:2500,place:'体育馆',phase:'live'}
const plan={owner:'student',eligible:true,revision:2,saved:[event],gap:20,journey:{day:'today',period:'下午',theme:'运动',avoid:'',strategy:'walk',expires:1900}}
const resume=(override={},live=event,time=1899)=>api.exports.resumeJourney({...plan,...override},'student',2,time,[live])
assert.deepEqual(resume(),{constraints:{day:'today',period:'下午',theme:'运动',avoid:'',gap:20},strategy:'walk'})
for(const bad of [{owner:'other'},{eligible:false},{journey:undefined},{revision:3},{gap:200},{journey:{...plan.journey,theme:'test'}}])assert.equal(resume(bad),undefined)
for(const change of [{revision:4},{place:'田径场'},{phase:'closed'},{starts:1820}])assert.equal(resume({},{...event,...change}),undefined)
assert.equal(resume({},event,1900),undefined)
console.log('PASS 12 journey continuation cases')
