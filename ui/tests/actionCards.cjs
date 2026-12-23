/* Run with node ui/tests/actionCards.cjs. Bundle in memory to test the production validator. */
const assert=require('node:assert/strict')
const esbuild=require('esbuild')
const source=esbuild.buildSync({entryPoints:['ui/src/services/actionCards.ts'],bundle:true,platform:'node',format:'cjs',write:false})
const api={}
new Function('module',source.outputFiles[0].text)(api)
const {normalizedCards}=api.exports

const facts=[{id:7,title:'阅读会'}]
const actions=[
  {id:'open-7',type:'openEvent',label:'查看活动',requiresConfirmation:false,target:'/events?id=7'},
  {id:'calendar-7',type:'addToCalendar',label:'加入日历',requiresConfirmation:true,target:'event:7'},
  {id:'booking-7',type:'reviewBooking',label:'核对报名',requiresConfirmation:true,target:'event:7'},
  {id:'graph-7',type:'openGraph',label:'查看关联',requiresConfirmation:false,target:'/chat?graph=1&event=7'},
]
const card=(requiresConfirmation)=>({
  id:'recommendation:7',kind:'recommendation',title:'阅读会',summary:'适合参加',
  requiresConfirmation,actions,
})
assert.equal(normalizedCards({facts,actionCards:[card(true)]}).length,1)
assert.equal(normalizedCards({facts,actionCards:[card(false)]}).length,0)
assert.equal(normalizedCards({facts,actionCards:[{...card(true),actions:actions.map((a,i)=>i? a:{...a,requiresConfirmation:true})}]}).length,0)
console.log('PASS action-card confirmation derivation and strict whitelist')
