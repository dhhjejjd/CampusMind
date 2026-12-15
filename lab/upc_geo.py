"""Rebuild with python lab/upc_geo.py path/to/OSM-map.json. OpenStreetMap contributors, ODbL."""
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
pois=[]
for name,i in [('体育馆',924350769),('南教楼',856247224),('讲堂群',924350798),('图书馆',924350767),('南门',8581684501),('东门',8581684500),('北门',8581684521),('西北门',8581684522)]:
 pts=[xy(j) for j in ways[i]['nodes'][:-1]] if i in ways else [xy(i)]
 center=[round(sum(v)/len(pts),2) for v in zip(*pts)]
 d,j=min((min(math.dist(xy(j),p) for p in pts),j) for j in network)
 print(name,i,round(d,1),j)
 pois.append(dict(name=name,id=i,pos=center,anchor=j if d<55 else None,gap=round(d)))
data=dict(source='https://api.openstreetmap.org/api/0.6/map.json?bbox=120.163,35.936,120.179,35.950',license='OpenStreetMap contributors ODbL 1.0',timestamp=raw['osm3s']['timestamp_osm_base'] if 'osm3s' in raw else raw.get('timestamp'),boundary=boundary,roads=roads,buildings=buildings,green=green,pois=pois,points={j:xy(j) for j in sorted(network)})
pathlib.Path('src/main/webapp/assets/upc-geo.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf8')
print(len(roads),len(buildings))
