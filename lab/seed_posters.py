"""Attach 99 themed poster designs to known demo events, preserving publisher uploads."""
from pathlib import Path
import hashlib, subprocess, sys
root=Path(__file__).resolve().parents[1]
cmd=[sys.argv[1],"--no-defaults","--default-character-set=utf8mb4","--batch","--skip-column-names"]
if len(sys.argv)>2: cmd+=["-h127.0.0.1","-P"+sys.argv[2],"-uroot"]
cmd+=["campus"]
def sql(query):
    return subprocess.check_output(cmd,input=query.encode("utf8")).decode("utf8").strip()
sql((root/"lab/event-art.sql").read_text("utf8"))
themes={"体育馆":"gym","田径场":"track","图书馆总馆":"catalog","图书馆东馆":"reading","讲堂群":"lecture","南教楼":"energy"}
topics={"校园影像工作坊":"workshop","春季摄影展":"photo","天文科普讲座":"sky","湿地声景分享会":"nature"}
records=sql("SELECT e.id,e.place,e.title FROM events e WHERE EXISTS (SELECT 1 FROM dataset_events d WHERE d.event_id=e.id) OR e.title IN ('校园影像工作坊','春季摄影展','天文科普讲座','湿地声景分享会') ORDER BY e.id")
seen={}
for line in records.splitlines():
    event,place,title=line.split("\t",2)
    theme=topics.get(title) or themes.get(place)
    if not theme:continue
    i=seen.get(theme,0);seen[theme]=i+1
    image=(root/f"src/main/webapp/assets/event-posters/{theme}-{i%16 if theme in themes.values() else 0}.jpg").read_bytes()
    if title=="东馆阅读会 · 候补递补体验":image=(root/"src/main/webapp/assets/event-posters/reading-invitation.jpg").read_bytes()
    version=hashlib.sha256(image).hexdigest()[:32]
    sql(f"INSERT IGNORE INTO event_art(event_id,version,image_bytes) VALUES({int(event)},'{version}',0x{image.hex()})")
print("Poster coverage:",sql("SELECT COUNT(*),COUNT(DISTINCT version) FROM event_art"))
