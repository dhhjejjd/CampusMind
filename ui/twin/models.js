import * as T from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
const mat = (color, metalness = 0, roughness = 0.78) =>
  new T.MeshStandardMaterial({ color, metalness, roughness })
export function palette() {
  const p = {
    limestone: mat(0xf3e9d2),
    concrete: mat(0xb8c7c3),
    roof: mat(0xb5c4c5, 0.65, 0.34),
    brick: mat(0xbb8269),
    metal: mat(0x718992, 0.65, 0.35),
    glass: new T.MeshPhysicalMaterial({
      color: 0x559ba9,
      metalness: 0.25,
      roughness: 0.13,
      clearcoat: 1,
      transparent: true,
      opacity: 0.84,
      emissive: 0x08262d,
    }),
    floor: mat(0xd8c9a7),
    wall: mat(0x9fbcc0),
    grass: mat(0x75a158),
    track: mat(0xbe654c),
    white: mat(0xfff1d2),
  }
  return p
}
export function mesh(parent, geo, material, x, y, z) {
  const m = new T.Mesh(geo, material)
  m.position.set(x, y, z)
  m.castShadow = m.receiveShadow = true
  parent.add(m)
  return m
}
export const box = (parent, m, x, y, z, w, h, d) =>
  mesh(parent, new T.BoxGeometry(w, h, d), m, x, y, z)
// Batch static geometry by material, within each independently movable floor.
export function batch(parent) {
  const groups = new Map()
  for (const o of [...parent.children]) {
    if (!o.isMesh || o.isInstancedMesh || Array.isArray(o.material)) continue
    o.updateMatrix()
    const geom = o.geometry.index
      ? o.geometry.toNonIndexed()
      : o.geometry.clone()
    geom.applyMatrix4(o.matrix)
    for (const k of Object.keys(geom.attributes))
      if (!['position', 'normal', 'uv'].includes(k)) geom.deleteAttribute(k)
    if (!geom.attributes.uv)
      geom.setAttribute(
        'uv',
        new T.BufferAttribute(
          new Float32Array(geom.attributes.position.count * 2),
          2,
        ),
      )
    const list = groups.get(o.material) || []
    list.push(geom)
    groups.set(o.material, list)
    parent.remove(o)
    o.geometry.dispose()
  }
  for (const [material, parts] of groups) {
    mesh(parent, mergeGeometries(parts, false), material, 0, 0, 0)
    parts.forEach((g) => g.dispose())
  }
}
function stadiumTexture() {
  const t = new T.TextureLoader().load('/assets/twin-materials/athletics.webp')
  t.colorSpace = T.SRGBColorSpace
  t.anisotropy = 4
  return t
}
export function building(b, p) {
  const root = new T.Group()
  root.position.set(b.x, 0, b.z)
  root.userData.id = b.id
  const floors = [],
    shell = new T.Group()
  root.add(shell)
  const { w, d, h } = b
  if (b.kind === 'field') {
    const plane = mesh(
      shell,
      new T.PlaneGeometry(w, d),
      new T.MeshStandardMaterial({ map: stadiumTexture(), roughness: 1 }),
      0,
      0.13,
      0,
    )
    plane.rotation.x = -Math.PI / 2
    for (let i = 0; i < 3; i++)
      box(
        shell,
        p.concrete,
        0,
        0.16 + i * 0.14,
        -d * 0.48 + i * 0.17,
        6,
        0.22,
        0.25,
      )
  } else if (b.kind === 'arena') {
    box(shell, p.limestone, 0, 0.55, 0, w * 0.94, 1.1, d * 0.94)
    box(shell, p.glass, 0, 1.6, 0, w * 0.93, 1.5, d * 0.85)
    const dome = mesh(
      shell,
      new T.SphereGeometry(1, 40, 14, 0, Math.PI * 2, 0, Math.PI / 2),
      p.roof,
      0,
      2.2,
      0,
    )
    dome.scale.set(w * 0.51, h * 0.58, d * 0.52)
    for (let i = -5; i <= 5; i++) {
      const nx = i / 6,
        k = Math.sqrt(1 - nx * nx)
      const pts = Array.from(
        { length: 25 },
        (_, j) =>
          new T.Vector3(
            nx * w * 0.51,
            2.23 + h * 0.58 * k * Math.sin((j * Math.PI) / 24),
            d * 0.52 * k * Math.cos((j * Math.PI) / 24),
          ),
      )
      mesh(
        shell,
        new T.TubeGeometry(new T.CatmullRomCurve3(pts), 24, 0.055, 5, false),
        p.metal,
        0,
        0,
        0,
      )
    }
    for (let i = -5; i <= 5; i++)
      box(shell, p.limestone, (i * w) / 12, 1.45, d * 0.435, 0.18, 2.25, 0.32)
  } else {
    const isLibrary = b.kind === 'library',
      story = h / 3
    for (let i = 0; i < 3; i++) {
      const level = new T.Group()
      level.position.y = i * story
      root.add(level)
      floors.push(level)
      const inset = isLibrary ? 1 - i * 0.065 : 1,
        W = w * inset,
        D = d * inset
      box(level, p.floor, 0, 0.18, 0, W, 0.36, D)
      for (const s of [-1, 1]) {
        box(
          level,
          isLibrary ? p.glass : p.brick,
          0,
          story * 0.53,
          s * D * 0.48,
          W * 0.96,
          story * 0.65,
          0.16,
        )
        box(
          level,
          p.glass,
          s * W * 0.48,
          story * 0.54,
          0,
          0.16,
          story * 0.65,
          D * 0.91,
        )
        for (let j = -4; j <= 4; j++)
          box(
            level,
            isLibrary ? p.metal : p.glass,
            (j * W) / 10,
            story * 0.53,
            s * D * 0.5,
            isLibrary ? 0.12 : W * 0.068,
            story * 0.62,
            0.12,
          )
      }
      for (let j = -1; j <= 1; j++)
        box(level, p.wall, j * W * 0.24, 0.55, 0, 0.12, 0.85, D * 0.62)
      if (!isLibrary)
        box(level, p.limestone, 0, story * 0.86, D * 0.51, W * 0.92, 0.15, 0.68)
      batch(level)
    }
    box(
      shell,
      p.roof,
      0,
      h + 0.12,
      0,
      w * (isLibrary ? 0.88 : 1.01),
      0.32,
      d * (isLibrary ? 0.88 : 1.01),
    )
    if (isLibrary) {
      box(shell, p.metal, -w * 0.13, h + 0.37, 0, w * 0.36, 0.22, d * 0.4)
      box(shell, p.glass, -w * 0.13, h + 0.58, 0, w * 0.34, 0.22, d * 0.37)
      for (let i = 0; i < 5; i++)
        box(
          shell,
          p.roof,
          -w * 0.27 + i * w * 0.07,
          h + 0.73,
          0,
          0.08,
          0.07,
          d * 0.38,
        )
      box(shell, p.roof, w * 0.28, h + 0.5, -d * 0.16, w * 0.12, 0.65, d * 0.22)
    } else {
      for (const x of [-1, 1])
        box(
          shell,
          p.brick,
          x * w * 0.32,
          h + 0.34,
          -d * 0.2,
          w * 0.15,
          0.66,
          d * 0.31,
        )
      // Covered entrance portico with a colonnade, and a glazed connector.
      box(shell, p.limestone, 0, h * 0.48, d * 0.56, w * 0.46, 0.25, d * 0.27)
      for (const x of [-0.2, -0.08, 0.08, 0.2])
        box(shell, p.concrete, x * w, h * 0.23, d * 0.65, 0.2, h * 0.46, 0.2)
      box(shell, p.glass, 0, h * 0.53, d * 0.51, w * 0.21, h * 0.22, 0.5)
    }
    for (let i = 0; i < 3; i++)
      box(
        shell,
        p.concrete,
        0,
        0.08 + i * 0.095,
        d * 0.48 + 0.5 - i * 0.18,
        w * 0.34,
        0.15,
        0.85 - i * 0.16,
      )
  }
  batch(shell)
  return { b, root, shell, floors }
}
