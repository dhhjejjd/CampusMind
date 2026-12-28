'use strict'

const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const esbuild = require('esbuild')

const source = fs.readFileSync(path.resolve(__dirname, '../src/agentWorkflowRouting.ts'), 'utf8')
const compiled = esbuild.transformSync(source, {loader:'ts', format:'cjs'}).code
const loaded = {exports:{}}
new Function('exports', 'module', compiled)(loaded.exports, loaded)
const {workflowEligible, shouldAutoRouteWorkflow} = loaded.exports
const student = {staffMode:false, mode:'regular', graph:false}

for (const text of ['请问国家奖学金申请条件是什么？', '帮我查一下请假规定']) {
  assert.equal(workflowEligible(text, student), true, 'explicit button remains available: ' + text)
  assert.equal(shouldAutoRouteWorkflow(text, student), false, 'knowledge query must stay in chat: ' + text)
}

for (const text of [
  '明天下午两点高数课发烧想去医院，帮我查下冲突并起草病假申请',
  '帮我找明天上午南教楼附近能自习的空闲教室并规划 3D 路线',
  '我大二修了 22 学分，专业排名 8%，帮我核对国奖申请资格',
  '我想请病假，明天下午两点到四点',
]) {
  assert.equal(shouldAutoRouteWorkflow(text, student), true, 'operational request should auto route: ' + text)
}

const boundary = '帮我办理请假' + '说明'.repeat(147) + '。'
assert.equal(boundary.length, 301)
assert.equal(workflowEligible(boundary.slice(0, -1), student), true)
assert.equal(workflowEligible(boundary, student), false)
assert.equal(shouldAutoRouteWorkflow(boundary, student), false)
assert.equal(workflowEligible('帮我办理请假', {staffMode:true, mode:'regular', graph:false}), false)
assert.equal(workflowEligible('帮我办理请假', {staffMode:false, mode:'regular', graph:true}), false)

const chat = fs.readFileSync(path.resolve(__dirname, '../src/Chat.vue'), 'utf8')
assert.match(chat, /if \(workflowIntent\.value\) \{ await routeWorkflow\(\); return \}/)
assert.match(chat, /v-if="workflowCandidate"[^>]*[\s\S]*?转为确认卡/)
console.log('PASS AgentWorkflowRouting: operational routing, knowledge queries, explicit button, 300-char boundary')
