#!/usr/bin/env python3
"""
CampusMind — High-Craft Walkable 1:1 Metric Architectural Campus World (Blender)
Iteration 2 (Photorealistic Architectural Polish):
  - Fixed Blender 5.3 MULTIPLE_SCATTERING sky exposure (AgX Medium High Contrast + golden-hour SUN)
  - Triplanar-projected horizontal brick/stone shaders (eliminates vertical wall striping)
  - Multi-pane recessed windows with vertical & horizontal mullions + entrance canopies
  - Smooth-shaded ribbed elliptical Gymnasium dome + tiered grandstand + soccer goals
  - Eight constant-width lanes and football markings fitted to the surveyed straightaways
  - Smooth-shaded multi-species trees (16-lobe branching sycamore, tapered coastal pine, golden ginkgo) + hedges
  - Smooth high-res fractal Northern mountain ridge + surrounding urban context + Coastal Bay sea view
  - 6 curated showcase cameras (including South-facing Coastal Bay coastal aerial) + 240-frame eye-level walkthrough

Usage:
  blender --background --python blender-project/build_campus_world.py -- --render-views --engine EEVEE --samples 32
  blender --background --python-exit-code 1 --python blender-project/build_campus_world.py -- --glb-only
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
import random
import struct
import tempfile
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

try:
    import bpy
    import bmesh
    from mathutils import Matrix, Vector
    HAS_BPY = True
except ImportError:
    HAS_BPY = False

XY = Tuple[float, float]

# Only real geometry is pickable. Missing POIs must never create empty targets.
VENUE_NODES = {
    "体育馆": "VenuePick_Arena",
    "田径场": "VenuePick_Track",
    "图书馆总馆": "VenuePick_LibraryMain",
    "图书馆东馆": "VenuePick_LibraryEast",
    "讲堂群": "VenuePick_LectureHalls",
    "南教楼": "VenuePick_SouthTeaching",
}

# Physical width and height of one repeat in the authored model, in metres.
TILE_METRES = {
    "facade-neutral.webp": (4.8, 2.4),
    "roof-neutral.webp": (6.0, 6.0),
    "paving-neutral.webp": (4.8, 4.8),
    "landscape-neutral.webp": (16.0, 16.0),
    "road-neutral.webp": (7.6, 7.6),
}


def log(msg: str):
    print(msg, flush=True)


# ---------------------------------------------------------------------------
# Pure-Python geometry & spatial utilities
# ---------------------------------------------------------------------------

def poly_bbox(pts: Sequence[XY]) -> Tuple[float, float, float, float]:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), max(xs), min(ys), max(ys)


def poly_area(pts: Sequence[XY]) -> float:
    n = len(pts)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) * 0.5


def poly_centroid(pts: Sequence[XY]) -> XY:
    if not pts:
        return (0.0, 0.0)
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def ensure_ccw(pts: Sequence[XY]) -> List[XY]:
    clean = list(pts)
    if len(clean) > 1 and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) < 1e-4:
        clean.pop()
    if len(clean) < 3:
        return clean
    s = 0.0
    for i in range(len(clean)):
        x1, y1 = clean[i]
        x2, y2 = clean[(i + 1) % len(clean)]
        s += x1 * y2 - x2 * y1
    if s < 0:
        clean.reverse()
    return clean



def inset_poly(pts: Sequence[XY], scale: float) -> List[XY]:
    cx, cy = poly_centroid(pts)
    return [(cx + (x - cx) * scale, cy + (y - cy) * scale) for x, y in pts]

def point_in_poly(x: float, y: float, poly: Sequence[XY]) -> bool:
    inside = False
    n = len(poly)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def polygon_dominant_angle(pts: Sequence[XY]) -> float:
    best_len = -1.0
    best_ang = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        L = math.hypot(x2 - x1, y2 - y1)
        if L > best_len:
            best_len = L
            best_ang = math.atan2(y2 - y1, x2 - x1)
    return best_ang


def load_campus_geo(geo_path: Path) -> dict:
    with open(geo_path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_coordinate_mapper(geo: dict):
    xs = [p[0] for p in geo["boundary"]]
    zs = [p[1] for p in geo["boundary"]]
    cx = (min(xs) + max(xs)) * 0.5
    cz = (min(zs) + max(zs)) * 0.5

    def to_xy(pt: Sequence[float]) -> XY:
        return (float(pt[0]) - cx, -(float(pt[1]) - cz))

    return to_xy, cx, cz


def bfs_walkthrough_path(geo: dict, to_xy, start_xy: XY, waypoints_xy: List[XY]) -> List[XY]:
    pts = {int(k): to_xy(v) for k, v in geo["points"].items()}
    adj: Dict[int, List[Tuple[int, float]]] = {}
    for a, b, kind in geo["roads"]:
        if a not in pts or b not in pts:
            continue
        pa, pb = pts[a], pts[b]
        w = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
        if kind in ("residential", "unclassified", "service"):
            w *= 0.85
        adj.setdefault(a, []).append((b, w))
        adj.setdefault(b, []).append((a, w))

    def nearest_node(target: XY) -> int:
        best_id, best_d = -1, 1e18
        for nid, p in pts.items():
            if nid not in adj:
                continue
            d = math.hypot(p[0] - target[0], p[1] - target[1])
            if d < best_d:
                best_d, best_id = d, nid
        return best_id

    def dijkstra(src: int, dst: int) -> List[int]:
        pq = [(0.0, src)]
        dist = {src: 0.0}
        prev: Dict[int, int] = {}
        while pq:
            d, u = heapq.heappop(pq)
            if u == dst:
                break
            if d > dist.get(u, 1e18):
                continue
            for v, w in adj.get(u, []):
                nd = d + w
                if nd < dist.get(v, 1e18):
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(pq, (nd, v))
        if dst not in prev and dst != src:
            return [src, dst]
        path, cur = [dst], dst
        while cur in prev:
            cur = prev[cur]
            path.append(cur)
        path.reverse()
        return path

    stops = [start_xy] + waypoints_xy
    full_xy: List[XY] = []
    for i in range(len(stops) - 1):
        seg = dijkstra(nearest_node(stops[i]), nearest_node(stops[i + 1]))
        for nid in seg:
            p = pts[nid]
            if not full_xy or math.hypot(p[0] - full_xy[-1][0], p[1] - full_xy[-1][1]) > 1.5:
                full_xy.append(p)
    return full_xy


# ---------------------------------------------------------------------------
# O(N) FastMeshBuilder with per-face smooth shading support
# ---------------------------------------------------------------------------

class FastMeshBuilder:
    def __init__(self):
        self.verts: List[Tuple[float, float, float]] = []
        self.faces: List[Tuple[int, ...]] = []
        self.mats: List[int] = []
        self.smooth: List[bool] = []

    def add_box(self, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, rot_z: float, mat_idx: int, smooth: bool = False):
        hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
        c, s = math.cos(rot_z), math.sin(rot_z)
        base = len(self.verts)
        for dz in (-hz, hz):
            for lx, ly in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)):
                self.verts.append((cx + lx * c - ly * s, cy + lx * s + ly * c, cz + dz))
        self.faces.extend([
            (base + 0, base + 3, base + 2, base + 1),
            (base + 4, base + 5, base + 6, base + 7),
            (base + 0, base + 1, base + 5, base + 4),
            (base + 1, base + 2, base + 6, base + 5),
            (base + 2, base + 3, base + 7, base + 6),
            (base + 3, base + 0, base + 4, base + 7),
        ])
        self.mats.extend([mat_idx] * 6)
        self.smooth.extend([smooth] * 6)

    def add_extruded_poly(self, pts: Sequence[XY], z0: float, z1: float, mat_idx: int, cap_top: bool = True, top_mat_idx: Optional[int] = None):
        n = len(pts)
        if n < 3 or z1 <= z0:
            return
        base = len(self.verts)
        for x, y in pts:
            self.verts.append((x, y, z0))
        for x, y in pts:
            self.verts.append((x, y, z1))
        for i in range(n):
            j = (i + 1) % n
            self.faces.append((base + i, base + j, base + n + j, base + n + i))
            self.mats.append(mat_idx)
            self.smooth.append(False)
        if cap_top:
            self.faces.append(tuple(base + n + i for i in range(n)))
            self.mats.append(top_mat_idx if top_mat_idx is not None else mat_idx)
            self.smooth.append(False)

    def add_flat_poly(self, pts: Sequence[XY], z: float, mat_idx: int):
        n = len(pts)
        if n < 3:
            return
        base = len(self.verts)
        for x, y in pts:
            self.verts.append((x, y, z))
        self.faces.append(tuple(base + i for i in range(n)))
        self.mats.append(mat_idx)
        self.smooth.append(False)

    def add_dome(
        self, cx: float, cy: float, z0: float, rx: float, ry: float, rz: float,
        mat_idx: int, u_seg: int = 48, v_seg: int = 18, ripple: float = 0.0, smooth: bool = True,
    ):
        base = len(self.verts)
        for iv in range(v_seg):
            phi = (math.pi * 0.5) * iv / v_seg
            cp, sp = math.cos(phi), math.sin(phi)
            for iu in range(u_seg):
                th = math.tau * iu / u_seg
                ct, st = math.cos(th), math.sin(th)
                if ripple:
                    r1 = math.sin(ct * 3.0 + cx * 0.004) * math.cos(st * 2.5 + cy * 0.003)
                    r2 = 0.5 * math.sin(ct * 7.0 - st * 5.0 + cx * 0.01)
                    rp = max(0.35, 1.0 + ripple * (r1 + r2))
                else:
                    rp = 1.0
                self.verts.append((cx + rx * cp * ct, cy + ry * cp * st, z0 + rz * (sp ** 1.15) * rp))
        apex = len(self.verts)
        self.verts.append((cx, cy, z0 + rz))
        for iv in range(v_seg - 1):
            r0 = base + iv * u_seg
            r1 = base + (iv + 1) * u_seg
            for iu in range(u_seg):
                jn = (iu + 1) % u_seg
                self.faces.append((r0 + iu, r0 + jn, r1 + jn, r1 + iu))
                self.mats.append(mat_idx)
                self.smooth.append(smooth)
        top_row = base + (v_seg - 1) * u_seg
        for iu in range(u_seg):
            jn = (iu + 1) % u_seg
            self.faces.append((top_row + iu, top_row + jn, apex))
            self.mats.append(mat_idx)
            self.smooth.append(smooth)


    def add_mountain_ridge_grid(
        self,
        x0: float,
        x1: float,
        y0: float,
        y1: float,
        nx: int,
        ny: int,
        mat_idx: int,
    ):
        """Continuous smooth-shaded Northern heightfield ridge (zero UV-pole pinching)."""
        base = len(self.verts)
        for iy in range(ny + 1):
            ty = iy / ny
            y = y0 + (y1 - y0) * ty
            # Smooth bell envelope along Y so foothills blend seamlessly into z = -0.6 at y0
            env_y = math.sin(ty * math.pi) ** 1.35
            for ix in range(nx + 1):
                tx = ix / nx
                x = x0 + (x1 - x0) * tx
                env_x = math.sin(tx * math.pi) ** 0.55
                # Multi-octave ridge harmonics for realistic Northern silhouette
                h1 = 155.0 * (0.55 + 0.45 * math.sin(tx * 5.2 + 0.6))
                h2 = 78.0 * math.cos(tx * 11.4 - ty * 2.1 + 0.4)
                h3 = 36.0 * math.sin(tx * 21.0 + ty * 6.5)
                h4 = 16.0 * math.cos(tx * 37.0 - ty * 13.0)
                # Main central-west peak near Northern
                peak = 125.0 * math.exp(-(((tx - 0.42) / 0.16) ** 2 + ((ty - 0.52) / 0.30) ** 2))
                peak2 = 90.0 * math.exp(-(((tx - 0.22) / 0.14) ** 2 + ((ty - 0.46) / 0.28) ** 2))
                peak3 = 85.0 * math.exp(-(((tx - 0.70) / 0.17) ** 2 + ((ty - 0.55) / 0.30) ** 2))
                z = -0.6 + env_y * env_x * max(0.0, h1 + h2 * 0.5 + h3 * 0.5 + h4 * 0.4 + peak + peak2 + peak3)
                self.verts.append((x, y, z))
        stride = nx + 1
        for iy in range(ny):
            for ix in range(nx):
                v00 = base + iy * stride + ix
                v10 = v00 + 1
                v11 = v00 + stride + 1
                v01 = v00 + stride
                self.faces.append((v00, v10, v11, v01))
                self.mats.append(mat_idx)
                self.smooth.append(True)

    def to_object(self, name: str, materials: Sequence[object], col):
        mesh = bpy.data.meshes.new(name + "_Mesh")
        mesh.from_pydata(self.verts, [], self.faces)
        for mt in materials:
            mesh.materials.append(mt)
        n_poly = len(mesh.polygons)
        if self.mats and n_poly == len(self.mats):
            mesh.polygons.foreach_set("material_index", self.mats)
        if self.smooth and n_poly == len(self.smooth):
            mesh.polygons.foreach_set("use_smooth", self.smooth)
        mesh.update()
        # glTF cannot reproduce Blender's Generated coordinates. Use a per-corner
        # metric UV set, preserving horizontal courses even on oblique facades.
        scales = [TILE_METRES.get(m.get("tile_file")) for m in materials]
        if any(scales):
            from array import array
            uv = array("f", [0.0]) * (2 * len(mesh.loops))
            for face in mesh.polygons:
                scale = scales[face.material_index]
                if not scale:
                    continue
                nx, ny, nz = face.normal
                horizontal = abs(nz) >= max(abs(nx), abs(ny))
                if not horizontal:
                    length = math.hypot(nx, ny)
                    tx, ty = -ny / length, nx / length
                for i in face.loop_indices:
                    x, y, z = self.verts[mesh.loops[i].vertex_index]
                    u, v = (x, y) if horizontal else (x * tx + y * ty, z)
                    uv[2 * i] = u / scale[0]
                    uv[2 * i + 1] = v / scale[1]
            mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", uv)
        obj = bpy.data.objects.new(name, mesh)
        col.objects.link(obj)
        return obj


def analyze_scene_data(geo_path: Path) -> dict:
    geo = load_campus_geo(geo_path)
    to_xy, _, _ = build_coordinate_mapper(geo)
    pois = {p["id"]: p for p in geo["pois"]}
    pois_by_name = {p["name"]: to_xy(p["pos"]) for p in geo["pois"]}
    pitch_polys = [ensure_ccw([to_xy(p) for p in ring]) for p in geo.get("pitches", []) for ring in p.get("rings", [])]
    hero_count = sum(1 for bid, _, _ in geo["buildings"] if bid in pois)
    pavilion_count = sum(1 for bid, pts, _ in geo["buildings"] if bid not in pois and poly_area(ensure_ccw([to_xy(p) for p in pts])) < 120.0)
    walk_route = bfs_walkthrough_path(
        geo, to_xy, pois_by_name.get("南门", (200.0, -400.0)),
        [pois_by_name.get(k, (0.0, 0.0)) for k in ("南教楼", "图书馆总馆", "田径场", "体育馆", "讲堂群")],
    )
    return {
        "version": "V3_Interactive_Realism",
        "buildings_total": len(geo["buildings"]),
        "hero_buildings": hero_count,
        "pavilions_lowrise": pavilion_count,
        "roads_total": len(geo["roads"]),
        "pitch_courts": len(pitch_polys),
        "walkthrough_nodes": len(walk_route),
    }


# ---------------------------------------------------------------------------
# Physically Calibrated PBR Materials (Horizontal Wall Projection, Zero Striping)
# ---------------------------------------------------------------------------

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def get_or_create_collection(name: str):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def make_pbr_material(
    name: str,
    base_color: Tuple[float, float, float, float],
    roughness: float = 0.65,
    metallic: float = 0.0,
    noise_scale: float = 0.35,
    noise_strength: float = 0.16,
    bump_strength: float = 0.08,
    wall_brick: bool = False,
    ground_tile: bool = False,
    color2: Optional[Tuple[float, float, float, float]] = None,
    brick_scale: float = 1.6,
    emission: Optional[Tuple[float, float, float, float]] = None,
    emission_strength: float = 0.0,
    tile_file: Optional[str] = None,
):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None and emission_strength > 0:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = emission
            bsdf.inputs["Emission Strength"].default_value = emission_strength
        elif "Emission" in bsdf.inputs:
            bsdf.inputs["Emission"].default_value = emission
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")

    if wall_brick or ground_tile:
        bn = nt.nodes.new("ShaderNodeTexBrick")
        bn.inputs["Scale"].default_value = brick_scale
        bn.inputs["Mortar Size"].default_value = 0.022
        bn.inputs["Mortar Smooth"].default_value = 0.12
        bn.inputs["Color1"].default_value = base_color
        bn.inputs["Color2"].default_value = color2 or (base_color[0] * 0.84, base_color[1] * 0.84, base_color[2] * 0.84, 1.0)
        bn.inputs["Mortar"].default_value = (0.30, 0.29, 0.27, 1.0)

        if wall_brick:
            # Project (X + Y, Z, 0) so brick/stone courses ALWAYS run horizontally on every 3D vertical wall!
            sep = nt.nodes.new("ShaderNodeSeparateXYZ")
            add_xy = nt.nodes.new("ShaderNodeMath")
            add_xy.operation = "ADD"
            comb = nt.nodes.new("ShaderNodeCombineXYZ")
            nt.links.new(tex_coord.outputs["Object"], sep.inputs["Vector"])
            nt.links.new(sep.outputs["X"], add_xy.inputs[0])
            nt.links.new(sep.outputs["Y"], add_xy.inputs[1])
            nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
            nt.links.new(sep.outputs["Z"], comb.inputs["Y"])
            nt.links.new(comb.outputs["Vector"], bn.inputs["Vector"])
        else:
            nt.links.new(tex_coord.outputs["Object"], bn.inputs["Vector"])

        nt.links.new(bn.outputs["Color"], bsdf.inputs["Base Color"])
        if bump_strength > 0:
            bump = nt.nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = bump_strength
            bump.inputs["Distance"].default_value = 0.025
            nt.links.new(bn.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = noise_scale
        noise.inputs["Detail"].default_value = 6.0
        noise.inputs["Roughness"].default_value = 0.65
        nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])

        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs[6].default_value = base_color
        c2 = color2 or (base_color[0] * (1.0 - noise_strength), base_color[1] * (1.0 - noise_strength), base_color[2] * (1.0 - noise_strength), 1.0)
        mix.inputs[7].default_value = c2
        nt.links.new(noise.outputs["Fac"], mix.inputs["Factor"])
        nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
        if bump_strength > 0:
            bump = nt.nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = bump_strength
            bump.inputs["Distance"].default_value = 0.04
            nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    if tile_file:
        tile_path = Path(__file__).resolve().parent.parent / "src" / "main" / "webapp" / "assets" / "pbr" / tile_file
        mat["tile_file"] = tile_file
        if not tile_path.is_file():
            raise FileNotFoundError(f"Missing local material tile: {tile_file}")
        image = bpy.data.images.load(str(tile_path), check_existing=True)
        if min(image.size) <= 0:
            raise ValueError(f"Unable to decode local material tile: {tile_file}")
        image_node = nt.nodes.new("ShaderNodeTexImage")
        image_node.name = f"NeutralTile_{tile_path.stem}"
        image_node.image = image
        image_node.extension = "REPEAT"
        image_node.interpolation = "Linear"
        nt.links.new(tex_coord.outputs["UV"], image_node.inputs["Vector"])
        # Keep the stone, clay and metal hues and their original bump nodes.
        detail = nt.nodes.new("ShaderNodeMixRGB")
        detail.blend_type = "MULTIPLY"
        detail.inputs[0].default_value = 0.32
        base = bsdf.inputs["Base Color"]
        nt.links.new(base.links[0].from_socket, detail.inputs[1])
        nt.links.new(image_node.outputs["Color"], detail.inputs[2])
        nt.links.new(detail.outputs["Color"], base)
    return mat


def create_material_library() -> Dict[str, object]:
    return {
        # Physically plausible linear albedo values (never > 0.72 so AgX renders rich, saturated colors!)
        "sandstone": make_pbr_material("Mat_Sandstone_Warm", (0.58, 0.51, 0.42, 1.0), color2=(0.50, 0.44, 0.36, 1.0), roughness=0.74, wall_brick=True, brick_scale=0.65, bump_strength=0.07, tile_file="facade-neutral.webp"),
        "terracotta": make_pbr_material("Mat_Terracotta_Brick", (0.42, 0.14, 0.09, 1.0), color2=(0.33, 0.11, 0.07, 1.0), roughness=0.80, wall_brick=True, brick_scale=1.35, bump_strength=0.12, tile_file="facade-neutral.webp"),
        "cream": make_pbr_material("Mat_Cream_Plaster", (0.64, 0.60, 0.53, 1.0), color2=(0.56, 0.52, 0.46, 1.0), roughness=0.70, wall_brick=True, brick_scale=0.45, bump_strength=0.04, tile_file="facade-neutral.webp"),
        "plinth": make_pbr_material("Mat_Granite_Plinth", (0.22, 0.24, 0.26, 1.0), color2=(0.18, 0.20, 0.22, 1.0), roughness=0.62, wall_brick=True, brick_scale=0.75, bump_strength=0.08),
        "slate_roof": make_pbr_material("Mat_Slate_Roof", (0.12, 0.15, 0.19, 1.0), roughness=0.58, noise_scale=0.25, noise_strength=0.22, bump_strength=0.08, tile_file="roof-neutral.webp"),
        "roof_deck": make_pbr_material("Mat_Roof_Deck", (0.20, 0.21, 0.22, 1.0), roughness=0.85, noise_scale=0.35, noise_strength=0.25, bump_strength=0.10, tile_file="roof-neutral.webp"),
        "shell_metal": make_pbr_material("Mat_Shell_Metal", (0.22, 0.34, 0.44, 1.0), roughness=0.24, metallic=0.82, noise_scale=0.4, noise_strength=0.10, bump_strength=0.03, tile_file="roof-neutral.webp"),
        "canopy_white": make_pbr_material("Mat_Canopy_White", (0.72, 0.73, 0.74, 1.0), roughness=0.32, metallic=0.28, noise_scale=0.2, noise_strength=0.06, bump_strength=0.02),
        "glass": make_pbr_material("Mat_Curtain_Glass", (0.04, 0.11, 0.18, 1.0), roughness=0.05, metallic=0.45, noise_scale=0.5, noise_strength=0.05, bump_strength=0.0),
        "mullion": make_pbr_material("Mat_Mullion_Dark", (0.09, 0.10, 0.12, 1.0), roughness=0.38, metallic=0.72, bump_strength=0.0),
        "louver": make_pbr_material("Mat_Louver_Bronze", (0.45, 0.34, 0.21, 1.0), roughness=0.32, metallic=0.76, bump_strength=0.0),
        "asphalt": make_pbr_material("Mat_Asphalt_Road", (0.07, 0.08, 0.09, 1.0), roughness=0.82, noise_scale=1.6, noise_strength=0.32, bump_strength=0.16, tile_file="road-neutral.webp"),
        "paver": make_pbr_material("Mat_Granite_Plaza", (0.46, 0.43, 0.39, 1.0), color2=(0.39, 0.37, 0.33, 1.0), roughness=0.76, ground_tile=True, brick_scale=1.85, bump_strength=0.06, tile_file="paving-neutral.webp"),
        "curb": make_pbr_material("Mat_Granite_Curb", (0.40, 0.40, 0.39, 1.0), roughness=0.72, noise_scale=0.8, noise_strength=0.16, bump_strength=0.07),
        "line_white": make_pbr_material("Mat_Paint_White", (0.82, 0.82, 0.80, 1.0), roughness=0.55, bump_strength=0.0),
        "track_red": make_pbr_material("Mat_Track_Red", (0.42, 0.09, 0.06, 1.0), roughness=0.80, noise_scale=2.2, noise_strength=0.20, bump_strength=0.10),
        "stripe": make_pbr_material("Mat_Turf_Stripe", (0.09, 0.32, 0.10, 1.0), roughness=0.88, noise_scale=0.25, bump_strength=0.08),
        "turf": make_pbr_material("Mat_Turf_Green", (0.07, 0.26, 0.08, 1.0), color2=(0.05, 0.21, 0.06, 1.0), roughness=0.88, noise_scale=0.25, noise_strength=0.25, bump_strength=0.08),
        "court_blue": make_pbr_material("Mat_Court_Blue", (0.08, 0.22, 0.38, 1.0), roughness=0.72, noise_scale=1.2, noise_strength=0.12, bump_strength=0.04),
        "lawn": make_pbr_material("Mat_Campus_Lawn", (0.09, 0.23, 0.07, 1.0), color2=(0.06, 0.16, 0.05, 1.0), roughness=0.94, noise_scale=0.18, noise_strength=0.38, bump_strength=0.14, tile_file="landscape-neutral.webp"),
        "coastal_ground": make_pbr_material("Mat_Coastal_Ground", (0.14, 0.21, 0.12, 1.0), roughness=0.94, noise_scale=0.015, noise_strength=0.28, bump_strength=0.12, tile_file="landscape-neutral.webp"),
        "sea": make_pbr_material("Mat_Sea_Water", (0.02, 0.10, 0.19, 1.0), color2=(0.015, 0.08, 0.16, 1.0), roughness=0.08, metallic=0.15, noise_scale=0.04, noise_strength=0.22, bump_strength=0.22),
        "mountain": make_pbr_material("Mat_Mountain_Mist", (0.08, 0.15, 0.11, 1.0), color2=(0.11, 0.13, 0.10, 1.0), roughness=0.96, noise_scale=0.012, noise_strength=0.45, bump_strength=0.32),
        "trunk": make_pbr_material("Mat_Tree_Trunk", (0.14, 0.09, 0.06, 1.0), roughness=0.92, noise_scale=2.2, noise_strength=0.25, bump_strength=0.20),
        "foliage_deep": make_pbr_material("Mat_Foliage_Deep", (0.04, 0.14, 0.05, 1.0), color2=(0.025, 0.09, 0.035, 1.0), roughness=0.88, noise_scale=1.6, noise_strength=0.35, bump_strength=0.22),
        "foliage_mid": make_pbr_material("Mat_Foliage_Mid", (0.07, 0.21, 0.06, 1.0), color2=(0.045, 0.14, 0.04, 1.0), roughness=0.86, noise_scale=1.6, noise_strength=0.35, bump_strength=0.22),
        "foliage_gold": make_pbr_material("Mat_Foliage_Gold", (0.34, 0.26, 0.06, 1.0), color2=(0.24, 0.18, 0.04, 1.0), roughness=0.86, noise_scale=1.6, noise_strength=0.35, bump_strength=0.22),
        "sculpture_red": make_pbr_material("Mat_Sculpture_Crimson", (0.58, 0.06, 0.05, 1.0), roughness=0.20, metallic=0.60, bump_strength=0.02),
        "sculpture_steel": make_pbr_material("Mat_Sculpture_Steel", (0.72, 0.74, 0.76, 1.0), roughness=0.16, metallic=0.94, bump_strength=0.01),
        "lamp_pole": make_pbr_material("Mat_Lamp_Pole", (0.08, 0.09, 0.11, 1.0), roughness=0.36, metallic=0.78, bump_strength=0.0),
        "lamp_glow": make_pbr_material("Mat_Lamp_Glow", (1.0, 0.90, 0.72, 1.0), roughness=0.2, emission=(1.0, 0.88, 0.65, 1.0), emission_strength=4.5, bump_strength=0.0),
        "wood": make_pbr_material("Mat_Bench_Wood", (0.28, 0.15, 0.07, 1.0), roughness=0.72, noise_scale=3.0, noise_strength=0.20, bump_strength=0.08),
    }


def add_facade_windows_and_bands(
    fb: FastMeshBuilder,
    pts: Sequence[XY],
    height: float,
    plinth_h: float,
    mat_glass: int,
    mat_mullion: int,
    mat_band: int,
    mat_louver: Optional[int] = None,
    dense: bool = False,
):
    n = len(pts)
    story_h = 3.9
    num_floors = max(1, int((height - plinth_h - 0.6) / story_h))
    bay_w = 4.2 if dense else 5.6

    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        edge_len = math.hypot(dx, dy)
        if edge_len < 4.5:
            continue
        ang = math.atan2(dy, dx)
        nx, ny = dy / edge_len, -dx / edge_len

        for fl in range(num_floors + 1):
            zf = plinth_h + fl * story_h
            if zf > height - 0.5:
                continue
            fb.add_box((x1 + x2) * 0.5 + nx * 0.16, (y1 + y2) * 0.5 + ny * 0.16, zf, edge_len + 0.22, 0.30, 0.36, ang, mat_band)

        usable = edge_len - 2.2
        bays = max(1, int(usable / bay_w))
        step = usable / bays
        win_w = min(step * 0.68, bay_w * 0.72)
        win_h = story_h * 0.58

        for fl in range(num_floors):
            zc = plinth_h + fl * story_h + story_h * 0.54
            if zc + win_h * 0.5 > height - 0.8:
                continue
            for b in range(bays):
                t = (1.1 + (b + 0.5) * step) / edge_len
                wx, wy = x1 + dx * t, y1 + dy * t
                # Glass pane + sill + header + center vertical mullion bar (realistic multi-pane windows!)
                fb.add_box(wx + nx * 0.10, wy + ny * 0.10, zc, win_w, 0.10, win_h, ang, mat_glass)
                fb.add_box(wx + nx * 0.17, wy + ny * 0.17, zc - win_h * 0.5, win_w + 0.22, 0.24, 0.16, ang, mat_mullion)
                fb.add_box(wx + nx * 0.16, wy + ny * 0.16, zc + win_h * 0.5, win_w + 0.18, 0.18, 0.14, ang, mat_mullion)
                fb.add_box(wx + nx * 0.16, wy + ny * 0.16, zc, 0.10, 0.14, win_h, ang, mat_mullion)
                if mat_louver is not None and fl >= 1 and (b % 2 == 0):
                    fb.add_box(wx + nx * 0.30, wy + ny * 0.30, zc + win_h * 0.26, win_w + 0.22, 0.42, 0.10, ang, mat_louver)


def build_all_buildings(geo: dict, to_xy, mats: Dict[str, object], col):
    pois = {p["id"]: p["name"] for p in geo["pois"]}
    # Preserve the material batches for context buildings. Every business
    # building owns its full facade, fenestration, trim, roof and any dome.
    batches = {}
    mat_list = [
        mats["sandstone"],    # 0
        mats["terracotta"],   # 1
        mats["cream"],        # 2
        mats["plinth"],       # 3
        mats["slate_roof"],   # 4
        mats["shell_metal"],  # 5
        mats["canopy_white"], # 6
        mats["glass"],        # 7
        mats["mullion"],      # 8
        mats["louver"],       # 9
        mats["roof_deck"],    # 10
    ]

    for bid, raw_pts, floors in geo["buildings"]:
        pts = ensure_ccw([to_xy(p) for p in raw_pts])
        if len(pts) < 3:
            continue
        name = pois.get(bid, "")
        batch = VENUE_NODES.get(name, "Campus_Buildings")
        if batch not in batches:
            batches[batch] = FastMeshBuilder()
        fb = batches[batch]
        area = poly_area(pts)
        x0, x1, y0, y1 = poly_bbox(pts)
        bw, bd = x1 - x0, y1 - y0
        cx, cy = poly_centroid(pts)
        ang = polygon_dominant_angle(pts)

        if not name and area < 120.0:
            h = 3.8 if area < 45.0 else 4.8
            fb.add_extruded_poly(pts, 0.0, 0.5, 3)
            fb.add_extruded_poly(pts, 0.5, h, 2)
            fb.add_box(cx, cy, h + 0.35, bw + 1.6, bd + 1.6, 0.55, ang, 4)
            continue

        if name == "体育馆":
            podium_h, wall_h = 2.6, 16.5
            fb.add_extruded_poly(pts, 0.0, podium_h, 3)
            fb.add_extruded_poly(pts, podium_h, wall_h, 0, top_mat_idx=10)
            add_facade_windows_and_bands(fb, pts, wall_h, podium_h, 7, 8, 6, mat_louver=9, dense=True)
            rx, ry, dome_h = bw * 0.46, bd * 0.46, 14.5
            # Smooth elliptical metallic shell dome + sleek tension collar & zenith oculus (no poking spikes)
            fb.add_dome(cx, cy, wall_h - 0.4, rx, ry, dome_h, 5, u_seg=64, v_seg=24, smooth=True)
            collar_pts = [(cx + math.cos(math.tau * k / 48) * (rx * 1.015), cy + math.sin(math.tau * k / 48) * (ry * 1.015)) for k in range(48)]
            fb.add_extruded_poly(collar_pts, wall_h - 0.6, wall_h + 0.65, 6, top_mat_idx=6)
            oculus_pts = [(cx + math.cos(math.tau * k / 32) * (rx * 0.24), cy + math.sin(math.tau * k / 32) * (ry * 0.24)) for k in range(32)]
            fb.add_extruded_poly(oculus_pts, wall_h + dome_h - 1.0, wall_h + dome_h + 0.55, 6, top_mat_idx=7)
            fb.add_box(cx + rx * 0.88, cy, 5.4, 10.5, 26.0, 0.85, 0.0, 6)
            continue

        if name == "图书馆总馆":
            plinth_h, main_h = 4.0, 26.0
            fb.add_extruded_poly(pts, 0.0, plinth_h, 3)
            fb.add_extruded_poly(pts, plinth_h, main_h, 0, top_mat_idx=10)
            add_facade_windows_and_bands(fb, pts, main_h, plinth_h, 7, 8, 0, dense=True)
            # Polygon-conforming stepped roof cornice + clerestory skylight (never overhangs courtyard!)
            fb.add_extruded_poly(pts, main_h, main_h + 1.4, 6, top_mat_idx=10)
            tier1 = inset_poly(pts, 0.78)
            fb.add_extruded_poly(tier1, main_h + 1.4, main_h + 4.2, 0, top_mat_idx=10)
            tier2 = inset_poly(pts, 0.60)
            fb.add_extruded_poly(tier2, main_h + 4.2, main_h + 6.0, 7, top_mat_idx=4)
            continue

        if name == "讲堂群":
            plinth_h, main_h = 3.2, 18.5
            fb.add_extruded_poly(pts, 0.0, plinth_h, 3)
            fb.add_extruded_poly(pts, plinth_h, main_h, 1, top_mat_idx=10)
            add_facade_windows_and_bands(fb, pts, main_h, plinth_h, 7, 8, 0, mat_louver=9, dense=True)
            fb.add_extruded_poly(pts, main_h, main_h + 1.2, 4, top_mat_idx=10)
            if point_in_poly(cx, cy, pts):
                fb.add_box(cx, cy, main_h + 2.4, min(bw * 0.24, 28.0), min(bd * 0.18, 22.0), 2.6, ang, 0)
                fb.add_box(cx, cy, main_h + 4.0, min(bw * 0.26, 30.0), min(bd * 0.20, 24.0), 0.55, ang, 4)
            continue

        if name == "游泳馆":
            main_h = 11.5
            fb.add_extruded_poly(pts, 0.0, 2.4, 3)
            fb.add_extruded_poly(pts, 2.4, main_h, 2, top_mat_idx=10)
            add_facade_windows_and_bands(fb, pts, main_h, 2.4, 7, 8, 6)
            fb.add_extruded_poly(pts, main_h, main_h + 1.2, 5, top_mat_idx=5)
            continue

        if name in ("南教楼", "文理楼", "逸夫实验楼"):
            fl = max(floors or 5, 5)
            wall_mat = 0 if name == "南教楼" else (1 if name == "逸夫实验楼" else 2)
            dense = True
        else:
            fl = min(floors, 8) if (floors and floors > 0) else (5 if area > 1800 else (4 if area > 600 else 3))
            wall_mat = 2 if cx < -120 else (1 if (bid % 3 == 0) else 0)
            dense = False

        plinth_h = 3.2
        main_h = max(11.5, fl * 3.85)
        fb.add_extruded_poly(pts, 0.0, plinth_h, 3)
        fb.add_extruded_poly(pts, plinth_h, main_h, wall_mat, top_mat_idx=10)
        add_facade_windows_and_bands(fb, pts, main_h, plinth_h, 7, 8, 2 if wall_mat == 1 else 3, dense=dense)
        # Dark slate roof parapet + recessed dark gravel roof deck + mechanical penthouse
        fb.add_extruded_poly(pts, main_h, main_h + 1.0, 4, top_mat_idx=10)
        if area > 900.0 and point_in_poly(cx, cy, pts):
            fb.add_box(cx, cy, main_h + 2.2, min(bw * 0.16, 11.0), min(bd * 0.14, 9.0), 2.4, ang, 3)
            fb.add_box(cx, cy, main_h + 3.55, min(bw * 0.17, 11.4), min(bd * 0.15, 9.4), 0.35, ang, 4)

    for node_name, builder in batches.items():
        builder.to_object(node_name, mat_list, col)


def build_terrain_and_horizon(geo: dict, to_xy, mats: Dict[str, object], col):
    fb = FastMeshBuilder()
    b_pts = ensure_ccw([to_xy(p) for p in geo["boundary"]])
    fb.add_flat_poly(b_pts, 0.0, 0)
    # Extended coastal plain north of Coastal Bay seawall
    fb.add_flat_poly([(-6000.0, -612.0), (6000.0, -612.0), (6000.0, 4200.0), (-6000.0, 4200.0)], -0.35, 1)
    # Coastal Bay seawall promenade + coastal balustrade rail
    fb.add_box(0.0, -612.0, -0.15, 12000.0, 16.0, 1.6, 0.0, 2)
    fb.add_box(0.0, -619.2, 1.05, 2400.0, 0.35, 0.95, 0.0, 2)
    # Vast Coastal Bay ocean plane extending to atmospheric horizon (no dark horizon gap!)
    fb.add_flat_poly([(-14000.0, -14000.0), (14000.0, -14000.0), (14000.0, -608.0), (-14000.0, -608.0)], -0.95, 3)
    # Continuous smooth-shaded Northern mountain ridge heightfield (zero pole pinching)
    fb.add_mountain_ridge_grid(-3800.0, 3800.0, 920.0, 3400.0, nx=96, ny=36, mat_idx=4)
    fb.to_object("Terrain_And_Horizon", [mats["lawn"], mats["coastal_ground"], mats["curb"], mats["sea"], mats["mountain"]], col)


def build_roads_and_plazas(geo: dict, to_xy, mats: Dict[str, object], col):
    pts = {int(k): to_xy(v) for k, v in geo["points"].items()}
    fb = FastMeshBuilder()
    main_segments: List[Tuple[XY, XY, float, float]] = []

    for a, b, kind in geo["roads"]:
        if a not in pts or b not in pts:
            continue
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        if L < 0.6:
            continue
        ang = math.atan2(dy, dx)
        mx, my = (ax + bx) * 0.5, (ay + by) * 0.5
        if kind in ("residential", "unclassified", "service"):
            fb.add_box(mx, my, 0.07, L + 2.0, 11.4, 0.14, ang, 2)
            fb.add_box(mx, my, 0.12, L + 1.4, 7.6, 0.12, ang, 0)
            if L > 10.0:
                main_segments.append(((ax, ay), (bx, by), L, ang))
                dashes = max(1, int(L / 8.0))
                for d in range(dashes):
                    t = (d + 0.5) / dashes
                    fb.add_box(ax + dx * t, ay + dy * t, 0.19, 3.2, 0.16, 0.02, ang, 3)
        else:
            fb.add_box(mx, my, 0.06, L + 0.8, 3.6, 0.12, ang, 1)

    # Ceremonial granite plaza + South Gate entrance apron
    pois = {p["name"]: to_xy(p["pos"]) for p in geo["pois"]}
    if "南门" in pois and "南教楼" in pois:
        sg, nt = pois["南门"], pois["南教楼"]
        # South Gate entrance paved apron
        fb.add_box(sg[0], sg[1] - 10.0, 0.09, 44.0, 52.0, 0.18, 0.0, 1)
        px, py = sg[0] * 0.55 + nt[0] * 0.45, sg[1] * 0.55 + nt[1] * 0.45
        ring_pts = [(px + math.cos(math.tau * i / 48) * 34.0, py + math.sin(math.tau * i / 48) * 34.0) for i in range(48)]
        fb.add_extruded_poly(ring_pts, 0.0, 0.16, 1)
        inner_ring = [(px + math.cos(math.tau * i / 48) * 18.0, py + math.sin(math.tau * i / 48) * 18.0) for i in range(48)]
        fb.add_extruded_poly(inner_ring, 0.16, 0.24, 2)

    fb.to_object("Campus_Roads_And_Plazas", [mats["asphalt"], mats["paver"], mats["curb"], mats["line_white"]], col)
    return main_segments


# Metres in a shared stadium frame. Lane dimensions are modelling targets,
# not a claim of survey-grade or competition certification.
HALF_STRAIGHT = 42.195
INNER_RADIUS = 36.5
LANE_WIDTH = 1.22
LANES = 8
OUTER_RADIUS = INNER_RADIUS + LANES * LANE_WIDTH
STAND_V = 55.0  # positive Blender normal, negative normal on the source map


class TrackFrame:
    """Fit the two surveyed straights without copying the sprint extensions into bends."""

    def __init__(self, outline: Sequence[XY]):
        pts = ensure_ccw(outline)
        if len(pts) < 4 or not all(math.isfinite(n) for p in pts for n in p):
            raise ValueError("Missing or non-finite athletics outline")
        sides = sorted(((math.dist(p, q), math.atan2(q[1] - p[1], q[0] - p[0]))
                        for p, q in zip(pts, pts[1:] + pts[:1])), reverse=True)
        (length, a), (other, b) = sides[:2]
        if other < 0.65 * length or math.cos(a - b) > -0.98:
            raise ValueError("Expected two opposing athletics straights")
        # Average unoriented lines, so reversing the winding does not cancel them.
        angle = math.atan2(math.sin(2*a) + math.sin(2*b), math.cos(2*a) + math.cos(2*b)) / 2
        self.c, self.s = math.cos(angle), math.sin(angle)
        u0, u1, v0, v1 = poly_bbox([(x*self.c + y*self.s, y*self.c - x*self.s) for x, y in pts])
        u, v = (u0 + u1) / 2, (v0 + v1) / 2
        self.x, self.y = u*self.c - v*self.s, u*self.s + v*self.c
        self.scale = min(1.0, (u1 - u0) / (2 * (HALF_STRAIGHT + OUTER_RADIUS)),
                         (v1 - v0) / (2 * OUTER_RADIUS))
        if self.scale < 0.75 or not 1.5 < (u1-u0)/(v1-v0) < 2.5:
            raise ValueError("Implausible athletics dimensions")

    def world(self, u, v):
        return (self.x + self.scale*(u*self.c - v*self.s),
                self.y + self.scale*(u*self.s + v*self.c))

    def local(self, x, y):
        dx, dy = (x - self.x) / self.scale, (y - self.y) / self.scale
        return dx*self.c + dy*self.s, dy*self.c - dx*self.s

    def excludes_tree(self, x, y):
        u, v = self.local(x, y)
        margin = 5.0 / self.scale
        return (math.hypot(max(0, abs(u)-HALF_STRAIGHT), v) < OUTER_RADIUS + margin
                or (abs(u) < 43 + margin and abs(v-STAND_V) < 5.75 + margin)
                or (abs(abs(u)-70) < 3 + margin and abs(abs(v)-44) < 1 + margin))


def stadium_ring(radius: float, segments: int = 80) -> List[XY]:
    """CCW capsule. Both endpoints of each semicircle lie on the tangents."""
    return [(sign * (HALF_STRAIGHT + radius*math.sin(i*math.pi/segments)),
             -sign * radius*math.cos(i*math.pi/segments))
            for sign in (1, -1) for i in range(segments + 1)]


def build_track_mesh(frame: TrackFrame) -> FastMeshBuilder:
    fb = FastMeshBuilder()
    rubber, grass, paint, concrete, canopy, blue, steel, lamp, stripe = range(9)

    def band(inner, outer, z, material, closed=True):
        # Shared vertices along the seam, with upward-facing quads throughout.
        n = len(inner)
        base = len(fb.verts)
        fb.verts.extend((x, y, z) for x, y in inner + outer)
        for i in range(n if closed else n-1):
            j = (i+1) % n
            fb.faces.append((base+i, base+n+i, base+n+j, base+j))
            fb.mats.append(material)
            fb.smooth.append(False)

    # Interleave rubber and paint on the same surface, never overlapping it.
    half_line = 0.075
    running_z = 0.24
    edge = stadium_ring(INNER_RADIUS - half_line)
    fb.add_extruded_poly(edge, 0, running_z, grass)
    for lane in range(LANES + 1):
        radius = INNER_RADIUS + lane * LANE_WIDTH
        outer = stadium_ring(radius + half_line)
        band(edge, outer, running_z, paint)
        if lane < LANES:
            edge = stadium_ring(radius + LANE_WIDTH - half_line)
            band(outer, edge, running_z, rubber)
    rim = stadium_ring(OUTER_RADIUS + 0.45)
    band(outer, rim, running_z, rubber)
    fb.add_extruded_poly(rim, 0, running_z, rubber, cap_top=False)

    def rect(u, v, width, height, z=0.33, material=paint):
        a, b = width/2, height/2
        fb.add_flat_poly([(u-a,v-b), (u+a,v-b), (u+a,v+b), (u-a,v+b)], z, material)

    def arc(u, v, r, start=0.0, end=math.tau):
        n = max(10, math.ceil((end-start)*12))
        closed = end-start == math.tau
        angles = [start + i*(end-start)/n for i in range(n if closed else n+1)]
        def points(radius):
            return [(u + radius*math.cos(a), v + radius*math.sin(a)) for a in angles]
        band(points(r-0.105), points(r+0.105), 0.36, paint, closed)

    # Finish and staggered starts. Each short radial mark stays inside its lane.
    rect(HALF_STRAIGHT, (INNER_RADIUS + OUTER_RADIUS)/2, 0.2, LANES*LANE_WIDTH)
    for lane in range(LANES):
        r = INNER_RADIUS + (lane + 0.5)*LANE_WIDTH
        angle = math.tau * lane*LANE_WIDTH/r
        rect(-HALF_STRAIGHT, -r, 0.16, LANE_WIDTH - 0.16)
        if lane:
            x, y = HALF_STRAIGHT + r*math.sin(angle), -r*math.cos(angle)
            fb.add_box(x, y, 0.31, 0.18, LANE_WIDTH - 0.16, 0.04, angle, paint)

    # A 105 x 68 pitch fits even at all four corners. Keep turf layers and
    # markings separated by more than the exported Draco quantisation step.
    end, side = 52.5, 34.0
    for i in range(0, 18, 2):
        rect(-end + (i+0.5)*105/18, 0, 105/18, 68, 0.28, stripe)
    rect(0, 0, 0.22, 68)
    arc(0, 0, 9.15)
    rect(0, 0, 0.46, 0.46, 0.37)
    for sign in (-1, 1):
        rect(0, sign*side, 105.22, 0.22)
        rect(sign*end, 0, 0.22, 67.78)
        for depth, width in ((16.5, 40.32), (5.5, 18.32)):
            rect(sign*(end-depth), 0, 0.22, width+0.22)
            for flank in (-1, 1):
                rect(sign*(end-depth/2), flank*width/2, depth-0.22, 0.22)
        spot = sign*(end-11)
        rect(spot, 0, 0.42, 0.42)
        phi = math.acos(5.5/9.15)
        mid = math.pi if sign > 0 else 0.0
        arc(spot, 0, 9.15, mid-phi, mid+phi)
        for flank in (-1, 1):
            a = math.atan2(-flank, -sign)
            arc(sign*end, flank*side, 1, a-math.pi/4, a+math.pi/4)
            fb.add_box(sign*end, flank*3.66, 1.46, 0.16, 0.16, 2.44, 0, paint)
            fb.add_box(sign*(end+1), flank*3.66, 0.36, 2, 0.12, 0.12, 0, paint)
            fb.add_box(sign*(end+2), flank*3.66, 1.32, 0.1, 0.1, 2, 0, paint)
        fb.add_box(sign*end, 0, 2.76, 0.16, 7.48, 0.16, 0, paint)
        fb.add_box(sign*(end+2), 0, 2.32, 0.1, 7.42, 0.1, 0, paint)
        for v in (-44, 44):
            fb.add_box(sign*70, v, 13.5, 0.75, 0.75, 27, 0, steel)
            fb.add_box(sign*70, v, 27, 5.5, 1.6, 2.2, 0, steel)
            for dx in (-2,-1,0,1,2):
                for dz in (-0.5,0.5):
                    fb.add_box(sign*70+dx, v-math.copysign(0.8,v), 27+dz, 0.82, 0.14, 0.78, 0, lamp)

    # Tiered seating faces the home straight, clear of the opposite footpath.
    for tier in range(9):
        v, h = STAND_V - 5 + tier*1.05, 0.65 + tier*0.55
        fb.add_box(0, v, h/2, 86, 1.05, h, 0, concrete)
        for u in range(-35, 36, 14):
            fb.add_box(u, v, h+0.12, 12.5, 0.64, 0.24, 0, blue)
    for u in range(-42, 43, 14):
        fb.add_box(u, STAND_V+4.9, 5.2, 0.5, 0.55, 10.4, 0, steel)
        fb.add_box(u, STAND_V+1, 10.2, 0.42, 9.2, 0.4, 0, steel)
    fb.add_box(0, STAND_V+1, 10.62, 86, 9.5, 0.44, 0, canopy)
    for u in range(-42, 43, 7):
        fb.add_box(u, STAND_V+1, 10.9, 0.14, 9.5, 0.12, 0, concrete)
    fb.verts = [(*frame.world(u, v), z) for u, v, z in fb.verts]
    return fb


def build_athletics_and_courts(geo: dict, to_xy, mats: Dict[str, object], col):
    mat_list = [mats[key] for key in ("track_red", "turf", "line_white", "plinth", "canopy_white",
                                      "court_blue", "lamp_pole", "lamp_glow", "stripe")]
    if geo.get("track"):
        frame = TrackFrame([to_xy(p) for p in geo["track"]["outer"]])
        build_track_mesh(frame).to_object(VENUE_NODES["田径场"], mat_list, col)

    # Adjacent courts are context geometry, never part of the pickable stadium.
    fb = FastMeshBuilder()
    for pitch in geo.get("pitches", []):
        for ring in pitch.get("rings", []):
            rp = ensure_ccw([to_xy(p) for p in ring])
            fb.add_extruded_poly(rp, 0.0, 0.14, 5)
            for i in range(len(rp)):
                p1, p2 = rp[i], rp[(i + 1) % len(rp)]
                L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
                ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
                fb.add_box((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, 0.16, L, 0.18, 0.02, ang, 2)

    if fb.faces:
        fb.to_object("Athletics_And_Courts", mat_list, col)


def build_landmarks_and_street_furniture(geo: dict, to_xy, main_segments, mats: Dict[str, object], col):
    pois = {p["name"]: to_xy(p["pos"]) for p in geo["pois"]}
    fb = FastMeshBuilder()
    mat_list = [mats["plinth"], mats["canopy_white"], mats["sculpture_red"], mats["sculpture_steel"], mats["lamp_pole"], mats["lamp_glow"], mats["wood"], mats["louver"]]

    # 1) South Gate Portal — cleanly centered on entrance apron, zero clipping
    if "南门" in pois:
        gx, gy = pois["南门"]
        for ox in (-11.0, -4.8, 4.8, 11.0):
            fb.add_box(gx + ox, gy, 3.8, 1.5, 2.0, 7.6, 0.0, 0)
        fb.add_box(gx, gy, 8.0, 27.0, 4.2, 1.2, 0.0, 1)
        fb.add_box(gx, gy - 2.15, 8.0, 12.0, 0.18, 0.72, 0.0, 7)  # Bronze emblem plaque

    # 2) Monumental "Creating the Sun" Sculpture at Central Plaza
    if "南门" in pois and "南教楼" in pois:
        sg, nt = pois["南门"], pois["南教楼"]
        sx, sy = sg[0] * 0.55 + nt[0] * 0.45, sg[1] * 0.55 + nt[1] * 0.45
        fb.add_box(sx, sy, 0.55, 11.0, 11.0, 1.1, 0.0, 0)
        fb.add_box(sx, sy, 1.45, 7.2, 7.2, 0.7, 0.0, 0)
        for k in range(22):
            a = -0.35 + k * 0.19
            fb.add_box(sx + math.cos(a) * 4.5, sy, 6.6 + math.sin(a) * 5.2, 1.0, 0.80, 1.25, 0.0, 3)
        for k in range(20):
            a = math.tau * k / 20
            fb.add_box(sx + math.cos(a) * 2.5, sy + 0.35, 8.8 + math.sin(a) * 2.5, 0.78, 0.52, 0.78, 0.0, 2)

    # 3) Street lamps & wooden benches along main avenues
    lamp_positions: List[XY] = []
    for (ax, ay), (bx, by), L, ang in main_segments:
        nx, ny = math.sin(ang), -math.cos(ang)
        steps = max(1, int(L / 30.0))
        for s in range(steps):
            t = (s + 0.5) / steps
            side = 1.0 if (s % 2 == 0) else -1.0
            lx = ax + (bx - ax) * t + nx * (5.2 * side)
            ly = ay + (by - ay) * t + ny * (5.2 * side)
            if any(math.hypot(lx - px, ly - py) < 22.0 for px, py in lamp_positions):
                continue
            lamp_positions.append((lx, ly))
            fb.add_box(lx, ly, 2.8, 0.18, 0.18, 5.6, ang, 4)
            fb.add_box(lx - nx * 0.7 * side, ly - ny * 0.7 * side, 5.55, 0.14, 1.4, 0.12, ang, 4)
            fb.add_box(lx - nx * 1.2 * side, ly - ny * 1.2 * side, 5.42, 0.36, 0.55, 0.14, ang, 5)
            if len(lamp_positions) % 3 == 0:
                bxp, byp = lx + nx * (0.9 * side), ly + ny * (0.9 * side)
                fb.add_box(bxp, byp, 0.45, 1.9, 0.55, 0.12, ang, 6)
                fb.add_box(bxp, byp, 0.22, 1.6, 0.45, 0.38, ang, 4)

    fb.to_object("Campus_Landmarks_Furniture", mat_list, col)


def create_tree_prototype(name: str, trunk_mat, canopy_mat, seed: int, height: float = 9.5, spread: float = 3.6, conifer: bool = False):
    """Smooth-shaded multi-lobe organic tree with branching silhouette."""
    rng = random.Random(seed)
    bm = bmesh.new()
    trunk_h = height * (0.35 if conifer else 0.44)
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8, radius1=0.28, radius2=0.12, depth=trunk_h)
    for v in bm.verts:
        v.co.z += trunk_h * 0.5
    for f in bm.faces:
        f.material_index = 0
        f.smooth = True

    if conifer:
        # Layered coastal pine tiers with organic jitter
        for tier, (z_frac, r_frac) in enumerate(((0.32, 0.88), (0.48, 0.74), (0.63, 0.58), (0.77, 0.42), (0.90, 0.26))):
            ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=spread * r_frac, radius2=0.14, depth=height * 0.28)
            for v in ret["verts"]:
                v.co.x *= 1.0 + rng.uniform(-0.10, 0.10)
                v.co.y *= 1.0 + rng.uniform(-0.10, 0.10)
                v.co.z += height * z_frac
                for f in v.link_faces:
                    f.material_index = 1
                    f.smooth = True
    else:
        # Add 3 angled primary limbs branching off upper trunk
        for b_idx in range(3):
            ba = math.tau * b_idx / 3.0 + rng.uniform(-0.3, 0.3)
            blen = height * 0.24
            ret_b = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6, radius1=0.12, radius2=0.05, depth=blen)
            rot_m = Matrix.Rotation(ba, 4, "Z") @ Matrix.Rotation(0.52, 4, "Y")
            bmesh.ops.rotate(bm, verts=ret_b["verts"], cent=(0, 0, 0), matrix=rot_m.to_3x3())
            off = Vector((math.cos(ba) * blen * 0.26, math.sin(ba) * blen * 0.26, trunk_h * 0.92 + blen * 0.32))
            for v in ret_b["verts"]:
                v.co += off
                for f in v.link_faces:
                    f.material_index = 0
                    f.smooth = True
        # 22 layered, slightly flattened organic leaf clusters (breaks up "balloon" silhouette)
        lobes = [(0.0, 0.0, height * 0.76, spread * 0.48), (0.0, 0.0, height * 0.92, spread * 0.34)]
        for k in range(20):
            a = math.tau * k / 20.0 + rng.uniform(-0.22, 0.22)
            tier = k % 3
            r = spread * (0.30 + tier * 0.22 + rng.uniform(-0.08, 0.10))
            z = height * (0.54 + (2 - tier) * 0.14 + rng.uniform(-0.06, 0.06))
            rad = spread * rng.uniform(0.24, 0.38)
            lobes.append((math.cos(a) * r, math.sin(a) * r, z, rad))
        for ox, oy, oz, rad in lobes:
            ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rad)
            for v in ret["verts"]:
                nudge = 1.0 + rng.uniform(-0.24, 0.24)
                v.co.x = ox + v.co.x * nudge
                v.co.y = oy + v.co.y * nudge
                v.co.z = oz + v.co.z * (0.72 * nudge)
                for f in v.link_faces:
                    f.material_index = 1
                    f.smooth = True

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(trunk_mat)
    mesh.materials.append(canopy_mat)
    return mesh


def build_trees(geo: dict, to_xy, main_segments, mats: Dict[str, object], col):
    track = TrackFrame([to_xy(p) for p in geo["track"]["outer"]]) if geo.get("track") else None
    pitch_polys = [ensure_ccw([to_xy(p) for p in ring]) for p in geo.get("pitches", []) for ring in p.get("rings", [])]
    bldg_polys = [(ensure_ccw([to_xy(p) for p in pts]), poly_bbox(ensure_ccw([to_xy(p) for p in pts]))) for _, pts, _ in geo["buildings"]]

    protos = [
        create_tree_prototype("Tree_Sycamore_Mid", mats["trunk"], mats["foliage_mid"], 11, height=9.5, spread=3.6, conifer=False),
        create_tree_prototype("Tree_Pine_Deep", mats["trunk"], mats["foliage_deep"], 23, height=11.0, spread=2.9, conifer=True),
        create_tree_prototype("Tree_Ginkgo_Gold", mats["trunk"], mats["foliage_gold"], 37, height=8.8, spread=3.0, conifer=False),
    ]

    def is_blocked(tx: float, ty: float) -> bool:
        if track and track.excludes_tree(tx, ty):
            return True
        for pp in pitch_polys:
            px0, px1, py0, py1 = poly_bbox(pp)
            if px0 - 5 <= tx <= px1 + 5 and py0 - 5 <= ty <= py1 + 5 and point_in_poly(tx, ty, pp):
                return True
        for bp, bb in bldg_polys:
            if bb[0] - 4 <= tx <= bb[1] + 4 and bb[2] - 4 <= ty <= bb[3] + 4 and point_in_poly(tx, ty, bp):
                return True
        return False

    rng = random.Random(2026)
    placed: List[XY] = []

    def spawn_tree(tx: float, ty: float, proto_idx: int):
        if any(math.hypot(tx - px, ty - py) < 6.8 for px, py in placed[-140:]):
            return
        if is_blocked(tx, ty):
            return
        placed.append((tx, ty))
        obj = bpy.data.objects.new(f"Tree_{len(placed):04d}", protos[proto_idx % len(protos)])
        obj.location = (tx, ty, 0.0)
        obj.rotation_euler = (0.0, 0.0, rng.uniform(0.0, math.tau))
        sc = rng.uniform(0.82, 1.24)
        obj.scale = (sc, sc, sc * rng.uniform(0.92, 1.12))
        col.objects.link(obj)

    for (ax, ay), (bx, by), L, ang in main_segments:
        nx, ny = math.sin(ang), -math.cos(ang)
        steps = max(1, int(L / 18.0))
        for s in range(steps):
            t = (s + 0.5) / steps
            for side in (-1.0, 1.0):
                spawn_tree(ax + (bx - ax) * t + nx * (7.4 * side), ay + (by - ay) * t + ny * (7.4 * side), 0 if (s % 6 != 0) else 2)

    for gpoly in geo["green"]:
        gp = ensure_ccw([to_xy(p) for p in gpoly])
        gcx, gcy = poly_centroid(gp)
        if track and track.excludes_tree(gcx, gcy):
            continue
        gx0, gx1, gy0, gy1 = poly_bbox(gp)
        count = max(2, min(18, int(poly_area(gp) / 360.0)))
        for _ in range(count * 2):
            if len(placed) >= 720:
                break
            tx, ty = rng.uniform(gx0, gx1), rng.uniform(gy0, gy1)
            if point_in_poly(tx, ty, gp):
                spawn_tree(tx, ty, rng.choices([0, 1, 2], weights=[58, 32, 10])[0])
    return len(placed)


def setup_world_and_render(engine: str, samples: int):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("Campus_Coastal_Sky")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    valid_types = [i.identifier for i in sky.bl_rna.properties["sky_type"].enum_items]
    sky.sky_type = "MULTIPLE_SCATTERING" if "MULTIPLE_SCATTERING" in valid_types else "NISHITA"
    sky.sun_disc = True
    sky.sun_elevation = math.radians(20.0)
    sky.sun_rotation = math.radians(228.0)
    for attr, val in (("air_density", 1.2), ("aerosol_density", 1.25), ("dust_density", 1.25), ("ozone_density", 1.4)):
        if hasattr(sky, attr):
            setattr(sky, attr, val)
    # Properly calibrated sky strength for Blender 5.3 physical MULTIPLE_SCATTERING (no more white-out!)
    bg.inputs["Strength"].default_value = 0.14
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Crisp golden-hour architectural SUN lamp for strong shadow definition in EEVEE
    sun_d = bpy.data.lights.new("Campus_GoldenHour_Sun", type="SUN")
    sun_d.energy = 3.2
    sun_d.color = (1.0, 0.92, 0.78)
    sun_d.angle = math.radians(1.2)
    sun_o = bpy.data.objects.new("Campus_GoldenHour_Sun", sun_d)
    sun_o.rotation_euler = (math.radians(70.0), 0.0, math.radians(228.0))
    scene.collection.objects.link(sun_o)

    if engine.upper() == "CYCLES":
        scene.render.engine = "CYCLES"
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
    else:
        for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                scene.render.engine = eng
                break
            except Exception:
                continue
        if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = max(32, samples)

    scene.render.resolution_x = 1440
    scene.render.resolution_y = 810
    scene.render.image_settings.file_format = "PNG"
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = -1.1


def add_look_at_camera(name: str, loc: Tuple[float, float, float], target: Tuple[float, float, float], lens: float, col):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens
    cam_data.clip_start = 0.3
    cam_data.clip_end = 18000.0
    cam_obj = bpy.data.objects.new(name, cam_data)
    cam_obj.location = Vector(loc)
    cam_obj.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    col.objects.link(cam_obj)
    return cam_obj


def setup_cameras_and_walkthrough(geo: dict, to_xy, col):
    pois = {p["name"]: to_xy(p["pos"]) for p in geo["pois"]}
    sg = pois.get("南门", (200.0, -450.0))
    nt = pois.get("南教楼", (150.0, -150.0))
    lib = pois.get("图书馆总馆", (-120.0, -20.0))
    trk = pois.get("田径场", (-330.0, 120.0))
    gym = pois.get("体育馆", (-490.0, 50.0))
    lec = pois.get("讲堂群", (40.0, 290.0))
    plaza = (sg[0] * 0.55 + nt[0] * 0.45, sg[1] * 0.55 + nt[1] * 0.45)

    cams = [
        add_look_at_camera("Cam_01_SouthGate_Walk", (sg[0] + 2.0, sg[1] - 36.0, 1.8), (plaza[0], plaza[1], 6.5), 28.0, col),
        add_look_at_camera("Cam_02_Library_Plaza", (lib[0] + 75.0, lib[1] - 95.0, 2.2), (lib[0], lib[1], 14.0), 28.0, col),
        add_look_at_camera("Cam_03_Track_Stadium", (trk[0] + 55.0, trk[1] - 68.0, 3.2), (gym[0], gym[1], 13.0), 28.0, col),
        add_look_at_camera("Cam_04_LectureHalls_Ave", (lec[0] - 115.0, lec[1] - 105.0, 2.4), (lec[0], lec[1], 10.0), 28.0, col),
        add_look_at_camera("Cam_05_Hero_Aerial", (180.0, -540.0, 185.0), (-80.0, 60.0, 10.0), 32.0, col),
        add_look_at_camera("Cam_06_Coastal_Sea_View", (-80.0, 460.0, 165.0), (140.0, -520.0, 0.0), 30.0, col),
    ]

    route_xy = bfs_walkthrough_path(geo, to_xy, sg, [nt, lib, trk, gym, lec])
    if len(route_xy) >= 4:
        curve_data = bpy.data.curves.new("Walkthrough_Road_Path", type="CURVE")
        curve_data.dimensions = "3D"
        curve_data.path_duration = 240
        spline = curve_data.splines.new("NURBS")
        spline.points.add(len(route_xy) - 1)
        for idx, (rx, ry) in enumerate(route_xy):
            spline.points[idx].co = (rx, ry, 1.75, 1.0)
        spline.use_endpoint_u = True
        curve_obj = bpy.data.objects.new("Walkthrough_Road_Path", curve_data)
        col.objects.link(curve_obj)

        walk_cam = add_look_at_camera("Cam_07_Walkthrough_EyeLevel", (route_xy[0][0], route_xy[0][1], 1.75), (route_xy[1][0], route_xy[1][1], 1.75), 26.0, col)
        con = walk_cam.constraints.new("FOLLOW_PATH")
        con.target = curve_obj
        con.use_curve_follow = True
        con.forward_axis = "TRACK_NEGATIVE_Z"
        con.up_axis = "UP_Y"
        bpy.context.scene.frame_start = 1
        bpy.context.scene.frame_end = 240
        curve_data.eval_time = 0.0
        curve_data.keyframe_insert(data_path="eval_time", frame=1)
        curve_data.eval_time = 240.0
        curve_data.keyframe_insert(data_path="eval_time", frame=240)

    bpy.context.scene.camera = cams[0]
    return cams


def export_web_world(repo_root: Path):
    """Export only the standard layout. The review scene has its own synthetic generator."""
    target = repo_root / "src" / "main" / "webapp" / "assets" / "campus-world-v3.glb"
    with tempfile.TemporaryDirectory(dir=target.parent, prefix="world-export-") as tmp:
        staged = Path(tmp) / target.name
        result = bpy.ops.export_scene.gltf(
            filepath=str(staged),
            export_format="GLB",
            export_yup=True,
            export_apply=True,
            export_cameras=False,
            export_lights=False,
            export_texcoords=True,
            export_image_format="NONE",  # GeoScene shares the five local tiles.
            export_draco_mesh_compression_enable=True,
            export_draco_mesh_compression_level=6,
            export_draco_position_quantization=14,
            export_draco_normal_quantization=10,
            export_draco_texcoord_quantization=14,
        )
        if "FINISHED" not in result:
            raise RuntimeError("Blender did not finish exporting the web scene")
        with staged.open("rb") as stream:
            magic, version, size, n, kind = struct.unpack("<4sIII4s", stream.read(20))
            if (magic, version, size, kind) != (b"glTF", 2, staged.stat().st_size, b"JSON"):
                raise ValueError("Invalid GLB header")
            doc = json.loads(stream.read(n))
        if doc.get("images") or "KHR_draco_mesh_compression" not in doc.get("extensionsRequired", []):
            raise ValueError("Expected Draco geometry and external runtime material tiles")
        staged.replace(target)
    log(f"EXPORTED_GLB: {target} ({target.stat().st_size} bytes)")


def main():
    t0 = time.time()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--render-views", action="store_true")
    parser.add_argument("--export-glb", action="store_true")
    parser.add_argument("--glb-only", action="store_true",
                        help="Export the standard web model without writing a .blend or rendering stills")
    parser.add_argument("--engine", default="EEVEE", choices=["EEVEE", "CYCLES"])
    parser.add_argument("--samples", type=int, default=32)
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parent.parent
    geo_path = repo_root / "src" / "main" / "webapp" / "assets" / "campus-geo.json"
    out_blend = repo_root / "blender-project" / "CampusMind_RealCampus_V3.blend"
    render_dir = repo_root / "blender-project" / "renders_v3"

    stats = analyze_scene_data(geo_path)
    log(f"DRY_RUN_STATS: {json.dumps(stats, ensure_ascii=False)}")
    if args.dry_run:
        return
    if not HAS_BPY:
        parser.error("Run inside Blender or pass --dry-run for geometry statistics")
    if args.glb_only and args.render_views:
        parser.error("--glb-only cannot be combined with --render-views")

    geo = load_campus_geo(geo_path)
    to_xy, _, _ = build_coordinate_mapper(geo)

    clear_scene()
    log(f"[1/7] Creating calibrated PBR material library (horizontal wall brick)... ({time.time()-t0:.1f}s)")
    mats = create_material_library()

    log(f"[2/7] Building terrain, Coastal Bay sea & smooth mountain horizon... ({time.time()-t0:.1f}s)")
    build_terrain_and_horizon(geo, to_xy, mats, get_or_create_collection("01_Terrain_And_Coast"))

    log(f"[3/7] Building 1,805 roads, curbs & plazas... ({time.time()-t0:.1f}s)")
    main_segments = build_roads_and_plazas(geo, to_xy, mats, get_or_create_collection("02_Roads_And_Plazas"))

    log(f"[4/7] Building the eight-lane athletics track, goals, grandstand & 6 courts... ({time.time()-t0:.1f}s)")
    build_athletics_and_courts(geo, to_xy, mats, get_or_create_collection("03_Athletics_And_Courts"))

    log(f"[5/7] Building 76 metric buildings + ribbed stadium dome + multi-pane mullions... ({time.time()-t0:.1f}s)")
    build_all_buildings(geo, to_xy, mats, get_or_create_collection("04_Campus_Buildings"))

    log(f"[6/7] Building South Gate, sculpture, street lamps, benches & smooth trees... ({time.time()-t0:.1f}s)")
    build_landmarks_and_street_furniture(geo, to_xy, main_segments, mats, get_or_create_collection("05_Landmarks_And_Streetscape"))
    ntrees = build_trees(geo, to_xy, main_segments, mats, get_or_create_collection("06_Campus_Trees"))
    log(f"      Spawned {ntrees} smooth multi-species trees. ({time.time()-t0:.1f}s)")

    if args.glb_only:
        export_web_world(repo_root)
        return

    log(f"[7/7] Setting up calibrated golden-hour lighting, 6 cameras & saving .blend... ({time.time()-t0:.1f}s)")
    setup_world_and_render(args.engine, args.samples)
    cams = setup_cameras_and_walkthrough(geo, to_xy, get_or_create_collection("07_Cameras_And_Walkthrough"))

    # Configure Blender 3D Viewports for seamless 360-degree free orbit & Shift+~ walk navigation
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                for space in area.spaces:
                    if space.type == "VIEW_3D":
                        space.clip_start = 0.25
                        space.clip_end = 18000.0
                        space.shading.type = "MATERIAL"

    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))
    if args.export_glb:
        export_web_world(repo_root)
    log(f"SAVED_BLEND: {out_blend} ({time.time()-t0:.1f}s)")

    if args.render_views:
        render_dir.mkdir(parents=True, exist_ok=True)
        for idx, cam in enumerate(cams, 1):
            bpy.context.scene.camera = cam
            out_png = render_dir / f"{cam.name}.png"
            bpy.context.scene.render.filepath = str(out_png)
            log(f"Rendering [{idx}/{len(cams)}] {cam.name}...")
            bpy.ops.render.render(write_still=True)
            log(f"RENDERED: {out_png} ({time.time()-t0:.1f}s)")


if __name__ == "__main__":
    main()
