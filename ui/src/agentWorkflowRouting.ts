export interface WorkflowRouteContext {
  staffMode: boolean
  mode: string
  graph: boolean
}

const topic = /(?:请假|病假|缓考|补考|空闲教室|自习|办事窗口|3D|3d|路线|国奖|奖学金|资助|绩点|资格)/
const request = /(?:帮我|请(?!问)|替我|起草|办理|提交|申请|查|找|规划|核对|自检|生成|计算|核算|安排|预约)/
// These words describe a request for an explanation or a policy lookup. Even when
// a phrase also contains a noun such as "申请条件", it must stay on normal chat.
const knowledgeQuery = /(?:请问|请教|告诉我|解释|是什么|什么意思|什么条件|哪些条件|怎么|怎样|如何|多少|多久|什么时候|哪里|哪儿|哪些|哪个|是否|能否|可不可以|规定|政策|条件|要求|标准|流程|区别)/
const generalQuestion = /(?:[？?]\s*$|(?:吗|么)\s*$|有没有|能否|可否)/
const explicitOperation = /(?:帮我(?:查|找|规划|核对|自检|生成|安排)?|起草|办理|提交|规划|核对|自检|生成|预约|计算|核算|安排)/

/** A bounded phrase that may be sent to the workflow parser, including by its explicit button. */
export function workflowEligible(text: string, context: WorkflowRouteContext): boolean {
  const value = text.trim()
  return !context.staffMode && context.mode === 'regular' && !context.graph &&
    value.length >= 2 && value.length <= 300 &&
    topic.test(value) && request.test(value)
}

/**
 * Enter-to-send only performs automatic routing for an operational request.
 * Knowledge questions remain in chat, while the explicit confirmation-card button
 * is still available whenever workflowEligible is true.
 */
export function shouldAutoRouteWorkflow(text: string, context: WorkflowRouteContext): boolean {
  const value = text.trim()
  if (!workflowEligible(value, context) || knowledgeQuery.test(value)) return false
  return !generalQuestion.test(value) || explicitOperation.test(value)
}
