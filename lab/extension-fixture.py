"""Generate isolated input for lab/extensibility.cjs; never edit the delivery defaults."""
from pathlib import Path
import argparse, json
p=argparse.ArgumentParser();p.add_argument("directory",type=Path);out=p.parse_args().directory
out.mkdir(parents=True,exist_ok=True)
if any(out.iterdir()):raise SystemExit("Choose an empty fixture directory.")
root=Path(__file__).resolve().parents[1]
data=(root/"src/main/resources/demo-accounts.tsv").read_text("utf8").rstrip()+"\n"
for account,role,gate in [("visitor-z","student",""),("media-lab","club","entry-z"),("review-z","admin",""),("entry-z","gate","")]:
    data+="\t".join((account,role,account,"fixture",gate,str(role=="student").lower(),"true"))+"\n"
(out/"accounts.tsv").write_text(data,"utf8")
public=out/"public";public.mkdir()
catalog=json.loads((root/"src/main/webapp/assets/campus-config.json").read_text("utf-8-sig"))
catalog["venues"].append({"name":"创新楼","x":30,"y":45,"media":"photography"})
(public/"campus-config.json").write_text(json.dumps(catalog,ensure_ascii=False,indent=2),"utf8")
