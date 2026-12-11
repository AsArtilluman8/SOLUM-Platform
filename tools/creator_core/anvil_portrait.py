"""Reusable portrait presets: author profiles/curves, never create mesh vertices."""
from dataclasses import dataclass
from copy import deepcopy
import math


def ellipse(x,y,count=16):
    return [(x*math.cos(a*math.tau/count),y*math.sin(a*math.tau/count)) for a in range(count)]


ROUND=[(0,.06),(.045,.414),(.133,.680),(.25,.866),(.50,1.),
       (.75,.866),(.867,.680),(.955,.414),(1,.06)]


@dataclass(frozen=True)
class Face:
    origin: tuple = (0,1.679,0)
    width: float = .222  # half width
    height: float = .266
    depth: float = .409
    jaw: float = .79
    eye_separation: float = .212
    eye_y: float = -.050
    eye_width: float = .077
    eye_height: float = .069
    iris_scale: float = .72
    outer_eye_lift: float = .014
    eye_tilt: float = 0.
    eye_offsets: tuple = ((0.,0.),(0.,0.))
    gaze: tuple = (0.,0.)
    iris_rim: tuple = (.105,.16,.032)
    brow_visibility: bool = True
    nose_y: float = -.103
    nose_width: float = .036
    nose_length: float = .041
    nose_projection: float = .039
    mouth_width: float = .086
    mouth_y: float = -.161
    mouth_smile: float = .017
    mouth_open: float = 0.


@dataclass(frozen=True)
class Hand:
    wrist: tuple
    axis: tuple = (0.,1.,0.)
    across: tuple = (1.,0.,0.)
    palm_half_width: float = .037
    palm_length: float = .079
    finger_length: tuple = (.084,.092,.081,.068)
    finger_curl: tuple = (.15,.20,1.12,1.27)
    spread: float = .19
    thumb_side: int = -1


class Portrait:
    def __init__(self,design):
        self.d=design
        self.tags={}
        self.palette={}
        self.ramps={}

    def part(self,name,prism,tint,**finish):
        if name in self.tags:
            raise ValueError('PORTRAIT_DUPLICATE_PART')
        self.tags[name]=prism['id']
        self.palette[prism['id']]=tint
        prism['finish']=finish
        return prism

    def fit_front(self,document,features,measure):
        """Seat named guide curves on one or more named native solids.

        Input path X/Y stays attributable to the author; C++ ray spans supply
        actual depth. This is a front-plane fit, not arbitrary camera mapping.
        """
        entities={p['id']:p for p in document['entities']}
        changes=[]; evidence={}
        for name,surfaces,offset in features:
            prism=deepcopy(entities[self.tags[name]])
            ox,oy,oz=prism['origin']
            knots=prism['finish']['knots']
            if prism['depth']!=1 or prism['yawDegrees']!=0 or len(knots)>12:
                raise ValueError('PORTRAIT_FIT_LOCAL_FRAME')
            rays=[dict(op='ray',axis='z',at=[ox+k[0],oy+k[1]]) for k in knots]
            ends=[[] for _ in knots]
            for shape in surfaces:
                spans=measure(self.tags[shape],rays)
                if len(spans)!=len(rays):
                    raise ValueError('PORTRAIT_FIT_RESULT_SHAPE')
                for row,hit in zip(ends,spans):
                    if hit['status']=='MEASURED':
                        row.append((hit['spans'][-1][1],shape))
            if any(not e for e in ends):
                raise ValueError('PORTRAIT_FIT_MISSING_SURFACE:'+name)
            chosen=[max(e) for e in ends]
            delta=[]
            for k,(z,_) in zip(knots,chosen):
                aligned=z+offset-oz
                delta.append(aligned-k[2]);k[2]=aligned
            changes.append(dict(op='replace',prism=prism))
            evidence[name]=dict(surface_points=len(knots),max_depth_adjustment_m=max(map(abs,delta)),
                                source_surfaces=sorted({k for _,k in chosen}),offset_m=offset)
        return changes,evidence

    def volume(self,name,center,size,tint,*,contour=None,stations=None,steps=3,tilt=0.):
        x,y,z=center
        a,b,c=size
        nominal=.22 if min(a,b)>=.050 else .027
        ring=contour if contour is not None else ellipse(nominal,nominal,20 if nominal>.1 else 12)
        keys=stations if stations is not None else [[t,max(.05,a/nominal*s),max(.05,b/nominal*s),0,0]
                                                    for t,s in ROUND]
        if tilt:
            c0,s0=math.cos(tilt),math.sin(tilt)
            ring=[(c0*x-s0*y,s0*x+c0*y) for x,y in ring]
        c=max(.01001,c)
        smallest=min(b[0]-a[0] for a,b in zip(keys,keys[1:]))
        steps=min(steps,max(1,int((2*c*smallest)/.0005)))
        return self.part(name,self.d.profile(x,y,z-c,2*c,ring),tint,
                         mode='loft',steps=steps,stations=keys)

    def strand(self,name,points,radius,thickness,tint,tip=None,*,steps=4,roll=None,profile=None,guide=(0,0,1)):
        # Width and thickness curves are separate, independent of sample density.
        # The first position is the origin; remaining points are in that local frame.
        count=len(points)
        if isinstance(radius,(int,float)):
            radius=[radius]*count
        if isinstance(thickness,(int,float)):
            thickness=[thickness]*count
        if len(radius)!=count or len(thickness)!=count or (roll and len(roll)!=count):
            raise ValueError('PORTRAIT_SPINE_SHAPE')
        origin=points[0]
        rings=[[*(v-u for u,v in zip(origin,pt)),w/.10,h/.10,(roll or [0]*count)[i]]
               for i,(pt,w,h) in enumerate(zip(points,radius,thickness))]
        prism=self.part(name,self.d.profile(*origin,1,profile or ellipse(.1,.1,12)),tint,
                        mode='spine',steps=steps,guide=list(guide),knots=rings)
        if tip is not None:
            self.ramps[prism['id']]=dict(root=tint[:3],tip=tip,steps=steps,knots=count)
            self.palette[prism['id']]=(1.,1.,1.,*tint[3:])
        return prism

    def face(self,s: Face,skin,iris,pupil):
        x0,y0,z0=s.origin
        def pos(x,y,z):
            return x0+x,y0+y,z0+z
        # Move the width and the chin separately. Profile dimensions remain independent
        # of sampling; eye, nose, mouth and eyebrows are individually editable parts.
        contour=[(x*(s.jaw+(1-s.jaw)*max(0.,min(1.,(y+.182)/.15))),y)
                 for x,y in ellipse(s.width,s.height,28)]
        keys=[[0,.08,.10,0,.012],[.15,.66,.65,0,.010],[.34,.93,.94,0,.014],
              [.52,1.,1.,0,.012],[.70,1.,.97,0,0],[.81,.956,.881,0,-.012],
              [.90,.82,.75,0,-.030],[.96,.60,.55,0,-.054],[1,.056,.054,0,-.069]]
        head=self.volume('head.surface',pos(0,0,-.028),(.2,.2,s.depth/2),skin,contour=contour,stations=keys,steps=3)
        ink=(.036,.012,.027,0.,.73)
        for (sign,label),(dx,dy) in zip(((-1,'l'),(1,'r')),s.eye_offsets,strict=True):
            x=sign*s.eye_separation/2+dx
            y=s.eye_y+dy
            w,h=s.eye_width,s.eye_height
            inset=.117
            gx,gy=s.gaze
            tilt=sign*s.eye_tilt
            def at(a,b,c):
                return pos(x+sign*w*a,y+h*b+s.eye_tilt*w*a,c+s.outer_eye_lift*a)
            # An almond aperture must tilt the aperture geometry, not just the color or iris.
            def aperture(name,ex,ey,center,d,tint):
                if not tilt:
                    return self.volume(name,center,(ex,ey,d),tint)
                steps=3
                keys=[[t,max(sx*.5,.05),max(sx*.5,.05),0,0] for t,sx in ROUND]
                contour=[]
                for u,v in ellipse(ex*2,ey*2,20):
                    v*=.64+.36*(1-(u/(2*ex))**2)
                    contour.append((u,v))
                return self.volume(name,center,(ex,ey,d),tint,contour=contour,stations=keys,tilt=tilt,steps=steps)
            aperture(f'eye.{label}.outline',w*1.085,h*1.10,pos(x,y,inset+.012),.033,ink)
            aperture(f'eye.{label}.sclera',w,h,pos(x,y-.003,inset+.023),.036,(.96,.91,.76,0.,.32))
            r=min(w,h)*s.iris_scale
            self.volume(f'eye.{label}.iris_rim',pos(x+gx,y+gy-.003,inset+.051),(r*1.04,r*1.04,.016),(*s.iris_rim,0.,.46))
            self.volume(f'eye.{label}.iris',pos(x+gx,y+gy-.003,inset+.059),(r*.92,r*.92,.014),iris)
            self.volume(f'eye.{label}.pupil',pos(x+gx,y+gy-.003,inset+.071),(r*.39,r*.43,.008),pupil)
            self.volume(f'eye.{label}.spark',pos(x+gx-.016,y+gy+.022,inset+.075),(.011,.010,.004),(.98,.94,.87,0.,.25),steps=2)
            self.strand(f'eye.{label}.upper_lid',[at(-.95,.12,.145),at(-.50,.80,.148),
                        at(.10,1.02,.143),at(.69,.80,.125),at(1.06,.36,.107)],
                        [.005,.007,.010,.010,.003],[.004,.010,.012,.009,.003],ink,steps=3)
            if s.brow_visibility:
                self.strand(f'brow.{label}',[at(-.89,1.39,.129),at(-.23,1.67,.126),
                            at(.37,1.84,.111),at(.92,1.67,.075)],
                            [.004,.010,.011,.004],[.003,.008,.009,.004],ink,steps=3)
        ny=s.nose_y
        self.volume('nose.bridge',pos(0,ny+.034,.139),(.022,s.nose_length*1.38,.025),skin)
        self.volume('nose.tip',pos(0,ny,.147+s.nose_projection*.35),
                    (s.nose_width,s.nose_length*.52,s.nose_projection*.61),skin)
        for sign,label in ((-1,'l'),(1,'r')):
            self.volume(f'nose.{label}.nostril',pos(sign*s.nose_width*.51,ny-.011,.164),
                        (.006,.0035,.004),(.26,.074,.054,0.,.72),steps=2)
        w=s.mouth_width/2
        y=s.mouth_y
        mouth=[pos(-w,y+s.mouth_smile*.72,.139),pos(-w*.52,y+.001,.163),
               pos(w*.04,y-.005,.169),pos(w*.55,y+.002,.162),pos(w,y+s.mouth_smile,.136)]
        self.strand('mouth.seam',mouth,[.003,.005+s.mouth_open*.5,.004+s.mouth_open,.005+s.mouth_open*.5,.003],
                    .0044,(.183,.034,.047,0.,.64),steps=4)
        self.strand('mouth.lower_lip',[(x,y-.006,z+.001) for x,y,z in mouth[1:4]],
                    [.003,.006,.004],.004,(.71,.28,.22,0.,.60),steps=3)
        return head

    def hand(self,name,s: Hand,skin,*,pins=None,nails=None,legacy_diagnostic_pins=False):
        """Editable posed hand: four separately articulated fingers, thumb and palm."""
        def unit(v):
            length=math.hypot(*v)
            if not length>.0001 or not math.isfinite(length):
                raise ValueError('PORTRAIT_HAND_FRAME')
            return tuple(x/length for x in v)
        y=unit(s.axis)
        projection=sum(a*b for a,b in zip(s.across,y))
        x=unit(tuple(a-projection*b for a,b in zip(s.across,y)))
        z=(x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0])
        length=s.palm_length; w=s.palm_half_width
        if not (.024<=w<=.084 and .050<=length<=.15 and s.thumb_side in (-1,1)
                and len(s.finger_length)==len(s.finger_curl)==4 and
                all(.040<=q<=.16 for q in s.finger_length) and
                all(0<=q<=1.6 for q in s.finger_curl) and 0<=s.spread<=.7):
            raise ValueError('PORTRAIT_HAND_RANGE')
        def at(a,b,c):
            return tuple(base+i*a+j*b+k*c for base,i,j,k in zip(s.wrist,x,y,z))
        fingers=('index','middle','ring','little')
        if pins is not None and not legacy_diagnostic_pins:
            raise ValueError('PORTRAIT_HAND_UNCONSTRAINED_PINS_REJECTED')
        if pins is not None and (set(pins)!=set(fingers) or any(len(v)!=3 for v in pins.values())):
            raise ValueError('PORTRAIT_HAND_TIP_PINS')
        self.strand(name+'.palm',[at(0,-.014,0),at(0,0,0),at(0,length*.46,0),at(0,length*.88,.003),
                    at(0,length*1.02,.002)],[w*.46,w*.62,w*.92,w,w*.85],
                    [.011,.015,.019,.017,.010],skin,steps=4,guide=z)
        for i,(f,n,curl) in enumerate(zip(fingers,s.finger_length,s.finger_curl)):
            # Xi separates finger roots; curl acts about the local across axis.
            shift=(.62-i*.415)*s.thumb_side
            root_y=length*(.89-(.09 if i==3 else 0.))
            bend=(0,curl*.28,curl*.84,curl*1.75)
            route=[at(shift*w,root_y,-.003)]
            along=depth=0.
            for j,arc in enumerate((.34,.28,.22,.16)):
                along+=n*arc*math.cos(bend[j]); depth+=n*arc*math.sin(bend[j])
                route.append(at(shift*w*(1+s.spread*(j+1)/4),root_y+along,-.003+depth))
            if pins:
                target=pins[f]
                delta=[b-a for a,b in zip(route[-1],target)]
                if not .40*n<math.dist(route[0],target)<1.65*n:
                    raise ValueError('PORTRAIT_HAND_PIN_REACH:'+f)
                route=[tuple(v+offset*((j/4)**1.33) for v,offset in zip(p,delta)) for j,p in enumerate(route)]
            width=w*(.255-i*.017)
            self.strand(name+'.'+f,route,[width*.9,width,width*.87,width*.77,width*.39],
                        [width,width,width*.83,width*.77,width*.47],skin,steps=3,guide=z)
            if nails:
                # The nail follows the distal segment and sits on the same side
                # of the knuckle as the chosen hand frame, rather than floating.
                end=route[-1];prev=route[-2];segment=math.dist(prev,end)
                if segment<.010:
                    raise ValueError('PORTRAIT_HAND_DISTAL_SHORT:'+f)
                nail_path=[tuple(a+(b-a)*t+k*(width*lift) for a,b,k in zip(prev,end,z))
                           for t,lift in ((.04,.70),(.44,.67),(.81,.47))]
                self.strand(name+'.nail.'+f,nail_path,[.004,.006,.003],.003,nails,steps=2,guide=z)
        dx=s.thumb_side*w
        self.strand(name+'.thumb',[at(dx*.49,length*.29,.002),at(dx*.83,length*.46,.006),
                    at(dx*1.12,length*.64,.018),at(dx*.99,length*.86,.032),
                    at(dx*.73,length*.94,.040)],[w*.34,w*.38,w*.31,w*.25,w*.13],
                    [w*.38,w*.38,w*.31,w*.26,w*.16],skin,steps=3,guide=z)

    def bust(self,*,neck_size,shoulders,skin,garment,trim):
        w,h,c=shoulders
        self.volume('body.chest',(0,1.227,-.075),(w,h,c),garment)
        self.volume('body.neck',(0,1.399,-.029),neck_size,skin)
        self.volume('garment.collar',(0,1.379,.014),(.121,.107,.115),garment)
        self.strand('garment.collar_trim',[(-.125,1.414,.050),(-.083,1.469,.094),
            (0,1.473,.135),(.083,1.469,.094),(.125,1.414,.050)],
            [.009,.014,.014,.014,.009],[.007,.011,.013,.011,.007],trim)
        for sign,label in ((-1,'l'),(1,'r')):
            self.strand('garment.'+label+'.lapel',[(sign*.107,1.396,.115),
                (sign*.178,1.341,.127),(sign*.228,1.262,.104),(sign*.271,1.164,.076),
                (sign*.273,1.085,.056)],[.030,.045,.054,.063,.040],
                [.021,.026,.030,.031,.020],trim)
