"""Cold lowering of pinned shipped HLSL into the EXISTING typed stage SSA.

No HLSL interpreter,asset-name matching,host particle math or new runtime op.
Source hashes identify exact formulas;pin signatures independently validate
their bindings. Unknown source stays with the caller's fail-closed lowerer.
"""
import hashlib

_MUL='d5ec53b10dc18bf42eca3d53d55d164a14d5a4bedf539e67254c1a195c68b191'
_SCALE='8026c6169514e0776335190d68570190edb26db0fbae11d70bea8c0c75acc3fc'
_EULER='2cae5512b49e326532dde65612ea2e8fcbdcf118ce882d60df4a3648ba6828b4'
_XYZ='dac30d663d2617b86127db647e2817df7ce61721d217dc69a395a9574d526358'
_QUAT_MATRIX='729f6a5ef53095d22a280244ab1c602a603a255321c52541dc3146d04a5c20f7'
_TWO_AXES='2d6ff668800ff66856c32e3e756b9cfc1655fa70c5ce147110ff5bc852b93c32'
_AXIS_EULER='b1254966f758018ee71a878f91ea52c34b33bb36e7f8feb502e8834cb80ea573'
_PACK_INTEGER_FLOAT='c998a70eddd390a91b6aea6651a17d957e2b9264aecb7ebc3676b159a9041b4c'
_UNPACK_INTEGER_FLOAT='7649176b5eaa5b1e16c59981b1cb0d57d059a82aca5c8d831edacd4b1dfb158a'
_BEZIER_FRAME='d5acae0c0890835c4e996a116ec20e59c2a15c35a91615599ea1107e0c556ebc'
_CATMULL_FRAME='0e7de21fed18aa801136bb063f405909d6d06bc459dbff40ec9c01994d9982ef'
_DISTANCE_FIELD_CASTS=('8ccd9756fb71eada32d649595914e89d995b5ab8af6bfceb5f51ccaf6fe9a051',
    '93c3a55b0c2747ab5806c30379d53338857e86c1ff19330e4b5eca2c540f8a34')
_AXES=(
    'd6de748f0dc9a446c4045044f0a4b622aac6b308c8b303b29e64b13de69e0452',
    'b92b05a41d977b67cae18f0a1b06026984bf3feb2ade6c4db91eb83e00470c5f',
    '080db33f23d9a53c7885784627585740a1c7e0dd20bd5c5a43ae0096b3137175')


def lower_math_hlsl(node,inputs,outputs,selected,shape,input_register,emit,*,sim_target=None):
    """Return a register,or None for unrecognized source. emit takes explicit
    (opcode,kind,width,args,**metadata);all execution remains native/GPU."""
    source=(node.get('source_properties')or{}).get('CustomHlsl')
    if not isinstance(source,str):return None
    digest=hashlib.sha256(''.join(source.split()).encode()).hexdigest()
    if digest==_UNPACK_INTEGER_FLOAT:
        if len(inputs)!=1 or inputs[0]['name']!='N'or shape(inputs[0])!=('float',1)or len(outputs)!=1 \
                or outputs[0]['id']!=selected['id']or selected['name']!='Result'or shape(selected)!=('float',1):
            raise ValueError('SOURCE_UNPACK_INTEGER_FLOAT_TYPED_SIGNATURE')
        if sim_target=='ENiagaraSimTarget::CPUSim':return emit('CONST','float',1,(),values=[0.])
        if sim_target!='ENiagaraSimTarget::GPUComputeSim':raise ValueError('SOURCE_UNPACK_INTEGER_FLOAT_TARGET_REQUIRED')
        def op(name,*args,kind='int',**extra):return emit(name,kind,1,args,**extra)
        def const(value):return op('CONST',values=[value])
        def mask(value,bits):return op('Integer::BitAnd',value,const(bits))
        def right(value,n):return op('UINT_BITS_RSHIFT',value,const(n))
        word=op('BITCAST_FLOAT_TO_INT',input_register(inputs[0]))
        sign=mask(right(word,16),0x8000)
        exponent=op('Numeric::Add',op('Numeric::Subtract',mask(right(word,23),0xff),const(127)),const(15))
        exponent=op('Integer::BitLShift',exponent,const(10));mantissa=mask(right(word,13),0x3ff)
        bits=op('Integer::BitOr',op('Integer::BitOr',sign,exponent),mantissa)
        return op('UINT_BITS_TO_FLOAT',op('Numeric::Subtract',bits,const(1024)),kind='float')
    if digest in _DISTANCE_FIELD_CASTS:
        # These shipped functions explicitly initialize all outputs before
        # #if GPU_SIMULATION. CPU is a defined no-query path,not a fallback
        # invented for a missing GPU world-distance-field implementation.
        interface=[p for p in inputs if p['name']=='NiagaraDataInterfaceCollisionQuery']
        other=[p for p in inputs if p['name']!='NiagaraDataInterfaceCollisionQuery']
        expected={'Position':('float',3),'RayTraceDirection':('float',3),
            'NumberOfIterations':('int',1),'TraceWidth':('float',1),'MinStepSize':('float',1)}
        expected_out={'IntersectionLocation':('float',3),'Intersects':('bool',1),
            'FinalLocationFieldGradient':('float',3),'DistanceToSurface':('float',1)}
        if digest==_DISTANCE_FIELD_CASTS[1]:expected_out['SpawnedInSurface']=('bool',1)
        if len(interface)!=1 or interface[0]['type'].get('object')!='/Script/Niagara.NiagaraDataInterfaceCollisionQuery' \
                or len(other)!=len(expected)or {p['name']:shape(p)for p in other}!=expected \
                or len(outputs)!=len(expected_out)or {p['name']:shape(p)for p in outputs}!=expected_out \
                or selected['id']not in{p['id']for p in outputs}:
            raise ValueError('SOURCE_DISTANCE_FIELD_TYPED_SIGNATURE')
        if sim_target=='ENiagaraSimTarget::GPUComputeSim':raise ValueError('SOURCE_DISTANCE_FIELD_GPU_PROVIDER_REQUIRED')
        if sim_target!='ENiagaraSimTarget::CPUSim':raise ValueError('SOURCE_DISTANCE_FIELD_TARGET_REQUIRED')
        kind,width=shape(selected)
        return emit('CONST',kind,width,(),values=[False if kind=='bool'else 0.]*width)
    if digest not in (_MUL,_SCALE,_EULER,_XYZ,_QUAT_MATRIX,_TWO_AXES,_AXIS_EULER,_PACK_INTEGER_FLOAT,_BEZIER_FRAME,_CATMULL_FRAME,*_AXES):return None
    signature={p['name']:shape(p)for p in inputs}
    if len(signature)!=len(inputs)or (digest not in(_AXIS_EULER,_BEZIER_FRAME,_CATMULL_FRAME)and(len(outputs)!=1 or outputs[0]['id']!=selected['id'])):
        raise ValueError('SOURCE_MATH_KERNEL_PIN_IDENTITY')
    if digest in(_BEZIER_FRAME,_CATMULL_FRAME):
        required={'t':('float',1),**{n:('float',3)for n in(('p0','p1','p2','p3')if digest==_BEZIER_FRAME else('v0','v1','v2','v3'))}};result=('float',3)
        if len(outputs)!=4 or selected['id']not in{p['id']for p in outputs}or {p['name']:shape(p)for p in outputs}!={n:('float',3)for n in('Position','Tangent','Normal','Binormal')}:
            raise ValueError('SOURCE_BEZIER_OUTPUT_SIGNATURE')
    elif digest==_PACK_INTEGER_FLOAT:required={'N':('float',1)};result=('float',1)
    elif digest==_MUL:required={'A':('matrix',4),'B':('matrix',4)};result=('matrix',4)
    elif digest==_SCALE:required={'Scale':('float',3)};result=('matrix',4)
    elif digest in (_EULER,_XYZ):required={n:('float',1)for n in ('Pitch','Yaw','Roll')};result=('float',4)
    elif digest==_TWO_AXES:required={n:('float',3)for n in ('XAxis','YAxis')};result=('float',4)
    elif digest==_AXIS_EULER:
        required={'AxisAngle':('float',4)};result=('float',1)
        if len(outputs)!=3 or selected['id']not in{p['id']for p in outputs}or {p['name']:shape(p)for p in outputs}!={n:('float',1)for n in('Yaw','Pitch','Roll')}:
            raise ValueError('SOURCE_AXIS_EULER_OUTPUT_SIGNATURE')
    else:required={'Q':('float',4)};result=('matrix',4)if digest==_QUAT_MATRIX else('float',3)
    output_name=selected['name']if digest in(_AXIS_EULER,_BEZIER_FRAME,_CATMULL_FRAME)else'myOutputFloat'if digest==_PACK_INTEGER_FLOAT else'ret'if digest==_MUL else'OutMatrix'if digest==_SCALE else'RotationQuat'if digest in(_EULER,_XYZ)else'M'if digest==_QUAT_MATRIX else'Quat'if digest==_TWO_AXES else'Vector'
    if signature!=required or shape(selected)!=result or selected['name']!=output_name:
        raise ValueError('SOURCE_MATH_KERNEL_TYPED_SIGNATURE')
    class Registers(dict):
        def __missing__(self,name):
            value=input_register(next(p for p in inputs if p['name']==name));self[name]=value;return value
    registers=Registers()
    def op(name,*args,width=1,kind='float',**extra):return emit(name,kind,width,args,**extra)
    def const(value):return op('CONST',values=[value])
    def part(value,lane):return op('COMPONENT',value,component=lane)
    def add(a,b):return op('Numeric::Add',a,b)
    def sub(a,b):return op('Numeric::Subtract',a,b)
    def mul(a,b):return op('Numeric::Mul',a,b)
    def pack(values):return op('PACK',*values,width=len(values))
    def matrix(rows):return op('PACK',*rows,kind='matrix',width=4)
    if digest in(_BEZIER_FRAME,_CATMULL_FRAME):
        # Evaluate only the demanded output. Position remains valid even on
        # a degenerate curve whose normalized Frenet frame is undefined.
        def vector(name,*args):return op(name,*args,width=3)
        def va(a,b):return vector('Numeric::Add',a,b)
        def vs(a,b):return vector('Numeric::Subtract',a,b)
        def vm(a,b):return vector('Numeric::Mul',a,b)
        t=registers['t'];p0,p1,p2,p3=[registers[n]for n in(('p0','p1','p2','p3')if digest==_BEZIER_FRAME else('v0','v1','v2','v3'))]
        three=const(3.);two=const(2.);six=const(6.)
        if digest==_BEZIER_FRAME:
            c1=vs(va(vs(p3,vm(three,p2)),vm(three,p1)),p0)
            c2=va(vs(vm(three,p2),vm(six,p1)),vm(three,p0));c3=vs(vm(three,p1),vm(three,p0))
        else:
            # Preserve the shipped expression EXACTLY,including +1.5*v2
            # in m4. Do not silently substitute a textbook Catmull-Rom basis.
            half=const(.5);factor=vm(const(-.5),p0)
            c1=va(va(va(factor,vm(const(1.5),p1)),vm(const(1.5),p2)),vm(half,p3))
            c2=va(va(va(p0,vm(const(-2.5),p1)),vm(two,p2)),vm(const(-.5),p3))
            c3=va(factor,vm(half,p2));p0=p1
        t2=mul(t,t)
        if selected['name']=='Position':
            return va(vm(va(vm(va(vm(c1,t),c2),t),c3),t),p0)if digest==_CATMULL_FRAME else va(va(va(vm(c1,mul(t2,t)),vm(c2,t2)),vm(c3,t)),p0)
        first=vm(vm(vm(three,c1),t),t)if digest==_CATMULL_FRAME else vm(vm(three,c1),t2)
        velocity=va(va(first,vm(vm(two,c2),t)),c3)
        if selected['name']=='Tangent':return vector('Numeric::Normalize',velocity)
        acceleration=va(vm(vm(six,c1),t),vm(two,c2))
        # HLSL's multiply/divide are left associative. Do not rewrite this
        # as velocity*(dotVA/dotVV): overflow and rounding domains differ.
        projection=vector('Numeric::Div',vm(velocity,op('Numeric::Dot',velocity,acceleration)),
            op('Numeric::Dot',velocity,velocity))
        normal=vector('Numeric::Normalize',vs(acceleration,projection))
        if selected['name']=='Normal':return normal
        return vector('Vector3::Cross',vector('Numeric::Normalize',velocity),normal)
    if digest==_PACK_INTEGER_FLOAT:
        # Exact saved HLSL, including its non-IEEE-half zero/exponent cases.
        # Numerical float->uint conversion precedes the bit recipe. No host
        # evaluation and no texture/asset-name special case enters runtime.
        def integer(v):return op('CONST',kind='int',values=[v])
        def bits(name,*args):return op(name,*args,kind='int')
        def mask(v,m):return bits('Integer::BitAnd',v,integer(m))
        def shift(v,n):return bits('Integer::BitLShift',v,integer(n))
        word=bits('FLOAT_TO_UINT_BITS',registers['N'])
        sign=shift(mask(word,0x8000),16)
        mant=shift(mask(word,0x3ff),13)
        exponent=mask(bits('UINT_BITS_RSHIFT',word,integer(10)),0x1f)
        empty=op('Numeric::CmpEQ',mask(word,0x7fff),integer(0),kind='bool')
        exponent=bits('SELECT',empty,integer(0),exponent)
        exponent=bits('Numeric::Add',bits('Numeric::Subtract',exponent,integer(15)),integer(127))
        packed=bits('Integer::BitOr',bits('Integer::BitOr',sign,shift(exponent,23)),mant)
        return op('BITCAST_INT_TO_FLOAT',packed)
    if digest==_MUL:return op('Matrix::MatrixMultiply',registers['A'],registers['B'],kind='matrix',width=4)
    zero=const(0.);one=const(1.)
    if digest==_AXIS_EULER:
        original=registers['AxisAngle'];scale=op('Numeric::Div',const(180.),const(3.141592653589793))
        # Source normalizes the FOUR-dimensional input then assigns only xyz;
        # Roll still reads ORIGINAL w. Never replace this with normalize(xyz).
        if selected['name']=='Roll':return mul(part(original,3),scale)
        normalized=op('Numeric::Normalize',original,width=4)
        x,y,z=[part(normalized,i)for i in range(3)]
        if selected['name']=='Pitch':
            horizontal=op('SQRT',add(mul(x,x),mul(y,y)))
            return mul(op('Numeric::ArcTangent2(Radians)',z,horizontal),scale)
        both=op('Boolean::LogicAnd',op('Numeric::CmpEQ',x,zero,kind='bool'),
            op('Numeric::CmpEQ',y,zero,kind='bool'),kind='bool')
        # Source's explicit0/0 yaw branch is defined. Avoid an eager undefined
        # atan2 intermediate before SELECT/native numeric guards.
        safe_x=op('SELECT',both,one,x)
        yaw=mul(op('Numeric::ArcTangent2(Radians)',y,safe_x),scale)
        return op('SELECT',both,zero,yaw)
    if digest==_SCALE:
        s=registers['Scale']
        return matrix([pack([part(s,0),zero,zero,zero]),pack([zero,part(s,1),zero,zero]),
            pack([zero,zero,part(s,2),zero]),pack([zero,zero,zero,one])])
    if digest in (_EULER,_XYZ):
        factor=const(3.1415927)
        if digest==_EULER:factor=op('Numeric::Div',op('Numeric::Div',factor,const(180.)),const(2.))
        # Keep source evaluation order/signs;not a generic convention-changing
        # Euler library. XYZ source uses pi,degree source uses pi/180/2.
        angles=[mul(registers[n],factor)for n in ('Pitch','Yaw','Roll')]
        sp,sy,sr=[op('SIN',v)for v in angles];cp,cy,cr=[op('COS',v)for v in angles]
        a= sub(mul(mul(cr,sp),sy),mul(mul(sr,cp),cy))
        b= sub(mul(mul(op('NEGATE',cr),sp),cy),mul(mul(sr,cp),sy))
        c= sub(mul(mul(cr,cp),sy),mul(mul(sr,sp),cy))
        d= add(mul(mul(cr,cp),cy),mul(mul(sr,sp),sy))
        return pack([a,b,c,d])
    if digest==_TWO_AXES:
        x,y=registers['XAxis'],registers['YAxis'];z=op('Vector3::Cross',x,y,width=3)
        trace=add(add(add(one,part(x,0)),part(y,1)),part(z,2))
        w=op('Numeric::Div',op('SQRT',trace),const(2.));rw=op('RCP',mul(const(4.),w))
        return pack([mul(sub(part(z,1),part(y,2)),rw),mul(sub(part(x,2),part(z,0)),rw),
            mul(sub(part(y,0),part(x,1)),rw),op('NEGATE',w)])
    q=registers['Q'];parts={};doubles={};products={}
    def component(axis):
        if axis not in parts:parts[axis]=part(q,'xyzw'.index(axis))
        return parts[axis]
    def product(name):
        if name not in products:
            a,b=name
            if b not in doubles:doubles[b]=add(component(b),component(b))
            products[name]=mul(component(a),doubles[b])
        return products[name]
    # Do not generate unused rows/products for one selected axis. Dead
    # expressions could overflow and trigger the native per-node guard even
    # when the source's actually used expression remains finite.
    def row(axis):
        p=product
        if axis==0:return [sub(one,add(p('yy'),p('zz'))),add(p('xy'),p('wz')),sub(p('xz'),p('wy'))]
        if axis==1:return [sub(p('xy'),p('wz')),sub(one,add(p('xx'),p('zz'))),add(p('yz'),p('wx'))]
        return [add(p('xz'),p('wy')),sub(p('yz'),p('wx')),sub(one,add(p('xx'),p('yy')))]
    if digest in _AXES:return pack(row(_AXES.index(digest)))
    # Source Matrix rows are carried by GLSL columns,matching existing PACK,
    # COMPONENT and Matrix:: lowering. Do not silently transpose a second time.
    return matrix([pack(row(i)+[zero])for i in range(3)]+[pack([zero,zero,zero,one])])


def lower_math_native(node,inputs,outputs,selected,shape,input_register,emit,*,sim_target):
    """Pinned UE5.1.1 NiagaraFunctionLibrary.cpp937-1021 GPU fast path.

    This is the shipped HLSL branch algorithm,not FQuat(matrix) or a guessed
    generic converter. NiagaraCommon.h431-434 defaults both flags tofalse.
    """
    from .contracts import _decoded_values
    signature=_decoded_values((node.get('source_properties')or{}).get('Signature',{}))
    if signature.get('Name')!='FastMatrixToQuaternion':return None
    if sim_target not in('ENiagaraSimTarget::GPUComputeSim','ENiagaraSimTarget::CPUSim'):
        raise ValueError('SOURCE_NATIVE_MATRIX_QUAT_TARGET_REQUIRED')
    if signature.get('OwnerName')!='FastPathLibrary'or signature.get('bMemberFunction',False)is not False \
            or signature.get('bRequiresContext',False)is not False or len(inputs)!=1 or len(outputs)!=1 \
            or inputs[0]['name']!='Mat'or selected['name']!='Quat'or outputs[0]['id']!=selected['id'] \
            or shape(inputs[0])!=('matrix',4)or shape(selected)!=('float',4):
        raise ValueError('SOURCE_NATIVE_MATRIX_QUAT_SIGNATURE')
    def op(name,*args,width=1,kind='float',**extra):return emit(name,kind,width,args,**extra)
    def const(v):return op('CONST',values=[v])
    zero=const(0.);one=const(1.);half=const(.5);m=input_register(inputs[0]);rows={};lanes={}
    def part(i,j):
        if i not in rows:rows[i]=op('COMPONENT',m,width=4,component=i)
        if(i,j)not in lanes:lanes[i,j]=op('COMPONENT',rows[i],component=j)
        return lanes[i,j]
    def add(a,b):return op('Numeric::Add',a,b)
    def sub(a,b):return op('Numeric::Subtract',a,b)
    def mul(a,b):return op('Numeric::Mul',a,b)
    def gt(a,b):return op('Numeric::CmpGT',a,b,kind='bool')
    def both(a,b):return op('Boolean::LogicAnd',a,b,kind='bool')
    def negate(a):return op('Boolean::LogicNot',a,kind='bool')
    trace=add(add(part(0,0),part(1,1)),part(2,2));positive=gt(trace,zero)
    xdominant=both(gt(part(0,0),part(1,1)),gt(part(0,0),part(2,2)))
    ydominant=gt(part(1,1),part(2,2));negative=negate(positive)
    active=[positive,both(negative,xdominant),both(both(negative,negate(xdominant)),ydominant),
        both(both(negative,negate(xdominant)),negate(ydominant))]
    if sim_target=='ENiagaraSimTarget::CPUSim':
        # Same pinned file1032-1084:Exec chooses first diagonal on ties,
        # whereas the GPU HLSL chain chooses its final Z arm. Preserve source
        # algorithm choice,not an assumed CPU/GPU equivalence. Execution still
        # uses target float32 SSA;this is not source CPU bit/FP64 parity.
        prefer_y=gt(part(1,1),part(0,0))
        best=op('SELECT',prefer_y,part(1,1),part(0,0));prefer_z=gt(part(2,2),best)
        active=[positive,both(both(negative,negate(prefer_y)),negate(prefer_z)),
            both(both(negative,prefer_y),negate(prefer_z)),both(negative,prefer_z)]
    def choose(values):
        value=values[3]
        for branch in(2,1,0):value=op('SELECT',active[branch],values[branch],value)
        return value
    # Select OPERANDS before arithmetic. SSA evaluates every instruction,so
    # four eager rsqrt/cross-sum arms would fault on unused invalid domains.
    # One selected source branch needs only one rsqrt/reciprocal pair.
    d=[part(i,i)for i in range(3)]
    first=choose([trace,d[0],d[1],d[2]])
    second=choose([zero,d[1],d[2],d[0]])
    third=choose([zero,d[2],d[0],d[1]])
    radical=add(sub(sub(first,second),third),one)
    inv=op('RSQRT',radical);scale=mul(half,inv);major=mul(half,op('RCP',inv))
    # Source x/y/z/w numerators in trace/X/Y/Z arms. None denotes the
    # dominant quaternion component,which reads major rather than a sum.
    terms=[([(1,2),None,(1,0),(2,0)],[(2,1),None,(0,1),(0,2)],1),
        ([(2,0),(0,1),None,(2,1)],[(0,2),(1,0),None,(1,2)],2),
        ([(0,1),(0,2),(1,2),None],[(1,0),(2,0),(2,1),None],3),
        ([None,(1,2),(2,0),(0,1)],[None,(2,1),(0,2),(1,0)],0)]
    q=[]
    for component,(left,right,major_branch)in enumerate(terms):
        a=choose([zero if item is None else part(*item)for item in left])
        b=choose([zero if item is None else part(*item)for item in right])
        # xyz subtract only in trace arm;w subtracts in every non-major arm.
        b=op('NEGATE',b)if component==3 else op('SELECT',positive,op('NEGATE',b),b)
        value=mul(add(a,b),scale)
        q.append(op('SELECT',active[major_branch],major,value))
    return op('PACK',*q,width=4)


def lower_matrix_convert(node,inputs,outputs,selected,shape,input_register,emit):
    """Exactly the saved member connections;never inferred struct order or
    missing-row identity/zero defaults. Only matrix-related paths handled here."""
    if not any(p.get('type',{}).get('object')=='/Script/Niagara.NiagaraMatrix'for p in (*inputs,*outputs)):return None
    from .module_eval import _guid_fields
    connections=(node.get('source_properties')or{}).get('Connections')
    items=connections.get('items')if isinstance(connections,dict)else None
    if not isinstance(items,list)or not items or connections.get('count')!=len(items):
        raise ValueError('SOURCE_MATRIX_CONVERT_CONNECTIONS')
    sources={p['id']:p for p in inputs};targets={p['id']:p for p in outputs};assigned={}
    def append(op,kind,width,args=(),**extra):return emit(op,kind,width,args,**extra)
    def path(raw):
        if not isinstance(raw,dict)or not isinstance(raw.get('items'),list)or raw.get('count')!=len(raw['items']):
            raise ValueError('SOURCE_MATRIX_CONVERT_PATH_SCHEMA')
        return tuple(raw['items'])
    def lanes(pin,member):
        kind,width=shape(pin)
        if kind=='matrix':
            if not member:return tuple(range(16))
            if len(member)not in(1,2)or member[0]not in('Row0','Row1','Row2','Row3'):
                raise ValueError('SOURCE_MATRIX_CONVERT_ROW_PATH')
            start=int(member[0][-1])*4
            if len(member)==1:return tuple(range(start,start+4))
            if member[1]not in('X','Y','Z','W'):raise ValueError('SOURCE_MATRIX_CONVERT_LANE_PATH')
            return(start+'XYZW'.index(member[1]),)
        if not member:return tuple(range(width))
        axes='RGBA'if pin['type'].get('object')=='/Script/CoreUObject.LinearColor'else'XYZW'
        if width==1 and member==('Value',):return(0,)
        if len(member)!=1 or member[0]not in axes[:width]:raise ValueError('SOURCE_MATRIX_CONVERT_VECTOR_PATH')
        return(axes.index(member[0]),)
    def scalar(register,pin,lane):
        kind,width=shape(pin)
        if kind=='matrix':
            register=append('COMPONENT','float',4,[register],component=lane//4)
            return append('COMPONENT','float',1,[register],component=lane%4)
        return register if width==1 else append('COMPONENT',kind,1,[register],component=lane)
    for item in items:
        fields=_guid_fields(item);source=sources.get(fields.get('SourcePinId'));target=targets.get(fields.get('DestinationPinId'))
        if source is None or target is None:raise ValueError('SOURCE_MATRIX_CONVERT_PIN_IDENTITY')
        if target['id']!=selected['id']:continue
        a=lanes(source,path(fields.get('SourcePath')));b=lanes(target,path(fields.get('DestinationPath')))
        source_kind=shape(source)[0];target_kind=shape(target)[0]
        if len(a)!=len(b)or('float'if source_kind=='matrix'else source_kind)!=('float'if target_kind=='matrix'else target_kind):
            raise ValueError('SOURCE_MATRIX_CONVERT_TYPE_OR_WIDTH')
        r=input_register(source)
        for src,dst in zip(a,b):
            if dst in assigned:raise ValueError('SOURCE_MATRIX_CONVERT_DUPLICATE_MEMBER')
            assigned[dst]=scalar(r,source,src)
    kind,width=shape(selected);count=16 if kind=='matrix'else width
    if set(assigned)!=set(range(count)):raise ValueError('SOURCE_MATRIX_CONVERT_INCOMPLETE_MEMBERS')
    if kind=='matrix':
        rows=[append('PACK','float',4,[assigned[i*4+j]for j in range(4)])for i in range(4)]
        return append('PACK','matrix',4,rows)
    return assigned[0]if width==1 else append('PACK',kind,width,[assigned[i]for i in range(width)])
