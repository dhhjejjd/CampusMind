import axios, { AxiosError } from 'axios'
import { ElMessage } from 'element-plus'
export const http = axios.create({ timeout: 20000 })
const key = 'zx-session'
export const token = () => sessionStorage.getItem(key) || ''
export function setToken(value: string) {
  if (value) sessionStorage.setItem(key, value)
  else sessionStorage.removeItem(key)
}
let refresh: Promise<string> | undefined
export async function credential() {
  const current = token()
  if (!current) return ''
  let exp = 0
  try {
    exp = JSON.parse(
      atob(current.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')),
    ).exp
  } catch {
    return current
  }
  if (!exp || exp * 1000 - Date.now() > 300000) return current
  if (!refresh)
    refresh = axios
      .post('/api/auth/refresh', null, {
        headers: { Authorization: 'Bearer ' + current },
        timeout: 9000,
      })
      .then((r) => {
        if (token() !== current) throw new Error('账号已切换')
        setToken(r.data.token)
        return String(r.data.token)
      })
      .catch((e) => {
        if ([401, 403].includes(e.response?.status) && token() === current)
          expired()
        throw e
      })
      .finally(() => {
        refresh = undefined
      })
  return refresh
}
export async function sessionHeaders(): Promise<Record<string,string>> {
  const auth = await credential()
  const grant = sessionStorage.getItem('zx-grant')
  return {...(auth ? {Authorization: 'Bearer ' + auth} : {}), ...(grant ? {'X-Campus-Grant': grant} : {})}
}
function expired() {
  setToken('')
  window.dispatchEvent(new Event('zx-expired'))
}
const inflight = new Set<string>()
const blobIds = new WeakMap<object, number>()
let nextBlobId = 1
function objectTag(obj: object): number {
  let id = blobIds.get(obj)
  if (!id) {
    id = nextBlobId++
    blobIds.set(obj, id)
  }
  return id
}
export function requestDataFingerprint(data: unknown): string {
  if (data === null || data === undefined) return ''
  if (data instanceof URLSearchParams) return 'params:' + data.toString()
  if (typeof File !== 'undefined' && data instanceof File) {
    return `file:${objectTag(data)}:${data.name}:${data.size}:${data.lastModified}:${data.type}`
  }
  if (typeof Blob !== 'undefined' && data instanceof Blob) {
    return `blob:${objectTag(data)}:${data.size}:${data.type}`
  }
  if (typeof FormData !== 'undefined' && data instanceof FormData) {
    const parts: string[] = []
    data.forEach((value, field) => {
      parts.push(`${encodeURIComponent(field)}=${requestDataFingerprint(value)}`)
    })
    return 'form:' + parts.join('&')
  }
  if (typeof ArrayBuffer !== 'undefined' && data instanceof ArrayBuffer) {
    return `ab:${objectTag(data)}:${data.byteLength}`
  }
  if (typeof ArrayBuffer !== 'undefined' && ArrayBuffer.isView(data)) {
    return `view:${objectTag(data)}:${data.byteLength}`
  }
  return 'json:' + (JSON.stringify(data) ?? String(data))
}
http.interceptors.request.use(async (c) => {
  const t = await credential()
  if (t) c.headers.Authorization = 'Bearer ' + t
  if (sessionStorage.getItem('zx-grant'))
    c.headers['X-Campus-Grant'] = sessionStorage.getItem('zx-grant')
  if (!['get', 'head'].includes(c.method || 'get')) {
    const id = [
      t,
      c.method,
      c.url,
      JSON.stringify(c.params),
      requestDataFingerprint(c.data),
    ].join('|')
    if (inflight.has(id)) throw new axios.CanceledError('操作正在提交')
    inflight.add(id)
    ;(c as any)._key = id
  }
  return c
})
http.interceptors.response.use(
  (r) => {
    inflight.delete((r.config as any)._key)
    return r
  },
  (e: AxiosError<any>) => {
    if (e.config) inflight.delete((e.config as any)._key)
    if (!axios.isCancel(e)) {
      if (
        e.response?.status === 401 &&
        token() &&
        e.config?.headers.Authorization === 'Bearer ' + token()
      )
        expired()
      // Profile renders a persistent retry state while face verification is offline.
      if(e.config?.url==='/api/face/manage' && e.config.method==='get' && e.response?.status!==401)
        return Promise.reject(e)
      if(e.config?.url==='/api/face/register'||e.config?.url==='/api/notice-draft'||(e.config?.url==='/api/rehearsal'&&e.response?.status!==403))return Promise.reject(e)
      const hint = e.response?.status===401 && e.config?.url==='/api/auth/recover'
        ? '账号或找回凭证无效，请检查凭证类型及有效期'
        : e.response?.status===401 && e.config?.url==='/api/auth/login'
          ? '账号或密码不正确，请重新输入'
          : e.response?.status===503 ? '服务暂不可用，请稍后重试' : ''
      ElMessage.error(
        hint || e.response?.data?.error ||
          e.response?.data?.detail ||
          (
            {
              403: '当前身份无权执行此操作',
              409: '记录已更新，请重新加载',
              503: '依赖服务暂不可用',
            } as Record<number, string>
          )[e.response?.status || 0] ||
          '请求未完成，请检查网络后重试',
      )
    }
    return Promise.reject(e)
  },
)
export const form = (values: Record<string, unknown>) =>
  new URLSearchParams(
    Object.entries(values)
      .filter(([, v]) => v !== null && v !== undefined)
      .map(([k, v]) => [k, String(v)]),
  )
export function download(file: Blob, name: string) {
  const url = URL.createObjectURL(file),
    a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 3000)
}
export async function frames(
  url: string,
  body: BodyInit,
  signal: AbortSignal,
  onFrame: (frame: any) => void,
  json = false,
) {
  const headers = await sessionHeaders()
  const r = await fetch(url, {
    method: 'POST',
    body,
    signal,
    headers: {
      ...headers,
      ...(json ? { 'Content-Type': 'application/json' } : {}),
    },
  })
  if (!r.ok || !r.body) throw Object.assign(new Error(
    r.status===429?'请求较多，请稍后再试。':
    r.status===401?'登录已过期，请重新登录。':
    r.status===403?'当前身份无法使用此功能。':
    r.status===409?'会话已更新，请先核对最新消息。':
    r.status>=500?'对话服务暂时不可用。':'未能提交，请检查输入。'
  ),{status:r.status})
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = '',
    done = false
  try {
    while (true) {
      const chunk = await reader.read()
      if (chunk.done) break
      buffer += chunk.value
      let i
      while ((i = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, i)
        buffer = buffer.slice(i + 1)
        if (!line.trim()) continue
        const f = JSON.parse(line)
        if (f.type === 'error') {
          if (f.retract) onFrame(f)
          throw Object.assign(new Error(f.data || '请求失败'), { retract: !!f.retract })
        }
        onFrame(f)
        if (f.type === 'done') done = true
      }
    }
    if (!done) throw Error('连接中断，回复未完成')
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
