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
  '帮我请病假并报修南教楼空调',
  '提醒我明天补交竞赛材料',
  '明天下午两点到四点高数课发烧，请病假并提醒我补交讲义，然后报修南教楼空调',
  '帮我创建一个待办，提交实验报告',
  '新增待办：续借教材',
  '请替我报修南教楼漏水的水龙头',
  '申请缓考，后天下午高数期末考试，生病住院',
  '明天下午帮我请事假',
  '帮我核算奖学金资格',
  '培养方案要求24学分，符合基本条件，帮我核算国奖申请资格',
  '培养方案规定为 24 学分，不满足基本条件，帮我核对奖学金资格',
  '请提醒我查收邮件',
  '找一间明天可用的空闲教室',
]) {
  assert.equal(shouldAutoRouteWorkflow(text, student), true, 'operational request should auto route: ' + text)
}
const chatOnly = [
  '请问请假和报修流程是什么？', '请问待办和报修政策怎么规定？',
  '培养方案要求24学分，帮我核算资格，并告诉我其余条件',
  '帮我查一下请假和报修的管理办法', '请假申请须提供哪些材料', '申请缓考要交什么证明',
  '帮我查查报修归谁管', '报修需要交费吗', '请帮我咨询病假申请截止日期',
  '先帮我请病假，然后告诉我报修规定', '我想请事假，可以吗？',
  '是否能提醒我申请病假', '为什么提交请假后没收到提醒', '请假有次数限制吗？',
  '帮我查下请假和报修的制度依据', '帮我 查 请 假 政 策', '帮我申请国奖需要几份材料',
  '帮我查报修电话', '报修单到哪一步了', '帮我查询上次请假进度', '查一下我的报修记录',
  '请假影响奖学金吗，顺便帮我报修', '查一下国奖申请资格', '帮我查一下报修费用',
  '帮我解释一下“提醒我交作业”这句话', '“帮我请假并报修空调”', '举例说明怎样办理请假',
  '不要帮我请假或创建待办', '先别提交报修', '取消提醒我交作业的待办',
  '不需要报修', '我不需要请假', '帮我看看我的请假', '查看我的提醒我补交作业的待办',
  '帮我整理今日待办', '查看提醒', '查看待办', '查明天的待办', '我的待办',
  '查看请假待办', '列出所有提醒', '提醒设置', '自动提醒', '帮我关闭提醒',
  '有合适的活动提醒我', '活动开始前提醒我', '提前十分钟提醒我出发', '每周推荐讲座并提醒我',
  '请给我推荐一些适合自习的活动', '查一下校车路线', '明天想看 3D 电影，帮我找活动',
]
for (const text of chatOnly) {
  assert.equal(shouldAutoRouteWorkflow(text, student), false, 'must stay out of workflow: ' + text)
}

const boundary = '帮我办理请假' + '说明'.repeat(147) + '。'
assert.equal(boundary.length, 301)
assert.equal(workflowEligible(boundary.slice(0, -1), student), true)
assert.equal(workflowEligible(boundary, student), false)
assert.equal(shouldAutoRouteWorkflow(boundary, student), false)
assert.equal(workflowEligible('帮我办理请假', {staffMode:true, mode:'regular', graph:false}), false)
assert.equal(workflowEligible('帮我办理请假', {staffMode:false, mode:'regular', graph:true}), false)
assert.equal(shouldAutoRouteWorkflow('帮我请假并报修', {...student, mode:'knowledge'}), false)

const chat = fs.readFileSync(path.resolve(__dirname, '../src/Chat.vue'), 'utf8')
assert.match(chat, /if \(workflowIntent\.value\) \{ await routeWorkflow\(\); return \}/)
assert.match(chat, /v-if="workflowCandidate"[^>]*[\s\S]*?转为确认卡/)
assert.match(chat, /上传图片转受控办事卡/)
assert.match(chat, /accept="image\/png,image\/jpeg,image\/webp"/)
const panel = fs.readFileSync(path.resolve(__dirname, '../src/AgentWorkflowPanel.vue'), 'utf8')
assert.match(panel, /selectedBatchIds/)
assert.match(panel, /batches\/\$\{item\.batchId\}\/confirm/)
assert.match(panel, /核对图片识别原文/)
console.log('PASS AgentWorkflowRouting: operational routing, ' + chatOnly.length + ' chat-only cases, explicit button, 300-char boundary')
