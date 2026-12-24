import * as T from 'three'
import { box, mesh, batch } from './models.js'
const surface = (color) =>
  new T.MeshStandardMaterial({ color, roughness: 0.94 })
export function landscape(scene, buildings, net) {
  const land = new T.Group()
  scene.add(land)
  const paving = surface(0xd6d1ba),
    road = surface(0x8c9895),
    edge = surface(0xe4ddc5)
  box(land, surface(0x94b17c), 0, -0.6, 0, 82, 1.2, 58)
  box(land, surface(0xbcb59e), 0, -1.15, 0, 82.25, 0.55, 58.25)
  const tile = new T.TextureLoader().load('/assets/twin-materials/plaza.webp')
  tile.colorSpace = T.SRGBColorSpace
  tile.wrapS = tile.wrapT = T.RepeatWrapping
  tile.repeat.set(6, 4)
  paving.map = tile
  for (const b of buildings)
    box(land, paving, b.x, 0.035, b.z, b.w + 1.4, 0.07, b.d + 1.35)
  for (const [u, v] of net.edges) {
    const length = Math.hypot(v.x - u.x, v.z - u.z),
      a = Math.atan2(v.x - u.x, v.z - u.z)
    for (const [y, width, m] of [
      [0.085, 1.65, edge],
      [0.115, 1.24, road],
    ]) {
      const seg = box(
        land,
        m,
        (u.x + v.x) / 2,
        y,
        (u.z + v.z) / 2,
        width,
        0.05,
        length + 0.15,
      )
      seg.rotation.y = a
    }
  }
  // Fixed seed keeps the landscape stable across data refreshes.
  let seed = 1753
  const rand = () => (seed = (1664525 * seed + 1013904223) >>> 0) / 4294967296
  const trees = []
  for (let i = 0; i < 430; i++) {
    const x = rand() * 79 - 39.5,
      z = rand() * 55 - 27.5
    if (
      buildings.some(
        (b) =>
          Math.abs(x - b.x) < b.w / 2 + 1.5 &&
          Math.abs(z - b.z) < b.d / 2 + 1.5,
      )
    )
      continue
    if (
      net.edges.some(
        ([a, b]) =>
          x >= Math.min(a.x, b.x) - 1.4 &&
          x <= Math.max(a.x, b.x) + 1.4 &&
          z >= Math.min(a.z, b.z) - 1.4 &&
          z <= Math.max(a.z, b.z) + 1.4,
      )
    )
      continue
    trees.push([x, z, 0.55 + rand() * 0.65])
  }
  const trunk = new T.InstancedMesh(
    new T.CylinderGeometry(0.12, 0.17, 1, 5),
    surface(0x8d7460),
    trees.length,
  )
  const canopy = new T.InstancedMesh(
    new T.IcosahedronGeometry(1, 0),
    surface(0xffffff),
    trees.length,
  )
  const dummy = new T.Object3D(),
    colour = new T.Color()
  trees.forEach(([x, z, k], i) => {
    dummy.position.set(x, k * 0.55, z)
    dummy.scale.set(k, k * 1.1, k)
    dummy.updateMatrix()
    trunk.setMatrixAt(i, dummy.matrix)
    dummy.position.y = k * 1.75
    dummy.rotation.y = i * 0.79
    dummy.scale.set(k * 0.88, k * 1.3, k * 0.88)
    dummy.updateMatrix()
    canopy.setMatrixAt(i, dummy.matrix)
    canopy.setColorAt(
      i,
      colour.setHSL(
        0.26 + rand() * 0.09,
        0.2 + rand() * 0.12,
        0.36 + rand() * 0.15,
      ),
    )
  })
  trunk.castShadow = canopy.castShadow = true
  scene.add(trunk, canopy)
  const lamps = [],
    bulb = new T.MeshStandardMaterial({
      color: 0xffe4a6,
      emissive: 0xffb454,
      emissiveIntensity: 0.05,
    })
  for (const [i, [u, v]] of net.edges.entries()) {
    const x = (u.x + v.x) / 2,
      z = (u.z + v.z) / 2,
      length = Math.hypot(v.x - u.x, v.z - u.z) || 1,
      nx = -(v.z - u.z) / length,
      nz = (v.x - u.x) / length,
      lx = x + nx * 1.05,
      lz = z + nz * 1.05
    box(land, road, lx, 0.85, lz, 0.09, 1.7, 0.09)
    box(land, bulb, lx, 1.72, lz, 0.38, 0.16, 0.28)
    if (i % 4 === 0) {
      const light = new T.PointLight(0xffbd72, 0, 11, 2)
      light.position.set(lx, 2, lz)
      scene.add(light)
      lamps.push(light)
    }
  }
  batch(land)
  const water = new T.ShaderMaterial({
    uniforms: { time: { value: 0 }, night: { value: 0 } },
    vertexShader: `
 varying vec3 P;
 void main(){vec4 p=modelMatrix*vec4(position,1.0);P=p.xyz;gl_Position=projectionMatrix*viewMatrix*p;}`,
    fragmentShader: `varying vec3 P;uniform float time;uniform float night;
 void main(){vec2 q=P.xz;float a=sin(q.x*.62+q.y*.35+time)*.08+sin(q.y*1.8-time*.82)*.045;
 vec3 n=normalize(vec3(a,1.,.1*cos(q.y*.8+time)));vec3 v=normalize(cameraPosition-P);
 vec3 reflection=reflect(-v,n);
 float fres=.025+.975*pow(1.-clamp(dot(n,v),0.,1.),5.);
 vec3 sky=mix(vec3(.66,.82,.84),vec3(.29,.58,.75),smoothstep(0.,1.,reflection.y));
 vec3 sea=mix(vec3(.12,.40,.44),sky,fres);
 sea+=vec3(.7,.62,.45)*.25*pow(max(dot(reflection,normalize(vec3(-.45,.7,.5))),0.),75.);
 sea+=.04*smoothstep(.73,.98,sin(q.y*.95+sin(q.x*.3+time*.3)+time));gl_FragColor=vec4(mix(sea,sea*.27,night),1.);
 #include <colorspace_fragment>
 }`,
  })
  const bay = new T.Shape()
  bay.moveTo(-42, 29)
  bay.lineTo(41, 29)
  bay.lineTo(41, -29)
  bay.lineTo(51, -29)
  bay.lineTo(51, 40)
  bay.lineTo(-42, 40)
  bay.closePath()
  const geom = new T.ShapeGeometry(bay)
  geom.rotateX(Math.PI / 2)
  water.side = T.DoubleSide
  mesh(scene, geom, water, 0, -0.7, 0)
  return { water, lamps, bulb }
}
