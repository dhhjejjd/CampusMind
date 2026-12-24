---
trigger: glob
globs: "ui/src/GeoScene.ts, ui/src/CampusMap.vue, blender-project/**"
description: 3D campus WebGL rendering, material palette, camera controls, and Blender 5.3.1 export rules
---

# 3D Campus Engineering Rules

## Coordinate & Layer Architecture (`ui/src/GeoScene.ts`)
- `campus-world-v3.glb` is loaded from `/assets/campus-world-v3.glb` and positioned at `(bcx, 0, bcz)` (midpoint of `g.boundary`) for 1:1 metric alignment with `g.pois` and 3D routes.
- Keep `legacyWorld` (procedural fallback) separate from `overlayLayer` (venue labels, occupancy beams, glowing 3D route). When `campus-world-v3.glb` loads, set `legacyWorld.visible = false` and filter raycast clickables via `isObjectVisible()`.

## Material Palette & Lighting
- Blender glTF 2.0 export ignores procedural shader nodes (`TexBrick`, `TexNoise`, `Mix`) and exports white fallback materials.
- `GeoScene.ts` overrides all 31 Blender materials by base name (`(m.name || '').split('.')[0]`) via `PALETTE` with calibrated PBR `MeshStandardMaterial`s and disposes replaced original materials.
- Day lighting baseline: `toneMappingExposure = 0.94`, `sun = 2.05`, `hemi = 0.92`, `environmentIntensity = 0.34`, fog `0xbdd2e0 @ 0.000065`. Keep `onNight` day-restore values identical to this baseline, and preserve `dayEmissiveIntensity` / `nightEmissiveIntensity` on `Mat_Curtain_Glass` and `Mat_Lamp_Glow`.

## Controls & UX
- Primary controls are Google-Earth-style mouse controls: left-drag orbit, right-drag pan (`screenSpacePanning = false`), scroll zoom, double-click glide, plus 6 camera presets (`全景鸟瞰`, `南门步行`, `图书馆广场`, `体育馆跑道`, `讲堂群大道`, `滨海海景`).
- Pointer down and wheel events MUST cancel active GSAP camera/target tweens (`cancelMotion()`) so user input never fights animations.

## Blender 5.3.1 Notes (`blender-project/build_campus_world.py`)
- Sky texture uses `MULTIPLE_SCATTERING` with `Strength=0.14`, `AgX - Medium High Contrast`, `exposure=-1.1`.
- Export command uses `--export-glb` targeting `src/main/webapp/assets/campus-world-v3.glb`.
- `build-ui.cjs` already copies Draco/Basis codecs to `src/main/webapp/assets/twin-codecs/` for future GLB compression.