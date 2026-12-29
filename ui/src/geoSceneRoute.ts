import * as T from 'three'
import type { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { gsap } from 'gsap'
import type { XY } from './geo'
import { disposeObject, material } from './geoScenePrimitives'

// The parent owns the camera and renderer. Replacing a path frees only the route's own objects.
export function createRouteLayer(
  root: T.Group,
  camera: T.PerspectiveCamera,
  controls: OrbitControls,
  invalidate: () => void,
) {
  const routeLayer = new T.Group(); root.add(routeLayer)
  let activeCurve: T.CatmullRomCurve3 | null = null
  let walkerMesh: T.Mesh | null = null
  let tourTween: gsap.core.Tween | null = null
  const stopTour = () => {
    tourTween?.kill()
    tourTween = null
  }

  const setRoute = (path: XY[]) => {
    stopTour()
    disposeObject(routeLayer)
    routeLayer.clear()
    activeCurve = null
    walkerMesh = null
    invalidate()
    if (path.length < 2) return
    const pts3 = path.map(([x, z]) => new T.Vector3(x, 7.5, z))
    const curve = new T.CatmullRomCurve3(pts3); activeCurve = curve
    const tube = new T.Mesh(new T.TubeGeometry(curve, Math.max(24, path.length * 4), 3.2, 8, false), material(0x38bdf8, { emissive: 0x2563eb, emissiveIntensity: .85, roughness: .25, metalness: .1 }))
    const startPin = new T.Mesh(new T.SphereGeometry(7, 14, 10), material(0x22c55e, { emissive: 0x16a34a, emissiveIntensity: .6 }))
    startPin.position.copy(pts3[0]).setY(11)
    const endPin = new T.Mesh(new T.SphereGeometry(8.5, 14, 10), material(0xf97316, { emissive: 0xea580c, emissiveIntensity: .8 }))
    endPin.position.copy(pts3[pts3.length - 1]).setY(12)
    const walker = new T.Mesh(new T.SphereGeometry(6.5, 16, 12), material(0xfef08a, { emissive: 0xfacc15, emissiveIntensity: 1.2 }))
    walker.position.copy(pts3[0]).setY(13); walkerMesh = walker
    routeLayer.add(tube, startPin, endPin, walker)
  }

  const tourRoute = () => {
    if (!activeCurve) return
    stopTour()
    const state = { t: 0 }
    tourTween = gsap.to(state, {
      t: 1, duration: 5.5, ease: 'power1.inOut',
      onUpdate: () => {
        if (!activeCurve) return
        const pos = activeCurve.getPointAt(state.t), ahead = activeCurve.getPointAt(Math.min(1, state.t + 0.06))
        const dir = ahead.clone().sub(pos).normalize()
        camera.position.set(pos.x - dir.x * 130, 88, pos.z - dir.z * 130)
        controls.target.set(ahead.x, 14, ahead.z); controls.update()
      },
      onComplete: () => { tourTween = null },
    })
  }

  function updateWalker(now: number) {
    if (activeCurve && walkerMesh) {
      const pt = activeCurve.getPointAt(((now / 4500) % 1))
      walkerMesh.position.set(pt.x, 13 + Math.sin(now / 260) * 1.6, pt.z)
    }
  }

  return { stopTour, setRoute, tourRoute, updateWalker }
}
