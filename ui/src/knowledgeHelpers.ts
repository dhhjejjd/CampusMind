export type Section = 'personal' | 'demo' | 'all'

export const KNOWLEDGE_STATE_NAMES: Record<string, string> = {
  trash: '回收站',
  pending: '等待索引',
  queued: '等待索引',
  ready: '可问答',
  failed: '处理失败',
  indexing: '索引中',
}

export const DEMO_KNOWLEDGE_SAMPLES: [string, string][] = [
  ['摄影展活动策划', '摄影展在图书馆总馆举行。志愿者提前 30 分钟布展，作品需标注题名与拍摄地点。'],
  ['羽毛球比赛报名说明', '比赛地点为体育馆。双打项目由两名队员报名，须携带运动鞋和球拍。'],
  ['社团会议纪要', '会议决定先完成海报校对，再由宣传组发布招募通知。物资组负责清点展架。'],
  ['大数据课程复习笔记', 'HDFS 将文件切分为块。NameNode 管理命名空间，DataNode 保存实际数据块。'],
  ['活动经费预算', '展板 6 块，每块 40 元。印刷 120 元。物料预算合计 360 元。'],
  ['校园活动时间安排', '周五 16:00 在讲堂群彩排。周六 09:00 到图书馆东馆参加阅读交流。'],
]

export const isExampleDomain = (domain: string) => domain === 'demo'
export const sectionForDomain = (domain: string): 'personal' | 'demo' => (isExampleDomain(domain) ? 'demo' : 'personal')
export const domainLabel = (domain: string) =>
  domain === 'personal' ? '个人资料' : isExampleDomain(domain) ? '示例资料' : domain

export function formatStorageBytes(bytes: number): string {
  return bytes < 1024
    ? bytes + ' B'
    : bytes < 1048576
      ? (bytes / 1024).toFixed(1) + ' KB'
      : (bytes / 1048576).toFixed(2) + ' MB'
}

export function isValidUploadBatch(file: File | undefined, batch: File[], dest: string): boolean {
  if (!file) return false
  if (batch.length > 12) return false
  if (batch.some((f) => !f.size || f.size > 8 * 1024 * 1024 || !/\.(pdf|docx?|xlsx?|txt|md)$/i.test(f.name))) return false
  if (!/^\w[\w-]{0,47}$/.test(dest)) return false
  return /\.(pdf|docx?|xlsx?|txt|md)$/i.test(file.name)
}
