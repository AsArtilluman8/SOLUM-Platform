"""Cold procedural mesh resources; no named-effect/runtime renderer branches."""
import argparse
import bisect
import hashlib
import json
import math
from pathlib import Path
import struct


def _width_profile(points, width, radius):
    """Normalized distance -> dimensionless width, no implicit sorting/clamping."""
    if points is None:
        return None
    if not isinstance(points, (list, tuple)) or not 2 <= len(points) <= 32:
        raise ValueError('MESH_WIDTH_PROFILE_POINT_BUDGET')
    result = []
    for point in points:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError('MESH_WIDTH_PROFILE_PAIR')
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in point):
            raise ValueError('MESH_WIDTH_PROFILE_NONFINITE')
        x, y = point
        if not 0 <= x <= 1 or not 0 <= y <= 4 or width * y >= radius:
            raise ValueError('MESH_WIDTH_PROFILE_RANGE')
        if result and x <= result[-1][0]:
            raise ValueError('MESH_WIDTH_PROFILE_ORDER')
        result.append((x, y))
    if result[0][0] != 0 or result[-1][0] != 1:
        raise ValueError('MESH_WIDTH_PROFILE_ENDPOINTS')
    if not any(y > 0 for _, y in result):
        raise ValueError('MESH_WIDTH_PROFILE_EMPTY')
    return result


def arc_ribbon(*,radius=1,width=.25,sweep=2.5,lift=.2,twist=.8,segments=48,pitch=0,width_profile=None):
    """Metre-based mesh; pitch rotates the whole authored arc about local +X.

    This is baked resource authoring, not a new runtime orientation convention.
    Position and normal receive the same rigid rotation; UV/winding are retained.
    Optional width_profile is a bounded piecewise-linear normalized-distance
    curve. Zero-width tips omit degenerate faces, not substitute a hidden epsilon.
    """
    values=(radius,width,sweep,lift,twist,pitch)
    if any(type(v)not in (int,float) or not math.isfinite(v) for v in values):raise ValueError('MESH_SHAPE_NONFINITE')
    if not(.01<=radius<=100 and .001<=width<radius and .01<=sweep<=2*math.pi and abs(lift)<=radius and abs(twist)<=2*math.pi and abs(pitch)<=2*math.pi):
        raise ValueError('MESH_SHAPE_RANGE')
    if type(segments)is not int or not 2<=segments<=128:raise ValueError('MESH_SHAPE_SEGMENT_BUDGET')
    profile = _width_profile(width_profile, width, radius)
    profile_x = [point[0] for point in profile] if profile else []
    vertices=[];indices=[];zero_rows=set()
    cp,sp=math.cos(pitch),math.sin(pitch)
    def rotate(v):return (v[0],cp*v[1]-sp*v[2],sp*v[1]+cp*v[2])
    for step in range(segments+1):
        t=step/segments;angle=(t-.5)*sweep;roll=(t-.5)*twist
        center=(radius*math.sin(angle),lift*math.sin(math.pi*t),-radius*math.cos(angle))
        across=(math.sin(angle)*math.cos(roll),math.sin(roll),-math.cos(angle)*math.cos(roll))
        tangent=(radius*math.cos(angle)*sweep,lift*math.pi*math.cos(math.pi*t),radius*math.sin(angle)*sweep)
        normal=(tangent[1]*across[2]-tangent[2]*across[1],tangent[2]*across[0]-tangent[0]*across[2],tangent[0]*across[1]-tangent[1]*across[0])
        length=math.sqrt(sum(v*v for v in normal));normal=tuple(v/length for v in normal)
        factor = 1
        if profile:
            right = min(len(profile)-1, max(1, bisect.bisect_right(profile_x, t)))
            x0, y0 = profile[right-1];x1, y1 = profile[right]
            factor = y0 + (y1-y0) * ((t-x0)/(x1-x0))
        if factor == 0:zero_rows.add(step)
        for side in (0,1):
            position=tuple(c+a*(side-.5)*width*factor for c,a in zip(center,across))
            vertices.extend((*rotate(position),t,float(side),*rotate(normal)))
    packed_vertices=struct.pack('<'+str(len(vertices))+'f',*vertices)
    rounded=struct.unpack('<'+str(len(vertices))+'f',packed_vertices)
    for step in range(segments):
        a=step*2
        for triangle in ((a,a+2,a+1),(a+1,a+2,a+3)):
            p,q,r=[rounded[i*8:i*8+3] for i in triangle]
            u=[q[j]-p[j] for j in range(3)];v=[r[j]-p[j] for j in range(3)]
            cross=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
            if sum(c*c for c in cross)<1e-20:
                if not any(i//2 in zero_rows for i in triangle):
                    raise ValueError('MESH_GEOMETRY_FLOAT32_COLLAPSE')
                continue
            indices.extend(triangle)
    if not indices:raise ValueError('MESH_WIDTH_PROFILE_UNRESOLVED_AT_SEGMENT_RESOLUTION')
    count=len(vertices)//8
    # Existing verified SVXMESH2; metre-based SOLUM_Y_UP declared by registrar.
    payload=b'SVXMESH2'+struct.pack('<4I',2,count,len(indices),8)
    payload+=packed_vertices+struct.pack('<'+str(len(indices))+'H',*indices)
    return payload,dict(vertices=count,indices=len(indices),basis='SOLUM_Y_UP',shape='ARC_RIBBON',
        parameters=dict(radius=radius,width=width,sweep=sweep,lift=lift,twist=twist,segments=segments,pitch=pitch,width_profile=profile),
        sha256=hashlib.sha256(payload).hexdigest(),runtime_status='PREPARED_NOT_EXECUTED')


def revolved_shell(*,radius=1,height=1.5,segments=48,axial_segments=16,
                   profile=None,twist=0):
    """Reusable Y-up open surface of revolution; UV=(circumference,height).

    Profile pairs are normalized height/radius factors, not a named effect.
    Profile breakpoints become exact mesh rows. Twist rotates successive rings,
    baking a helical UV seam. This is a mesh asset, NOT a simulated fluid volume.
    Radius-zero poles omit only degenerate faces; no hidden thickness epsilon.
    """
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (radius,height,twist)):
        raise ValueError('MESH_SHELL_NONFINITE')
    if not .01<=radius<=100 or not .01<=height<=100 or abs(twist)>2*math.pi:
        raise ValueError('MESH_SHELL_RANGE')
    if type(segments)is not int or not 3<=segments<=128 or type(axial_segments)is not int or not 1<=axial_segments<=64:
        raise ValueError('MESH_SHELL_SEGMENT_BUDGET')
    raw=[[0,1],[1,1]] if profile is None else profile
    if not isinstance(raw,(list,tuple)) or not 2<=len(raw)<=32:
        raise ValueError('MESH_SHELL_PROFILE_BUDGET')
    shape=[]
    for pair in raw:
        if not isinstance(pair,(list,tuple)) or len(pair)!=2 or any(type(v)not in(int,float) or not math.isfinite(v) for v in pair):
            raise ValueError('MESH_SHELL_PROFILE_PAIR')
        t,r=pair
        if not 0<=t<=1 or not 0<=r<=4 or shape and t<=shape[-1][0]:
            raise ValueError('MESH_SHELL_PROFILE_RANGE_OR_ORDER')
        shape.append((t,r))
    if shape[0][0]!=0 or shape[-1][0]!=1 or not any(r>0 for _,r in shape):
        raise ValueError('MESH_SHELL_PROFILE_ENDPOINTS_OR_EMPTY')
    times=sorted(set([i/axial_segments for i in range(axial_segments+1)]+[t for t,_ in shape]))
    if abs(twist)*max(b-a for a,b in zip(times,times[1:]))>math.pi/2:
        raise ValueError('MESH_SHELL_UNRESOLVED_TWIST_OR_PROFILE')
    row_size=segments+1
    if (len(times)-1)*segments*6>49152:
        raise ValueError('MESH_SHELL_INDEX_BUDGET')
    knots=[t for t,_ in shape];vertices=[];poles=set()
    for row,t in enumerate(times):
        right=min(len(shape)-1,max(1,bisect.bisect_right(knots,t)))
        t0,r0=shape[right-1];t1,r1=shape[right]
        factor=r0+(r1-r0)*((t-t0)/(t1-t0))
        delta_y=height*(t1-t0)
        if delta_y<=0:raise ValueError('MESH_SHELL_FLOAT32_COLLAPSE')
        slope=radius*(r1-r0)/delta_y
        # Smooth normals at profile corners, without rounding actual geometry.
        if t==t0 and right>1:
            ta,ra=shape[right-2]
            delta_y=height*(t0-ta)
            if delta_y<=0:raise ValueError('MESH_SHELL_FLOAT32_COLLAPSE')
            slope=slope*.5+(radius*(r0-ra)/delta_y)*.5
        if not math.isfinite(slope):raise ValueError('MESH_SHELL_PROFILE_SLOPE_NONFINITE')
        normal_length=math.hypot(1,slope)
        if factor==0:poles.add(row)
        for step in range(row_size):
            u=step/segments
            angle=(0 if step==segments else 2*math.pi*u)+twist*t
            cs,sn=math.cos(angle),math.sin(angle)
            vertices.extend((radius*factor*cs,height*t,radius*factor*sn,u,t,
                             cs/normal_length,-slope/normal_length,sn/normal_length))
    packed=struct.pack('<'+str(len(vertices))+'f',*vertices)
    rounded=struct.unpack('<'+str(len(vertices))+'f',packed);indices=[]
    for row in range(len(times)-1):
        for step in range(segments):
            a=row*row_size+step;b=a+row_size
            for triangle in ((a,b,a+1),(a+1,b,b+1)):
                p,q,r=[rounded[i*8:i*8+3] for i in triangle]
                x=[q[j]-p[j] for j in range(3)];y=[r[j]-p[j] for j in range(3)]
                cross=(x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0])
                if sum(c*c for c in cross)<1e-20:
                    if not any(i//row_size in poles for i in triangle):
                        raise ValueError('MESH_SHELL_FLOAT32_COLLAPSE')
                    continue
                normal=rounded[triangle[0]*8+5:triangle[0]*8+8]
                if sum(a*b for a,b in zip(cross,normal))<=0:
                    raise ValueError('MESH_SHELL_UNRESOLVED_TWIST_OR_PROFILE')
                indices.extend(triangle)
    if not indices:raise ValueError('MESH_SHELL_EMPTY_GEOMETRY')
    count=len(vertices)//8
    payload=b'SVXMESH2'+struct.pack('<4I',2,count,len(indices),8)+packed
    payload+=struct.pack('<'+str(len(indices))+'H',*indices)
    return payload,dict(vertices=count,indices=len(indices),basis='SOLUM_Y_UP',shape='REVOLVED_SHELL',
        parameters=dict(radius=radius,height=height,segments=segments,axial_segments=axial_segments,
                        profile=shape,twist=twist),sha256=hashlib.sha256(payload).hexdigest(),
        runtime_status='PREPARED_NOT_EXECUTED')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path)
    for name,default in [('radius',1),('width',None),('sweep',None),('lift',None),('twist',None),('pitch',None)]:parser.add_argument('--'+name,type=float,default=default)
    parser.add_argument('--segments',type=int,default=48)
    parser.add_argument('--width-profile',help='JSON normalized-distance/width-factor pairs; 2..32 points')
    parser.add_argument('--shape',choices=('arc','shell'),default='arc')
    parser.add_argument('--height',type=float)
    parser.add_argument('--axial-segments',type=int)
    parser.add_argument('--radius-profile',help='Shell normalized-height/radius pairs;2..32points')
    args=parser.parse_args()
    if args.width_profile and len(args.width_profile)>4096:parser.error('Width profile byte budget')
    if args.radius_profile and len(args.radius_profile)>4096:parser.error('Radius profile byte budget')
    if args.shape=='shell':
        if args.width_profile or any(getattr(args,k)is not None for k in ('width','sweep','lift','pitch')):
            parser.error('Shell does not accept arc-only inputs')
        profile=json.loads(args.radius_profile) if args.radius_profile else None
        payload,receipt=revolved_shell(radius=args.radius,height=1.5 if args.height is None else args.height,segments=args.segments,
            axial_segments=16 if args.axial_segments is None else args.axial_segments,profile=profile,
            twist=0 if args.twist is None else args.twist)
    else:
        if args.radius_profile or args.height is not None or args.axial_segments is not None:
            parser.error('Arc does not accept shell-only inputs')
        profile=json.loads(args.width_profile) if args.width_profile else None
        defaults=dict(radius=1,width=.25,sweep=2.5,lift=.2,twist=.8,segments=48,pitch=0)
        payload,receipt=arc_ribbon(**{name:default if getattr(args,name)is None else getattr(args,name)
            for name,default in defaults.items()},width_profile=profile)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('xb') as out:out.write(payload)
    print(json.dumps(receipt))


if __name__=='__main__':main()
