"""Bake vector-authored twin material maps to local WebP textures (no external imagery)."""
from pathlib import Path
from PIL import Image, ImageDraw
out = Path(__file__).resolve().parents[1] / "src/main/webapp/assets/twin-materials"
out.mkdir(exist_ok=True)
im = Image.new("RGB", (2048, 1024), "#638355")
d = ImageDraw.Draw(im)
def xy(x,y): return (round((x+12)*2048/24),round((y+6.5)*1024/13))
def oval(r,color):
    x0,y0=xy(-5.4-r,-r); x1,y1=xy(5.4+r,r)
    d.rounded_rectangle((x0,y0,x1,y1),radius=round((y1-y0)/2),fill=color)
for n in range(8,0,-1):
    oval(4.65+n*.155,"#fff2da")
    oval(4.65+n*.155-.028,"#ab5846")
oval(4.65,"#fff2da");oval(4.62,"#528c53")
for j in range(8):
    if j%2==0:d.rectangle((xy(-6.15+j*1.538,-3.3),xy(-6.15+(j+1)*1.538,3.3)),fill="#5b985a")
d.rectangle((xy(-6.15,-3.3),xy(6.15,3.3)),outline="#fff7da",width=5)
d.line((xy(0,-3.3),xy(0,3.3)),fill="white",width=5)
d.ellipse((xy(-.95,-.95),xy(.95,.95)),outline="white",width=5)
for x0,x1 in [(-6.15,-4.5),(4.5,6.15)]:
    d.rectangle((xy(x0,-1.55),xy(x1,1.55)),outline="white",width=5)
im.resize((1024,512),Image.Resampling.LANCZOS).save(out/"athletics.webp",quality=91)
im=Image.new("RGB",(128,128),"#bdb8a8");d=ImageDraw.Draw(im)
for row in range(8):
    for col in range(-1,4):
        x=48*col+row%2*24
        d.rectangle((x,row*16,x+46,row*16+14),fill=["#e2ddce","#d8d4c5","#dbd8cd"][(row+col)%3])
im.save(out/"plaza.webp",quality=86)

