import * as T from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import {
  CSS2DRenderer,
  CSS2DObject,
} from 'three/addons/renderers/CSS2DRenderer.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js'
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { gsap } from 'gsap'
import { building, palette, batch } from './models.js'
import { landscape } from './landscape.js'
import { network, stats } from './network.mjs'

function release(root) {
  const geometries = new Set(),
    materials = new Set(),
    textures = new Set()
  root.traverse((o) => {
    if (o.geometry) geometries.add(o.geometry)
    for (const m of [].concat(o.material || [])) materials.add(m)
  })
  for (const m of materials) {
    for (const v of Object.values(m)) if (v?.isTexture) textures.add(v)
    m.dispose()
  }
  geometries.forEach((g) => g.dispose())
  textures.forEach((t) => t.dispose())
}
export function createScene(
  host,
  buildings,
  { select, onFail, onPerformance },
) {
  const scene = new T.Scene(),
    cam = new T.PerspectiveCamera(39, 1, 0.15, 380),
    labels = new CSS2DRenderer()
  const canvasOptions = { alpha: false, powerPreference: 'high-performance' }
  let gl = new T.WebGLRenderer({ ...canvasOptions, antialias: true })
  let pendingFPS = 0,
    low = false,
    active = true,
    visible = true,
    night = false,
    selected = '',
    level = 0,
    frame,
    tween,
    previous = 0,
    sum = 0,
    num = 0,
    poor = 0
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
  host.append(gl.domElement, labels.domElement)
  labels.domElement.className = 'twin-label-layer'
  const controls = new OrbitControls(cam, host)
  controls.enableDamping = true
  controls.minDistance = 9
  controls.maxDistance = 165
  controls.maxPolarAngle = Math.PI * 0.455
  controls.minPolarAngle = 0.12
  controls.target.set(0, 0, 0)
  cam.position.set(0, 106, 20)
  controls.update()
  const hemi = new T.HemisphereLight(0xfff5dc, 0xa9b59e, 2.1),
    sun = new T.DirectionalLight(0xffebcd, 2.5)
  sun.position.set(-38, 62, 24)
  sun.castShadow = true
  Object.assign(sun.shadow.camera, {
    left: -55,
    right: 55,
    top: 49,
    bottom: -49,
    far: 150,
  })
  sun.shadow.camera.updateProjectionMatrix()
  sun.shadow.mapSize.set(1024, 1024)
  sun.shadow.normalBias = 0.08
  scene.add(hemi, sun)
  scene.fog = new T.FogExp2(0xd4e3dc, 0.0035)
  let envTarget
  function configure() {
    gl.setPixelRatio(Math.min(devicePixelRatio || 1, low ? 0.8 : 2))
    gl.shadowMap.enabled = !low
    gl.shadowMap.type = T.PCFSoftShadowMap
    gl.toneMapping = T.ACESFilmicToneMapping
    gl.toneMappingExposure = 0.82
    gl.setClearColor(night ? 0x122638 : 0xcbded9)
    const pm = new T.PMREMGenerator(gl),
      room = new RoomEnvironment()
    envTarget?.dispose()
    envTarget = pm.fromScene(room, 0.04)
    scene.environment = envTarget.texture
    room.dispose()
    pm.dispose()
    gl.domElement.addEventListener('webglcontextlost', contextLost)
  }
  function contextLost(e) {
    e.preventDefault()
    if (active) onFail('图形设备连接中断')
  }
  configure()
  const net = network(buildings),
    p = palette(),
    land = landscape(scene, buildings, net),
    items = new Map(),
    pick = []
  let snapshot = [],
    roomLabels = []
  const rings = [],
    proxyMeshes = []
  let combined,
    optimizedKey = ''
  function optimizeBuildings() {
    if (!low) return
    const key = [
      selected,
      level,
      ...[...items.values()].filter((it) => it.precise).map((it) => it.b.id),
    ].join('/')
    if (optimizedKey === key) return
    optimizedKey = key
    if (combined) {
      scene.remove(combined)
      combined.traverse((o) => o.geometry?.dispose())
    }
    combined = new T.Group()
    for (const it of items.values()) {
      if (it.precise) continue
      it.root.updateMatrixWorld(true)
      for (const part of [it.shell, ...it.floors])
        for (const m of part.children) {
          if (!m.isMesh) continue
          m.visible = false
          if (!part.visible) continue
          const clone = new T.Mesh(m.geometry.clone(), m.material)
          clone.applyMatrix4(m.matrixWorld)
          combined.add(clone)
        }
    }
    batch(combined)
    scene.add(combined)
  }
  for (const b of buildings) {
    const item = building(b, p)
    scene.add(item.root)
    items.set(b.id, item)
    pick.push(item.root)
    const proxy = new T.Mesh(new T.BoxGeometry(b.w, b.h, b.d))
    proxy.position.set(b.x, b.h / 2, b.z)
    proxy.userData.id = b.id
    proxy.updateMatrixWorld()
    proxyMeshes.push(proxy)
    const label = document.createElement('button')
    label.type = 'button'
    label.className = 'twin-pin'
    const title = document.createElement('b')
    title.textContent = b.name
    const detail = document.createElement('span')
    label.append(title, detail)
    label.addEventListener('click', (e) => {
      e.stopPropagation()
      select(b.name)
    })
    const tag = new CSS2DObject(label)
    tag.position.set(0, b.h + 1.3, b.kind === 'field' ? -b.d * 0.45 : 0)
    item.root.add(tag)
    Object.assign(item, { label, detail, tag })
    const marker = new T.Mesh(
      new T.RingGeometry(1.08, 1.22, 36),
      new T.MeshBasicMaterial({
        color: 0x39896a,
        transparent: true,
        opacity: 0.7,
        side: T.DoubleSide,
        depthWrite: false,
      }),
    )
    marker.rotation.x = -Math.PI / 2
    marker.position.set(b.x, 0.18, b.z + b.d / 2 + 1)
    scene.add(marker)
    rings.push(marker)
    const beam = new T.Mesh(
      new T.CylinderGeometry(0.1, 0.3, 1, 12),
      new T.MeshBasicMaterial({
        color: 0x64dfba,
        transparent: true,
        opacity: 0.45,
        depthWrite: false,
      }),
    )
    beam.position.copy(marker.position)
    scene.add(beam)
    Object.assign(item, { marker, beam })
  }
  const draco = new DRACOLoader().setDecoderPath('/assets/twin-codecs/draco/'),
    ktx = new KTX2Loader()
      .setTranscoderPath('/assets/twin-codecs/basis/')
      .detectSupport(gl)
  const loader = new GLTFLoader().setDRACOLoader(draco).setKTX2Loader(ktx)
  for (const it of items.values()) {
    if (!it.b.modelUrl) continue
    const url = new URL(it.b.modelUrl, location.origin)
    if (url.origin !== location.origin || !url.pathname.endsWith('.glb'))
      continue
    loader.load(
      url.href,
      ({ scene: model }) => {
        if (!active) {
          release(model)
          return
        }
        const bounds = new T.Box3().setFromObject(model),
          size = bounds.getSize(new T.Vector3()),
          center = bounds.getCenter(new T.Vector3())
        if (Math.min(size.x, size.y, size.z) <= 0) {
          release(model)
          return
        }
        const wrapper = new T.Group()
        model.position.sub(new T.Vector3(center.x, bounds.min.y, center.z))
        wrapper.add(model)
        wrapper.scale.set(it.b.w / size.x, it.b.h / size.y, it.b.d / size.z)
        it.root.add(wrapper)
        it.precise = wrapper
        for (const part of [it.shell, ...it.floors])
          part.children.forEach((m) => (m.visible = true))
        section()
      },
      undefined,
      () => {
        it.label.title = '精模未载入，使用本地建筑模型'
      },
    )
  }
  function annotateRooms() {
    for (const tag of roomLabels) {
      tag.removeFromParent()
      tag.element.remove()
    }
    roomLabels = []
    const it = [...items.values()].find((i) => i.b.name === selected)
    if (!it || !level || !it.floors.length) return
    const rooms = new Map()
    for (const row of snapshot.filter(
      (e) => e.place === selected && e.floor_no === level,
    )) {
      const room = row.room_name || '已登记楼层'
      rooms.set(room, [...(rooms.get(room) || []), row.title])
    }
    // The venue and floor are recorded; exact classroom coordinates are unavailable.
    // Keep room names together in a single floor annotation, rather than inventing seats or coordinates.
    if (rooms.size) {
      const note = document.createElement('span')
      note.className = 'tw-room-tag'
      note.textContent = [...rooms]
        .map(([name, titles]) => name + ' · ' + titles.length + ' 场')
        .join(' / ')
      note.title = [...rooms]
        .map(([room, titles]) => room + '：' + titles.join('、'))
        .join('；')
      const tag = new CSS2DObject(note)
      tag.position.set(0, (level * it.b.h) / 3 + 0.9, 0)
      it.root.add(tag)
      roomLabels.push(tag)
    }
  }
  function metrics(events) {
    snapshot = events
    for (const it of items.values()) {
      const m = stats(events, it.b.name),
        color = !m.capacity
          ? 0x738d89
          : m.ratio >= 0.9
            ? 0xe45c4d
            : m.ratio >= 0.65
              ? 0xe0a235
              : 0x308566
      it.detail.textContent = m.active.length
        ? m.active[0].title +
          ' · 占用 ' +
          Math.round(m.ratio * 100) +
          '% · 签到 ' +
          m.arrived +
          ' · 余票 ' +
          m.remaining
        : '当前无活动 · 累计签到 ' + m.arrived
      it.label.title = it.detail.textContent
      it.marker.material.color.setHex(color)
      it.beam.material.color.setHex(color)
      it.beam.visible = m.active.length > 0
      it.beam.scale.y = 1 + 5 * m.ratio
      it.beam.position.y = 0.2 + it.beam.scale.y / 2
    }
    annotateRooms()
  }
  function section() {
    for (const it of items.values()) {
      const cut = it.b.name === selected && level > 0 && it.floors.length > 0
      it.shell.visible = !cut && !it.precise
      if (it.precise) it.precise.visible = !cut
      it.floors.forEach((f, i) => {
        f.visible = cut ? i < level : !it.precise
        f.position.y = (i * it.b.h) / 3 + (cut && i === level - 1 ? 0.65 : 0)
      })
      it.label.classList.toggle('chosen', it.b.name === selected)
    }
    optimizeBuildings()
    annotateRooms()
  }
  function fly(name, floor = 0) {
    selected = name
    level = floor
    section()
    tween?.kill()
    const it = [...items.values()].find((i) => i.b.name === name)
    const target = it
        ? new T.Vector3(it.b.x, it.b.h * 0.29, it.b.z)
        : new T.Vector3(),
      range = it ? Math.max(it.b.w, it.b.d) * 1.7 : 80
    const dest = it
      ? target
          .clone()
          .add(new T.Vector3(range * 0.37, range * 0.86, range * 0.87))
      : new T.Vector3(0, 106, 20)
    const duration = reduced ? 0 : 0.82
    tween = gsap
      .timeline()
      .to(
        cam.position,
        { x: dest.x, y: dest.y, z: dest.z, duration, ease: 'power2.inOut' },
        0,
      )
      .to(
        controls.target,
        {
          x: target.x,
          y: target.y,
          z: target.z,
          duration,
          ease: 'power2.inOut',
        },
        0,
      )
  }
  controls.addEventListener('start', () => tween?.kill())
  let path, orb, curve
  function route(points) {
    if (path) {
      scene.remove(path, orb)
      release(path)
      release(orb)
      path = orb = curve = null
    }
    if (!points || points.length < 2) return
    curve = new T.CurvePath()
    for (let i = 1; i < points.length; i++) {
      const a = points[i - 1],
        b = points[i]
      curve.add(
        new T.LineCurve3(
          new T.Vector3(a.x, 0.31, a.z),
          new T.Vector3(b.x, 0.31, b.z),
        ),
      )
    }
    path = new T.Mesh(
      new T.TubeGeometry(curve, points.length * 12, 0.16, 6, false),
      new T.MeshBasicMaterial({ color: 0x0a979f }),
    )
    orb = new T.Mesh(
      new T.SphereGeometry(0.37, 12, 8),
      new T.MeshBasicMaterial({ color: 0xffffa8 }),
    )
    scene.add(path, orb)
  }
  function light(value) {
    night = value
    gl.setClearColor(night ? 0x122638 : 0xcbded9)
    scene.fog.color.setHex(night ? 0x152d47 : 0xd4e3dc)
    hemi.intensity = night ? 0.48 : 1.27
    sun.intensity = night ? 0.34 : 2.1
    sun.color.setHex(night ? 0x9cbeff : 0xffebcd)
    scene.environmentIntensity = night ? 0.24 : 0.56
    p.glass.emissive.setHex(night ? 0xffb755 : 0x08262d)
    p.glass.emissiveIntensity = night ? 0.95 : 0.16
    land.bulb.emissiveIntensity = night ? 3 : 0.05
    land.lamps.forEach((l) => (l.intensity = night ? 38 : 0))
    land.water.uniforms.night.value = Number(night)
  }
  function size() {
    const { width, height } = host.getBoundingClientRect()
    if (width && height) {
      cam.aspect = width / height
      cam.updateProjectionMatrix()
      gl.setSize(width, height, false)
      labels.setSize(width, height)
    }
  }
  const resize = new ResizeObserver(size)
  resize.observe(host)
  size()
  light(false)
  const ray = new T.Raycaster()
  let down
  const press = (e) => {
    down = [e.clientX, e.clientY]
  }
  const up = (e) => {
    if (
      !down ||
      Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5 ||
      e.target.closest('button')
    )
      return
    const r = host.getBoundingClientRect()
    ray.setFromCamera(
      {
        x: (2 * (e.clientX - r.left)) / r.width - 1,
        y: 1 - (2 * (e.clientY - r.top)) / r.height,
      },
      cam,
    )
    const match = ray
      .intersectObjects(low ? proxyMeshes : pick, true)
      .find((h) => {
        for (let o = h.object; o; o = o.parent) if (!o.visible) return false
        return true
      })
    if (match) {
      let o = match.object
      while (o && !o.userData.id) o = o.parent
      if (o) select(items.get(o.userData.id).b.name)
    }
  }
  host.addEventListener('pointerdown', press)
  host.addEventListener('pointerup', up)
  // Keep venue labels readable when perspective brings two roofs together.
  const projected = new T.Vector3()
  function placeLabels() {
    const occupied = []
    const w = host.clientWidth,
      h = host.clientHeight
    const list = [...items.values()].sort(
      (a, b) => Number(b.b.name === selected) - Number(a.b.name === selected),
    )
    for (const { tag, label } of list) {
      tag.getWorldPosition(projected).project(cam)
      if (
        Math.abs(projected.x) > 1 ||
        Math.abs(projected.y) > 1 ||
        Math.abs(projected.z) > 1
      )
        continue
      const x = ((1 + projected.x) * w) / 2,
        y = ((1 - projected.y) * h) / 2
      const half = label.offsetWidth / 2,
        height = label.offsetHeight / 2
      if (!half) continue
      const dx = Math.max(half + 2, Math.min(w - half - 2, x)) - x
      const dy =
        [0, -26, 26, -52, 52, -78, 78].find(
          (d) =>
            y + d > height &&
            y + d < h - height &&
            !occupied.some(
              (o) =>
                Math.abs(o.x - x - dx) < half + o.half + 3 &&
                Math.abs(o.y - y - d) < height + o.height + 3,
            ),
        ) ?? 0
      const shift = dx + 'px ' + dy + 'px'
      if (label.style.translate !== shift) label.style.translate = shift
      occupied.push({ x: x + dx, y: y + dy, half, height })
    }
  }
  function economy() {
    let next
    try {
      next = new T.WebGLRenderer({ ...canvasOptions, antialias: false })
    } catch {
      return
    }
    low = true
    const old = gl
    old.domElement.removeEventListener('webglcontextlost', contextLost)
    old.domElement.replaceWith(next.domElement)
    gl = next
    old.dispose()
    old.forceContextLoss()
    configure()
    size()
    optimizeBuildings()
  }
  const intersect = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting
    previous = 0
  })
  intersect.observe(host)
  function tick(t) {
    if (!active) return
    frame = requestAnimationFrame(tick)
    if (document.hidden || !visible) {
      previous = 0
      return
    }
    if (previous) {
      sum += Math.min(500, t - previous)
      num++
    }
    previous = t
    if (sum >= 1500) {
      const fps = Math.round((num * 1000) / sum)
      poor = fps < 34 ? poor + 1 : 0
      if (!low && poor >= 2) economy()
      pendingFPS = fps
      sum = num = 0
    }
    controls.update()
    land.water.uniforms.time.value = reduced ? 0 : t * 0.00075
    if (!reduced)
      rings.forEach((m, i) =>
        m.scale.setScalar(1 + 0.24 * (0.5 + 0.5 * Math.sin(t * 0.002 + i))),
      )
    if (curve)
      orb.position.copy(curve.getPointAt(reduced ? 0.5 : (t % 5200) / 5200))
    gl.render(scene, cam)
    labels.render(scene, cam)
    placeLabels()
    if (pendingFPS) {
      onPerformance({ fps: pendingFPS, low, draws: gl.info.render.calls })
      pendingFPS = 0
    }
  }
  frame = requestAnimationFrame(tick)
  return {
    fly,
    route,
    light,
    metrics,
    destroy() {
      active = false
      cancelAnimationFrame(frame)
      resize.disconnect()
      intersect.disconnect()
      controls.dispose()
      tween?.kill()
      draco.dispose()
      ktx.dispose()
      host.removeEventListener('pointerdown', press)
      host.removeEventListener('pointerup', up)
      gl.domElement.removeEventListener('webglcontextlost', contextLost)
      proxyMeshes.forEach((o) => {
        o.geometry.dispose()
        o.material.dispose()
      })
      release(scene)
      envTarget.dispose()
      gl.dispose()
      gl.forceContextLoss()
      host.replaceChildren()
    },
  }
}
