"""Build the neutral review-campus GLB from the six generated venue meshes.

The source venue meshes are project-generated and self-contained. This script
only assembles them at the neutral campus coordinates. It does not download
or claim survey-grade or photogrammetry assets.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import trimesh


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src/main/webapp/assets"
OUTPUT = ASSETS / "campus-world-neutral.glb"
VENUES = {
    "VenuePick_Arena": ("sports-hall.glb", (209.67, 755.08)),
    "VenuePick_SouthTeaching": ("south-teaching.glb", (850.62, 956.87)),
    "VenuePick_LectureHalls": ("lecture-halls.glb", (742.13, 506.19)),
    "VenuePick_LibraryMain": ("library-main.glb", (584.58, 822.29)),
    "VenuePick_LibraryEast": ("library-east.glb", (650.00, 865.00)),
    "VenuePick_Track": ("athletics-field.glb", (372.77, 671.66)),
}


def campus_center() -> tuple[float, float]:
    geo = json.loads((ASSETS / "campus-geo.json").read_text(encoding="utf-8"))
    xs = [point[0] for point in geo["boundary"]]
    zs = [point[1] for point in geo["boundary"]]
    return (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2


def translation(x: float, z: float, cx: float, cz: float, scale: float = 1.0) -> np.ndarray:
    matrix = np.eye(4, dtype=np.float64)
    matrix[0, 0] = matrix[1, 1] = matrix[2, 2] = scale
    # Match build_campus_world.py's neutral coordinate mapper. Geo Y is
    # mirrored into the Three.js Z axis, while GeoScene adds the campus
    # boundary midpoint when mounting the world.
    matrix[0, 3] = x - cx
    matrix[2, 3] = -(z - cz)
    return matrix


def main() -> None:
    cx, cz = campus_center()
    scene = trimesh.Scene()
    for venue_node, (filename, (x, z)) in VENUES.items():
        source = trimesh.load(ASSETS / "twin-models" / filename, force="scene")
        parent = venue_node
        scene.graph.update(parent, metadata={"venueNode": venue_node, "pick_role": "venue"})
        # Keep the generated meshes at their authored proportions and attach
        # each one beneath an exact, neutral, selectable node name.
        for node in source.graph.nodes_geometry:
            transform, geometry_name = source.graph.get(node)
            geometry = source.geometry[geometry_name].copy()
            scene.add_geometry(
                geometry,
                node_name=f"{parent}_{node}",
                geom_name=f"{parent}_{geometry_name}",
                parent_node_name=parent,
                transform=translation(x, z, cx, cz) @ transform,
            )
    OUTPUT.write_bytes(scene.export(file_type="glb"))
    print(f"generated {OUTPUT} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
