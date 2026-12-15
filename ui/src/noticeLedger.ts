// Web Locks serializes work. The IDB transaction also gives tabs a shared
// committed view even when their localStorage snapshots still differ.
export async function sendOnce(key: string, ids: string[], current: () => boolean, send: () => void) {
  const db = await new Promise<IDBDatabase>((resolve, reject) => {
    const req = indexedDB.open('zx-reminders', 1)
    req.onupgradeneeded = () => req.result.createObjectStore('sent')
    req.onerror = () => reject(req.error)
    req.onsuccess = () => resolve(req.result)
  })
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction('sent', 'readwrite')
      tx.oncomplete = () => resolve()
      tx.onabort = () => reject(tx.error ?? new Error('通知记录不可用'))
      const store = tx.objectStore('sent')
      const read = store.get(key)
      read.onsuccess = () => {
        try {
          if (!current()) return
          const prev = read.result ?? JSON.parse(localStorage.getItem(key + ':seen') || '[]')
          const seen = new Set<string>(prev)
          if (ids.every(id => seen.has(id))) return
          const next = [...new Set([...seen, ...ids])].slice(-Math.max(500, ids.length))
          store.put(next, key).onsuccess = () => {
            try {
              if (current()) send()
              else tx.abort()
            } catch { tx.abort() }
          }
        } catch { tx.abort() }
      }
    })
  } finally { db.close() }
}
