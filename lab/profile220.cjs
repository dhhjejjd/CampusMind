const {transformSync}=require('esbuild')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const box={exports:{}}
require('node:vm').runInNewContext(transformSync(fs.readFileSync('ui/src/services/profileMemory.ts','utf8'),{loader:'ts',format:'cjs'}).code,{module:box})
const {rememberEdit,recoverEdit}=box.exports
const before={interest:'摄影',gap:30,paused:false,quiet:true}
const after={...before,interest:'',gap:15}
const scope={uid:'student',sync:false}
const item=rememberEdit(scope,before,after,500)
assert.equal(rememberEdit(scope,before,before,500),null)
assert.equal(rememberEdit({...scope,uid:''},before,after,500),null)
before.interest='音乐'
assert.equal(recoverEdit(item,scope,after,30499).interest,'摄影')
assert.equal(recoverEdit(item,scope,after,30500),null)
assert.equal(recoverEdit(item,{...scope,sync:true},after,501),null)
assert.equal(recoverEdit(item,{...scope,uid:'other'},after,501),null)
assert.equal(recoverEdit(item,scope,{...after,quiet:false},501),null)
console.log('PASS 220 isolated preference undo and expiry boundary')
