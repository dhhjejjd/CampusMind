"""Rebuild with python lab/campus_geo_builder.py path/to/OSM-map.json. OpenStreetMap contributors, ODbL."""
import collections,json,math,sys,pathlib
raw=json.load(open(sys.argv[1],encoding='utf8'))
es=raw['elements']
nodes={e['id']:(e['lon'],e['lat']) for e in es if e['type']=='node'}
ways={e['id']:e for e in es if e['type']=='way'}
def xy(i):
 x,y=nodes[i]
 return [round((x-120.163)*90120,2),round((35.950-y)*111000,2)]
boundary=[xy(i) for i in ways[222840628]['nodes']]
def inside(p):
 x,y=p
 return sum((a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0] for a,b in zip(boundary,boundary[1:]))%2
def allowed(t):
 return all(t.get(k) not in ('private','no','customers','permit') for k in ['access','foot']) and not t.get('construction')
blocked={e['id'] for e in es if e['type']=='node' and (not allowed(e.get('tags',{})) or e.get('tags',{}).get('barrier') in ['wall','fence','block'])}
roads=[];buildings=[];green=[];network=set()
for i,w in ways.items():
 t=w.get('tags',{});ids=w['nodes'];pts=[xy(j) for j in ids]
 if not any(inside(p) for p in pts):continue
 if 'building' in t and pts[0]==pts[-1]:
  levels=t.get('building:levels','')
  buildings.append([i,pts,int(levels) if levels.isdigit() else 0])
 if t.get('leisure') in ['garden','pitch','park'] or t.get('landuse')=='grass':green.append(pts)
 h=t.get('highway')
 if h not in ['footway','path','residential','service','steps','unclassified','pedestrian'] or not allowed(t) or t.get('area')=='yes' or 'oneway:foot' in t:continue
 for a,b in zip(ids,ids[1:]):
  if a in blocked or b in blocked or not inside(xy(a)) or not inside(xy(b)):continue
  roads.append([a,b,h]);network.update([a,b])
# The track is a relation. Its outer/inner ways have no standalone leisure tags.
# Reject changed or partial source data rather than silently using the soccer pitch.
def require(ok, message):
 if not ok: raise ValueError(message)
track_rel=next((r for r in es if r['type']=='relation' and r['id']==10606154),None)
require(track_rel and all(track_rel.get('tags',{}).get(k)==v for k,v in
 {'leisure':'track','sport':'running','type':'multipolygon'}.items()),'Review OSM track relation 10606154')
track={}
for role,way_id in [('outer',764688531),('inner',764688532)]:
 require([m['ref'] for m in track_rel['members'] if m['role']==role and m['type']=='way']==[way_id],
         'Review track '+role+' geometry')
 ring=[xy(i) for i in ways[way_id]['nodes']]
 require(len(ring)>=4 and ring[0]==ring[-1] and all(inside(p) for p in ring),'Incomplete track '+role)
 track[role]=ring

# The library's closest vertex in the former map is a restricted gate.
# Use the reviewed road node near the other gate. Never add an artificial last leg.
library=ways[924350767]
gate=next((e for e in es if e['type']=='node' and e['id']==8629536079),None)
require(library.get('tags',{}).get('amenity')=='library' and
        len(set(library['nodes']) & set(ways[930702738]['nodes']))>=2 and
        gate and gate['id'] in library['nodes'] and gate.get('tags',{}).get('barrier')=='gate' and
        allowed(gate['tags']) and gate['id'] not in blocked,'Review library outline and access')
pois=[]
for name,i in [('体育馆',924350769),('南教楼',856247224),('讲堂群',924350798),('图书馆总馆',924350767),('田径场',10606154),('南门',8581684501),('东门',8581684500),('北门',8581684521),('西北门',8581684522)]:
 pts=track['outer'][:-1] if i==10606154 else [xy(j) for j in ways[i]['nodes'][:-1]] if i in ways else [xy(i)]
 center=[round(sum(v)/len(pts),2) for v in zip(*pts)]
 refs=pts
 note=None
 if i==924350767:
  refs=[xy(gate['id'])]
  note='路线止于总馆附近道路。按馆方公告由南门进馆，请留意临时调整。'
 elif i==10606154:
  center=[round((min(v)+max(v))/2,2) for v in zip(*pts)]
  note='路线止于跑道外侧步道，入口请以现场指引为准。'
 d,j=min((min(math.dist(xy(j),p) for p in refs),j) for j in network)
 if i in [924350767,10606154]:
  require(j=={924350767:2317863651,10606154:7984106885}[i] and d<55,
          'Road geometry changed, recheck anchor for '+name)
 print(name,i,round(d,1),j)
 poi=dict(name=name,id=i,pos=center,anchor=j if d<55 else None,gap=round(d))
 if note:poi['note']=note
 pois.append(poi)
# Additional reviewed buildings and pitches. Retain source geometry, never use legacy pins.
extensions=json.loads((pathlib.Path(__file__).resolve().parents[1]/'ui/src/venueExtensions.json').read_text('utf8'))
pitches=[]
for item in extensions:
 name=item['name']; identifiers=item['ways']; shapes=[]
 for i in identifiers:
  w=ways[i]; tags=w.get('tags',{}); pts=[xy(j) for j in w['nodes']]
  require(allowed(tags) and len(pts)>=4 and pts[0]==pts[-1] and all(inside(p) for p in pts),
          'Review closed outline or access for '+name)
  if item['kind']=='pitch':
   require(tags.get('sport')=='soccer' and tags.get('leisure')=='pitch' and tags.get('name')=='足球场',
           'Review football pitch '+str(i))
  else:
   require(tags.get('name')==name and 'building' in tags,'Review building '+name)
  shapes.append(pts)
 vertices=[p for shape in shapes for p in shape[:-1]]
 center=[round((min(v)+max(v))/2,2) for v in zip(*vertices)]
 d,j=min((min(math.dist(xy(j),p) for p in vertices),j) for j in network)
 require(j==item['anchor'] and d<40,'Review road reference for '+name)
 pois.append(dict(name=name,id=identifiers[0],pos=center,anchor=j,gap=round(d),note=item['note']))
 if item['kind']=='pitch':pitches.append(dict(id=identifiers[0],rings=shapes))
 print(name,identifiers[0],round(d,1),j)
data=dict(pitches=pitches,source='https://api.openstreetmap.org/api/0.6/map.json?bbox=120.163,35.936,120.179,35.950',license='OpenStreetMap contributors ODbL 1.0',timestamp=raw['osm3s']['timestamp_osm_base'] if 'osm3s' in raw else raw.get('timestamp'),boundary=boundary,roads=roads,buildings=buildings,green=green,track=track,pois=pois,points={j:xy(j) for j in sorted(network)})
pathlib.Path('src/main/webapp/assets/campus-geo.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf8')
print(len(roads),len(buildings))
