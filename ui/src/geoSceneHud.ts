import * as T from 'three'
import type { Geo } from './geo'

export type CameraPreset = {
  label: string
  pos: [number, number, number]
  target: [number, number, number]
}

export function buildCameraPresets(g: Geo, bcx: number, bcz: number): CameraPreset[] {
  const poiPos = (name: string, fbX: number, fbZ: number): [number, number] => {
    const p = g.pois.find((v) => v.name === name)
    return p ? [p.pos[0], p.pos[1]] : [bcx + fbX, bcz + fbZ]
  }
  if (g.scene === 'neutral') {
    const presets: CameraPreset[] = [
      { label: '全景鸟瞰', pos: [bcx + 125, 590, bcz + 700], target: [bcx, 0, bcz] },
    ]
    for (const [name, label] of [['体育馆', '体育馆'], ['田径场', '跑道'], ['图书馆总馆', '学习中心'], ['图书馆东馆', '学习分馆'], ['讲堂群', '讲堂'], ['南教楼', '教学楼']]) {
      const [x, z] = poiPos(name, 0, 0)
      presets.push({ label, pos: [x + 65, 38, z + 130], target: [x, 12, z] })
    }
    return presets
  }
  const sg = poiPos('南门', 200, 450),
    nt = poiPos('南教楼', 150, 150),
    lib = poiPos('图书馆总馆', -120, 20),
    trk = poiPos('田径场', -330, -120),
    gym = poiPos('体育馆', -490, -50),
    lec = poiPos('讲堂群', 40, -290)
  const plaza: [number, number] = [sg[0] * 0.55 + nt[0] * 0.45, sg[1] * 0.55 + nt[1] * 0.45]

  return [
    { label: '全景鸟瞰', pos: [bcx + 180, 185, bcz + 540], target: [bcx - 80, 10, bcz - 60] },
    { label: '南门步行', pos: [sg[0] + 6, 16, sg[1] + 52], target: [plaza[0], 6, plaza[1]] },
    { label: '图书馆广场', pos: [lib[0] + 78, 22, lib[1] + 96], target: [lib[0], 12, lib[1]] },
    { label: '体育馆跑道', pos: [trk[0] + 60, 24, trk[1] + 78], target: [gym[0], 10, gym[1]] },
    { label: '讲堂群大道', pos: [lec[0] - 110, 22, lec[1] + 105], target: [lec[0], 10, lec[1]] },
    { label: '滨海海景', pos: [bcx - 80, 165, bcz - 460], target: [bcx + 140, 0, bcz + 520] },
  ]
}

export function mountCameraPresetBar(
  el: HTMLElement,
  presets: CameraPreset[],
  onFlyTo: (pos: [number, number, number], target: [number, number, number]) => void,
) {
  if (getComputedStyle(el).position === 'static') el.style.position = 'relative'
  const camBar = document.createElement('div')
  camBar.setAttribute('data-campus-cam-bar', '1')
  camBar.title = '左键旋转 · 右键平移 · 滚轮缩放 · 双击飞往 · WASD 漫游'
  Object.assign(camBar.style, {
    position: 'absolute',
    left: '50%',
    bottom: '8px',
    transform: 'translateX(-50%)',
    display: 'flex',
    flexWrap: 'nowrap',
    alignItems: 'center',
    justifyContent: 'flex-start',
    gap: '4px',
    padding: '4px 7px',
    borderRadius: '999px',
    zIndex: '18',
    background: 'rgba(15, 23, 42, 0.72)',
    backdropFilter: 'blur(10px)',
    border: '1px solid rgba(255, 255, 255, 0.16)',
    boxShadow: '0 6px 18px rgba(0, 0, 0, 0.26)',
    maxWidth: 'calc(100% - 16px)',
    overflowX: 'auto',
    scrollbarWidth: 'none',
    pointerEvents: 'auto',
  })
  presets.forEach((preset) => {
    const btn = document.createElement('button')
    btn.type = 'button'
    btn.textContent = preset.label
    Object.assign(btn.style, {
      border: 'none',
      borderRadius: '999px',
      padding: '3px 8px',
      fontSize: '11px',
      lineHeight: '1.35',
      fontWeight: '600',
      color: '#f1f5f9',
      background: 'rgba(255, 255, 255, 0.12)',
      cursor: 'pointer',
      whiteSpace: 'nowrap',
      flexShrink: '0',
      transition: 'background 0.15s ease',
    })
    btn.onmouseenter = () => {
      btn.style.background = 'rgba(56, 189, 248, 0.42)'
    }
    btn.onmouseleave = () => {
      btn.style.background = 'rgba(255, 255, 255, 0.12)'
    }
    btn.onclick = (ev) => {
      ev.stopPropagation()
      onFlyTo(preset.pos, preset.target)
    }
    camBar.append(btn)
  })
  const hint = document.createElement('span')
  hint.textContent = '左旋 · 右移 · 滚轮 · 双击'
  Object.assign(hint.style, {
    fontSize: '10px',
    lineHeight: '1.3',
    color: '#cbd5e1',
    opacity: '0.82',
    padding: '0 4px',
    whiteSpace: 'nowrap',
    flexShrink: '0',
  })
  camBar.append(hint)
  el.append(camBar)
  const syncLayout = () => {
    hint.style.display = el.clientWidth >= 680 ? 'inline' : 'none'
  }
  syncLayout()
  return { camBar, syncLayout }
}

export function createWasdWalkController(
  camera: T.PerspectiveCamera,
  target: T.Vector3,
  onMove: () => void,
) {
  const keys = new Set<string>()
  const onKeyDown = (e: KeyboardEvent) => {
    const tag = (e.target as HTMLElement | null)?.tagName
    if (tag === 'INPUT' || tag === 'TEXTAREA' || (e.target as HTMLElement | null)?.isContentEditable) return
    const k = e.key.toLowerCase()
    if (['w', 'a', 's', 'd', 'q', 'e', 'shift', 'arrowup', 'arrowdown', 'arrowleft', 'arrowright'].includes(k)) keys.add(k)
  }
  const onKeyUp = (e: KeyboardEvent) => {
    keys.delete(e.key.toLowerCase())
  }
  const onBlur = () => {
    keys.clear()
  }
  addEventListener('keydown', onKeyDown)
  addEventListener('keyup', onKeyUp)
  addEventListener('blur', onBlur)

  const walkFwd = new T.Vector3(),
    walkRight = new T.Vector3(),
    walkDelta = new T.Vector3()

  const step = (dt: number) => {
    if (keys.size === 0) return
    const speed = (keys.has('shift') ? 140 : 48) * dt
    camera.getWorldDirection(walkFwd)
    walkFwd.y = 0
    if (walkFwd.lengthSq() > 1e-6) walkFwd.normalize()
    walkRight.crossVectors(walkFwd, camera.up).normalize()
    walkDelta.set(0, 0, 0)
    if (keys.has('w') || keys.has('arrowup')) walkDelta.addScaledVector(walkFwd, speed)
    if (keys.has('s') || keys.has('arrowdown')) walkDelta.addScaledVector(walkFwd, -speed)
    if (keys.has('d') || keys.has('arrowright')) walkDelta.addScaledVector(walkRight, speed)
    if (keys.has('a') || keys.has('arrowleft')) walkDelta.addScaledVector(walkRight, -speed)
    if (keys.has('e')) walkDelta.y += speed * 0.6
    if (keys.has('q')) walkDelta.y -= speed * 0.6
    if (walkDelta.lengthSq() > 0) {
      onMove()
      camera.position.add(walkDelta)
      target.add(walkDelta)
      if (camera.position.y < 1.75) {
        const lift = 1.75 - camera.position.y
        camera.position.y = 1.75
        target.y += lift
      }
    }
  }

  const dispose = () => {
    removeEventListener('keydown', onKeyDown)
    removeEventListener('keyup', onKeyUp)
    removeEventListener('blur', onBlur)
  }

  return { step, dispose }
}
