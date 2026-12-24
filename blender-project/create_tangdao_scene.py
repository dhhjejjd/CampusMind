import bpy, json, math, os
from collections import deque
from mathutils import Vector
from math import radians

root = os.path.abspath(os.environ.get('CAMPUS_ROOT', os.getcwd()))
assets = os.path.join(root, 'src', 'main', 'webapp', 'assets')
out = os.path.join(root, 'blender-project')
os.makedirs(out, exist_ok=True)
geo = json.load(open(os.path.join(assets, 'campus-geo.json'), encoding='utf-8'))

# Clean scene
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)


def mat(name, color, rough=.7, metallic=0.0, emission=None):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    m.use_nodes = True
    bs = m.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value = (*color, 1)
    bs.inputs['Roughness'].default_value = rough
    bs.inputs['Metallic'].default_value = metallic
    if emission:
        bs.inputs['Emission Color'].default_value = (*emission, 1)
        bs.inputs['Emission Strength'].default_value = 2.0
    return m


mat_ground = mat('Lawn', (0.19, .38, .24), .95)
mat_path = mat('Paving', (0.57, .57, .52), .9)
mat_road = mat('Asphalt', (.06, .075, .075), .92)
mat_wall = mat('Context Building', (.52, .57, .56), .82)
mat_roof = mat('Context Roof', (.10, .16, .17), .72)
mat_glass = mat('Context Window', (.08, .32, .42), .22, .25)
mat_trim = mat('Facade Trim', (.78, .68, .43), .46, .15)
mat_trunk = mat('Tree Trunk', (.23, .13, .07), .95)
mat_leaf = mat('Tree Canopy', (.07, .32, .16), .9)
mat_lamp = mat('Lamp Metal', (.08, .1, .12), .35, .7)
mat_glow = mat('Lamp Glow', (.8, .55, .18), .3, 0, (1.0, .42, .12))
mat_water = mat('Campus Water', (.04, .25, .32), .22, .35)


def cube(name, loc, scale, material, bevel=0):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(material)
    if bevel:
        mod = o.modifiers.new('soft edges', 'BEVEL')
        mod.width = bevel
        mod.segments = 2
    return o


def cyl(name, loc, radius, depth, material, verts=10):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc)
    o = bpy.context.object
    o.name = name
    o.data.materials.append(material)
    return o


def tree(loc, s=1.0):
    cyl('StreetTree_Trunk', (loc[0], loc[1], 4.5 * s), 0.65 * s, 9.0 * s, mat_trunk, 8)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=4.2 * s, location=(loc[0], loc[1], 10.5 * s))
    o = bpy.context.object
    o.name = 'StreetTree_Canopy'
    o.scale = (1, 1, .92)
    o.data.materials.append(mat_leaf)


def road(p, q, width=7.5):
    x1, y1 = p
    x2, y2 = q
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L < 0.5:
        return None
    o = cube('CampusRoad', ((x1 + x2) / 2, (y1 + y2) / 2, 0.08), (L / 2, width / 2, .08), mat_road, .15)
    o.rotation_euler[2] = math.atan2(dy, dx)
    return o


def path(p, q, width=2.8):
    x1, y1 = p
    x2, y2 = q
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L < 0.5:
        return None
    o = cube('Walkway', ((x1 + x2) / 2, (y1 + y2) / 2, 0.12), (L / 2, width / 2, .05), mat_path, .08)
    o.rotation_euler[2] = math.atan2(dy, dx)
    return o


def facade_detail(cx, cy, w, d, h):
    count = max(2, min(8, int(w / 12)))
    for side in (-1, 1):
        y = cy + side * (d / 2 + .06)
        for i in range(count):
            x = cx - w / 2 + (i + .5) * w / count
            cube('FacadeWindow', (x, y, h * .55), (min(2.2, w / count * .24), .08, max(1.4, h * .14)), mat_glass)
    count2 = max(2, min(8, int(d / 12)))
    for side in (-1, 1):
        x = cx + side * (w / 2 + .06)
        for i in range(count2):
            y = cy - d / 2 + (i + .5) * d / count2
            cube('FacadeWindow', (x, y, h * .55), (.08, min(2.2, d / count2 * .24), max(1.4, h * .14)), mat_glass)
    cube('RoofTrim', (cx, cy, h + .42), (w / 2 + .35, d / 2 + .35, .14), mat_trim)


# Map coordinates -> Blender XY (metres scale 0.55)
S = .55
def xy(p):
    return (p[0] * S, p[1] * S)


def lookup_point(pts, node):
    if isinstance(pts, dict):
        return xy(pts[str(node)]) if str(node) in pts else None
    if isinstance(node, int) and 0 <= node < len(pts):
        return xy(pts[node])
    return None


# Terrain (top face at z = 0.0)
boundary = [xy(p) for p in geo['boundary']]
minx = min(p[0] for p in boundary)
maxx = max(p[0] for p in boundary)
miny = min(p[1] for p in boundary)
maxy = max(p[1] for p in boundary)
cube('CampusTerrain', ((minx + maxx) / 2, (miny + maxy) / 2, -1.5), ((maxx - minx) / 2 + 40, (maxy - miny) / 2 + 40, 1.5), mat_ground)
cube('CampusBayWater', (maxx + 34, (miny + maxy) / 2, -0.8), (36, (maxy - miny) / 2 + 20, 0.8), mat_water)

# Roads and footpaths
pts = geo['points']
for a, b, kind in geo.get('roads', [])[:520]:
    p = lookup_point(pts, a)
    q = lookup_point(pts, b)
    if p and q:
        (road if kind != 'footway' else path)(p, q, 7.5 if kind != 'footway' else 2.8)

# Identify the 6 hero GLB venues BEFORE building context blocks so placeholders never overlap GLBs.
venue_files = {
    '体育馆': 'sports-hall',
    '田径场': 'athletics-field',
    '图书馆总馆': 'library-main',
    '图书馆东馆': 'library-east',
    '讲堂群': 'lecture-halls',
    '南教楼': 'south-teaching',
}
poi_by_name = {p['name']: p for p in geo['pois']}
venue_ids = {poi_by_name[n]['id'] for n in venue_files if n in poi_by_name}
bldg_boxes = []

for bid, poly, floors in geo['buildings']:
    p = [xy(v) for v in poly]
    bx0, bx1 = min(v[0] for v in p), max(v[0] for v in p)
    by0, by1 = min(v[1] for v in p), max(v[1] for v in p)
    bldg_boxes.append((bx0 - 3.5, bx1 + 3.5, by0 - 3.5, by1 + 3.5))
    if bid in venue_ids:
        continue
    cx = (bx0 + bx1) / 2
    cy = (by0 + by1) / 2
    w = max(bx1 - bx0, 6.0)
    d = max(by1 - by0, 6.0)
    h = max(7.5, min(26.0, (floors or 3) * 3.4))
    cube('ContextBlock_%s' % bid, (cx, cy, h / 2), (w / 2, d / 2, h / 2), mat_wall, .45)
    cube('ContextRoof_%s' % bid, (cx, cy, h + .22), (w / 2 + .25, d / 2 + .25, .22), mat_roof, .2)
    facade_detail(cx, cy, w, d, h)


def inside_any_building(tx, ty):
    for x0, x1, y0, y1 in bldg_boxes:
        if x0 <= tx <= x1 and y0 <= ty <= y1:
            return True
    return False


# Trees on green polygons, strictly rejecting candidates that intersect any building footprint.
for patch in geo.get('green', [])[:36]:
    p = [xy(v) for v in patch]
    cx = sum(v[0] for v in p) / len(p)
    cy = sum(v[1] for v in p) / len(p)
    for i in range(4):
        tx = cx + (i - 1.5) * 6.5
        ty = cy + ((i * 11) % 9 - 4) * 1.4
        if not inside_any_building(tx, ty):
            tree((tx, ty), .75 + (i % 2) * .2)

# Gates and warm street lamps
for poi in geo['pois']:
    name = poi['name']
    x, y = xy(poi['pos'])
    if '门' in name:
        cube('GatePillarL_' + name, (x - 5, y, 4), (0.9, 0.9, 4), mat_wall, .2)
        cube('GatePillarR_' + name, (x + 5, y, 4), (0.9, 0.9, 4), mat_wall, .2)
        cube('GateBeam_' + name, (x, y, 8), (6, .6, .6), mat_wall, .15)
        bpy.ops.object.text_add(location=(x, y, 9.2))
        t = bpy.context.object
        t.name = 'GateSign_' + name
        t.data.body = name
        t.data.align_x = 'CENTER'
        t.data.size = 2.0
        t.data.extrude = .04
        t.data.materials.append(mat_glow)

for poi in geo['pois'][:8]:
    x, y = xy(poi['pos'])
    cyl('LampPole', (x + 4, y, 4), .12, 8, mat_lamp, 8)
    bpy.ops.object.light_add(type='POINT', location=(x + 4, y, 8.2))
    l = bpy.context.object
    l.name = 'WarmLamp'
    l.data.energy = 80
    l.data.color = (1, .48, .18)
    l.data.shadow_soft_size = 3

# Import 6 hero GLB venues under dedicated wrapper empties, uniformly scaled and grounded to z = 0.0.
for name, file in venue_files.items():
    p = poi_by_name.get(name)
    if not p:
        continue
    fp = next((b for b in geo['buildings'] if b[0] == p['id']), None)
    if fp:
        fpts = [xy(v) for v in fp[1]]
        x = (min(v[0] for v in fpts) + max(v[0] for v in fpts)) / 2
        y = (min(v[1] for v in fpts) + max(v[1] for v in fpts)) / 2
        target_w = max(18.0, max(v[0] for v in fpts) - min(v[0] for v in fpts))
        target_d = max(18.0, max(v[1] for v in fpts) - min(v[1] for v in fpts))
    else:
        x, y = xy(p['pos'])
        target_w = target_d = 30.0
    pathglb = os.path.join(assets, 'twin-models', file + '.glb')
    if not os.path.exists(pathglb):
        continue
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=pathglb)
    new_objs = [o for o in bpy.data.objects if o not in before]
    top_objs = [o for o in new_objs if o.parent is None or o.parent not in new_objs]
    wrapper = bpy.data.objects.new('Venue_' + name, None)
    bpy.context.collection.objects.link(wrapper)
    for o in top_objs:
        o.parent = wrapper
    bpy.context.view_layer.update()

    meshes = [o for o in new_objs if o.type == 'MESH']
    corners = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    if not corners:
        continue
    raw_w = max(v.x for v in corners) - min(v.x for v in corners)
    raw_d = max(v.y for v in corners) - min(v.y for v in corners)
    scale = min(target_w / max(raw_w, 1.0), target_d / max(raw_d, 1.0))
    wrapper.scale = (scale, scale, scale)
    bpy.context.view_layer.update()

    corners = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    cx0 = (min(v.x for v in corners) + max(v.x for v in corners)) / 2
    cy0 = (min(v.y for v in corners) + max(v.y for v in corners)) / 2
    min_z = min(v.z for v in corners)
    wrapper.location = (x - cx0, y - cy0, -min_z)
    bpy.context.view_layer.update()

# Build a real connected road path via BFS between North Gate -> Sports Hall for the walkthrough camera.
adj = {}
for edge in geo.get('roads', []):
    if len(edge) < 2:
        continue
    a, b = edge[0], edge[1]
    adj.setdefault(a, []).append(b)
    adj.setdefault(b, []).append(a)


def bfs_path(start, goal):
    if start not in adj or goal not in adj:
        return []
    q = deque([(start, [start])])
    seen = {start}
    while q:
        u, cur = q.popleft()
        if u == goal:
            return cur
        for v in adj.get(u, []):
            if v not in seen:
                seen.add(v)
                q.append((v, cur + [v]))
    return []


start_anchor = poi_by_name.get('北门', {}).get('anchor')
goal_anchor = poi_by_name.get('体育馆', {}).get('anchor')
chain = bfs_path(start_anchor, goal_anchor) if start_anchor is not None and goal_anchor is not None else []
keys = [lookup_point(pts, node) for node in chain]
keys = [k for k in keys if k is not None]
if len(keys) < 4:
    keys = [xy(poi_by_name[n]['pos']) for n in ('北门', '图书馆总馆', '讲堂群', '体育馆') if n in poi_by_name]

cu = bpy.data.curves.new('WalkThrough_Path', 'CURVE')
cu.dimensions = '3D'
cu.bevel_depth = .18
spl = cu.splines.new('BEZIER')
spl.bezier_points.add(len(keys) - 1)
for b, p in zip(spl.bezier_points, keys):
    b.co = (p[0], p[1], 18.0)
    b.handle_left_type = b.handle_right_type = 'AUTO'
pathobj = bpy.data.objects.new('WalkThrough_Path', cu)
bpy.context.collection.objects.link(pathobj)
cu.materials.append(mat_glow)

bpy.ops.object.camera_add(location=(0, 0, 0))
cam = bpy.context.object
cam.name = 'Walkthrough_Camera'
cam.data.lens = 36
bpy.context.scene.camera = cam
con = cam.constraints.new('FOLLOW_PATH')
con.target = pathobj
con.use_curve_follow = False
con.offset_factor = 0
con.keyframe_insert('offset_factor', frame=1)
con.offset_factor = 1
con.keyframe_insert('offset_factor', frame=240)

center_pt = ((minx + maxx) / 2, (miny + maxy) / 2, 10.0)
bpy.ops.object.empty_add(location=center_pt)
look_target = bpy.context.object
look_target.name = 'Walkthrough_LookTarget'
track = cam.constraints.new('TRACK_TO')
track.target = look_target
track.track_axis = 'TRACK_NEGATIVE_Z'
track.up_axis = 'UP_Y'

# Lighting & World
world = bpy.context.scene.world or bpy.data.worlds.new('CampusWorld')
bpy.context.scene.world = world
world.use_nodes = True
world.node_tree.nodes['Background'].inputs['Color'].default_value = (.22, .34, .48, 1)
world.node_tree.nodes['Background'].inputs['Strength'].default_value = .75

bpy.ops.object.light_add(type='SUN', location=(0, 0, 120))
sun = bpy.context.object
sun.name = 'AfternoonSun'
sun.rotation_euler = (radians(34), radians(-18), radians(-28))
sun.data.energy = 4.2
sun.data.angle = radians(12)

sc = bpy.context.scene
sc.frame_set(1)
sc.render.engine = 'BLENDER_EEVEE_NEXT'
sc.render.resolution_x = 1280
sc.render.resolution_y = 720
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = 'PNG'
sc.render.filepath = os.path.join(out, 'walkthrough-preview.png')
sc.render.film_transparent = False
sc['project_note'] = 'Campus exploratory 3D street scene. Imported venue assets are project-generated GLBs grounded to terrain; context blocks are map-derived placeholders.'

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, 'CampusMind_Tangdao_Walkable.blend'))
bpy.ops.render.render(write_still=True)
