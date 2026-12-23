// Exercise local handoff intent without importing the app or using network.
const {transformSync}=require('esbuild')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const box={exports:{}}
require('node:vm').runInNewContext(transformSync(fs.readFileSync('ui/src/services/helpHandoff.ts','utf8'),{loader:'ts',format:'cjs'}).code,{module:box})
const {helpHandoff}=box.exports
for(const prefix of ['学习求助：','转为求助草稿: ','帮我找同学讲解 ']){
  const next=helpHandoff(prefix+'我没听懂')
  assert.equal(next.explicit,true)
  assert.equal(next.text,'我没听懂')
}
assert.equal(helpHandoff('学习求助').text,'')
assert.equal(helpHandoff('那道题怎么做？').explicit,false)
for (const query of ['不要学习求助：打开日历','帮我报名','学习求助有哪些功能',''])assert.equal(helpHandoff(query),null)
console.log('PASS draft handoff recognizer, no implicit send')
