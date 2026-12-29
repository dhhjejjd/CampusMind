import * as T from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import type { Geo, XY } from './geo'
import { center, material, ornamentalTrees, shape, type NeutralPbrMaps } from './geoScenePrimitives'

export function addCampusLandscape(
  g: Geo,
  legacyWorld: T.Group,
  maps: NeutralPbrMaps,
  register: (object: T.Object3D, venue?: string) => T.Object3D,
  view: { reduced: boolean; span: number; cx: number; maxZ: number },
) {
  const { reduced, span, cx, maxZ } = view
  const { landscape: groundTex, road: roadTex, paving: pavingTex } = maps
  const groundMat = material(0x98b79b, { map: groundTex, roughness: 1 })
  const roadMat = material(0xaeb6b8, { map: roadTex, roughness: .93 })
  const pathMat = material(0xd8d1bc, { map: pavingTex, roughness: .98 })
  const greenMat = material(0x73a678, { map: groundTex, roughness: 1 })
  const coneMat = material(0x2d765b, { roughness: 1 })

  const flat = (pts: XY[], m: T.Material, y: number, venue?: string) => {
    const o = new T.Mesh(new T.ShapeGeometry(shape(pts)).rotateX(-Math.PI / 2).translate(0, y, 0), m)
    o.receiveShadow = true; return register(o, venue)
  }

  flat(g.boundary, groundMat, -2)

  const coneCount = g.green.length * 10
  const greenCones = coneCount ? new T.InstancedMesh(new T.ConeGeometry(8, 29, 7), coneMat, coneCount) : null
  let coneIdx = 0
  const treeDummy = new T.Object3D()
  for (const green of g.green) {
    flat(green, greenMat, -.4)
    const [x, z] = center(green)
    for (let i = 0; i < 10; i++) {
      treeDummy.position.set(x + ((i * 31) % 70) - 35, 13, z + ((i * 47) % 70) - 35)
      treeDummy.scale.setScalar(.58 + (i % 3) * .13); treeDummy.updateMatrix()
      greenCones?.setMatrixAt(coneIdx++, treeDummy.matrix)
    }
  }
  if (greenCones) { greenCones.instanceMatrix.needsUpdate = true; greenCones.castShadow = !reduced; register(greenCones) }
  ornamentalTrees(legacyWorld, g.green, reduced)

  const water = new T.Mesh(new T.PlaneGeometry(span * .48, span * .11, 24, 8), new T.MeshStandardMaterial({ color: 0x4d9fb3, roughness: .18, metalness: .4, transparent: true, opacity: .48 }))
  water.rotation.x = -Math.PI / 2; water.position.set(cx + span * .12, -1.1, maxZ + span * .18); register(water)

  const roadGeos: T.BufferGeometry[] = [], pathGeos: T.BufferGeometry[] = []
  for (const [a, b, kind] of g.roads) {
    const p = g.points[a], q = g.points[b]
    if (!p || !q) continue
    const dx = q[0] - p[0], dz = q[1] - p[1], length = Math.hypot(dx, dz)
    if (length < .5) continue
    const angle = Math.atan2(dz, dx)
    const seg = new T.PlaneGeometry(length, kind === 'footway' ? 4.5 : 10)
      .rotateX(-Math.PI / 2).rotateY(-angle).translate((p[0] + q[0]) / 2, .1, (p[1] + q[1]) / 2)
    ;(kind === 'footway' ? pathGeos : roadGeos).push(seg)
  }
  if (roadGeos.length) {
    const merged = mergeGeometries(roadGeos, false); roadGeos.forEach(s => s.dispose())
    if (merged) { const m = new T.Mesh(merged, roadMat); m.receiveShadow = true; register(m) }
  }
  if (pathGeos.length) {
    const merged = mergeGeometries(pathGeos, false); pathGeos.forEach(s => s.dispose())
    if (merged) { const m = new T.Mesh(merged, pathMat); m.receiveShadow = true; register(m) }
  }

  if (g.track) {
    const outer = new T.Mesh(new T.ShapeGeometry(shape(g.track.outer)), material(0xc65545, { roughness: .85 }))
    outer.rotation.x = -Math.PI / 2; outer.position.y = .35; register(outer, '田径场')
    flat(g.track.inner, material(0x4c9a6c, { roughness: .9 }), .5, '田径场')
  }
}
