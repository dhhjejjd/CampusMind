/**
 * Small, deterministic edge/cloud policy shared by web and the Android bridge.
 * It never sends content anywhere. Callers decide whether a cloud request is
 * allowed after inspecting the returned decision.
 */
export type InferenceSource = '本机智能助手' | '在线智能检索' | '离线只读'
export type RouteDecision = {
  source: InferenceSource
  online: boolean
  uploadAllowed: boolean
  reason: 'sensitive' | 'multi-hop' | 'simple' | 'offline-readonly'
  intent: 'private-search' | 'graph-reasoning' | 'simple-query'
}

const sensitive = /隐私|身份证|手机号|密码|票码|人脸|复习本|我的资料|个人计划|报名记录|签到记录/i
const multiHop = /跨文档|多跳|知识图谱|图谱|关系|综合归纳|比较多份|为什么.*同时|因果/i
const simple = /^(在吗|你好|谢谢|几点|今天|明天|活动|场馆|地点|帮助|你是谁)/i

export function decideInference(input: string, online = typeof navigator === 'undefined' ? true : navigator.onLine): RouteDecision {
  const text = String(input || '').trim()
  if (!online) return { source: '离线只读', online: false, uploadAllowed: false, reason: 'offline-readonly', intent: 'simple-query' }
  if (sensitive.test(text)) return { source: '本机智能助手', online: true, uploadAllowed: false, reason: 'sensitive', intent: 'private-search' }
  if (multiHop.test(text)) return { source: '在线智能检索', online: true, uploadAllowed: true, reason: 'multi-hop', intent: 'graph-reasoning' }
  return { source: '本机智能助手', online: true, uploadAllowed: false, reason: simple.test(text) ? 'simple' : 'simple', intent: 'simple-query' }
}
export function requiresLocalOnly(input: string): boolean { return sensitive.test(String(input || '')) }

export function sourceHint(d: RouteDecision): string {
  if (d.reason === 'offline-readonly') return '仅显示已同步内容，联网后恢复智能检索'
  if (d.reason === 'sensitive') return '敏感内容留在本机，不上传原文'
  if (d.reason === 'multi-hop') return '在线检索多个资料并返回依据'
  return '简单问题优先在本机快速处理'
}

export function isOnline(): boolean { return typeof navigator === 'undefined' || navigator.onLine }

type Snapshot = { uid: string; savedAt: number; events: unknown[]; tickets: unknown[]; notes: unknown[] }
const SNAP = 'zx-edge-snapshot:v1'
const QUEUE = 'zx-edge-note-queue:v1'

export function saveEdgeSnapshot(snapshot: Omit<Snapshot, 'savedAt'>) {
  try { localStorage.setItem(SNAP, JSON.stringify({ ...snapshot, savedAt: Date.now() })) } catch { /* storage is optional */ }
}
export function readEdgeSnapshot(uid: string): Snapshot | undefined {
  try {
    const value = JSON.parse(localStorage.getItem(SNAP) || 'null')
    return value?.uid === uid ? value : undefined
  } catch { return undefined }
}
export type PendingNote = { id: string; uid: string; body: string; baseRevision: number; createdAt: number }
export type QueueNoteResult = 'queued' | 'updated' | 'full' | 'failed'
export const MAX_PENDING_NOTES_PER_ACCOUNT = 50
export function queueNote(note: Omit<PendingNote, 'createdAt'>): QueueNoteResult {
  try {
    if (!note.uid || !note.id) return 'failed'
    const raw = localStorage.getItem(QUEUE)
    const rows = raw ? JSON.parse(raw) : []
    if (!Array.isArray(rows) || rows.some((x: PendingNote) => !x?.uid || !x?.id)) return 'failed'
    const valid = rows as PendingNote[]
    const other = valid.filter(x => x.uid !== note.uid)
    const mine = valid.filter(x => x.uid === note.uid)
    const index = mine.findIndex(x => x.id === note.id)
    if (index < 0 && mine.length >= MAX_PENDING_NOTES_PER_ACCOUNT) return 'full'
    const entry = { ...note, createdAt: Date.now() }
    const nextMine = index >= 0 ? mine.map((x, i) => i === index ? entry : x) : [...mine, entry]
    localStorage.setItem(QUEUE, JSON.stringify([...other, ...nextMine]))
    return index >= 0 ? 'updated' : 'queued'
  } catch { return 'failed' }
}
export function pendingNotes(uid: string): PendingNote[] {
  try { return (JSON.parse(localStorage.getItem(QUEUE) || '[]') as PendingNote[]).filter(x => x.uid === uid) } catch { return [] }
}
export function removePendingNote(id: string, uid?: string) {
  try { localStorage.setItem(QUEUE, JSON.stringify((JSON.parse(localStorage.getItem(QUEUE) || '[]') as PendingNote[]).filter(x => !(x.id === id && (!uid || x.uid === uid))))) } catch {}
}

export type OfflineNoteSession = { uid: string; token: string; grant: string }

export async function drainPendingNotes(
  uid: string,
  session: () => OfflineNoteSession,
  send: (item: PendingNote, headers: Record<string, string>) => Promise<void>,
  remove: (id: string) => void = id => removePendingNote(id, uid),
): Promise<'drained' | 'account-changed' | 'blocked'> {
  const start = session()
  if (!uid || start.uid !== uid || !start.token) return 'account-changed'
  const bound = { Authorization: 'Bearer ' + start.token, 'X-Campus-Grant': start.grant }
  const sameSession = () => {
    const current = session()
    return current.uid === uid && current.token === start.token && current.grant === start.grant
  }
  for (const item of pendingNotes(uid)) {
    if (!sameSession()) return 'account-changed'
    try {
      await send(item, { ...bound })
      remove(item.id)
    } catch (error: any) {
      if (error.response?.status === 409) remove(item.id)
      else return 'blocked'
    }
    if (!sameSession()) return 'account-changed'
  }
  return 'drained'
}
