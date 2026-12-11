"""Typed residual -> Vulkan compute source, not a scheduler or renderer.

UE 5.1.1 bd14f12b: NiagaraEmitterInstanceShader.usf219-242/314-339
and NiagaraDataInterfaceCurveTemplate.ush10-56 own RNG/LUT semantics.
The caller must provide validated current/initial input snapshots and the
source invocation's thread/tick/delta. Compiling does not admit GPU execution.
"""
import hashlib
import json
import math
import re
import struct

SOURCE_REVISION = 'bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'

# Same typed compiler/native storage. These new authored-profile operations
# use pinned UE5.1.1 builtin formulas,not an assertion that the legacy imported
# residual lowerer already provides all source type/domain requirements.
AUTHORED_MATH_BUILTINS = frozenset((
    'Integer::BitAnd','Integer::BitOr','Integer::BitXOr','Integer::BitNot',
    'Integer::BitLShift','Integer::BitRShift',
    'Boolean::LogicAnd','Boolean::LogicOr','Boolean::LogicNot',
    'Boolean::LogicEq','Boolean::LogicNEq',
    'Numeric::Min','Numeric::Max','Numeric::Clamp','Numeric::Sign','Numeric::Step',
    'Numeric::Ceil','Numeric::Trunc','Numeric::Frac'))


def _float(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('GPU_LITERAL_NONFINITE_OR_UNTYPED')
    try:
        rounded = struct.unpack('<f', struct.pack('<f', value))[0]
    except (OverflowError, struct.error) as error:
        raise ValueError('GPU_LITERAL_FLOAT_RANGE') from error
    if not math.isfinite(rounded):
        raise ValueError('GPU_LITERAL_FLOAT_RANGE')
    return f'uintBitsToFloat(0x{struct.unpack("<I", struct.pack("<f", rounded))[0]:08x}u)'


def _type(kind, width):
    if kind not in ('float', 'int', 'bool') or type(width) is not int or not 1 <= width <= 4:
        raise ValueError('GPU_REGISTER_TYPE_UNSUPPORTED')
    return kind if width == 1 else {'float': 'vec', 'int': 'ivec', 'bool': 'bvec'}[kind] + str(width)


def compile_gpu_particle_program(program, native_curves, *, source_revision, field_layout=None,
                                 previous_snapshots=None, birth_zero_fields=None, initial_snapshots=None,
                                 source_unique_id=False, source_spawn_schedule=False, capture_birth_initial=False):
    """Compile only the already source-selected GPU residual, fail closed.

    ABI: immutable current/initial vec4 records, separate output vec4 records.
    Stable sorted field layout is explicit in the returned manifest, NOT Java
    enum ordinals. Dynamic matrices use source UE row-vector centimetres.
    Birth interpolation is the dispatcher's duty; this shader does not infer it.
    """
    if source_revision != SOURCE_REVISION:
        raise ValueError('GPU_SOURCE_VERSION_UNPROVEN')
    if program.get('sim_target') != 'ENiagaraSimTarget::GPUComputeSim':
        raise ValueError('GPU_PROGRAM_SOURCE_TARGET_REQUIRED')
    if not re.fullmatch('[0-9a-f]{64}', program.get('source_sha256', '')):
        raise ValueError('GPU_PROGRAM_SOURCE_IDENTITY_REQUIRED')
    return _compile_particle_kernel(program,native_curves,source_revision=source_revision,
        field_layout=field_layout,previous_snapshots=previous_snapshots,birth_zero_fields=birth_zero_fields,
        initial_snapshots=initial_snapshots,source_unique_id=source_unique_id,source_spawn_schedule=source_spawn_schedule,
        capture_birth_initial=capture_birth_initial)


def _compile_particle_kernel(program,native_curves,*,source_revision=None,field_layout=None,
                             previous_snapshots=None,birth_zero_fields=None,initial_snapshots=None,
                             source_unique_id=False,source_spawn_schedule=False,authored=False,capture_birth_initial=False):
    # Shared typed arithmetic/lanes,not another interpreter. Only the public
    # source entry above may certify UE authority;the authored entry below owns
    # its own origin,units,stages and numeric-fault contract.
    code = program.get('instructions', [])
    if not 1 <= len(code) <= 512 or not program.get('fields'):
        raise ValueError('GPU_PROGRAM_BUDGET_OR_OUTPUT_REQUIRED')
    # All fields have one packed vec4 lane, with declared type/width. Unknown
    # fields are never silently initialized, and input validation is mandatory.
    shapes = {}
    required = {'current': set(), 'initial': set()}

    def field(name, kind, width):
        _type(kind, width)
        if not isinstance(name, str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_.]*', name):
            raise ValueError('GPU_FIELD_NAME_INVALID')
        shape = (kind, width)
        if name in shapes and shapes[name] != shape:
            raise ValueError('GPU_FIELD_TYPE_CONFLICT:' + name)
        shapes[name] = shape

    for index, instruction in enumerate(code):
        _type(instruction['kind'], instruction['width'])
        args = instruction.get('args', [])
        if any(type(a) is not int or not 0 <= a < index for a in args):
            raise ValueError('GPU_OPERAND_ORDER_INVALID')
        if instruction['op'] in ('CURRENT_PARTICLE_FIELD', 'INITIAL_PARTICLE_FIELD'):
            name = instruction['source_field']
            field(name, instruction['kind'], instruction['width'])
            required['initial' if instruction['op'].startswith('INITIAL') else 'current'].add(name)
    for name, output in program['fields'].items():
        if type(output) is not int or not 0 <= output < len(code):
            raise ValueError('GPU_OUTPUT_REGISTER_INVALID')
        field(name, code[output]['kind'], code[output]['width'])
    if field_layout is not None:
        for name, shape in field_layout.items():
            field(name, *shape)
    birth_zero_fields = birth_zero_fields or {}
    for name,shape in birth_zero_fields.items():field(name,*shape)
    previous_snapshots = previous_snapshots or {}
    initial_snapshots = initial_snapshots or {}
    if source_unique_id:field('Particles.UniqueID','int',1)
    stage = program.get('source_identity', '').rsplit('.', 1)[-1]
    if capture_birth_initial and (authored or stage != 'SpawnScript' or not source_spawn_schedule):
        raise ValueError('GPU_BIRTH_CAPTURE_SOURCE_SPAWN_SCHEDULE_REQUIRED')
    if previous_snapshots and stage not in ('SpawnScript', 'UpdateScript'):
        raise ValueError('GPU_PREVIOUS_SOURCE_STAGE_REQUIRED')
    for destination, source in previous_snapshots.items():
        if not destination.startswith('Particles.Previous.') or not source.startswith('Particles.') or source not in shapes:
            raise ValueError('GPU_PREVIOUS_SOURCE_FIELD_UNAVAILABLE:' + destination)
        field(destination, *shapes[source])
    for destination,source in initial_snapshots.items():
        if not destination.startswith('Particles.Initial.') or source not in shapes:
            raise ValueError('GPU_INITIAL_SOURCE_FIELD_UNAVAILABLE:'+destination)
        field(destination,*shapes[source])
    names = sorted(shapes)
    offsets = {name: index for index, name in enumerate(names)}
    if len(names) > 256:
        raise ValueError('GPU_FIELD_LAYOUT_BUDGET')
    prologue = ['#version 450', 'layout(local_size_x=64) in;',
        'layout(set=0,binding=0,std430) readonly buffer Current {vec4 currentData[];};',
        'layout(set=0,binding=1,std430) '+('' if (authored and stage=='INITIALIZE') or capture_birth_initial else 'readonly ')+
            'buffer Initial {vec4 initialData[];};',
        'layout(set=0,binding=2,std430) '+('' if capture_birth_initial else 'writeonly ')+
            'buffer Output {vec4 outputData[];};',
        'layout(set=0,binding=3,std140) uniform Invocation {',
        'uvec4 dispatch; vec4 positionDelta; vec4 ownerRows[16];'+
        ('uvec4 spawnHeader;uvec4 spawnEnds[2];vec4 spawnGroups[8];vec4 previousOwner;' if source_spawn_schedule else '')+'} inputData;',
        # Source rand4 packs (Seed4,Seed1,Seed2,Seed3); uint wrap is the same
        # int32 bit arithmetic, including negative counters and upper24bits.
        'vec4 sourceRand4(uint thread,uint tick,uint counter) {',
        'uvec4 v=uvec4(counter,thread,tick,thread)*1664525u+1013904223u;',
        'v.x+=v.y*v.w;v.y+=v.z*v.x;v.z+=v.x*v.y;v.w+=v.y*v.z;',
        'v.x+=v.y*v.w;v.y+=v.z*v.x;v.z+=v.x*v.y;v.w+=v.y*v.z;',
        'return vec4(v>>8u)/16777216.0;}',
    ]
    if authored:prologue.append('layout(set=0,binding=4,std430) buffer Health {uint faultMask;} health;')
    curve_receivers = {}
    resources = native_curves['lookup_resources']
    for binding in native_curves['bindings']:
        receiver = binding['receiver']
        lookup = resources[binding['lookup_ref']]
        if receiver in curve_receivers and curve_receivers[receiver] != lookup:
            raise ValueError('GPU_CURVE_RECEIVER_CONFLICT')
        curve_receivers[receiver] = lookup
    curves_used = {}
    lines = ['void main(){uint particle=gl_GlobalInvocationID.x;',
        'if(particle>=inputData.dispatch.x)return;',
        f'uint base=particle*{len(names)}u;',
        'uint randomCounter=0xffffffffu;',
        # Preserve unmodified typed fields in a SEPARATE output allocation.
        f'for(uint i=0u;i<{len(names)}u;i++)outputData[base+i]=currentData[base+i];']
    if source_spawn_schedule:
        if stage not in ('SpawnScript','UpdateScript'):raise ValueError('GPU_SOURCE_SCHEDULE_STAGE_REQUIRED')
        lines += ['uint sourceExecIndex=particle;float spawnTime=0.0;float sourceDelta=inputData.positionDelta.w;',
            'vec3 sourceOwner=inputData.positionDelta.xyz;',
            'if(particle>=inputData.spawnHeader.x && inputData.spawnHeader.y>0u){',
            'uint relative=particle-inputData.spawnHeader.x;uint group=0u;',
            'for(uint i=0u;i<8u;i++)group+=uint(relative>=inputData.spawnEnds[i/4u][i%4u]);',
            'if(group>=inputData.spawnHeader.z)return;',
            'sourceExecIndex=relative-floatBitsToUint(inputData.spawnGroups[group].w);',
            'spawnTime=inputData.spawnGroups[group].y+inputData.spawnGroups[group].x*float(sourceExecIndex);']
        if stage=='SpawnScript':
            lines += ['float spawnAlpha=spawnTime/inputData.positionDelta.w;',
                'sourceOwner=mix(inputData.previousOwner.xyz,inputData.positionDelta.xyz,spawnAlpha);']
        else:lines += ['sourceDelta-=spawnTime;']
        lines += ['}']
        if stage=='SpawnScript':lines += ['if(particle<inputData.spawnHeader.x)return;']
    if stage == 'SpawnScript':
        for name in sorted(birth_zero_fields):
            lines.append(f'outputData[base+{offsets[name]}u]=vec4(0.0);')
        if source_unique_id:
            exec_index='sourceExecIndex' if source_spawn_schedule else 'particle'
            lines.append(f'outputData[base+{offsets["Particles.UniqueID"]}u]=vec4(uintBitsToFloat(inputData.dispatch.w+{exec_index}),0.0,0.0,0.0);')
    if stage == 'UpdateScript':
        for destination, source in sorted(previous_snapshots.items()):
            # UE LoadUpdateVariables captures current BEFORE particle modules.
            lines.append(f'outputData[base+{offsets[destination]}u]=currentData[base+{offsets[source]}u];')
            required['current'].add(source)

    def arg(instruction, position, width=None):
        args = instruction['args']
        if position >= len(args):
            raise ValueError('GPU_OPERAND_MISSING:' + instruction['op'])
        source = code[args[position]]
        if width is not None and source['width'] not in (1, width):
            raise ValueError('GPU_OPERAND_WIDTH_MISMATCH')
        return 'r' + str(args[position])

    for index, instruction in enumerate(code):
        op, kind, width = instruction['op'], instruction['kind'], instruction['width']
        typ = _type(kind, width)
        arity = {'CONST':0,'CURRENT_PARTICLE_FIELD':0,'INITIAL_PARTICLE_FIELD':0,'OWNER_POSITION':0,
            'CURRENT_STEP_DELTA':0,'OWNER_LOCAL_TO_WORLD_ROW':0,'OWNER_WORLD_TO_LOCAL_ROW':0,
            'OWNER_LOCAL_TO_WORLD_NO_SCALE_ROW':0,'OWNER_WORLD_TO_LOCAL_NO_SCALE_ROW':0,
            'Numeric::Add':2,'Numeric::Subtract':2,'Numeric::Mul':2,'Numeric::Div':2,
            'COMPONENT':1,'PACK':width,'SELECT':3,'SQRT':1,'RSQRT':1,'RCP':1,'SIN':1,'COS':1,
            'NORMALIZE':1,'POW':2,'ACOS':1,'ABS':1,'FLOOR':1,'NEGATE':1,'Numeric::Rand':1,'Numeric::Rand Float':1,'NATIVE_CURVE':1,
            'CMP_GT':2,'CMP_LT':2,'CMP_LE':2,'CMP_GE':2,'CMP_EQ':2,'CMP_NE':2}.get(op)
        if op in AUTHORED_MATH_BUILTINS:
            if not authored:raise ValueError('GPU_AUTHORED_BUILTIN_SOURCE_PROFILE_UNPROVEN:'+op)
            arity=(1 if op in ('Integer::BitNot','Boolean::LogicNot','Numeric::Sign','Numeric::Step',
                'Numeric::Ceil','Numeric::Trunc','Numeric::Frac') else 3 if op=='Numeric::Clamp' else 2)
        if arity is None:raise ValueError('GPU_OPERATION_UNLOWERED:' + op)
        if len(instruction['args']) != arity:raise ValueError('GPU_OPERAND_ARITY_INVALID:' + op)
        if op == 'CONST':
            values = instruction.get('values', [])
            if len(values) != width:
                raise ValueError('GPU_LITERAL_WIDTH_MISMATCH')
            literals = []
            for value in values:
                if kind == 'bool':
                    if type(value) not in (int, float, bool) or value not in (0, 1):
                        raise ValueError('GPU_BOOL_LITERAL_INVALID')
                    literals.append('true' if value else 'false')
                elif kind == 'int':
                    if type(value) not in (int, float) or int(value) != value or not -2147483648 <= value <= 2147483647:
                        raise ValueError('GPU_INT_LITERAL_INVALID')
                    literals.append(str(int(value)))
                else:
                    literals.append(_float(value))
            expression = literals[0] if width == 1 else typ + '(' + ','.join(literals) + ')'
        elif op in ('Numeric::Add', 'Numeric::Subtract', 'Numeric::Mul', 'Numeric::Div'):
            integer=authored and kind=='int' and op!='Numeric::Div'
            if (kind != 'float' and not integer) or any(code[a]['kind'] != kind for a in instruction['args']):
                raise ValueError('GPU_ARITHMETIC_TYPE_UNPROVEN')
            operator = {'Numeric::Add': '+', 'Numeric::Subtract': '-', 'Numeric::Mul': '*', 'Numeric::Div': '/'}[op]
            if integer:
                unsigned='uint' if width==1 else f'uvec{width}'
                expression=f'{typ}({unsigned}({arg(instruction,0,width)}){operator}{unsigned}({arg(instruction,1,width)}))'
            else:expression = f'({arg(instruction,0,width)}{operator}{arg(instruction,1,width)})'
        elif op.startswith('Integer::') and op in AUTHORED_MATH_BUILTINS:
            if kind!='int' or width!=1 or any((code[a]['kind'],code[a]['width'])!=('int',1) for a in instruction['args']):
                raise ValueError('GPU_BITWISE_SCALAR_INT32_REQUIRED')
            left=arg(instruction,0)
            if op=='Integer::BitNot':expression=f'(~{left})'
            else:
                right=arg(instruction,1)
                if op in ('Integer::BitLShift','Integer::BitRShift'):
                    # No target-dependent undefined shifts. Authored health
                    # already quarantines the entire programme on any fault;
                    # never mask a bad count into another valid operation.
                    lines.append(f'if({right}<0||{right}>=32){{atomicOr(health.faultMask,2u);return;}}')
                    expression=(f'int(uint({left})<<uint({right}))' if op=='Integer::BitLShift'
                                else f'({left}>>{right})')
                else:
                    operator={'Integer::BitAnd':'&','Integer::BitOr':'|','Integer::BitXOr':'^'}[op]
                    expression=f'({left}{operator}{right})'
        elif op.startswith('Boolean::') and op in AUTHORED_MATH_BUILTINS:
            if kind!='bool' or width!=1 or any((code[a]['kind'],code[a]['width'])!=('bool',1) for a in instruction['args']):
                raise ValueError('GPU_LOGIC_SCALAR_BOOL_REQUIRED')
            left=arg(instruction,0)
            if op=='Boolean::LogicNot':expression=f'(!{left})'
            else:
                operator={'Boolean::LogicAnd':'&&','Boolean::LogicOr':'||','Boolean::LogicEq':'==','Boolean::LogicNEq':'!='}[op]
                expression=f'({left}{operator}{arg(instruction,1)})'
        elif op in ('Numeric::Min','Numeric::Max','Numeric::Clamp','Numeric::Sign'):
            if kind not in ('float','int') or any(code[a]['kind']!=kind for a in instruction['args']):
                raise ValueError('GPU_RANGE_NUMERIC_TYPE_REQUIRED')
            arguments=[f'{typ}({arg(instruction,i,width)})' for i in range(arity)]
            if op=='Numeric::Clamp':
                invalid=(f'({arguments[1]}>{arguments[2]})' if width==1 else
                    f'any(greaterThan({arguments[1]},{arguments[2]}))')
                lines.append(f'if({invalid}){{atomicOr(health.faultMask,4u);return;}}')
            function={'Numeric::Min':'min','Numeric::Max':'max','Numeric::Clamp':'clamp','Numeric::Sign':'sign'}[op]
            expression=function+'('+','.join(arguments)+')'
        elif op=='Numeric::Step':
            operand=code[instruction['args'][0]]
            if (kind,width)!=(operand['kind'],operand.get('width',1))or not(kind=='float'or(kind=='int'and width==1)):
                raise ValueError('GPU_SOURCE_STEP_TYPE_REQUIRED')
            first=arg(instruction,0,width)
            expression=f'({first}>=0?1:0)'if kind=='int'else f'step({typ}(0.0),{typ}({first}))'
        elif op in ('Numeric::Ceil','Numeric::Trunc','Numeric::Frac'):
            if kind!='float' or any(code[a]['kind']!='float' for a in instruction['args']):
                raise ValueError('GPU_FLOAT_INTRINSIC_TYPE_REQUIRED')
            first=f'{typ}({arg(instruction,0,width)})'
            function={'Numeric::Ceil':'ceil','Numeric::Trunc':'trunc','Numeric::Frac':'fract'}.get(op)
            expression=function+'('+first+')'
        elif op == 'COMPONENT':
            component = instruction.get('component')
            source = code[instruction['args'][0]]
            if width != 1 or type(component) is not int or not 0 <= component < source['width'] or kind != source['kind']:
                raise ValueError('GPU_COMPONENT_SHAPE_INVALID')
            expression = arg(instruction, 0) + (f'[{component}]' if source['width'] > 1 else '')
        elif op == 'PACK':
            if len(instruction['args']) != width or any(code[a]['width'] != 1 or code[a]['kind'] != kind for a in instruction['args']):
                raise ValueError('GPU_PACK_SHAPE_INVALID')
            expression = typ + '(' + ','.join(arg(instruction, i) for i in range(width)) + ')'
        elif op.startswith('CMP_'):
            if kind != 'bool' or width != 1 or any(code[a]['width'] != 1 for a in instruction['args']):
                raise ValueError('GPU_COMPARISON_SHAPE_UNPROVEN')
            operator = {'CMP_GT': '>', 'CMP_LT': '<', 'CMP_LE': '<=', 'CMP_GE': '>=', 'CMP_EQ': '==', 'CMP_NE': '!='}.get(op)
            if operator is None:
                raise ValueError('GPU_COMPARISON_UNKNOWN')
            expression = f'({arg(instruction,0)}{operator}{arg(instruction,1)})'
        elif op == 'SELECT':
            condition = code[instruction['args'][0]]
            if condition['kind'] != 'bool' or condition['width'] != 1 or any(code[a]['kind'] != kind or code[a]['width'] != width for a in instruction['args'][1:]):
                raise ValueError('GPU_SELECT_SHAPE_UNPROVEN')
            expression = f'({arg(instruction,0)}?{arg(instruction,1)}:{arg(instruction,2)})'
        elif op in ('SQRT', 'RSQRT', 'RCP', 'SIN', 'COS', 'NORMALIZE', 'POW', 'ACOS', 'ABS', 'FLOOR', 'NEGATE'):
            if kind != 'float' or any(code[a]['kind'] != 'float' for a in instruction['args']):
                raise ValueError('GPU_INTRINSIC_TYPE_UNPROVEN')
            first = arg(instruction, 0, width)
            if op == 'POW':
                expression = f'pow(max({typ}({first}),{typ}(0.0)),{typ}({arg(instruction,1,width)}))'
            elif op == 'RCP':
                expression = f'({typ}(1.0)/{first})'
            elif op == 'NEGATE':
                expression = f'(-({first}))'
            else:
                function = {'SQRT':'sqrt','RSQRT':'inversesqrt','SIN':'sin','COS':'cos',
                    'NORMALIZE':'normalize','ACOS':'acos','ABS':'abs','FLOOR':'floor'}[op]
                expression = function + '(' + first + ')'
        elif op in ('CURRENT_PARTICLE_FIELD', 'INITIAL_PARTICLE_FIELD'):
            data = 'initialData' if op.startswith('INITIAL') else 'currentData'
            name=instruction['source_field']
            if op=='INITIAL_PARTICLE_FIELD' and source_spawn_schedule:
                captures=[destination for destination,source in initial_snapshots.items() if source==name]
                if len(captures)>1:raise ValueError('GPU_INITIAL_SOURCE_CAPTURE_AMBIGUOUS:'+name)
                if captures:
                    required['initial'].discard(name)
                    name=captures[0];required['current'].add(name);data='currentData'
            # LoadUpdateVariables captures Previous from this frame's input,
            # not last frame's already stored Previous lane.
            if op=='CURRENT_PARTICLE_FIELD' and stage=='UpdateScript' and name in previous_snapshots:
                name=previous_snapshots[name]
                required['current'].discard(instruction['source_field'])
                required['current'].add(name)
            expression = f'{data}[base+{offsets[name]}u]'
            expression += ['','.x','.xy','.xyz',''][width]
            expression = ('floatBitsToInt('+expression+')') if kind=='int' else typ + '(' + expression + ')'
        elif op == 'OWNER_POSITION':
            if (kind, width) != ('float', 3):raise ValueError('GPU_OWNER_POSITION_SHAPE')
            expression = 'sourceOwner' if source_spawn_schedule else 'inputData.positionDelta.xyz'
        elif op == 'CURRENT_STEP_DELTA':
            if (kind, width) != ('float', 1):raise ValueError('GPU_DELTA_SHAPE')
            expression = 'sourceDelta' if source_spawn_schedule else 'inputData.positionDelta.w'
        elif op in ('OWNER_LOCAL_TO_WORLD_ROW','OWNER_WORLD_TO_LOCAL_ROW','OWNER_LOCAL_TO_WORLD_NO_SCALE_ROW','OWNER_WORLD_TO_LOCAL_NO_SCALE_ROW'):
            component = instruction.get('component')
            if (kind,width) != ('float',4) or type(component) is not int or not 0 <= component < 4:
                raise ValueError('GPU_OWNER_MATRIX_SHAPE')
            block = ('OWNER_LOCAL_TO_WORLD_ROW','OWNER_WORLD_TO_LOCAL_ROW','OWNER_LOCAL_TO_WORLD_NO_SCALE_ROW','OWNER_WORLD_TO_LOCAL_NO_SCALE_ROW').index(op)
            expression = f'inputData.ownerRows[{block*4+component}]'
        elif op in ('Numeric::Rand', 'Numeric::Rand Float'):
            if kind != 'float' or len(instruction['args']) != 1 or code[instruction['args'][0]]['width'] != width:
                raise ValueError('GPU_RANDOM_SHAPE_UNPROVEN')
            if op == 'Numeric::Rand Float' and width != 1:
                raise ValueError('GPU_RANDOM_SCALAR_WIDTH')
            lines.append(f'vec4 random{index}=sourceRand4(particle+inputData.dispatch.z,inputData.dispatch.y,--randomCounter);')
            expression = f'random{index}' + ['','.x','.xy','.xyz',''][width] + '*' + arg(instruction,0)
        elif op == 'NATIVE_CURVE':
            receiver = instruction['curve_receiver'];lookup = curve_receivers.get(receiver)
            if lookup is None or lookup['source_sha256'] != instruction['curve_source_sha256'] or kind != 'float' or lookup['channels'] != width:
                raise ValueError('GPU_CURVE_RECEIVER_IDENTITY_OR_SHAPE')
            expected = [lookup['minimum'],lookup['inverse'],lookup['intervals']]
            if instruction['values'] != expected or len(lookup['values']) != width*(lookup['intervals']+1):
                raise ValueError('GPU_CURVE_LAYOUT_MISMATCH')
            if receiver not in curves_used:
                number = len(curves_used);curves_used[receiver] = number
                # GLSL bitcast is not a global constant expression. Store LUT
                # as constant uint bits, convert at the sampling site without
                # decimal reparsing, precision loss or a second resource owner.
                values = ','.join(_float(value)[16:-1] for value in lookup['values'])
                prologue.append(f'const uint lut{number}[{len(lookup["values"])}]=uint[]({values});')
                prologue += [f'{typ} curve{number}(float time){{',
                    f'float p=clamp((time-{_float(lookup["minimum"])})*{_float(lookup["inverse"])},0.0,1.0)*{_float(lookup["intervals"])};',
                    f'int a=int(floor(p));int b=min(a+1,{lookup["intervals"]});float f=fract(p);',
                    'return '+typ+'('+','.join(f'(uintBitsToFloat(lut{number}[a*{width}+{k}])+f*(uintBitsToFloat(lut{number}[b*{width}+{k}])-uintBitsToFloat(lut{number}[a*{width}+{k}])))' for k in range(width))+');}']
            expression = f'curve{curves_used[receiver]}({arg(instruction,0)})'
        else:
            raise ValueError('GPU_OPERATION_UNLOWERED:' + op)
        lines.append(f'{typ} r{index}={expression};')
    if authored:
        checks=[]
        for name,register in program['fields'].items():
            if shapes[name][0]!='float':continue
            width=shapes[name][1];value='r'+str(register)
            checks.append(f'(isnan({value})||isinf({value}))' if width==1 else f'(any(isnan({value}))||any(isinf({value})))')
        if checks:lines.append('if('+ '||'.join(checks)+'){atomicOr(health.faultMask,1u);return;}')
        if stage=='INITIALIZE':
            lines.append(f'for(uint i=0u;i<{len(names)}u;i++)initialData[base+i]=currentData[base+i];')
    output_expressions = {}
    for name, register in program['fields'].items():
        kind,width=shapes[name];expression='r'+str(register)
        if kind == 'bool':expression=f'({expression}?1.0:0.0)' if width==1 else f'vec{width}({expression})'
        elif kind == 'int':expression=f'intBitsToFloat({expression})'
        expression = 'vec4('+expression+(',0.0'*(4-width) if width<4 else '')+')'
        output_expressions[name] = expression
        lines.append(f'outputData[base+{offsets[name]}u]={expression};')
        if authored and stage=='INITIALIZE':lines.append(f'initialData[base+{offsets[name]}u]={expression};')
    if stage == 'SpawnScript':
        for destination, source in sorted((previous_snapshots | initial_snapshots).items()):
            if source not in program['fields'] and source not in birth_zero_fields:
                raise ValueError('GPU_PREVIOUS_BIRTH_FIELD_NOT_PUBLISHED:' + source)
            # UE HandlePreviousValuesForSpawn captures final Spawn values.
            lines.append(f'outputData[base+{offsets[destination]}u]={output_expressions.get(source,"vec4(0.0)")};')
    if capture_birth_initial:
        # Existing rows already returned above. Capture the FINAL newborn
        # Spawn record,including Previous/Initial/UniqueID,BEFORE same-tick
        # residual Update. The native owner never uploads birth particles.
        lines.append(f'for(uint i=0u;i<{len(names)}u;i++)initialData[base+i]=outputData[base+i];')
    lines.append('}')
    shader='\n'.join(prologue+lines)+'\n'
    manifest={'schema':'solum.source-gpu-particle-program/v1','source_revision':source_revision,
        'source_identity':program.get('source_identity'),'source_sha256':program['source_sha256'],
        'program_sha256':hashlib.sha256(json.dumps(program,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
        'shader_sha256':hashlib.sha256(shader.encode()).hexdigest(),'local_size_x':64,
        'field_layout':[{'name':name,'offset_vec4':offsets[name],'kind':shapes[name][0],'width':shapes[name][1]} for name in names],
        'required_inputs':{key:sorted(value) for key,value in required.items()},
        'published_outputs':sorted(set(program['fields']) | set(previous_snapshots) |
            ((set(birth_zero_fields)|set(initial_snapshots)|({'Particles.UniqueID'} if source_unique_id else set())) if stage=='SpawnScript' else set())),
        'source_previous_snapshots':dict(sorted(previous_snapshots.items())),
        'source_birth_zero_fields':sorted(birth_zero_fields) if stage=='SpawnScript' else [],
        'source_initial_snapshots':dict(sorted(initial_snapshots.items())),
        'integer_storage':'INT32_BITS_IN_VEC4_NOT_NUMERIC_FLOAT',
        'source_unique_id':source_unique_id,
        'source_spawn_schedule':source_spawn_schedule,
        'invocation_bytes':480 if source_spawn_schedule else 288,
        'source_spawn_schedule_contract':'spawnHeader=existing,births,groups,reserved;8paddedUEendOffsets;8asintGroupRecords;previousOwner;no implicit source count' if source_spawn_schedule else 'NOT_CONNECTED',
        'dispatch_w_contract':'Engine_Emitter_TotalSpawnedParticles;particle=group_relative_ExecIndex' if source_unique_id else 'UNUSED',
        'source_rng_order_authority':'retained normalized residual order;UE compiled invocation order parity UNVERIFIED',
        'curve_receivers':{receiver:curve_receivers[receiver]['source_sha256'] for receiver in curves_used},
        'binding_contract':'0=current_readonly;1=initial_readonly;2=distinct_output;3=current_UE_rows_position_delta_count_tick_thread_base',
        'host_obligations':['validate input presence/types/finite domain;track field validity,never infer zero defaults','non-aliasing snapshots/output','source thread/tick/delta and interpolation',
            'birth initial snapshot before residual Update','source dispatch/compaction/alive and lifetime','compute/write-to-consumer barriers'],
        'gpu_executed':False,'UE_parity':False}
    if capture_birth_initial:
        manifest['initial_capture_contract']='FINAL_NEWBORN_SPAWN_BEFORE_RESIDUAL_UPDATE_V1'
    if authored:
        manifest.update(schema='solum.vfx.authored-gpu-stage/v1',origin='SOLUM_AUTHORED',source_revision=None,
            source_identity=None,units='SOLUM_Y_UP_METRES_SECONDS',stage=stage,
            source_rng_order_authority='RANDOM_NOT_ADMITTED_BY_AUTHORED_PROFILE_V1',
            binding_contract='0=current_readonly;1=initialized_snapshot;2=distinct_output;3=canonical_owner_dt_count_tick;4=sticky_fault_u32',
            numeric_fault_contract='nonfinite published outputs preserve current particle;atomic sticky fault1;initial snapshot captured only on valid INITIALIZE',
            integer_arithmetic='INT32_MODULAR_ADD_SUB_MUL',
            host_obligations=['validate explicit declared seed/default types and finite inputs','native current/initial/output lifetime and non-aliasing',
                              'initialize before update;canonical owner metres and delta seconds',
                              'finite per-particle publication retains the entire previous particle on fault;observe sticky health asynchronously and quarantine when observed;no global-transaction claim',
                              'reset only via explicit reinitialization;initial snapshot seeded before dispatch',
                              'compute-to-consumer barriers;no implicit CPU executor fallback'])
    return shader,manifest


def compile_authored_gpu_programme(document):
    """Authored front door into the SAME typed lane/arithmetic compiler.

    Functions desugar into existing instructions,not another VM. Stage writes
    feed later stage reads by SSA references;UPDATE never pretends to be UE.
    The caller must persist this source in its canonical asset and use the
    health-enabled native owner. Shader compile alone is NOT runtime admission.
    """
    def need(ok,reason):
        if not ok:raise ValueError('AUTHORED_PROGRAM_'+reason)
    def fields(value,allowed,required=None):
        need(isinstance(value,dict) and (required or allowed)<=set(value)<=allowed,'FIELDS')
    def ident(name):return isinstance(name,str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_.]{0,95}',name)
    def shape(value):
        need(isinstance(value,dict),'TYPE');_type(value.get('kind'),value.get('width'))
        return value['kind'],value['width']
    def literal(kind,width,values):
        need(isinstance(values,list) and len(values)==width,'LITERAL_WIDTH')
        for value in values:
            if kind=='bool':need(type(value)is bool,'BOOL_LITERAL')
            elif kind=='int':need(type(value)is int and -2147483648<=value<=2147483647,'INT_LITERAL')
            else:_float(value)
    try:raw=json.dumps(document,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    except (ValueError,TypeError,RecursionError):raise ValueError('AUTHORED_PROGRAM_ENCODING')
    need(len(raw)<=65536,'BYTE_BUDGET')
    document=json.loads(raw) # immutable source snapshot,not a borrowed mutable dict
    base_fields={'schema','id','units','attributes','functions','stages'}
    fields(document,base_fields|{'ports'},base_fields)
    need(document['schema']=='solum.vfx.stage-programme/v1' and ident(document['id']),'SCHEMA_ID')
    need(document['units']=='SOLUM_Y_UP_METRES_SECONDS','UNITS')
    attributes=document['attributes'];need(isinstance(attributes,dict) and 1<=len(attributes)<=256,'ATTRIBUTES')
    layout={}
    for name,entry in attributes.items():
        need(ident(name),'ATTRIBUTE_NAME');fields(entry,{'kind','width','initial'})
        kind,width=shape(entry);literal(kind,width,entry['initial']);layout[name]=(kind,width)
    if 'ports' in document:
        ports=document['ports'];fields(ports,{'domain','space','inputs','outputs'})
        need(ports['domain']=='MESH_VERTICES' and ports['space']=='LOCAL','PORT_DOMAIN_SPACE')
        inputs,outputs=ports['inputs'],ports['outputs']
        need(isinstance(inputs,dict) and len(inputs)<=256,'PORT_INPUTS')
        input_types={'POSITION':3,'UV0':2,'NORMAL':3,'SOURCE_COLOR':4,'SOURCE_TANGENT':4}
        for name,semantic in inputs.items():
            need(isinstance(semantic,str) and semantic in input_types and name in layout
                and layout[name]==('float',input_types[semantic]),'PORT_INPUT_TYPE')
        output_types={'POSITION':3,'UV0':2,'UV1':2,'COLOR':4,'TANGENTS':4,
            **{'CUSTOM'+str(i):None for i in range(8)}}
        need(isinstance(outputs,dict) and 'POSITION' in outputs and 1<=len(outputs)<=13,'PORT_OUTPUTS')
        for semantic,name in outputs.items():
            need(semantic in output_types and isinstance(name,str) and name in layout
                and layout[name][0]=='float'
                and (output_types[semantic] is None or layout[name][1]==output_types[semantic]),'PORT_OUTPUT_TYPE')
    functions=document['functions'];need(isinstance(functions,dict) and len(functions)<=32,'FUNCTION_BUDGET')
    for name,body in functions.items():
        need(ident(name),'FUNCTION_NAME');fields(body,{'parameters','instructions','result'})
        need(isinstance(body['parameters'],list) and len(body['parameters'])<=16,'FUNCTION_PARAMETERS')
        for parameter in body['parameters']:fields(parameter,{'kind','width'});shape(parameter)
        need(isinstance(body['instructions'],list) and 1<=len(body['instructions'])<=512,'FUNCTION_INSTRUCTIONS')
    stages=document['stages'];order=('SPAWN','INITIALIZE','UPDATE','EVENT','OUTPUT')
    need(isinstance(stages,dict) and set(stages)<=set(order) and bool(stages),'STAGES')
    allowed={'CONST','Numeric::Add','Numeric::Subtract','Numeric::Mul','Numeric::Div','COMPONENT','PACK','SELECT',
        'SQRT','RSQRT','RCP','SIN','COS','NORMALIZE','POW','ACOS','ABS','FLOOR','NEGATE',
        'CMP_GT','CMP_LT','CMP_LE','CMP_GE','CMP_EQ','CMP_NE','CURRENT_PARTICLE_FIELD','INITIAL_PARTICLE_FIELD',
        'OWNER_POSITION','CURRENT_STEP_DELTA',
        'Integer::BitAnd','Integer::BitOr','Integer::BitXOr','Integer::BitNot','Integer::BitLShift','Integer::BitRShift',
        'Boolean::LogicAnd','Boolean::LogicOr','Boolean::LogicNot','Boolean::LogicEq','Boolean::LogicNEq',
        'Numeric::Min','Numeric::Max','Numeric::Clamp','Numeric::Sign','Numeric::Step','Numeric::Ceil','Numeric::Trunc','Numeric::Frac'}
    digest=hashlib.sha256(raw).hexdigest();used=set();compiled={}
    for group,names in (('INITIALIZE',order[:2]),('UPDATE',order[2:])):
        code=[];published={};used_stages=[]
        def emit(instructions,parameters=(),stack=(),pure=False):
            remap=[]
            need(isinstance(instructions,list) and len(instructions)<=512,'INSTRUCTION_BUDGET')
            for index,entry in enumerate(instructions):
                need(isinstance(entry,dict),'INSTRUCTION');kind,width=shape(entry)
                op=entry.get('op');args=entry.get('args')
                need(isinstance(op,str),'OPERATION_TYPE')
                need(isinstance(args,list) and all(type(a)is int and 0<=a<index for a in args),'OPERAND_ORDER')
                actual=[remap[a] for a in args]
                if op=='ARG':
                    fields(entry,{'op','kind','width','args','parameter'})
                    parameter=entry['parameter'];need(pure and not args and type(parameter)is int and 0<=parameter<len(parameters),'ARGUMENT')
                    register=parameters[parameter];need(shape(code[register])==(kind,width),'ARGUMENT_TYPE')
                    remap.append(register);continue
                if op=='CALL':
                    fields(entry,{'op','kind','width','args','function'})
                    target=entry['function'];need(ident(target) and target in functions and target not in stack and len(stack)<8,'FUNCTION_CYCLE_OR_MISSING')
                    body=functions[target];need(len(actual)==len(body['parameters']),'CALL_ARITY')
                    for register,parameter in zip(actual,body['parameters']):need(shape(code[register])==shape(parameter),'CALL_TYPE')
                    inner=emit(body['instructions'],actual,stack+(target,),True)
                    result=body['result'];need(type(result)is int and 0<=result<len(inner),'FUNCTION_RESULT')
                    register=inner[result];need(shape(code[register])==(kind,width),'FUNCTION_RESULT_TYPE')
                    remap.append(register);used.add(target);continue
                need(op in allowed,'OPERATION_UNAVAILABLE:'+str(op))
                leaf=op in ('CURRENT_PARTICLE_FIELD','INITIAL_PARTICLE_FIELD')
                need(not pure or not(leaf or op in ('OWNER_POSITION','CURRENT_STEP_DELTA')),'FUNCTION_NOT_PURE')
                extra={'values'} if op=='CONST' else {'source_field'} if leaf else {'component'} if op=='COMPONENT' else set()
                fields(entry,{'op','kind','width','args'}|extra)
                node=dict(entry,args=actual)
                if op=='CONST':literal(kind,width,entry['values'])
                if leaf:
                    name=entry['source_field'];need(ident(name) and name in layout and layout[name]==(kind,width),'ATTRIBUTE_READ_TYPE')
                    need(not args,'ATTRIBUTE_READ_ARITY')
                    need(op!='INITIAL_PARTICLE_FIELD' or group=='UPDATE','INITIAL_READ_BEFORE_INITIALIZE')
                    if op=='CURRENT_PARTICLE_FIELD' and name in published:
                        remap.append(published[name]);continue
                if op.startswith('CMP_'):
                    need(len(actual)==2 and shape(code[actual[0]])==shape(code[actual[1]]),'COMPARISON_TYPE')
                    need(code[actual[0]]['kind']!='bool' or op in ('CMP_EQ','CMP_NE'),'BOOL_ORDER')
                need(len(code)<512,'EXPANDED_INSTRUCTION_BUDGET')
                remap.append(len(code));code.append(node)
            return remap
        for stage in names:
            if stage not in stages:continue
            body=stages[stage];fields(body,{'instructions','fields'})
            need(isinstance(body['fields'],dict) and len(body['fields'])<=256,'OUTPUTS')
            remap=emit(body['instructions'])
            outputs={}
            for name,index in body['fields'].items():
                need(name in layout and type(index)is int and 0<=index<len(remap),'OUTPUT_ATTRIBUTE')
                register=remap[index];need(shape(code[register])==layout[name],'OUTPUT_TYPE')
                outputs[name]=register
            published.update(outputs);used_stages.append(stage)
        if not published:
            # Explicitly declared initial values are the identity initializer;
            # empty UPDATE is metadata-visible and can skip dispatch in owner.
            name=next(iter(attributes));kind,width=layout[name]
            code.append(dict(op='CURRENT_PARTICLE_FIELD',kind=kind,width=width,args=[],source_field=name))
            published[name]=len(code)-1
        program=dict(instructions=code,fields=published,source_identity=document['id']+'.'+group,source_sha256=digest)
        shader,manifest=_compile_particle_kernel(program,{'lookup_resources':{},'bindings':[]},field_layout=layout,authored=True)
        manifest.update(programme_sha256=digest,ordered_stages=used_stages,source_schema=document['schema'],
            entry_noop=not used_stages,required_native_profile='SOLUM_TYPED_GPU_HEALTH_V1',
            stage_trigger_contract='INITIALIZE once;UPDATE/EVENT/OUTPUT ordered each accepted update;external event routing not admitted',
            population_contract='native authored owner V1 fixed initialized capacity or zero-count pause;dynamic admission belongs to emitter scheduler')
        added=sorted({entry['op'] for entry in code}&AUTHORED_MATH_BUILTINS)
        if added:
            manifest['authored_math_builtins']=dict(version=1,operations=added,
                source_formulas='UE5.1.1 NiagaraEditorCommon builtin expressions;constrained authored types/domains,not imported profile certification',
                health_fault_bits={'nonfinite_publication':1,'shift_count_outside_0_31':2,'reversed_clamp_bounds':4})
        compiled[group]=dict(shader=shader,manifest=manifest)
    return dict(schema='solum.vfx.compiled-programme/v1',origin='SOLUM_AUTHORED',programme=document,
        programme_sha256=digest,units=document['units'],stages=compiled,
        used_functions=sorted(used),unreferenced_functions=sorted(set(functions)-used),
        numeric_profile='FLOAT32_IEEE_FINITE_PUBLICATION_INT32_MODULAR',
        initial_snapshot='FINAL_SPAWN_INITIALIZE_OUTPUT',gpu_executed=False,runtime_admitted=False)


def cook_authored_gpu_programme(document,capacity):
    """Cold canonical artefact,not execution admission or another IR.

    Derive BOTH binaries here from the validated source via installed trusted
    tools;no caller-supplied shader substitutes. The editable source is embedded
    once;field layout/seed and shaders are derived cache in the same packet.
    """
    import shutil,subprocess,tempfile
    from pathlib import Path
    if type(capacity)is not int or not 1<=capacity<=4096:raise ValueError('AUTHORED_PROGRAM_CAPACITY')
    compiled=compile_authored_gpu_programme(document)
    compiler,validator=shutil.which('glslc'),shutil.which('spirv-val')
    if not compiler or not validator:raise ValueError('AUTHORED_PROGRAM_LOCAL_COMPILER_UNAVAILABLE')
    binaries=[]
    with tempfile.TemporaryDirectory(prefix='solum-authored-cook-') as folder:
        for stage in ('INITIALIZE','UPDATE'):
            path=Path(folder)/(stage+'.comp');path.write_text(compiled['stages'][stage]['shader'])
            binary=path.with_suffix('.spv')
            for command in ([compiler,'--target-env=vulkan1.0','-O',str(path),'-o',str(binary)],
                            [validator,'--target-env','vulkan1.0',str(binary)]):
                result=subprocess.run(command,capture_output=True,text=True,timeout=20)
                if result.returncode:raise ValueError('AUTHORED_PROGRAM_COMPILE_REJECT:'+result.stderr[-2048:])
            raw=binary.read_bytes()
            if not 20<=len(raw)<=256*1024 or len(raw)%4:raise ValueError('AUTHORED_PROGRAM_SHADER_BYTES')
            binaries.append(raw)
    source=json.dumps(compiled['programme'],sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    ports=compiled['programme'].get('ports')
    packet=bytearray(b'SVXSTG02' if ports is not None else b'SVXSTG01')+struct.pack('<I',len(source))+source+hashlib.sha256(source).digest()
    layout=compiled['stages']['UPDATE']['manifest']['field_layout']
    packet+=struct.pack('<II',capacity,len(layout));seed=bytearray()
    for field in layout:
        name=field['name'].encode();kind={'float':0,'int':1,'bool':2}[field['kind']]
        packet+=struct.pack('<H',len(name))+name+bytes([kind,field['width']])
        values=compiled['programme']['attributes'][field['name']]['initial']
        for i in range(4):
            value=values[i] if i<len(values) else 0
            seed+=struct.pack('<i' if kind==1 else '<f',value)
    packet+=seed
    if ports is not None:
        # Derived typed port cache,NOT another editable source. Exact fresh
        # compiler admission binds it to the source like layout/seed/shaders.
        # Generic programmes without ports retain their original v1 bytes.
        indices={entry['name']:i for i,entry in enumerate(layout)}
        ins=('POSITION','UV0','NORMAL','SOURCE_COLOR','SOURCE_TANGENT')
        outs=('POSITION','UV0','UV1','COLOR','TANGENTS',*(f'CUSTOM{i}' for i in range(8)))
        packet+=struct.pack('<BBH',1,1,len(ports['inputs'])) # MESH_VERTICES,LOCAL
        for name,semantic in sorted(ports['inputs'].items()):
            packet+=struct.pack('<HBB',indices[name],ins.index(semantic),0)
        packet+=struct.pack('<HH',len(ports['outputs']),0)
        for semantic in outs:
            if semantic in ports['outputs']:
                field=indices[ports['outputs'][semantic]]
                packet+=struct.pack('<BBH',outs.index(semantic),layout[field]['width'],field)
    for raw in binaries:packet+=struct.pack('<I',len(raw))+raw
    packet+=hashlib.sha256(packet).digest()
    if len(packet)>1024*1024:raise ValueError('AUTHORED_PROGRAM_PACKET_BUDGET')
    return bytes(packet)
