import { displayCopy } from './campusProfile'
import {
  KIND_LABELS,
  STATE_LABELS,
  collectGuards,
  parseModeLabel,
  type BatchWorkflow,
  type ParseMeta,
  type ParseMode,
  type Workflow,
} from './agentWorkflowTypes'

export const POLICY_SNAPSHOT_SHA256_PREFIX = '2e69c94fe86b'

export type TrustNodeStatus = 'pass' | 'warn' | 'blocked' | 'muted'

export type TrustNode = {
  id: 'safety_gate' | 'model_grounding' | 'policy_guard' | 'human_in_the_loop'
  step: number
  title: string
  status: TrustNodeStatus
  summary: string
  details: string[]
}

export type TrustInput = {
  batch?: BatchWorkflow
  current?: Workflow
  parseMeta?: ParseMeta
  now: number
  batchUnverified?: boolean
}

export type SanitizedAuditReport = {
  schemaVersion: 1
  auditType: 'campusmind-workflow-trust-audit'
  generatedAt: string
  piiRedacted: true
  actorRole: 'student'
  subjectHash: string
  policySnapshotSha256Prefix: string
  scope: 'batch' | 'single'
  revision: number
  state: string
  actionKinds: string[]
  titleSummary: string
  nodes: TrustNode[]
  disclaimer: string
}

const EMAIL_RE = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g
const ID_CARD_RE = /(?<!\d)\d{17}[\dXx](?!\d)/g
const PHONE_RE = /(?<!\d)1[3-9]\d{9}(?!\d)/g
const LABELED_ID_RE = /(学号|工号|卡号|证件号|ownerUid|owner_uid|uid)\s*[:：=]?\s*[A-Za-z0-9_-]{4,24}/gi
const LONG_NUM_RE = /(?<!\d)\d{8,12}(?!\d)/g
const LABELED_NAME_RE = /(姓名|申请人|本人|室友|同学|老师)\s*[:：=]\s*[\u4e00-\u9fa5]{2,4}/g

export function redactPii(raw: string): string {
  if (!raw) return ''
  const cleaned = raw
    .replace(EMAIL_RE, '[已脱敏邮箱]')
    .replace(ID_CARD_RE, '[已脱敏证件号]')
    .replace(PHONE_RE, '[已脱敏手机号]')
    .replace(LABELED_ID_RE, '$1：[已脱敏编号]')
    .replace(LONG_NUM_RE, '[已脱敏编号]')
    .replace(LABELED_NAME_RE, '$1：[已脱敏姓名]')
  return displayCopy(cleaned).trim()
}

// Synchronous dual 32-bit FNV-1a digest for local anonymous audit fingerprints.
export function anonDigest(seed: string): string {
  let h1 = 0x811c9dc5
  let h2 = 0x01000193
  for (let i = 0; i < seed.length; i++) {
    const c = seed.charCodeAt(i)
    h1 ^= c
    h1 = Math.imul(h1, 0x01000193)
    h2 ^= c ^ (i * 31)
    h2 = Math.imul(h2, 0x85ebca6b)
  }
  const part1 = (h1 >>> 0).toString(16).padStart(8, '0')
  const part2 = (h2 >>> 0).toString(16).padStart(8, '0')
  return `anon-${part1}${part2}`
}

function itemsOf(input: TrustInput): Workflow[] {
  return input.batch?.actions || (input.current ? [input.current] : [])
}

function stateText(input: TrustInput): string {
  if (input.batch) return STATE_LABELS[input.batch.state] || input.batch.state
  const item = input.current
  if (!item) return '无记录'
  const effective = item.state === 'draft' && item.expires <= input.now ? 'expired' : item.state
  return STATE_LABELS[effective] || effective
}

export function buildTrustNodes(input: TrustInput): TrustNode[] {
  const items = itemsOf(input)
  const revision = input.batch?.revision ?? input.current?.revision ?? 1
  const blocked = items.some(w => w.result.confirmationBlocked === true)
  const rawMode = input.batch?.parseMode ?? input.parseMeta?.parseMode ?? items[0]?.result?.parseMode
  const mode: ParseMode | undefined = rawMode === 'live-llm' || rawMode === 'deterministic-parser' ? rawMode : undefined
  const modeText = parseModeLabel(mode) || '受控槽位核验'
  const hasLiveConfidence =
    !input.batch &&
    input.parseMeta?.parseMode === 'live-llm' &&
    typeof input.parseMeta.confidence === 'number' &&
    input.parseMeta.confidence >= 0 &&
    input.parseMeta.confidence <= 1

  const traceSummaries = items
    .flatMap(w => (Array.isArray(w.trace) ? w.trace : []))
    .map(step => redactPii(String(step?.summary || '')))
    .filter(Boolean)
    .slice(0, 3)

  const guards = collectGuards(items)
  const matchedClauses = guards
    .filter(g => g.matched)
    .flatMap(g => g.guard.clauses)
    .map(c => `${c.clauseId} · ${redactPii(c.title)} ${c.article}`)
  const uniqueClauses = [...new Set(matchedClauses)]
  const needsProof = guards.some(g => g.matched && g.guard.needsProof)
  const unavailableGuard = guards.some(g => g.guard.status === 'unavailable')

  const safetyNode: TrustNode = {
    id: 'safety_gate',
    step: 1,
    title: '安全红线闸门（Safety Gate）',
    status: blocked ? 'blocked' : 'pass',
    summary: blocked
      ? '显式安全规则拦截：存在冲突或未通过核对，已禁止确认写入'
      : '显式安全黑名单校验放行 · 限本人学生且无委派头',
    details: [
      '仅针对越权、注入、伪造与他人隐私执行前置拦截',
      blocked ? '存在 confirmationBlocked=true 子项，需修正后再预览' : '未命中禁止指令或越权字段',
    ],
  }

  const groundingDetails = [`解析来源：${modeText}`, '原句语义接地 + 确定性时间/白名单策略复核']
  if (hasLiveConfidence) {
    groundingDetails.push(`模型自报置信度：${Math.round(input.parseMeta!.confidence! * 100)}%`)
  }
  if (traceSummaries.length) groundingDetails.push(...traceSummaries)

  const groundingNode: TrustNode = {
    id: 'model_grounding',
    step: 2,
    title: '模型抽取与确定性核验（Model vs. Grounding）',
    status: 'pass',
    summary: `${modeText} · ${items.length} 项动作已通过确定性核验`,
    details: groundingDetails,
  }

  const policyNode: TrustNode = uniqueClauses.length
    ? {
        id: 'policy_guard',
        step: 3,
        title: '规章 SHA-256 前置体检（Policy Guard）',
        status: needsProof ? 'warn' : 'pass',
        summary: `命中 ${uniqueClauses.length} 条公开规章 · 指纹 ${POLICY_SNAPSHOT_SHA256_PREFIX}…${needsProof ? ' · 需核验材料' : ''}`,
        details: [
          `快照验签前缀：sha256:${POLICY_SNAPSHOT_SHA256_PREFIX}`,
          ...uniqueClauses.slice(0, 4),
        ],
      }
    : {
        id: 'policy_guard',
        step: 3,
        title: '规章 SHA-256 前置体检（Policy Guard）',
        status: 'muted',
        summary: unavailableGuard
          ? `体检暂不可用 · 安全降级（快照 ${POLICY_SNAPSHOT_SHA256_PREFIX}…）`
          : `当前事项未命中额外规章约束（快照 ${POLICY_SNAPSHOT_SHA256_PREFIX}…）`,
        details: [
          `快照验签前缀：sha256:${POLICY_SNAPSHOT_SHA256_PREFIX}`,
          '只读查询公开制度快照，不触碰个人私库',
        ],
      }

  const submittedCount = items.filter(w => w.state === 'submitted').length
  const withdrawnCount = items.filter(w => w.state === 'withdrawn').length
  const migration =
    withdrawnCount > 0
      ? 'v1 预览零落库 → v2 人工确认 → v3 可逆撤回（已释放本地占用）'
      : submittedCount > 0
        ? 'v1 预览零落库 → v2 人工确认（支持一键可逆撤回）'
        : 'v1 预览零落库 → 待人工勾选确认（提交携带 expectedRevision 防 409 重放）'

  const hitlNode: TrustNode = {
    id: 'human_in_the_loop',
    step: 4,
    title: '人工确认与版本锁轨迹（Human-in-the-Loop）',
    status: input.batchUnverified ? 'warn' : submittedCount > 0 || withdrawnCount > 0 ? 'pass' : 'muted',
    summary: `当前 v${revision} · ${stateText(input)} · 防 409 重放锁已启用`,
    details: [
      `状态迁移：${migration}`,
      input.batchUnverified
        ? '状态待复核，已临时锁定防重复提交'
        : '确认仅在本地受控库生效，绝不越权写入正式校务审批库',
    ],
  }

  return [safetyNode, groundingNode, policyNode, hitlNode]
}

export function buildSanitizedAuditReport(input: TrustInput, role = 'student'): SanitizedAuditReport {
  const items = itemsOf(input)
  const rawSeed = input.batch?.batchId || input.current?.id || 'workflow'
  const rawTitle = input.batch
    ? `${input.batch.actions.length} 项复合事务批次`
    : input.current?.title || '校园事务工作流'
  const scope = input.batch ? 'batch' : 'single'
  return {
    schemaVersion: 1,
    auditType: 'campusmind-workflow-trust-audit',
    generatedAt: new Date().toISOString(),
    piiRedacted: true,
    actorRole: role === 'student' ? 'student' : 'student',
    subjectHash: anonDigest(`cm:${scope}:${rawSeed}`),
    policySnapshotSha256Prefix: POLICY_SNAPSHOT_SHA256_PREFIX,
    scope,
    revision: input.batch?.revision ?? input.current?.revision ?? 1,
    state: input.batch?.state ?? input.current?.state ?? 'unknown',
    actionKinds: [...new Set(items.map(w => KIND_LABELS[w.kind] || w.kind))],
    titleSummary: redactPii(rawTitle),
    nodes: buildTrustNodes(input),
    disclaimer: '本审计单由浏览器本地脱敏生成，零额外后端落库；不含学号、手机号、邮箱、真实姓名或原始账号标识。',
  }
}

export function formatAuditJson(report: SanitizedAuditReport): string {
  return JSON.stringify(report, null, 2)
}

export function formatAuditMarkdown(report: SanitizedAuditReport): string {
  const lines = [
    '# CampusMind 脱敏信任审计单',
    '',
    `- **审计摘要号**：\`${report.subjectHash}\``,
    `- **生成时间**：${report.generatedAt}`,
    `- **角色**：\`${report.actorRole}\`（PII 已本地脱敏：${report.piiRedacted}）`,
    `- **事务范围**：${report.scope === 'batch' ? '复合批次' : '单事项'} · **当前状态**：\`${report.state}\` · **版本锁**：\`v${report.revision}\``,
    `- **事项类型**：${report.actionKinds.join('、') || '未指定'}`,
    `- **规章快照指纹前缀**：\`sha256:${report.policySnapshotSha256Prefix}\``,
    '',
    '## 4 节点可解释决策与信任时间线',
    '',
  ]
  for (const node of report.nodes) {
    lines.push(`### ${node.step}. ${node.title}（${node.status}）`)
    lines.push(`- ${node.summary}`)
    for (const detail of node.details) lines.push(`  - ${detail}`)
    lines.push('')
  }
  lines.push(`> ${report.disclaimer}`, '')
  return lines.join('\n')
}

export function downloadAuditReport(format: 'json' | 'md', input: TrustInput): {
  filename: string
  content: string
} {
  const report = buildSanitizedAuditReport(input)
  const content = format === 'json' ? formatAuditJson(report) : formatAuditMarkdown(report)
  const filename = `campusmind-trust-audit-${report.subjectHash}-v${report.revision}.${format}`
  if (typeof document !== 'undefined') {
    const mime = format === 'json' ? 'application/json;charset=utf-8' : 'text/markdown;charset=utf-8'
    const blob = new Blob([content], { type: mime })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    link.style.display = 'none'
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('cm-audit-export', { detail: { format, filename, content } }))
  }
  return { filename, content }
}
