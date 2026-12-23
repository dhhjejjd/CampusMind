import bpy, json, math, os, sys
from mathutils import Vector
from math import radians
root = os.path.abspath(os.environ.get('CAMPUS_ROOT', os.getcwd()))
assets = os.path.join(root, 'src', 'main', 'webapp', 'assets')
out = os.path.join(root, 'blender-project')
os.makedirs(out, exist_ok=True)
geo = json.load(open(os.path.join(assets,'campus-geo.json'), encoding='utf-8'))
# clean
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
for datablocks in (bpy.data.meshes,bpy.data.curves,bpy.data.materials,bpy.data.cameras,bpy.data.lights):
    pass
# materials
def mat(name, color, rough=.7, metallic=0.0, emission=None):
    m=bpy.data.materials.get(name) or bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
    bs=m.node_tree.nodes.get('Principled BSDF'); bs.inputs['Base Color'].default_value=(*color,1); bs.inputs['Roughness'].default_value=rough; bs.inputs['Metallic'].default_value=metallic
    if emission:
        bs.inputs['Emission Color'].default_value=(*emission,1); bs.inputs['Emission Strength'].default_value=2.0
    return m
mat_ground=mat('Lawn',(0.19,.38,.24),.95); mat_path=mat('Paving',(0.57,.57,.52),.9); mat_road=mat('Asphalt',(.06,.075,.075),.92); mat_line=mat('Road Marking',(.82,.78,.56),.7); mat_wall=mat('Context Building',(.5,.56,.55),.82); mat_roof=mat('Context Roof',(.08,.14,.14),.72); mat_glass=mat('Context Window',(.08,.32,.42),.22,.25); mat_trim=mat('Facade Trim',(.78,.68,.43),.46,.15); mat_trunk=mat('Tree Trunk',(.23,.13,.07),.95); mat_leaf=mat('Tree Canopy',(.07,.32,.16),.9); mat_lamp=mat('Lamp Metal',(.08,.1,.12),.35,.7); mat_glow=mat('Lamp Glow',(.8,.55,.18),.3,0,(1.0,.35,.08)); mat_water=mat('Tangdao Water',(.04,.25,.32),.22,.35)
# helpers
def cube(name, loc, scale, material, bevel=0):
    bpy.ops.mesh.primitive_cube_add(location=loc); o=bpy.context.object; o.name=name; o.scale=scale; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True); o.data.materials.append(material)
    if bevel:
        mod=o.modifiers.new('soft edges','BEVEL'); mod.width=bevel; mod.segments=3
    return o
def cyl(name, loc, radius, depth, material, verts=10):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc); o=bpy.context.object; o.name=name; o.data.materials.append(material); return o
def tree(loc, s=1):
    cyl('StreetTree_Trunk',(loc[0],loc[1],8*s),1.2*s,16*s,mat_trunk,8)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=7*s,location=(loc[0],loc[1],19*s)); o=bpy.context.object; o.name='StreetTree_Canopy'; o.scale=(1,1,.9); o.data.materials.append(mat_leaf)
def road(p,q,width=9):
    x1,y1=p; x2,y2=q; dx=x2-x1;dy=y2-y1; L=math.hypot(dx,dy); o=cube('CampusRoad',((x1+x2)/2,(y1+y2)/2,-.4),(L/2,width/2,.2),mat_road,.6); o.rotation_euler[2]=math.atan2(dy,dx); return o
def path(p,q,width=3):
    x1,y1=p; x2,y2=q; dx=x2-x1;dy=y2-y1; L=math.hypot(dx,dy); o=cube('Walkway',((x1+x2)/2,(y1+y2)/2,.1),(L/2,width/2,.08),mat_path,.3); o.rotation_euler[2]=math.atan2(dy,dx); return o
def facade_detail(cx,cy,w,d,h,idx):
    # Lightweight repeated facade elements provide depth without pretending to
    # be surveyed architectural details.
    count=max(2,min(8,int(w/12)))
    for side in (-1,1):
        y=cy+side*(d/2+.035)
        for i in range(count):
            x=cx-w/2+(i+.5)*w/count
            cube('FacadeWindow',(x,y,h*.56),(min(2.4,w/count*.23),.08,max(1.4,h*.10)),mat_glass,.08)
    count2=max(2,min(8,int(d/12)))
    for side in (-1,1):
        x=cx+side*(w/2+.035)
        for i in range(count2):
            y=cy-d/2+(i+.5)*d/count2
            cube('FacadeWindow',(x,y,h*.56),(.08,min(2.4,d/count2*.23),max(1.4,h*.10)),mat_glass,.08)
    cube('RoofTrim',(cx,cy,h+.52),(w/2+.45,d/2+.45,.12),mat_trim,.12)
# map coordinates -> blender XY, metres scale .55
S=.55
def xy(p): return (p[0]*S, p[1]*S)
# terrain
boundary=[xy(p) for p in geo['boundary']]; minx=min(p[0] for p in boundary); maxx=max(p[0] for p in boundary); miny=min(p[1] for p in boundary); maxy=max(p[1] for p in boundary)
cube('CampusTerrain',((minx+maxx)/2,(miny+maxy)/2,-2),((maxx-minx)/2+35,(maxy-miny)/2+35,2),mat_ground,.8)
# water edge
cube('TangdaoBayWater',(maxx+28,(miny+maxy)/2,-1.3), (35,(maxy-miny)/2,1),mat_water,.4)
# roads and paths
# Keep the scene explorable while avoiding thousands of individual Blender
# objects. Primary roads plus a representative set of footpaths are enough for
# the street-scale preview, with the full graph retained by the web map.
for a,b,kind in geo.get('roads',[])[:520]:
    pts=geo['points']; p=xy(pts[str(a)] if isinstance(pts,dict) and str(a) in pts else pts[a]); q=xy(pts[str(b)] if isinstance(pts,dict) and str(b) in pts else pts[b]); (road if kind!='footway' else path)(p,q,9 if kind!='footway' else 3)
# context buildings from footprints, preserve real six as imported later
for bid, poly, floors in geo['buildings']:
    p=[xy(v) for v in poly]; cx=sum(v[0] for v in p)/len(p); cy=sum(v[1] for v in p)/len(p); w=max(v[0] for v in p)-min(v[0] for v in p); d=max(v[1] for v in p)-min(v[1] for v in p); h=max(5,(floors or 2)*2.8)
    w=max(w,4); d=max(d,4)
    cube('ContextBlock_%s'%bid,(cx,cy,h/2),(w/2,d/2,h/2),mat_wall,.8); cube('ContextRoof_%s'%bid,(cx,cy,h+.25),(w/2+.3,d/2+.3,.25),mat_roof,.4); facade_detail(cx,cy,w,d,h,bid)
# trees on green polygons deterministic grid
for patch in geo.get('green',[])[:30]:
    p=[xy(v) for v in patch]; cx=sum(v[0] for v in p)/len(p); cy=sum(v[1] for v in p)/len(p)
    for i in range(3): tree((cx+(i-1)*7,cy+((i*11)%9-4)),.65+(i%2)*.18)
# gates and street furniture
for poi in geo['pois']:
    name=poi['name']; x,y=xy(poi['pos']);
    if '门' in name:
        cube('GatePillarL_'+name,(x-5,y,4),(1,1,4),mat_wall,.3); cube('GatePillarR_'+name,(x+5,y,4),(1,1,4),mat_wall,.3); cube('GateBeam_'+name,(x,y,8),(6,.6,.6),mat_wall,.2)
        bpy.ops.object.text_add(location=(x,y,9)); t=bpy.context.object; t.name='GateSign_'+name; t.data.body=name; t.data.align_x='CENTER'; t.data.size=2; t.data.extrude=.04; t.data.materials.append(mat_glow)
# lamps along principal road sample points
for i,poi in enumerate(geo['pois'][:8]):
    x,y=xy(poi['pos']); cyl('LampPole',(x+4,y,4),.12,8,mat_lamp,8); bpy.ops.object.light_add(type='POINT',location=(x+4,y,8)); l=bpy.context.object; l.name='WarmLamp'; l.data.energy=80; l.data.color=(1,.45,.15); l.data.shadow_soft_size=3
# import GLB venues
venue_files={'体育馆':'sports-hall','田径场':'athletics-field','图书馆总馆':'library-main','图书馆东馆':'library-east','讲堂群':'lecture-halls','南教楼':'south-teaching'}
poi_by_name={p['name']:p for p in geo['pois']}
for name,file in venue_files.items():
    p=poi_by_name.get(name);
    if not p: continue
    x,y=xy(p['pos']); fp=next((b for b in geo['buildings'] if b[0]==p['id']),None); target=max(18,(max(v[0] for v in fp[1])-min(v[0] for v in fp[1]))*S if fp else 30)
    pathglb=os.path.join(assets,'twin-models',file+'.glb');
    if os.path.exists(pathglb):
        before=set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=pathglb); imported=[o for o in bpy.data.objects if o not in before and o.type=='MESH']
        rootobjs=[o for o in imported if not o.parent]
        for o in rootobjs: o.name='Venue_'+name; o.location.x += x; o.location.y += y;
        allobj=[o for o in imported]; bb=[]
        for o in allobj:
            if o.type=='MESH': bb.extend([o.matrix_world@Vector(c) for c in o.bound_box])
        if bb:
            size=max(max(v.x for v in bb)-min(v.x for v in bb),max(v.y for v in bb)-min(v.y for v in bb)); scale=target/max(size,1)
            for o in rootobjs: o.scale*=scale
# walkable camera path along a connected road chain. Point ids are OSM ids.
pts=geo['points']; chain=[]
for edge in geo.get('roads',[]):
    if len(edge)<2: continue
    a,b=edge[0],edge[1]
    if not chain: chain=[a,b]
    elif chain[-1]==a: chain.append(b)
    elif chain[-1]==b: chain.append(a)
    if len(chain)>=18: break
keys=[xy(pts[str(node)]) for node in chain if str(node) in pts]
if len(keys)<4:
    keys=[xy((941.23,1257.53)),xy((850.62,956.87)),xy((742.13,506.19)),xy((584.58,822.29))]
cu=bpy.data.curves.new('WalkThrough_Path','CURVE'); cu.dimensions='3D'; cu.bevel_depth=.12; spl=cu.splines.new('BEZIER'); spl.bezier_points.add(len(keys)-1)
for b,p in zip(spl.bezier_points,keys): b.co=(p[0],p[1],3.2); b.handle_left_type=b.handle_right_type='AUTO'
pathobj=bpy.data.objects.new('WalkThrough_Path',cu); bpy.context.collection.objects.link(pathobj); cu.materials.append(mat_glow)
bpy.ops.object.camera_add(location=((minx+maxx)/2,miny-110,150.0)); cam=bpy.context.object; cam.name='Walkthrough_Camera'; cam.data.lens=42; bpy.context.scene.camera=cam
con=cam.constraints.new('FOLLOW_PATH'); con.target=pathobj; con.use_curve_follow=False; con.forward_axis='FORWARD_X'; con.offset_factor=0; con.keyframe_insert('offset_factor',frame=1); con.offset_factor=1; con.keyframe_insert('offset_factor',frame=240)
# look target
center=((minx+maxx)/2,(miny+maxy)/2,18)
bpy.ops.object.empty_add(location=center); target=bpy.context.object; target.name='Walkthrough_LookTarget'; track=cam.constraints.new('TRACK_TO'); track.target=target; track.track_axis='TRACK_NEGATIVE_Z'; track.up_axis='UP_Y'
# lighting/world
world=bpy.context.scene.world or bpy.data.worlds.new('CampusWorld'); bpy.context.scene.world=world; world.use_nodes=True; world.node_tree.nodes['Background'].inputs['Color'].default_value=(.16,.24,.34,1); world.node_tree.nodes['Background'].inputs['Strength'].default_value=.65
bpy.ops.object.light_add(type='SUN', location=(0,0,120)); sun=bpy.context.object; sun.name='AfternoonSun'; sun.rotation_euler=(radians(28),radians(-20),radians(-30)); sun.data.energy=4.5; sun.data.angle=radians(18)
# render
sc=bpy.context.scene; sc.frame_set(1); sc.render.engine='BLENDER_EEVEE_NEXT'; sc.render.resolution_x=1280; sc.render.resolution_y=720; sc.render.resolution_percentage=100; sc.render.image_settings.file_format='PNG'; sc.render.filepath=os.path.join(out,'walkthrough-preview.png'); sc.render.film_transparent=False
sc['project_note']='Tangdao Bay campus exploratory street scene. Imported venue assets are project-generated GLBs. Context blocks are map-derived placeholders pending licensed survey/model data.'
sc['reference_sources']='Official venue descriptions, published campus plan, campus guide imagery reviewed 2026-12-23.'
# save and render
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out,'CampusMind_Tangdao_Walkable.blend')); bpy.ops.render.render(write_still=True)
