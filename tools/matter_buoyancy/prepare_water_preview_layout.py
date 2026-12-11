#!/usr/bin/env python3
"""Cold 3D site blockout and one illustrated CPU scout still. No engine physics."""
import json, math, random, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from prepare_terrace import Mesh, glb, h

PALETTE = {
    "soil":"#3d5446","hill":"#577d57","meadow":"#6d9263","deep":"#327c88",
    "water":"#53acb5","whitewater":"#b6dfd7","gravel":"#bca888","walk":"#d1b99b",
    "stone":"#626c70","rock":"#425755","plaster":"#ded3b8","wood":"#91684b",
    "glass":"#5c9aab","tank":"#469799","dark":"#263d42","trunk":"#66513d",
    "crown":"#3e7752","crown_light":"#598d57","crown_dark":"#315d45",
    "pink":"#dc7c82","gold":"#e6ae62","wine":"#9d3c53","vinyl":"#de955a","fish":"#ffd578",
}
def rgb(color):return tuple(int(color[i:i+2],16) for i in (1,3,5))
def orient(points):
    a,b,c=points[:3]
    u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
    n=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
    length=math.sqrt(sum(q*q for q in n))
    return tuple(q/max(length,1e-9) for q in n)

class Site:
    def __init__(self): self.faces=[]
    def face(self,mat,points):
        self.faces.append((mat,points,orient(points)))
    def box(self,mat,x,y,z,w,height,d):
        a,b=x-w/2,x+w/2;c,e=z-d/2,z+d/2;t=y+height
        for f in [[(a,t,e),(b,t,e),(b,t,c),(a,t,c)],[(a,y,e),(b,y,e),(b,t,e),(a,t,e)],
                  [(b,y,e),(b,y,c),(b,t,c),(b,t,e)],[(a,y,c),(a,y,e),(a,t,e),(a,t,c)],
                  [(b,y,c),(a,y,c),(a,t,c),(b,t,c)],[(a,y,c),(b,y,c),(b,y,e),(a,y,e)]]:
            self.face(mat,f)
    def oval(self,mat,x,y,z,rx,rz,n=28):
        self.face(mat,[(x+rx*math.cos(-j*math.tau/n),y,z+rz*math.sin(-j*math.tau/n)) for j in range(n)])
    def ribbon(self,mat,pts,width):
        for a,b in zip(pts,pts[1:]):
            x,y,z=a;xx,yy,zz=b
            d=math.hypot(xx-x,zz-z);ox=(zz-z)*width/(2*d);oz=(x-xx)*width/(2*d)
            self.face(mat,[(x-ox,y,z-oz),(xx-ox,yy,zz-oz),(xx+ox,yy,zz+oz),(x+ox,y,z+oz)])
    def lathe(self,mat,x,y,z,profile,n=20):
        for (ra,lo),(rb,hi) in zip(profile,profile[1:]):
            for j in range(n):
                a=j*math.tau/n;b=(j+1)*math.tau/n
                self.face(mat,[(x+ra*math.cos(a),y+lo,z+ra*math.sin(a)),(x+rb*math.cos(a),y+hi,z+rb*math.sin(a)),
                               (x+rb*math.cos(b),y+hi,z+rb*math.sin(b)),(x+ra*math.cos(b),y+lo,z+ra*math.sin(b))])
    def tree(self,x,y,z,seed):
        r=random.Random(seed);height=r.uniform(3.2,6.4);width=height*r.uniform(.20,.31)
        self.lathe("trunk",x,y,z,[(width*.09,0),(width*.06,height*.56)],6)
        for level in range(3):
            y0=height*(.31+level*.17);rad=width*(1-level*.24)
            self.lathe(("crown_dark","crown","crown_light")[level],x,y,z,
                       [(.04,y0-.20),(rad,y0),(rad*.53,y0+height*.19),(.03,y0+height*.34)],7)
    def export(self,path):
        mesh=Mesh()
        for mat,points,n in self.faces:
            p,normals,uv,ix=mesh.parts[mat];base=len(p)
            p.extend(points);normals.extend([n]*len(points));uv.extend((x*.1,z*.1) for x,_,z in points)
            for i in range(1,len(points)-1):ix.extend((base,base+i,base+i+1))
        linear=lambda q:(q/255)**2.2
        mats={m:(tuple(linear(q) for q in rgb(c)),.85,0,None,True) for m,c in PALETTE.items()}
        return glb(path,mesh,mats,{})

ZONES=[
    ("pool_terrace","Бассейн",(30,1.6,22)),("puddles","Лужи",(-7,.12,28)),
    ("river_mill","Река и мельница",(36,7.0,-18)),("waterfall","Водопад",(20,4.0,-15)),
    ("lake_wake","Озеро и катер",(-3,.7,-4)),("fountain","Фонтан",(-28,.4,24)),
    ("wine","Винная терраса",(17,1.3,32)),("aquarium","Океанариум",(-36,1.2,-10)),
]

def build():
    s=Site()
    s.box("soil",0,-2.25,0,98,2.05,80)
    s.box("meadow",0,-.20,0,98,.20,80)
    # Arrival → public plaza → waterfront walk around a central lake.
    s.ribbon("walk",[(-37,.08,38),(-29,.08,24),(-17,.08,25),(-4,.08,28),(14,.08,29),(25,.08,27)],3.8)
    s.oval("gravel",-6,.03,-7,27,20)
    s.oval("deep",-6,.07,-7,25.1,18.6)
    s.oval("water",-8,.075,1.4,17,7.5)
    # Forested headwater ridge at the back and right edge.
    def ridge(x,z):
        front=min(1,max(0,(-z-12)/15))
        lake_edge=math.hypot((x+6)/27,(z+7)/20)
        shore=min(1,max(0,(lake_edge-1.00)/.21))
        return -.05+front*shore*(.20+7.8*math.exp(-((x-33)/19)**2-((z+34)/15)**2)+2.5*math.exp(-((x+20)/34)**2-((z+34)/8)**2))
    for iz in range(7):
        za=-40+iz*4;zb=za+4
        for ix in range(23):
            xa=-47+ix*4;xb=xa+4
            s.face("hill",
                   [(xa,ridge(xa,zb),zb),(xb,ridge(xb,zb),zb),(xb,ridge(xb,za),za),(xa,ridge(xa,za),za)])
    way=[(-30,23),(-39,12),(-39,-8),(-34,-19),(-20,-27),(3,-28),(21,-24),(29,-20)]
    walk=[]
    for (ax,az),(bx,bz) in zip(way,way[1:]):
        count=max(1,int(math.hypot(bx-ax,bz-az)))
        for i in range(count):
            u=i/count;x=ax+(bx-ax)*u;z=az+(bz-az)*u
            walk.append((x,max(.07,ridge(x,z)+.20),z))
    walk.append((29,ridge(29,-20)+.2,-20));s.ribbon("gravel",walk,2.3)
    r=random.Random(281)
    for i in range(53):
        x=r.uniform(-46,44);z=r.uniform(-39,-27.3)
        if not (24<x<44 and z>-35):s.tree(x,ridge(x,z)-.1,z,409+i)
    # Descending stream, beside the old mill; waterfall connects to lake.
    s.ribbon("rock",[(43,8.9,-36),(40,8.0,-30),(32,7.1,-24),(30,5.1,-19),(23,4.4,-17),(20,.14,-15)],7.2)
    s.ribbon("water",[(43,9.02,-36),(40,8.12,-30),(32,7.22,-24),(30,5.22,-19),(23,4.55,-17),(20,.22,-15)],3.95)
    s.ribbon("whitewater",[(23,4.56,-17.9),(21.3,2.46,-16.4),(20,.25,-15.5),(15.9,.16,-12.6)],1.55)
    s.oval("whitewater",16.2,.14,-13.1,3.65,1.28)
    s.box("stone",36,4.7,-19.3,9,1,7.2);s.box("wood",36,5.7,-19.3,7.4,4.4,5.3)
    s.box("dark",36,10.1,-19.3,8.1,.42,6.1)
    # Mill wheel: readable round silhouette and radial pin positions.
    cx,cy,cz=31.5,7.0,-16.3
    for j in range(20):
        a=j*math.tau/20;b=(j+1)*math.tau/20
        s.face("wood",[(cx+rad*math.cos(u),cy+rad*math.sin(u),cz) for rad,u in ((2.45,a),(2.45,b),(1.99,b),(1.99,a))])
        if j%2==0:
            s.face("gold",[(cx,cy,cz+.01),(cx+2.1*math.cos(a-.049),cy+2.1*math.sin(a-.049),cz+.01),
                           (cx+2.1*math.cos(a+.049),cy+2.1*math.sin(a+.049),cz+.01)])
    # Wake layout marks share the lake plane and line up with the boat.
    s.ribbon("whitewater",[(-22,.115,7),(-15,.12,3),(-8,.12,-.7),(-3,.13,-4)],.75)
    s.ribbon("whitewater",[(-20,.115,1),(-13,.12,-.9),(-8,.12,-2.8),(-3,.13,-4)],.30)
    s.face("plaster",[(-5,.38,-3),(-3.6,.42,-5),(-.2,.42,-6.3),(-1.8,.46,-3.3),(-3.6,.39,-2.0)])
    s.box("dark",-2.9,.43,-3.92,1.35,.55,1.18)
    # Pool hero piece stays at the sunny east end of the promenade.
    s.box("walk",29,.01,21,25,.54,20);s.box("dark",29,.558,23,14.0,.06,8.2)
    s.box("water",29,.62,23,13.4,.06,7.6)
    s.box("plaster",29,.55,14.3,18.5,4.1,5.5)
    s.box("glass",26,.83,17.12,11.6,3.15,.19);s.box("wood",37.1,.8,17.12,2,3.21,.21)
    s.box("plaster",29,4.59,14.44,20.5,.37,6.4)
    for x,z in ((26.7,22.8),(31.3,24.7)):
        s.lathe("pink" if x<30 else "gold",x,.65,z,[(.40,.02),(.48,.20),(.95,.36),(1.28,.2),(1.22,.02),(.40,.02)],16)
    for z in (20,22.3,24.6,26.9):s.box("plaster",38.1,.62,z,1.75,.37,1.25)
    # Entry square and low fountain, not a landmark inside the lake.
    s.oval("walk",-28,.11,23.8,6.3,5.65)
    s.lathe("stone",-28,.11,23.8,[(2.8,0),(3.1,.22),(3.04,.8),(2.67,.77),(2.67,.47)],22)
    s.oval("water",-28,.62,23.8,2.68,2.68)
    s.lathe("water",-28,.65,23.8,[(.24,0),(.22,.7),(.155,2.1),(.09,2.76)],12)
    for x,z,rx,rz in ((-10,26,1.44,.68),(-6.6,28,1.52,.59),(-3.4,28.6,.95,.5)):
        s.oval("deep",x,.10,z,rx,rz,18)
    # Aquarium on opposite bank; wine macro on terrace edge.
    s.box("stone",-36,.07,-10,10.5,.62,11)
    s.box("tank",-36,.69,-10,9.8,4.45,9.3)
    s.box("dark",-36,5.03,-10,10.45,.31,9.95)
    for x in (-40.4,-36.0,-31.65):s.box("dark",x,.7,-5.20,.16,4.35,.16)
    for x,y,z in ((-38.5,2.5,-5.14),(-34.5,3.6,-5.09),(-36.1,2.15,-5.07)):
        s.face("fish",[(x-.65,y,z),(x-.12,y+.23,z),(x+.35,y,z),(x-.12,y-.22,z)])
        s.face("fish",[(x+.24,y,z),(x+.66,y+.20,z),(x+.65,y-.22,z)])
    s.box("wood",16.8,.07,32.5,7.2,1.07,3.4)
    s.lathe("glass",18.1,1.14,32.2,[(.44,0),(.49,.09),(.11,.18),(.15,.78),(.44,.89),(.59,1.35),(.49,1.94)],16)
    s.lathe("wine",18.1,1.14,32.2,[(.17,.87),(.43,1.03),(.50,1.27)],16)
    s.lathe("crown_dark",15.8,1.14,32.8,[(.39,0),(.42,.10),(.42,1.24),(.15,1.57),(.14,2.07)],16)
    s.ribbon("wine",[(16.24,2.42,32.63),(17.41,2.57,32.42),(18.1,2.42,32.21)],.075)
    return s

def still(site,out,*,perspective=False):
    # Software scout rendering: real blockout geometry, flat lambert colours.
    # Draw order/labels are layout aids, not Filament AO or water evidence.
    canvas=np.empty((1040,1500,3),np.uint8);canvas[:]=rgb("#182425")
    depth_buffer=np.full((1040,1500),-np.inf,np.float32)
    font_root=Path("/usr/share/fonts/truetype/dejavu")
    try:
        big=ImageFont.truetype(str(font_root/"DejaVuSans-Bold.ttf"),35)
        small=ImageFont.truetype(str(font_root/"DejaVuSans.ttf"),14)
        label=ImageFont.truetype(str(font_root/"DejaVuSans-Bold.ttf"),15)
    except OSError:
        big=small=label=ImageFont.load_default()
    if perspective:
        eye=np.array((59.,51.,96.))
        forward=np.array((-3.,1.,-4.))-eye
        forward/=np.linalg.norm(forward)
        camera_right=np.cross(forward,(0.,1.,0.));camera_right/=np.linalg.norm(camera_right)
        up=np.cross(camera_right,forward)
        def proj(p):
            v=np.asarray(p)-eye;z=np.dot(v,forward)
            return (750+1320*np.dot(v,camera_right)/z,370-1320*np.dot(v,up)/z)
        def depth(p):
            return 1/np.dot(np.asarray(p)-eye,forward)
    else:
        def proj(p):
            x,y,z=p;return (750+12.0*(.924*x-.382*z),500+12.0*(.53*(.382*x+.924*z)-.848*y))
        def depth(p):
            x,y,z=p;return .848*(.382*x+.924*z)+.53*y
    for mat,pts,norm in site.faces:
        shade=.74+.26*max(0.,-.42*norm[0]+.79*norm[1]+.38*norm[2])
        color=tuple(round(x*shade) for x in rgb(PALETTE[mat]))
        projected=[(*proj(p),depth(p)) for p in pts]
        for i in range(1,len(pts)-1):
            (ax,ay,az),(bx,by,bz),(cx,cy,cz)=(projected[j] for j in (0,i,i+1))
            det=(bx-ax)*(cy-ay)-(by-ay)*(cx-ax)
            if abs(det)<.001:continue
            left=max(0,math.floor(min(ax,bx,cx)));right=min(1500,math.ceil(max(ax,bx,cx))+1)
            top=max(0,math.floor(min(ay,by,cy)));bottom=min(1040,math.ceil(max(ay,by,cy))+1)
            if right<=left or bottom<=top:continue
            py,px=np.ogrid[top:bottom,left:right];u=px+.5-ax;v=py+.5-ay
            b=((cy-ay)*u-(cx-ax)*v)/det;c=((bx-ax)*v-(by-ay)*u)/det
            q=az+(bz-az)*b+(cz-az)*c
            buf=depth_buffer[top:bottom,left:right]
            mask=(b>=-1.e-7)&(c>=-1.e-7)&(b+c<=1.0000001)&(q>buf)
            buf[mask]=q[mask];canvas[top:bottom,left:right][mask]=color
    im=Image.fromarray(canvas);d=ImageDraw.Draw(im)
    if perspective:
        im.save(out,optimize=True)
        return
    d.text((49,38),"SOLUM  /  WATER PREVIEW",font=big,fill="#f1e7d8")
    d.text((51,90),"01  SITE BLOCKOUT     •     SOURCE: 3D LAYOUT     •     PHYSICS / LIGHTING NOT ACTIVE",font=small,fill="#c0cebc")
    layout_offsets=[(34,34),(10,35),(28,-44),(-36,-46),(-62,-35),(-26,42),(15,57),(-105,-25)]
    for i,((_,name,p),off) in enumerate(zip(ZONES,layout_offsets),1):
        x,y=proj(p);a,b=x+off[0],y+off[1]
        d.line((x,y,a,b),fill="#e8e3cf",width=1);d.ellipse((x-2,y-2,x+2,y+2),fill="#e8e3cf")
        words=f"{i:02}  {name}";w=d.textlength(words,font=label)+21
        d.rounded_rectangle((a-6,b-4,a+w,b+22),radius=5,fill="#203032")
        d.text((a+3,b),words,fill="#ffead2",font=label)
    d.text((50,987),"FOREST → HEADWATER → FALLS → LAKE     /     TERRACE · FOUNTAIN · WINE · AQUARIUM",font=small,fill="#c0cebc")
    im.save(out,optimize=True)

def main(work,download):
    work.mkdir(exist_ok=False);download.mkdir(exist_ok=False)
    site=build();mesh=work/"water_preview_layout.glb"
    triangles=site.export(mesh)
    terrace=Path("_work/water_system_20261119/terrace_v3/terrace.glb")
    descriptor={"schema":"solum.water_preview_blockout/v1","state":"LAYOUT_ONLY_NO_RUNTIME",
        "mesh":{"file":mesh.name,"sha256":h(mesh.read_bytes()),"triangles":triangles},
        "zones":[{"id":i,"label":name,"anchor_xyz":point} for i,name,point in ZONES],
        "pool_hero":{"source":str(terrace),"sha256":h(terrace.read_bytes()),
             "layout_slot":"pool_terrace","state":"KEEP_105R_INTEGRATE_WITHOUT_HERO_BACKDROP"},
        "font":"DejaVu if available","landscape":{"forest_seed":281,"status":"MASSING_NOT_SPEEDTREE"},
        "frame":"CPU_ORTHOGRAPHIC_SCOUT_NOT_FILAMENT",
        "unavailable_source":["CLAUDE_AQUARIUM_PROTOTYPE"],
        "khronos":"See SOLUM_WATER_PREVIEW_RU.md: references only in this pass, no hero bottle/glass donor confirmed"}
    (work/"LAYOUT.json").write_text(json.dumps(descriptor,ensure_ascii=False,indent=2)+"\n")
    still(site,download/"water_preview_layout.png")
    for f in (mesh,work/"LAYOUT.json"):
        (download/f.name).write_bytes(f.read_bytes())
    print(f"LAYOUT_READY zones={len(ZONES)} triangles={triangles} frame={download/'water_preview_layout.png'}")

if __name__=="__main__":main(*(Path(s) for s in sys.argv[1:]))
