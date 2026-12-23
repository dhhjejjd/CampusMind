import { credential, token } from './http'
import type { EventRow } from './store'
let setup: Promise<void> | undefined
function script(src: string) {
  return new Promise<void>((resolve, reject) => {
    const s = document.createElement('script')
    s.src = src
    s.onload = () => resolve()
    s.onerror = () => reject(Error('签到组件加载失败'))
    document.head.append(s)
  })
}
export async function attendance(
  e: EventRow,
  role: string,
  refresh: () => Promise<void>,
  poster: () => Promise<void>,
  calendar: () => void,
) {
  await credential()
  if (!setup)
    setup = script('/scan.js')
      .then(() => script('/assets/attendance.js'))
      .catch((error) => {
        setup = undefined
        throw error
      })
  await setup
  const w = window as any
  w.CampusFiles = { poster }
  w.campusAttendance.open(
    e,
    role,
    () => ({
      Authorization: 'Bearer ' + token(),
      ...(sessionStorage.getItem('zx-grant')
        ? { 'X-Campus-Grant': sessionStorage.getItem('zx-grant') }
        : {}),
    }),
    refresh,
    role==='gate'?undefined:{ title: e.title, calendar },
  )
}
