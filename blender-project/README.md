# CampusMind Tangdao walkable Blender scene

This folder contains an exploratory, walkable Blender scene for the campus
digital-twin presentation. It is generated from the repository's
`src/main/webapp/assets/campus-geo.json` road, footprint and POI data, together
with six project-generated GLB venue assets.

## Open and preview

- Blender version used: 4.5.10 LTS
- Open `CampusMind_Tangdao_Walkable.blend` in Blender.
- Select `Walkthrough_Camera` and scrub the timeline from frame 1 to 240 to
  move along the connected campus road path.
- `walkthrough-preview.png` is the verified first-frame render.
- Rebuild from the project root with Blender in background mode and the
  `CAMPUS_ROOT` environment variable pointing at the repository.

## Evidence and limits

The scene is a spatially coherent prototype for navigation and interaction.
The road and footprint layout is derived from the project's campus data and
the six venue meshes are generated within this project. They are not licensed
survey-grade BIM or photogrammetry models. Context buildings remain
map-derived placeholders until licensed survey/model data is supplied.
No claim is made that the preview is a measured street view or a physical
people-flow sensor. Activity and occupancy values belong to the web
application's business data layer.

Public references reviewed for the spatial arrangement include the official
venue descriptions and published campus-plan/guide material. Copyright and
attribution details remain in the repository documentation.
