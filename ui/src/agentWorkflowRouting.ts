export interface WorkflowRouteContext {
  staffMode: boolean
  mode: string
  graph: boolean
}

const topic = /请假|病假|事假|缓考|补考|空闲教室|自习|办事窗口|3D|路线|国奖|奖学金|助学金|资助|绩点|资格|报修|维修|故障|待办|提醒/i
const request = /帮我|给我|替我|请|起草|办理|提交|申请|查|找|规划|核对|自检|生成|计算|核算|安排|预约|报修|维修|提醒我|待办|记下/
// A single question, negation or quoted example can change the meaning of the
// whole sentence. Do not strip that part and execute the rest as a command.
const question = /[?？“”「」『』"]|请问|请教|咨询|告诉我|解释|说明一下|举例|示例|假如|如果|什么|怎么|怎样|如何|为何|多少|多久|哪|谁|几点|几天|几次|几份|是否|能否|可否|能不能|可不可以|要不要|需不需要|有没有|吗|么[。！!，,]|[呢么]$/
const information = /规定|政策|制度|条款|条例|细则|办法|规则|指南|须知|条件|要求|标准|流程|步骤|手续|渠道|注意事项|依据|区别|限制|期限|时限|截止日期|费用|收费|电话|进度|记录|历史|状态|查询|需要|须提供/
const negative = /不要|不想|不用|无需|不必|不需要|不能|别(?:再|给我|帮我|替我|提交|创建|报修|提醒|请假)|取消|撤销|撤回|关闭|删除|停止/
// The existing activity subscription and personal reminder controls own these.
const alerts = /每周.*推荐|有.*活动.*提醒我|活动开始前.*提醒|提前.*提醒我.*(?:出发|参加)|提醒设置|自动提醒|我的订阅/
const lookup = /(?:查看|看看|列出|整理|显示|查一?下|查查|帮我查)(?:我的|昨天的|今天的|明天的|最近的|所有|已经|之前的|有关|关于|[的了])*(?:请假|病假|事假|缓考|报修|维修|提醒|待办)/
const personalTask = /提醒我.+|(?:创建|新建|新增|添加|记|加|安排)(?:一?[个条项份])?待办|^待办[：:]/
const leave = /(?:帮我|替我|我要|我想|申请|起草|生成|办理|提交|需要|请|并且?|然后|同时|另外)(?:一份|一下)?(?:请假|请病假|请事假|病假|事假|缓考)|请[病事]假|(?:请假|缓考)(?:$|[，,。；;]|并|然后|同时)/
const repair = /(?:^|帮我|替我|给我|我要|我想|需要|请|申请|提交|并且?|然后|同时|另外|再|[，,；;])(?:报修|维修)(?!单|表|点|部门)/
const space = /(?:找|查|预约|安排|规划).*(?:空闲教室|自习室|办事窗口|3d路线)|规划.*(?:自习|路线)/i
const assessment = /(?:核对|核算|计算|自检|检查).*(?:国奖|奖学金|助学金|资助|绩点|学业资格)|(?:国奖|奖学金|助学金|资助|绩点|学业资格).*(?:自检|核算|计算)/

function compact(text: string) {
  return text.normalize('NFKC').replace(/[\s\u200b-\u200f\ufeff]/g, '')
}

export function isWorkflowInquiry(text: string): boolean {
  // A declared credit requirement or basic-condition statement supplies a
  // slot to a self-check. Leave other uses of 条件 and 要求 in chat.
  const value = compact(text)
    .replace(/(?:培养方案)?(?:要求|规定)(?:为|是|满)?\d+(?:\.\d+)?学分/g, '')
    .replace(/(?:不)?(?:符合|满足)基本条件/g, '')
    .replace(/(?<!不)需要(?=请假|请病假|请事假|报修|创建待办)/g, '我要')
  return question.test(value) || information.test(value) || negative.test(value) || lookup.test(value)
}

/** A bounded phrase that may be sent to the workflow parser, including by its explicit button. */
export function workflowEligible(text: string, context: WorkflowRouteContext): boolean {
  const value = compact(text)
  return !context.staffMode && context.mode === 'regular' && !context.graph &&
    value.length >= 2 && text.trim().length <= 300 &&
    topic.test(value) && request.test(value)
}

/**
 * Enter-to-send only performs automatic routing for an operational request.
 * Knowledge questions remain in chat, while the explicit confirmation-card button
 * is still available whenever workflowEligible is true.
 */
export function shouldAutoRouteWorkflow(text: string, context: WorkflowRouteContext): boolean {
  if (!workflowEligible(text, context) || isWorkflowInquiry(text)) return false
  const value = compact(text)
  if (alerts.test(value)) return false
  return [personalTask, leave, repair, space, assessment].some(operation => operation.test(value))
}
