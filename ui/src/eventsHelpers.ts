import QRCode from 'qrcode'
import { displayCopy } from './campusProfile'
import type { EventRow } from './store'

export const EVENT_PHASES: Record<string, string> = {
  live: '已发布',
  ended: '已结束',
  draft: '草稿',
  pending: '待审核',
  rejected: '已退回',
  cancelled: '已取消',
}

export type WalletAction = 'confirm' | 'cancel'
export type WalletTicket = {
  ticket_id: number
  state: string
  expires: number
  actionVersion?: number
  revision?: number
  canCancel?: boolean
  canConfirm?: boolean
  cancelReason?: string
  confirmReason?: string
}

export function formatGateWait(seconds: number): string {
  const mins = Math.ceil(seconds / 60)
  return [
    Math.floor(mins / 1440) ? Math.floor(mins / 1440) + ' 天' : '',
    Math.floor((mins % 1440) / 60) ? Math.floor((mins % 1440) / 60) + ' 小时' : '',
    mins % 60 ? (mins % 60) + ' 分钟' : '',
  ]
    .filter(Boolean)
    .join(' ')
}

export const dayStamp = (n: number): string => new Date((n + 28800) * 1000).toISOString().slice(0, 10)
export const dayIndex = (epoch: number): number => Math.floor((epoch + 28800) / 86400)

export const formatEventDate = (t: number): string =>
  new Date(t * 1000).toLocaleString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })

export function buildMonthGrid(monthStartMs: number, counts: Map<string, number>) {
  const offset = (new Date(monthStartMs).getUTCDay() + 6) % 7
  return Array.from({ length: 42 }, (_, i) => {
    const d = new Date(monthStartMs + (i - offset) * 86400000)
    const stamp = d.toISOString().slice(0, 10)
    return {
      stamp,
      label: d.getUTCDate(),
      outside: d.getUTCMonth() !== new Date(monthStartMs).getUTCMonth(),
      count: counts.get(stamp) ?? 0,
    }
  })
}

export function walletActionBlocked(action: WalletAction, e: EventRow, t: WalletTicket, nowSec: number): string {
  if (t.actionVersion !== 1) return '票夹服务需更新，请刷新后再操作'
  if (e.revision !== t.revision) return '活动信息已更新，请重新核对'
  if (e.phase !== 'live' || nowSec >= e.ends) return '活动已关闭'
  if (t.state === 'offered' && nowSec >= t.expires) return '邀请已过期，请刷新票夹'
  if (action === 'confirm') return t.canConfirm === true ? '' : t.confirmReason || '暂不可确认'
  return t.canCancel === true ? '' : t.cancelReason || '暂不可取消'
}

export async function renderEventPosterBlob(e: EventRow, origin: string): Promise<Blob | null> {
  const link = new URL('/#/events?id=' + e.id, origin)
  const qr = await QRCode.toCanvas(link.href, { width: 320, margin: 2 })
  const c = document.createElement('canvas')
  c.width = 840
  c.height = 940
  const g = c.getContext('2d')!
  g.fillStyle = '#103347'
  g.fillRect(0, 0, 840, 940)
  g.fillStyle = '#9be1d4'
  g.font = '26px sans-serif'
  g.fillText('CampusMind  /  校园活动', 60, 88)
  g.fillStyle = 'white'
  g.font = 'bold 43px sans-serif'
  const chars = Array.from(displayCopy(e.title))
  let line = '',
    y = 190
  for (const ch of chars) {
    if (g.measureText(line + ch).width > 720) {
      if (y >= 355) {
        line = line.slice(0, -1) + '…'
        break
      }
      g.fillText(line, 60, y)
      y += 55
      line = ''
    }
    line += ch
  }
  g.fillText(line, 60, y)
  g.font = '26px sans-serif'
  g.fillText(displayCopy(e.place) + '  ·  ' + formatEventDate(e.starts), 60, Math.min(y + 75, 450), 720)
  g.drawImage(qr, 260, 500)
  g.fillText('扫码查看活动详情', 305, 874)
  return new Promise((resolve) => c.toBlob((b) => resolve(b)))
}

export function buildEventIcsBlob(e: EventRow, host: string): Blob {
  const stamp = (v: number) => new Date(v * 1000).toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '')
  const esc = (v: string) => v.replace(/\\/g, '\\\\').replace(/\r?\n/g, '\\n').replace(/[,;]/g, '\\$&')
  return new Blob(
    [
      [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        'PRODID:-//CampusMind//Events//CN',
        'BEGIN:VEVENT',
        'UID:event-' + e.id + '@' + host,
        'DTSTAMP:' + stamp(Date.now() / 1000),
        'DTSTART:' + stamp(e.starts),
        'DTEND:' + stamp(e.ends),
        'SUMMARY:' + esc(e.title),
        'LOCATION:' + esc(e.place),
        'END:VEVENT',
        'END:VCALENDAR',
        '',
      ].join('\r\n'),
    ],
    { type: 'text/calendar;charset=utf-8' },
  )
}
