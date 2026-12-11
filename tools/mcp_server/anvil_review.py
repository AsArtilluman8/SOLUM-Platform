"""Read-only silhouette evidence from C++-cooked meshes and explicit reference masks."""
import base64
import binascii
import math
import struct
import zlib

if __package__:
    from . import anvil_tools
else:
    import anvil_tools


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def number(x, lo, hi):
    return type(x) in (int,float) and lo<=x<=hi


def projection(camera):
    require(set(camera)=={'yaw','elevation','distance','fov_y','target','aspect'},'ANVIL_REVIEW_CAMERA_FIELDS')
    require(all(number(camera[k],a,b) for k,a,b in [('yaw',-360,360),('elevation',-85,85),
                ('distance',.05,5000),('fov_y',10,110),('aspect',.25,4)]) and
                isinstance(camera['target'],list) and len(camera['target'])==3 and
                all(number(v,-200000,200000) for v in camera['target']), 'ANVIL_REVIEW_CAMERA_RANGE')
    y,e=math.radians(camera['yaw']),math.radians(camera['elevation'])
    c,s=math.cos(y),math.sin(y); ce,se=math.cos(e),math.sin(e)
    forward=(s*ce,se,c*ce); right=(c,0,-s); up=(-s*se,ce,-c*se)
    eye=[x+camera['distance']*d for x,d in zip(camera['target'],forward)]
    focal=.5/math.tan(math.radians(camera['fov_y'])/2)
    def project(point):
        v=[x-e for x,e in zip(point,eye,strict=True)]
        depth=-sum(x*d for x,d in zip(v,forward))
        require(depth>=.025,'ANVIL_REVIEW_NEAR_PLANE_UNSUPPORTED')
        u=sum(x*d for x,d in zip(v,right))*focal/(depth*camera['aspect'])
        w=sum(x*d for x,d in zip(v,up))*focal/depth
        return .5+u,.5-w
    return project


def paint(mask, poly, width, height, value):
    """Even-odd scan conversion at pixel centers, including clipped triangles."""
    vs=[(x*width,y*height) for x,y in poly]
    edges=list(zip(vs,vs[1:]+vs[:1]))
    lo=max(0,math.ceil(min(y for _,y in vs)-.5))
    hi=min(height,math.ceil(max(y for _,y in vs)-.5))
    for row in range(lo,hi):
        y=row+.5
        xs=sorted(a[0]+(b[0]-a[0])*(y-a[1])/(b[1]-a[1]) for a,b in edges if (a[1]>y)!=(b[1]>y))
        for a,b in zip(xs[::2],xs[1::2],strict=True):
            start=max(0,math.ceil(a-.5));end=min(width,math.ceil(b-.5))
            if end>start:
                offset=row*width
                mask[offset+start:offset+end]=value*(end-start)


def png(model,reference,width,height):
    colors=bytes((20,28,37,82,190,220,255,127,75,207,217,222))
    packed=bytearray()
    for y in range(height):
        packed.append(0)
        for m,r in zip(model[y*width:(y+1)*width],reference[y*width:(y+1)*width]):
            i=3*(m+2*r);packed.extend(colors[i:i+3])
    def chunk(kind,data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',binascii.crc32(kind+data)&0xffffffff)
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+
            chunk(b'IDAT',zlib.compress(packed))+chunk(b'IEND',b''))


def fit_frame(pairs, fit_ids, check_ids, extent, limit):
    """Least-squares orientation-preserving 2D similarity, with separate holdouts."""
    w,h=extent
    fit=[pairs[i] for i in fit_ids]
    means=[tuple(sum(p[k][axis] for p in fit)/len(fit) for axis in range(2)) for k in range(2)]
    x,y=means
    center=lambda p,o: (p[0]-o[0],p[1]-o[1])
    src=[center(a,x) for a,_ in fit]; dst=[center(b,y) for _,b in fit]
    for points in (src,dst):
        xx=sum(a*a for a,b in points); yy=sum(b*b for a,b in points); xy=sum(a*b for a,b in points)
        require(xx+yy>=64 and (xx*yy-xy*xy)>.001*(xx+yy)**2,'ANVIL_REVIEW_CALIBRATION_DEGENERATE')
    den=sum(a*a+b*b for a,b in src)
    u=sum(a*c+b*d for (a,b),(c,d) in zip(src,dst))/den
    v=sum(a*d-b*c for (a,b),(c,d) in zip(src,dst))/den
    scale=math.hypot(u,v); roll=math.degrees(math.atan2(v,u))
    require(.5<=scale<=2 and abs(roll)<=25,'ANVIL_REVIEW_CALIBRATION_OUT_OF_RANGE')
    ox=y[0]-u*x[0]+v*x[1]; oy=y[1]-v*x[0]-u*x[1]
    def pixel(p): return u*p[0]-v*p[1]+ox,v*p[0]+u*p[1]+oy
    out={}
    for role,ids in [('fit',fit_ids),('holdout',check_ids)]:
        for i in ids:
            p,q=pairs[i];a,b=pixel(p)
            out[i]=dict(role=role,delta_px=[round(a-q[0],4),round(b-q[1],4)],error_height=math.hypot(a-q[0],b-q[1])/h)
    fit_rms=math.sqrt(sum(out[i]['error_height']**2 for i in fit_ids)/len(fit_ids))
    check_max=max(out[i]['error_height'] for i in check_ids)
    r=dict(kind='IMAGE_PLANE_SIMILARITY_NOT_3D_CAMERA_SOLVE', scale=scale, roll_degrees=roll,
           translation_px=[ox,oy],fit_rms_height=fit_rms,holdout_max_height=check_max,limit_height=limit,
           status='WITHIN_DECLARED_RESIDUAL' if max(fit_rms,check_max)<=limit else 'HIGH_RESIDUAL_DIAGNOSTIC_ONLY',
           landmarks=out)
    def normalized(p):
        a,b=pixel((p[0]*w,p[1]*h)); return a/w,b/h
    return normalized,r


def calibrate(document,camera,spec):
    require(isinstance(spec,dict) and set(spec)=={'landmarks','fit_ids','check_ids','max_error_height'},
            'ANVIL_REVIEW_CALIBRATION_FIELDS')
    marks=spec['landmarks']; fit,check=spec['fit_ids'],spec['check_ids']; limit=spec['max_error_height']
    require(isinstance(marks,list) and 4<=len(marks)<=12 and number(limit,.002,.20),
            'ANVIL_REVIEW_CALIBRATION_BUDGET')
    require(all(isinstance(x,list) and all(isinstance(v,str) and 1<=len(v)<=40 for v in x) for x in (fit,check)) and
            3<=len(fit)<=8 and 1<=len(check)<=8 and len(set(fit+check))==len(fit)+len(check)==len(marks),
            'ANVIL_REVIEW_CALIBRATION_ROLES')
    w,h=512.,512./camera['aspect']
    converted=[]
    for m in marks:
        require(isinstance(m,dict) and set(m)=={'id','entity','selector','pixel'} and isinstance(m['id'],str) and
                isinstance(m['pixel'],list) and len(m['pixel'])==2 and all(number(v,0,1) for v in m['pixel']),
                'ANVIL_REVIEW_CALIBRATION_LANDMARK')
        converted.append(dict(m,pixel=[m['pixel'][0]*w,m['pixel'][1]*h]))
    require({m['id'] for m in converted}==set(fit+check),'ANVIL_REVIEW_CALIBRATION_LANDMARK_SET')
    cam={k:v for k,v in camera.items() if k!='aspect'}
    result=anvil_tools.call('anvil.compare_view',dict(document=document,camera=dict(cam,width=w,height=h),
                           landmarks=converted,anchors=fit[:2],dry_run=False))
    require(result['ok'],result['errors'][0] if result['errors'] else 'ANVIL_REVIEW_NATIVE_LANDMARKS')
    image={m['id']:m['pixel'] for m in converted}
    pairs={r['id']:(r['modelPixel'],image[r['id']]) for r in result['result']['comparison']['landmarks']}
    return fit_frame(pairs,fit,check,(w,h),limit)


def compare(geometry,camera,reference,align=None):
    project=projection(camera)
    require(set(reference)-{'calibration'}=={'include','exclude','regions'},'ANVIL_REVIEW_REFERENCE_FIELDS')
    width,height=256,round(256/camera['aspect'])
    if height>256:
        width,height=round(256*camera['aspect']),256
    mask=bytearray(width*height);model=bytearray(width*height)
    for field,value in [('include',b'\x01'),('exclude',b'\x00')]:
        polygons=reference[field]
        require(isinstance(polygons,list) and (1 if field=='include' else 0)<=len(polygons)<=12,
                'ANVIL_REVIEW_POLYGON_BUDGET')
        for poly in polygons:
            require(isinstance(poly,list) and 3<=len(poly)<=192 and all(isinstance(p,list) and len(p)==2 and
                    all(number(x,0,1) for x in p) for p in poly),'ANVIL_REVIEW_REFERENCE_POLYGON')
            paint(mask,poly,width,height,value)
    require(sum(mask)>0,'ANVIL_REVIEW_EMPTY_REFERENCE')
    total=0;clipped=0;rows=0
    for o in geometry['objects']:
        pts=[project(v) for v in o['points']]
        if align:
            pts=[align(p) for p in pts]
        clipped+=sum(not(0<=x<=1 and 0<=y<=1) for x,y in pts)
        for a,b,c,_ in o['triangles']:
            ys=(pts[a][1],pts[b][1],pts[c][1])
            rows+=max(0, min(height,math.ceil(max(ys)*height)) - max(0,math.floor(min(ys)*height)))
            require(rows<=1_500_000,'ANVIL_REVIEW_RASTER_BUDGET')
            paint(model,[pts[a],pts[b],pts[c]],width,height,b'\x01');total+=1
    def counts(start_x,start_y,end_x,end_y):
        overlap=model_only=ref_only=0
        for y in range(start_y,end_y):
            a=y*width+start_x;b=y*width+end_x
            for m,r in zip(model[a:b],mask[a:b]):
                overlap+=m&r;model_only+=m&(1-r);ref_only+=r&(1-m)
        union=overlap+model_only+ref_only
        return dict(iou=round(overlap/union,6) if union else None,
                    shared_pixels=overlap,extra_model_pixels=model_only,missing_model_pixels=ref_only)
    regions=reference['regions']
    require(isinstance(regions,list) and len(regions)<=16,'ANVIL_REVIEW_REGION_BUDGET')
    details={}
    for r in regions:
        require(isinstance(r,dict) and set(r)=={'id','box'} and isinstance(r['id'],str) and
                1<=len(r['id'])<=48 and r['id'] not in details and isinstance(r['box'],list) and
                len(r['box'])==4 and all(number(x,0,1) for x in r['box']), 'ANVIL_REVIEW_REGION')
        a,b,c,d=r['box'];require(c>a and d>b,'ANVIL_REVIEW_REGION_BOUNDS')
        details[r['id']]=counts(math.floor(a*width),math.floor(b*height),math.ceil(c*width),math.ceil(d*height))
    overlay=png(model,mask,width,height)
    return dict(metrics=counts(0,0,width,height),regions=details,extent=[width,height],revision=geometry['revision'],
           triangles=total,offscreen_vertices=clipped,kind='PROJECTED_GEOMETRY_VS_ANNOTATED_MASK',
           warnings=['NOT_ARTISTIC_OR_DEVICE_ACCEPTANCE','ALPHA_AND_OCCLUSION_LAYERS_NOT_MODELED'],
           legend={'blue':'extra model','orange':'missing model','light_gray':'overlap','dark':'empty'},
           overlay_png_base64=base64.b64encode(overlay).decode('ascii'))


def spine_evidence(document,geometry,targets):
    """Report turn angles and lengths from the centers of actual cooked rings."""
    require(isinstance(targets,list) and 1<=len(targets)<=12,'ANVIL_REVIEW_SPINE_TARGET_BUDGET')
    source={o['id']:o for o in document['entities']}; baked={o['id']:o for o in geometry['objects']}
    result={}
    def direction(a,b):
        d=tuple(y-x for x,y in zip(a,b,strict=True));length=math.hypot(*d)
        require(length>1.e-9,'ANVIL_REVIEW_SPINE_CONSECUTIVE_CENTERS')
        return tuple(x/length for x in d),length
    def angles(centers):
        axes,lengths=zip(*(direction(a,b) for a,b in zip(centers,centers[1:])),strict=True)
        return [math.degrees(math.acos(max(-1.,min(1.,sum(x*y for x,y in zip(a,b,strict=True))))))
                for a,b in zip(axes,axes[1:])],list(lengths)
    for item in targets:
        require(isinstance(item,dict) and set(item)=={'id','entity'} and isinstance(item['id'],str) and
                isinstance(item['entity'],str) and 1<=len(item['id'])<=48 and item['id'] not in result,
                'ANVIL_REVIEW_SPINE_TARGET')
        key=item['entity'];require(key in source and key in baked,'BLOCKOUT_TARGET_MISSING')
        o=source[key]; f=o.get('finish',{})
        require(f.get('mode')=='spine' and 'polar' not in o,'ANVIL_REVIEW_NON_SPINE_OR_PATTERN')
        steps=f['steps']; k=len(f['knots']); columns=len(o['ring']);points=baked[key]['points']
        require(len(points)==columns*(1+(k-1)*steps),'ANVIL_REVIEW_SPINE_RING_LAYOUT')
        rings=[tuple(sum(p[i] for p in points[j:j+columns])/columns for i in range(3))
               for j in range(0,len(points),columns)]
        dense,dl=angles(rings); joints,lengths=angles(rings[::steps]); direct=math.dist(rings[0],rings[-1])
        result[item['id']]=dict(entity=key,joint_turn_degrees=joints,joint_span_m=lengths,
            cooked_arclength_m=sum(dl),cooked_peak_sample_turn_deg=max(dense,default=0),
            direct_endpoint_span_m=direct,ring_centerline_m=rings[::steps])
    return dict(revision=geometry['revision'],measurements=result,kind='COOKED_SPINE_RING_CENTERS',
           warnings=['NOT_JOINT_AXES_OR_SKIN_DEFORMATION','CONTACT_REQUIRES_INDEPENDENT_SURFACE_TEST'])


def call(tool,args):
    dry=args.get('dry_run',True)
    if dry:
        return dict(tool=tool,ok=True,dry_run=True,errors=[],result={'executed':False,'document_written':False})
    try:
        alignment=None; calibration=None
        if tool=='anvil.review.silhouette':
            projection(args['camera']) # Validate before native work.
            if 'calibration' in args['reference']:
                alignment,calibration=calibrate(args['document'],args['camera'],args['reference']['calibration'])
        native=anvil_tools.call('anvil.inspect',dict(document=args['document'],dry_run=False))
        require(native['ok'],native['errors'][0] if native['errors'] else 'ANVIL_REVIEW_NATIVE_INSPECT')
        if tool=='anvil.review.spine':
            result=spine_evidence(args['document'],native['result']['geometry'],args['targets'])
            return dict(tool=tool,ok=True,dry_run=False,errors=[],result=result)
        result=compare(native['result']['geometry'],args['camera'],args['reference'],alignment)
        result['calibration']=calibration
        if calibration and calibration['status']=='HIGH_RESIDUAL_DIAGNOSTIC_ONLY':
            result['warnings'].append('CALIBRATION_HOLDOUT_OR_FIT_HIGH_RESIDUAL')
        return dict(tool=tool,ok=True,dry_run=False,errors=[],result=result)
    except (ValueError,TypeError,OverflowError) as e:
        reason=str(e) if isinstance(e,ValueError) and str(e).replace('_','').isalnum() else 'ANVIL_REVIEW_INVALID_INPUT'
        return dict(tool=tool,ok=False,dry_run=False,errors=[reason],result={'receipt':dict(
            OWNER='ANVIL_REFERENCE_REVIEW',REASON_CODE=reason,INPUT_STATE=tool,
            EXPECTED='NATIVE_GEOMETRY_MEASUREMENTS',ACTUAL='NOT_MEASURED',ACTION_TAKEN='KEEP_DOCUMENT')})
