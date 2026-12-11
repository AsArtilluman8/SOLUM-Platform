"""Cold Anvil authoring: length-constrained planar finger chains in a palm frame.

Produces proposed spine controls, not triangles, a rig, or a contact claim.
Anvil still admits all shape edits through the existing native transaction.
"""
import math


def dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))


def add(a,b):
    return tuple(x+y for x,y in zip(a,b,strict=True))


def mul(a,s):
    return tuple(x*s for x in a)


def sub(a,b):
    return add(a,mul(b,-1.))


def unit(v):
    length=math.hypot(*v)
    if length<1.e-8:
        raise ValueError('ANVIL_GRIP_DEGENERATE_FRAME')
    return mul(v,1./length)


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def palm_rotation(forward,normal,degrees):
    """Fixed reference-frame axes: across, forward, then palm-normal."""
    f=unit(forward)
    n=unit(sub(normal,mul(f,dot(f,normal))))
    axes=(cross(f,n),f,n)
    angles=[(math.cos(a),math.sin(a)) for a in map(math.radians,degrees)]
    def rotate(v):
        for axis,(c,s) in zip(axes,angles,strict=True):
            v=add(add(mul(v,c),mul(cross(axis,v),s)),mul(axis,dot(axis,v)*(1.-c)))
        return tuple(v)
    return rotate


def solve(root,forward,normal,lengths,target,*,relative=(0.,.16,.48,1.),
          joint_caps=(30.,55.,65.),spread_cap=28.,base_limits=(-28.,65.),tolerance=.001):
    """Fit radius by monotone curl, then fit base orientation; never stretch links."""
    if any(len(v)!=3 or not all(math.isfinite(x) for x in v) for v in (root,forward,normal,target)):
        raise ValueError('ANVIL_GRIP_INPUT_VECTOR')
    if (len(lengths)!=4 or len(relative)!=4 or len(joint_caps)!=3 or
            not all(.005<=v<=.25 for v in lengths) or relative[0]!=0 or relative[-1]!=1 or
            not all(a<b for a,b in zip(relative,relative[1:])) or
            not all(0<=v<=120 for v in joint_caps) or not 0<=spread_cap<=60 or
            len(base_limits)!=2 or not -85<=base_limits[0]<=base_limits[1]<=85 or
            not .00005<=tolerance<=.010):
        raise ValueError('ANVIL_GRIP_CONTRACT_RANGE')
    f=unit(forward); g=unit(sub(normal,mul(f,dot(f,normal))))
    d=sub(target,root); t=dot(d,g)
    w=sub(d,mul(g,t)); along=dot(w,f)
    sideways=sub(w,mul(f,along))
    lateral=math.hypot(*sideways)
    requested=math.atan2(lateral,along) if math.hypot(along,lateral)>1.e-9 else 0.
    spread=min(requested,math.radians(spread_cap)) if lateral>1.e-8 else 0.
    if lateral>1.e-8:
        f=add(mul(f,math.cos(spread)),mul(sideways,math.sin(spread)/lateral))
    t_forward=dot(d,f)
    desired=math.hypot(t_forward,t)
    total=sum(lengths)
    # Within <pi total bend, all pairwise link direction dot products
    # decrease monotonically. Endpoint length can be solved by bisection.
    cap=math.radians(min(160.,*(a/(y-x) for a,x,y in zip(joint_caps,relative,relative[1:]))))
    def end(c):
        return tuple(sum(s*l for s,l in zip(values,lengths,strict=True)) for values in
                     (tuple(math.cos(c*q) for q in relative),tuple(math.sin(c*q) for q in relative)))
    lower=math.hypot(*end(cap));lo,hi=0.,cap
    for _ in range(36):
        middle=(lo+hi)/2
        if math.hypot(*end(middle))>desired: lo=middle
        else: hi=middle
    curl=(lo+hi)/2
    nominal=end(curl)
    base=math.atan2(t,t_forward)-math.atan2(nominal[1],nominal[0])
    base=min(math.radians(base_limits[1]),max(math.radians(base_limits[0]),base))
    route=[tuple(root)]
    for ratio,length in zip(relative,lengths,strict=True):
        a=base+ratio*curl
        route.append(add(route[-1],add(mul(f,length*math.cos(a)),mul(g,length*math.sin(a)))))
    residual=math.dist(route[-1],target)
    code='TARGET_REACHED' if residual<=tolerance else 'BEYOND_FULL_EXTENSION' if math.dist(root,target)>total+tolerance else 'JOINT_OR_SPREAD_LIMIT'
    return dict(points=route,endpoint_residual_m=residual,max_reach_m=total,min_plane_reach_m=lower,
                root_to_target_m=math.dist(root,target),base_flex_deg=math.degrees(base),spread_deg=math.degrees(spread),
                turn_deg=[math.degrees(curl*(b-a)) for a,b in zip(relative,relative[1:])],reason=code,
                max_segment_error_m=max(abs(math.dist(a,b)-l) for a,b,l in zip(route,route[1:],lengths)))


def wrist_fit(chains,forward,normal,max_shift,*,tolerance=.001):
    """Bounded common translation search. Search failure isn't a proof of impossibility."""
    if not 1<=len(chains)<=5 or len(max_shift)!=3 or not all(0<=v<=.08 for v in max_shift):
        raise ValueError('ANVIL_GRIP_WRIST_SEARCH_BOUNDS')
    def evaluate(shift):
        s={name:solve(add(c['root'],shift),forward,normal,c['lengths'],c['target'],tolerance=tolerance)
           for name,c in chains.items()}
        errors=[v['endpoint_residual_m'] for v in s.values()]; move=math.hypot(*shift)
        if max(errors)<=tolerance:
            return (0,move,max(errors)),s
        return (1,max(errors)+.25*sum(errors)/len(errors),move),s
    zero=(0.,0.,0.)
    best,data=evaluate(zero);base=data;shift=zero
    factors=(0.,-.5,.5,-1.,1.)
    for div in (1.,4.,16.,64.):
        start=shift
        for a in factors:
            for b in factors:
                for c in factors:
                    pick=tuple(x+f*d/div for x,f,d in zip(start,(a,b,c),max_shift))
                    if any(abs(x)>d+1.e-12 for x,d in zip(pick,max_shift)):
                        continue
                    score,value=evaluate(pick)
                    if score<best:
                        best,data,shift=score,value,pick
    return dict(before=base,proposed=data,wrist_shift_m=shift,applied=False,
                reason='PROPOSAL_WITHIN_ENDPOINT_TOLERANCE' if best[0]==0 else 'WRIST_SEARCH_RESIDUAL_REMAINS')


def palm_fit(chains,forward,normal,max_shift,pivot,max_rotation,*,tolerance=.001):
    """Optimize one rigid wrist frame; all knuckle roots follow the same rotation."""
    if (len(max_rotation)!=3 or not all(0<=v<=45. for v in max_rotation) or
            len(pivot)!=3 or not all(math.isfinite(v) for v in pivot)):
        raise ValueError('ANVIL_GRIP_PALM_SEARCH_BOUNDS')
    fixed=wrist_fit(chains,forward,normal,max_shift,tolerance=tolerance)
    reach_bounds=(*max_shift,*max_rotation)
    active=tuple(i for i,b in enumerate(reach_bounds) if b>0.)
    zero=(0.,)*3
    cache={}

    def evaluate(state):
        if state not in cache:
            shift=state[:3]
            rotate=palm_rotation(forward,normal,state[3:])
            f,n=rotate(forward),rotate(normal)
            wrist=add(pivot,shift)
            hits={name:solve(add(wrist,rotate(sub(c['root'],pivot))),f,n,c['lengths'],c['target'],
                             tolerance=tolerance) for name,c in chains.items()}
            errors=tuple(h['endpoint_residual_m'] for h in hits.values())
            worst=max(errors)
            effort=sum((state[i]/reach_bounds[i])**2 for i in active)
            score=(0,effort,worst) if worst<=tolerance else (1,worst+.25*sum(errors)/len(errors),effort)
            cache[state]=(score,hits)
        return cache[state]

    state=(*fixed['wrist_shift_m'],*zero)
    best,hits=evaluate(state)
    for scale in (.5,.25,.125,.0625,.03125):
        for _ in range(2):
            start=state
            # Include coupled translation/rotation moves; either alone can worsen reach.
            directions=([(i,) for i in active]+
                        [(i,j) for i in active if i<3 for j in active if j>=3])
            for coords in directions:
                for signs in ((1.,),(-1.,)) if len(coords)==1 else ((1.,1.),(1.,-1.),(-1.,1.),(-1.,-1.)):
                    proposal=list(start)
                    for i,d in zip(coords,signs,strict=True):
                        limit=reach_bounds[i]
                        proposal[i]=max(-limit,min(limit,start[i]+d*scale*limit))
                    trial=tuple(proposal)
                    score,data=evaluate(trial)
                    if score<best:
                        best,hits,state=score,data,trial
            if state==start:
                break
    rotate=palm_rotation(forward,normal,state[3:])
    return dict(before=fixed['before'],fixed_orientation=fixed['proposed'],proposed=hits,applied=False,
                wrist_shift_m=state[:3],wrist_rotation_deg=state[3:],pivot=add(pivot,state[:3]),
                palm_forward=rotate(forward),palm_normal=rotate(normal),pose_evaluations=len(cache),
                reason='PROPOSAL_WITHIN_ENDPOINT_TOLERANCE' if best[0]==0 else 'PALM_SEARCH_RESIDUAL_REMAINS')


def call(tool,args):
    dry=args.get('dry_run',True)
    outcome=dict(tool=tool,dry_run=dry,ok=False,errors=[],result=None)
    if dry:
        return dict(outcome,ok=True,result=dict(executed=False,applied=False))
    def vector(v,limit):
        return isinstance(v,list) and len(v)==3 and all(type(x) in (int,float) and abs(x)<=limit for x in v)
    try:
        chains=args['chains'];forward=args['forward'];normal=args['normal'];shift=args['max_wrist_shift_m']
        t=args['tolerance_m']
        if (not all(vector(v,1.) for v in (forward,normal,shift)) or not isinstance(chains,list) or
                not 1<=len(chains)<=5 or type(t) not in (int,float) or not .00005<=t<=.010):
            raise ValueError('ANVIL_GRIP_TOOL_INPUT')
        inputs={}
        for c in chains:
            if (not isinstance(c,dict) or set(c)!={'id','root','lengths','target'} or
                    not isinstance(c['id'],str) or not 1<=len(c['id'])<=32 or c['id'] in inputs or
                    not all(vector(c[k],1000.) for k in ('root','target')) or not isinstance(c['lengths'],list) or
                    len(c['lengths'])!=4 or not all(type(x) in (int,float) and .005<=x<=.25 for x in c['lengths'])):
                raise ValueError('ANVIL_GRIP_CHAIN_INPUT')
            inputs[c['id']]=c
        rotation=args.get('max_wrist_rotation_deg');pivot=args.get('wrist_pivot')
        if ('max_wrist_rotation_deg' in args or 'wrist_pivot' in args):
            if not vector(rotation,45.) or not vector(pivot,1000.):
                raise ValueError('ANVIL_GRIP_PALM_SEARCH_BOUNDS')
            result=palm_fit(inputs,forward,normal,shift,pivot,rotation,tolerance=t)
            scope='BOUNDED_RIGID_POSE_SEARCH_NOT_A_GLOBAL_OPTIMUM'
        else:
            result=wrist_fit(inputs,forward,normal,shift,tolerance=t)
            scope='BOUNDED_TRANSLATION_ONLY_NOT_A_GLOBAL_OPTIMUM'
        result['warnings']=[scope,'ENDPOINT_FIT_IS_NOT_SURFACE_CONTACT_OR_SKINNING']
        return dict(outcome,ok=True,result=result)
    except (ValueError,TypeError,OverflowError) as exc:
        reason=str(exc) if str(exc).startswith('ANVIL_GRIP_') else 'ANVIL_GRIP_INVALID_INPUT'
        return dict(outcome,errors=[reason],result=dict(receipt=dict(OWNER='ANVIL_GRIP_AUTHORING',
            REASON_CODE=reason,INPUT_STATE='CONSTRAINED_CHAIN_PARAMETERS',EXPECTED='BOUNDED_PROPOSAL',
            ACTUAL='NOT_EVALUATED',ACTION_TAKEN='KEEP_DOCUMENT')))
