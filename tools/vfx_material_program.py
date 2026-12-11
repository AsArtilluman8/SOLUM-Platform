"""Cold authored functions -> existing typed material kernel -> Filament.

No arbitrary shader code, per-frame interpreter or claim of imported UE origin.
The selected UE expression profile supplies already-tested mathematical semantics.
Program admission and device execution remain separate proof obligations.
"""
import hashlib
import json
import math
import re
import sys
import base64
import subprocess
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).with_name('ue_asset_tool') / 'src'))
from ueassettool.material_kernel import compile_kernel, filament_source
from ueassettool.errors import UEAssetError

SCHEMA = 'solum.vfx.material-functions/v1'
SURFACE_SCHEMA = 'solum.vfx.material-functions/v2'
COLOR_CONTRACT = 'solum.unlit-exposure-relative/v1'
SURFACE_COLOR_CONTRACT = 'solum.lit-linear-emission-relative/v1'
SURFACE_INDEPENDENT_EMISSION_CONTRACT = 'solum.lit-linear-emission-independent/v1'
ID = re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,95}\Z')
MAX_BYTES = 65536


class MaterialProgramError(ValueError):
    def __init__(self, reason, item='PROGRAM'):
        self.receipt = dict(OWNER='VFX_MATERIAL_FUNCTION_COMPILER', REASON_CODE=reason,
            INPUT_STATE={'item': item}, EXPECTED='BOUNDED_TYPED_FUNCTIONS_AND_BOUND_INPUTS',
            ACTUAL='PROGRAM_REJECTED', ACTION_TAKEN='KEEP_PREVIOUS_DOCUMENT')
        super().__init__(reason + ':' + item)


def fail(reason, item='PROGRAM'):
    raise MaterialProgramError(reason, item)


def finite(value):
    return type(value) in (int, float) and math.isfinite(value) and abs(value) <= 1e6


def link(slot, ref):
    if (not isinstance(ref, dict) or set(ref) - {'node', 'channels'}
            or not isinstance(ref.get('node'), str) or not ID.fullmatch(ref['node'])
            or ref.get('channels', '') not in ('', 'r', 'g', 'b', 'a', 'rg', 'rgb', 'rgba')):
        fail('FUNCTION_REFERENCE_INVALID', slot)
    mask = ref.get('channels', '')
    return dict(slot=slot, connected=True, expression={'object': ref['node']},
                mask={'enabled': bool(mask), **{c: c in mask for c in 'rgba'}})


# Required input sets are explicit: source defaults must not hide a broken wire.
OPS = {
    'UV': ('TextureCoordinate', {}, set()),
    'ParticleColor': ('ParticleColor', {}, set()),
    'ParticleAge': ('SolumParticleAgeSeconds', {}, set()),
    'ParticleNormalizedAge': ('SolumParticleNormalizedAge', {}, set()),
    'DynamicParameter': ('DynamicParameter', {}, {'default'}),
    'Scalar': ('Constant', {}, {'value'}),
    'Vector2': ('Constant2Vector', {}, {'value'}),
    'Color': ('Constant3Vector', {}, {'value'}),
    'Parameter': ('ScalarParameter', {}, {'name', 'default'}),
    'Pan': ('Panner', {'uv': 'Coordinate'}, {'speed'}),
    'Sample': ('TextureSample', {'uv': 'Coordinates'}, {'resource', 'color_space'}),
    'Flipbook': ('TextureSampleParameterSubUV', {}, {'resource', 'color_space', 'columns', 'rows'}),
    'Add': ('Add', {'a': 'A', 'b': 'B'}, set()),
    'Subtract': ('Subtract', {'a': 'A', 'b': 'B'}, set()),
    'Multiply': ('Multiply', {'a': 'A', 'b': 'B'}, set()),
    'Divide': ('Divide', {'a': 'A', 'b': 'B'}, set()),
    'Power': ('Power', {'a': 'Base', 'b': 'Exponent'}, set()),
    'Mix': ('LinearInterpolate', {'a': 'A', 'b': 'B', 'weight': 'Alpha'}, set()),
    'Clamp': ('Clamp', {'value': 'Input', 'min': 'Min', 'max': 'Max'}, set()),
    'OneMinus': ('OneMinus', {'value': 'Input'}, set()),
    'Abs': ('Abs', {'value': 'Input'}, set()),
    'Fract': ('Frac', {'value': 'Input'}, set()),
    'Saturate': ('Saturate', {'value': 'Input'}, set()),
    'Append': ('AppendVector', {'a': 'A', 'b': 'B'}, set()),
    'Step': ('Step', {'edge': 'Y', 'value': 'X'}, set()),
}


def directional_warp_nodes(prefix, uv, resource, angle_degrees, strength):
    """Cold expansion to existing typed GPU math, not a Python frame evaluator.

    Material Maker directional_warp.mmg, pin
    7d6daae3c74c09720afe4138ce09699ab3591ce1: constant angle-map subset. Angle degrees conversion
    and centered RED displacement retained; full-cell clip is SOLUM's explicit
    boundary contract, not donor wrap parity. See material_maker_warp_MIT.txt.
    Returns nodes, displaced UV reference, scalar cell coverage reference.
    The caller must register/verify the LINEAR_DATA map in the resource pack.
    """
    if not isinstance(prefix,str) or not ID.fullmatch(prefix) or len(prefix)>64:
        fail('WARP_PREFIX_INVALID')
    if not isinstance(resource,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,256}',resource):
        fail('WARP_RESOURCE_INVALID')
    if not finite(angle_degrees) or not -180<=angle_degrees<=180 or not finite(strength) or not -1<=strength<=1:
        fail('WARP_PARAMETERS_INVALID')
    link('uv',uv)  # validate the external wire before producing any nodes
    def ref(key,channels=None):
        return dict(node=prefix+'.'+key,**({'channels':channels} if channels else {}))
    def n(key,function,params=None,**inputs):
        return dict(id=prefix+'.'+key,function=function,params=params or {},inputs=inputs)
    angle=angle_degrees*0.01745329251
    nodes=[n('map','Sample',dict(resource=resource,color_space='LINEAR_DATA',filter='NEAREST',wrap='REPEAT'),uv=uv),
        n('half','Scalar',dict(value=.5)),n('gain','Scalar',dict(value=strength)),
        n('centered','Subtract',a=ref('map','r'),b=ref('half')),
        n('amount','Multiply',a=ref('centered'),b=ref('gain')),
        n('direction','Vector2',dict(value=[math.cos(angle),math.sin(angle)])),
        n('offset','Multiply',a=ref('direction'),b=ref('amount')),
        n('uv','Add',a=uv,b=ref('offset')),
        n('zero','Scalar',dict(value=0)),n('one','Scalar',dict(value=1))]
    for axis in ('r','g'):
        nodes += [n(axis+'lo','Step',edge=ref('zero'),value=ref('uv',axis)),
            n(axis+'hi','Step',edge=ref('uv',axis),value=ref('one')),
            n(axis+'inside','Multiply',a=ref(axis+'lo'),b=ref(axis+'hi'))]
    nodes.append(n('coverage','Multiply',a=ref('rinside'),b=ref('ginside')))
    return nodes,ref('uv'),ref('coverage')


def height_warp_nodes(prefix, uv, resource, amount, epsilon, mode='slope', strength=None):
    """Material Maker warp.mmg at7d6daae: texture-height subset, not its runtime.

    Four wrapped RED taps form a central DIFFERENCE, NOT a derivative divided
    by2epsilon. Distance-to-top additionally multiplies by1-center height.
    Explicit repeat/linear sampling is this texture function's contract; it
    does not claim parity with arbitrary donor procedural functions/filtering.
    Only cold node expansion; existing typed kernel/Filament execute the math.
    """
    if not isinstance(prefix,str) or not ID.fullmatch(prefix) or len(prefix)>64:
        fail('WARP_PREFIX_INVALID')
    if not isinstance(resource,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,256}',resource):
        fail('HEIGHT_WARP_RESOURCE_INVALID')
    if not finite(amount) or not 0<=amount<=1 or not finite(epsilon) or not .005<=epsilon<=.2:
        fail('HEIGHT_WARP_CONTROLS_INVALID')
    if mode not in ('slope','distance_to_top'):fail('HEIGHT_WARP_MODE_INVALID')
    link('uv',uv)
    if strength is not None:link('strength',strength)
    def ref(name,channels=None):return dict(node=prefix+'.'+name,**({'channels':channels} if channels else {}))
    def n(name,op,params=None,**inputs):return dict(id=prefix+'.'+name,function=op,params=params or {},inputs=inputs)
    sample=dict(resource=resource,color_space='LINEAR_DATA',filter='LINEAR',wrap='REPEAT')
    nodes=[n('xoffset','Vector2',dict(value=[epsilon,0])),
        n('yoffset','Vector2',dict(value=[0,epsilon])),n('gain','Scalar',dict(value=amount))]
    for axis in ('x','y'):
        for side,op in (('plus','Add'),('minus','Subtract')):
            key=axis+side
            nodes += [n(key,op,a=uv,b=ref(axis+'offset')),
                n(key+'wrap','Fract',value=ref(key)),
                n(key+'sample','Sample',dict(sample),uv=ref(key+'wrap'))]
        nodes.append(n(axis+'slope','Subtract',a=ref(axis+'plussample','r'),b=ref(axis+'minussample','r')))
    nodes.append(n('slope','Append',a=ref('xslope'),b=ref('yslope')))
    slope=ref('slope')
    if mode=='distance_to_top':
        nodes += [n('center','Sample',dict(sample),uv=uv),
            n('distance','OneMinus',value=ref('center','r')),
            n('weighted','Multiply',a=slope,b=ref('distance'))]
        slope=ref('weighted')
    if strength is not None:
        nodes.append(n('strength','Multiply',a=slope,b=strength));slope=ref('strength')
    nodes += [n('offset','Multiply',a=slope,b=ref('gain')),n('uv','Add',a=uv,b=ref('offset'))]
    return nodes,ref('uv')


def compile_program(document):
    try:
        raw = json.dumps(document, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    except (ValueError, TypeError, OverflowError, RecursionError):
        fail('PROGRAM_ENCODING_INVALID')
    if len(raw) > MAX_BYTES: fail('PROGRAM_BYTE_BUDGET')
    lit=isinstance(document,dict) and document.get('schema')==SURFACE_SCHEMA
    fields={'schema','id','blend','color_contract','nodes','outputs'}|({'shading'} if lit else set())
    if (not isinstance(document, dict) or set(document) != fields
            or document['schema'] != (SURFACE_SCHEMA if lit else SCHEMA) or not isinstance(document['id'], str)
            or not ID.fullmatch(document['id'])):
        fail('PROGRAM_SCHEMA_INVALID')
    if lit and document['shading']!='lit':fail('PROGRAM_SHADING_UNSUPPORTED')
    if document['blend'] not in (('opaque','transparent') if lit else ('transparent','add')):fail('PROGRAM_BLEND_UNSUPPORTED')
    independent=lit and document['color_contract']=='LINEAR_SURFACE_EXPOSURE_INDEPENDENT_EMISSION'
    color_contract=(SURFACE_INDEPENDENT_EMISSION_CONTRACT if independent else SURFACE_COLOR_CONTRACT)if lit else COLOR_CONTRACT
    if not independent and document['color_contract'] != ('LINEAR_SURFACE_EMISSION_RELATIVE' if lit else 'EXPOSURE_RELATIVE'):
        fail('PROGRAM_COLOR_CONTRACT_UNSUPPORTED')
    nodes = document['nodes']
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= 64: fail('PROGRAM_NODE_BUDGET')
    required_outputs={'base_color','emissive','opacity','roughness','metallic','specular'} if lit else {'color','opacity'}
    optional_outputs={'normal','ambient_occlusion'} if lit else set()
    if (not isinstance(document['outputs'],dict) or not required_outputs<=set(document['outputs'])
            or set(document['outputs'])-required_outputs-optional_outputs):
        fail('PROGRAM_OUTPUTS_INVALID')
    ids, lowered, parameters, dependencies = set(), [], [], {}
    sampling={};explicit_sampling=False
    atlas = None
    for node in nodes:
        if (not isinstance(node, dict) or set(node) != {'id', 'function', 'params', 'inputs'}
                or not isinstance(node['id'], str) or not ID.fullmatch(node['id']) or node['id'] in ids):
            fail('FUNCTION_ID_INVALID_OR_DUPLICATE')
        name = node['id']; ids.add(name)
        if not isinstance(node['function'], str) or node['function'] not in OPS:
            fail('FUNCTION_NOT_BOUND', name)
        kind, slots, fields = OPS[node['function']]
        p, inputs = node['params'], node['inputs']
        optional={'filter','wrap'} if kind in ('TextureSample','TextureSampleParameterSubUV') else set()
        if not isinstance(p, dict) or not fields<=set(p) or set(p)-fields-optional or not isinstance(inputs, dict) or set(inputs) != set(slots):
            fail('FUNCTION_FIELDS_INVALID', name)
        attrs = {}
        if kind == 'TextureCoordinate':
            attrs = dict(CoordinateIndex=0, UTiling=1., VTiling=1., UnMirrorU=False, UnMirrorV=False)
        elif kind == 'Constant':
            if not finite(p['value']): fail('FUNCTION_NUMBER_INVALID', name)
            attrs = {'R': p['value']}
        elif kind == 'Constant2Vector':
            v=p['value']
            if not isinstance(v,list) or len(v)!=2 or not all(map(finite,v)):
                fail('FUNCTION_VECTOR2_INVALID',name)
            attrs=dict(R=v[0],G=v[1])
        elif kind == 'Constant3Vector':
            v = p['value']
            if not isinstance(v, list) or len(v) != 3 or not all(map(finite, v)):
                fail('FUNCTION_COLOR_INVALID', name)
            attrs = {'Constant': dict(zip(('r', 'g', 'b'), v))}
        elif kind == 'DynamicParameter':
            v=p['default']
            if not isinstance(v,list) or len(v)!=4 or not all(map(finite,v)):
                fail('FUNCTION_DYNAMIC_DEFAULT_INVALID',name)
            attrs=dict(ParameterIndex=0,DefaultValue=dict(zip(('r','g','b','a'),v)))
        elif kind == 'ScalarParameter':
            if (not isinstance(p['name'], str) or not ID.fullmatch(p['name'])
                    or p['name'] in parameters or not finite(p['default'])):
                fail('FUNCTION_PARAMETER_INVALID_OR_DUPLICATE', name)
            parameters.append(p['name'])
            if len(parameters)>16: fail('FUNCTION_PARAMETER_BUDGET', name)
            attrs = dict(ParameterName=p['name'], DefaultValue=p['default'])
        elif kind == 'Panner':
            speed = p['speed']
            if not isinstance(speed, list) or len(speed) != 2 or not all(map(finite, speed)):
                fail('FUNCTION_PAN_SPEED_INVALID', name)
            attrs = dict(ConstCoordinate=0, SpeedX=speed[0], SpeedY=speed[1], bFractionalPart=False)
        elif kind in ('TextureSample','TextureSampleParameterSubUV'):
            if (not isinstance(p['resource'], str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,256}', p['resource'])
                    or p['color_space'] not in ('LINEAR_DATA', 'SRGB_COLOR')):
                fail('FUNCTION_TEXTURE_CONTRACT_INVALID', name)
            options=dict(filter=p.get('filter','LINEAR'),wrap=p.get('wrap','RESOURCE'))
            if options['filter'] not in ('LINEAR','NEAREST','TRILINEAR') or options['wrap'] not in ('RESOURCE','CLAMP','REPEAT'):
                fail('FUNCTION_SAMPLER_UNSUPPORTED',name)
            if kind=='TextureSampleParameterSubUV' and options['filter']=='TRILINEAR':
                fail('FUNCTION_ATLAS_MIP_LAYOUT_UNSUPPORTED',name)
            key=(p['resource'],p['color_space'])
            if key in sampling and sampling[key]!=options:fail('FUNCTION_SAMPLER_RESOURCE_CONFLICT',name)
            sampling[key]=options
            explicit_sampling|=bool(set(p)&optional)
            attrs = dict(Texture={'object': p['resource']}, MipValueMode='TMVM_None',
                SamplerType='SAMPLERTYPE_Color' if p['color_space'] == 'SRGB_COLOR' else 'SAMPLERTYPE_LinearColor')
            if kind == 'TextureSampleParameterSubUV':
                grid={key:p[key] for key in ('columns','rows')}
                if any(type(v) is not int or not 1<=v<=16 for v in grid.values()):
                    fail('FUNCTION_ATLAS_GRID_INVALID',name)
                if atlas is not None and atlas != grid: fail('FUNCTION_ATLAS_GRID_CONFLICT',name)
                atlas=grid
                attrs['bBlend']=True
        links = [link(target, inputs[source]) for source, target in slots.items()]
        dependencies[name] = [item['expression']['object'] for item in links]
        lowered.append(dict(object=name, **{'class': 'MaterialExpression' + kind}, attributes=attrs, inputs=links))
    if lit:
        slots=dict(base_color='BaseColor',emissive='EmissiveColor',opacity='Opacity',roughness='Roughness',
            metallic='Metallic',specular='Specular',normal='Normal',ambient_occlusion='AmbientOcclusion')
        outputs=[link(slots[key],value) for key,value in document['outputs'].items()]
    else:outputs=[link('EmissiveColor',document['outputs']['color']),link('Opacity',document['outputs']['opacity'])]
    for ref in [r for refs in dependencies.values() for r in refs] + [r['expression']['object'] for r in outputs]:
        if ref not in ids: fail('FUNCTION_DEPENDENCY_MISSING', ref)
    visited, active, order = set(), set(), []
    def visit(name):
        if name in active: fail('FUNCTION_CYCLE', name)
        if name in visited: return
        active.add(name)
        for ref in dependencies[name]: visit(ref)
        active.remove(name); visited.add(name); order.append(name)
    for name in dependencies: visit(name)
    by_id = {node['object']: node for node in lowered}
    plan = dict(schema='solum.material-execution-plan/v1', source_engine='5.1.1', nodes=[by_id[key] for key in order],
        outputs=outputs, parameter_overrides=[], switch_decisions=[],
        material_contract=dict(domain='MD_Surface',blend=document['blend'],shading='lit' if lit else 'unlit',
            two_sided=True,bDisableDepthTest=False,**({'bTangentSpaceNormal':True} if lit else {})))
    kernel = compile_kernel(plan, runtime_scalar_parameters=tuple(sorted(parameters)),
        authored_particle_inputs=any(n['function'] in ('ParticleAge','ParticleNormalizedAge') for n in nodes))
    if kernel['status'] != 'LOWERED_HOST_ONLY':
        fail('FUNCTION_KERNEL_REJECTED', str(kernel.get('blockers'))[:1000])
    required = set(kernel['required_inputs'])
    if required - {'sourceUv0', 'particleColor', 'gameTime', 'validatedSamplers',
                   'solumParticleAgeSeconds','solumParticleNormalizedAge',
                   'particleSubUv0','particleSubUv1','particleSubUvBlend','dynamic0'}:
        fail('FUNCTION_INPUT_NOT_BOUND', ','.join(sorted(required)))
    kernel['origin'] = 'SOLUM_AUTHORED'
    try:
        shader = filament_source(kernel, blend=document['blend'], two_sided=True,
            shading='lit' if lit else 'unlit',authored_color_contract=color_contract)
    except UEAssetError as error:
        fail('FUNCTION_SHADER_REJECTED', str(error))
    textures = [dict(resource=r['object'], uniform=r['parameter'],
                     color_space='SRGB_COLOR' if r['sampler_type'] == 'SAMPLERTYPE_Color' else 'LINEAR_DATA')
                for r in kernel['resources']]
    if explicit_sampling:
        for texture in textures:
            texture.update(sampling[(texture['resource'],texture['color_space'])])
    if atlas:
        atlas_resources={n['params']['resource'] for n in nodes if n['function']=='Flipbook'}
        for texture in textures: texture['atlas']=texture['resource'] in atlas_resources
    return dict(schema='solum.vfx.material-program/v1', origin='SOLUM_AUTHORED',
        source_sha256=hashlib.sha256(raw).hexdigest(),
        math_profile='UE_5_1_1_BUILTIN_EXPRESSIONS',color_contract=color_contract,shading='lit' if lit else 'unlit',
        required_inputs=sorted(required), textures=textures,
        atlas=atlas,
        parameters=kernel['runtime_scalar_parameters'], kernel=kernel, filament_source=shader)


def construction_graph(document, texture='layer_texture', packet_kind=None, inputs=None):
    """Resolve a data-only source graph through the existing compiler.

    Symbolic image slots are declared by the canonical material,not arbitrary
    paths or runtime resource IDs. Additional particle attributes still require
    matching producer closure;never invent default bindings.
    """
    import copy
    compiled = compile_program(document)
    if packet_kind not in (None, 'PATH_FUNCTIONS', 'PARTICLE_BIRTHS'):
        fail('CONSTRUCTION_PACKET_KIND')
    allowed = {'sourceUv0', 'particleColor', 'gameTime', 'validatedSamplers'}
    if set(compiled['required_inputs']) - allowed:
        fail('CONSTRUCTION_INPUT_UNAVAILABLE', ','.join(sorted(set(compiled['required_inputs']) - allowed)))
    if 'particleColor' not in compiled['required_inputs']:
        fail('CONSTRUCTION_PARTICLE_COLOR_REQUIRED')
    by_id = {node['id']: node for node in document['nodes']}
    alpha_dependencies = {}
    def uses_alpha(ref):
        node = by_id[ref['node']]
        if node['function'] == 'ParticleColor':
            return 'a' in ref.get('channels', 'rgba')
        if node['id'] not in alpha_dependencies:
            alpha_dependencies[node['id']] = any(uses_alpha(value) for value in node['inputs'].values())
        return alpha_dependencies[node['id']]
    if not uses_alpha(document['outputs']['opacity']):
        fail('CONSTRUCTION_PARTICLE_OPACITY_REQUIRED')
    slots={'layer_texture':'SRGB_COLOR'}
    if inputs is not None and not isinstance(inputs,dict):fail('CONSTRUCTION_TEXTURE_SLOT_INVALID')
    for name,entry in (inputs or {}).items():
        if not isinstance(name,str) or not ID.fullmatch(name) or name=='layer_texture' or not isinstance(entry,dict):
            fail('CONSTRUCTION_TEXTURE_SLOT_INVALID')
        if entry.get('color_space') not in ('SRGB_COLOR','LINEAR_DATA'):
            fail('CONSTRUCTION_TEXTURE_ROLE_INVALID',name)
        slots[name]=entry['color_space']
    if len(slots)>8:fail('CONSTRUCTION_TEXTURE_SLOT_BUDGET')
    if not compiled['textures'] or {t['resource'] for t in compiled['textures']}!=set(slots) or any(
            t['color_space']!=slots[t['resource']] for t in compiled['textures']):
        fail('CONSTRUCTION_TEXTURE_SLOT_UNAVAILABLE')
    resolved_ids={name:name for name in slots}
    if isinstance(texture,str):resolved_ids['layer_texture']=texture
    elif isinstance(texture,dict) and set(texture)==set(slots):resolved_ids=texture
    else:fail('CONSTRUCTION_TEXTURE_RESOLUTION_INCOMPLETE')
    # Flipbook needs atlas birth attributes not supplied by this profile.
    if compiled.get('atlas'):
        fail('CONSTRUCTION_ATLAS_INPUT_UNAVAILABLE')
    resolved = copy.deepcopy(document)
    for node in resolved['nodes']:
        if node['function'] in ('Sample', 'Flipbook'):
            if node['params']['resource'] not in slots:
                fail('CONSTRUCTION_TEXTURE_SLOT_UNAVAILABLE', node['id'])
            node['params']['resource'] = resolved_ids[node['params']['resource']]
    return resolved


def binding_document(program, binary, overrides=None):
    """One immutable derived resource: binary + instance bindings; no file-path loader."""
    overrides = {} if overrides is None else overrides
    parameters = {p['name']: p for p in program['parameters']}
    if not isinstance(overrides, dict) or set(overrides) - parameters.keys():
        fail('INSTANCE_PARAMETER_UNKNOWN')
    if not 1 <= len(binary) <= 1024 * 1024: fail('PROGRAM_BINARY_BUDGET')
    atlas=program.get('atlas')
    lit=program.get('shading')=='lit'
    sampling=any('filter' in t or 'wrap' in t for t in program['textures'])
    dynamic0='dynamic0' in program['required_inputs']
    fields = [
        ('origin', 'SOLUM_AUTHORED'), ('source.sha256', program['source_sha256']),
        ('color.contract',program['color_contract']),('blend',program['kernel']['material_contract']['blend']),
        ('clock', 'SOLUM_PRESENTATION_SECONDS'), ('program.sha256', hashlib.sha256(binary).hexdigest()),
        ('program.base64', base64.b64encode(binary).decode('ascii')),
        ('uv', str('sourceUv0' in program['required_inputs']).lower()),
        ('time', str('gameTime' in program['required_inputs']).lower()),
        ('textures', str(len(program['textures']))),
    ]
    if sampling:fields[-1:-1]=[('shading','lit' if lit else 'unlit'),('dynamic0',str(dynamic0).lower()),('atlas',str(bool(atlas)).lower())]
    elif lit:fields[-1:-1]=[('shading','lit'),('dynamic0',str(dynamic0).lower()),('atlas',str(bool(atlas)).lower())]
    elif dynamic0:fields.insert(len(fields)-1,('atlas',str(bool(atlas)).lower()))
    for index, texture in enumerate(program['textures']):
        fields.extend((f'texture.{index}.{field}', texture[key]) for field, key in
                      (('uniform', 'uniform'), ('resource', 'resource'), ('color', 'color_space')))
        if sampling:fields.extend([(f'texture.{index}.filter',texture.get('filter','LINEAR')),
            (f'texture.{index}.wrap',texture.get('wrap','RESOURCE'))])
        if program.get('atlas'): fields.append((f'texture.{index}.atlas',str(texture['atlas']).lower()))
    fields.append(('parameters', str(len(parameters))))
    for index, parameter in enumerate(program['parameters']):
        value = overrides.get(parameter['name'], parameter['default'])
        if not finite(value): fail('INSTANCE_PARAMETER_INVALID', parameter['name'])
        # The native owner parses a finite decimal float, no binary64 promise.
        fields.extend([(f'parameter.{index}.uniform', parameter['uniform']),
                       (f'parameter.{index}.value', str(float(value)))])
    # v3 reserves the existing z/w clock slots even if this shader only reads x/y.
    # No geometry stride change or collision with dissolve/softness in v1.
    particle_clock=bool(atlas or set(program['required_inputs']) & {'solumParticleAgeSeconds','solumParticleNormalizedAge'})
    if particle_clock:fields.append(('particle.clock','NORMALIZED_AGE_SECONDS_CUSTOM0_ZW'))
    elif dynamic0 or lit or sampling:fields.append(('particle.clock','NONE'))
    if dynamic0 or lit or sampling:fields.append(('particle.dynamic','INDEXED_DYNAMIC0_CUSTOM2_V1' if dynamic0 else 'NONE'))
    if atlas:fields.extend([('atlas.columns',str(atlas['columns'])),('atlas.rows',str(atlas['rows'])),
                           ('atlas.contract','SOLUM_PARTICLE_SUBUV_CLAMP_LAST_PNG_ROWS_V1')])
    return ('solum.vfx.authored-material-binding/v6\n' if sampling else 'solum.vfx.authored-material-binding/v5\n' if lit else 'solum.vfx.authored-material-binding/v4\n' if dynamic0 else 'solum.vfx.authored-material-binding/v3\n' if atlas else 'solum.vfx.authored-material-binding/v2\n' if particle_clock
            else 'solum.vfx.authored-material-binding/v1\n') + ''.join(k + '\t' + v + '\n' for k, v in fields)


def build_program(document, output, overrides=None, matc=None):
    """Offline only. Publish no bundle on compiler/binding failure; no GPU/APK."""
    program = compile_program(document)
    output = Path(output)
    if output.exists(): fail('PROGRAM_OUTPUT_ALREADY_EXISTS')
    matc = Path(matc) if matc else Path(__file__).resolve().parents[1] / '_work/toolchains/filament_1_71_4_arm/filament/bin/matc'
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='vfx-material-', dir=output.parent) as temporary:
        root = Path(temporary)
        source, binary = root / 'program.mat', root / 'program.filamat'
        source.write_text(program['filament_source'])
        result = subprocess.run([str(matc), '-p', 'mobile', '-a', 'all', '-S', '-o', str(binary), str(source)],
                                capture_output=True, text=True, timeout=90)
        if result.returncode: fail('PROGRAM_MATC_REJECTED', result.stderr[-1600:])
        raw = binary.read_bytes()
        binding = binding_document(program, raw, overrides)
        (root / 'program.svfxmat').write_text(binding)
        (root / 'functions.json').write_text(json.dumps(document, indent=2, allow_nan=False) + '\n')
        receipt = dict(schema='solum.vfx.material-build/v1', origin='SOLUM_AUTHORED',
            source_sha256=program['source_sha256'], matc_sha256=hashlib.sha256(matc.read_bytes()).hexdigest(),
            binary_sha256=hashlib.sha256(raw).hexdigest(), binding_sha256=hashlib.sha256(binding.encode()).hexdigest(),
            parameters=program['parameters'], textures=program['textures'],
            status='OFFLINE_COMPILED_NOT_DEVICE_PROVEN')
        (root / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
        root.rename(output)
    return receipt


def strict_json(text):
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:fail('PROGRAM_DUPLICATE_JSON_KEY',key)
            result[key]=value
        return result
    return json.loads(text,object_pairs_hook=unique,
        parse_constant=lambda value:fail('PROGRAM_NUMBER_NONFINITE',value))


def derive_instance(compiled, output, overrides, *, expected_source_sha=None):
    """Change only instance values. Verify retained artifacts; never invoke matc."""
    compiled=Path(compiled).resolve(strict=True);output=Path(output)
    if output.exists():fail('PROGRAM_OUTPUT_ALREADY_EXISTS')
    def read(name,budget):
        file=compiled/name
        if file.is_symlink():fail('COMPILED_BUNDLE_SYMLINK',name)
        with file.open('rb') as stream:raw=stream.read(budget+1)
        if len(raw)>budget:fail('COMPILED_BUNDLE_BYTE_BUDGET',name)
        return raw
    source=read('functions.json',MAX_BYTES)
    program=compile_program(strict_json(source.decode('utf-8')))
    receipt=strict_json(read('receipt.json',65536).decode('utf-8'))
    binary=read('program.filamat',1024*1024)
    shader=read('program.mat',512*1024)
    original_binding=read('program.svfxmat',2*1024*1024)
    if (receipt.get('schema')!='solum.vfx.material-build/v1'
            or receipt.get('source_sha256')!=program['source_sha256']
            or (expected_source_sha is not None and expected_source_sha!=program['source_sha256'])
            or receipt.get('binary_sha256')!=hashlib.sha256(binary).hexdigest()
            or receipt.get('binding_sha256')!=hashlib.sha256(original_binding).hexdigest()
            or shader!=program['filament_source'].encode()):
        fail('COMPILED_BUNDLE_CHANGED')
    binding=binding_document(program,binary,overrides).encode()
    receipt=dict(receipt, binding_sha256=hashlib.sha256(binding).hexdigest(),
        instance_from_binding_sha256=hashlib.sha256(original_binding).hexdigest(),
        shader_compiler_executed=False,status='OFFLINE_INSTANCE_DERIVED_NOT_DEVICE_PROVEN')
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='vfx-instance-',dir=output.parent) as temporary:
        root=Path(temporary)
        for name,raw in (('functions.json',source),('program.mat',shader),('program.filamat',binary),('program.svfxmat',binding)):
            (root/name).write_bytes(raw)
        (root/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        root.rename(output)
    return receipt


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--overrides',default='{}',help='Scalar instance overrides as a JSON object')
    parser.add_argument('--reuse-compiled',type=Path,help='Verified previous bundle: derive instance WITHOUT shader recompilation')
    args=parser.parse_args()
    try:
        with args.source.open('rb') as stream:raw=stream.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:fail('PROGRAM_BYTE_BUDGET')
        document=strict_json(raw.decode('utf-8'));overrides=strict_json(args.overrides)
        receipt=(derive_instance(args.reuse_compiled,args.output,overrides,
                    expected_source_sha=compile_program(document)['source_sha256']) if args.reuse_compiled
                 else build_program(document,args.output,overrides))
        print(json.dumps(receipt,ensure_ascii=False))
        return 0
    except (OSError,ValueError,subprocess.TimeoutExpired) as error:
        receipt=getattr(error,'receipt',dict(OWNER='VFX_MATERIAL_FUNCTION_COMPILER',
            REASON_CODE=type(error).__name__,INPUT_STATE='SOURCE_OR_LOCAL_MATC',
            EXPECTED='OFFLINE_COMPILED_MATERIAL_BUNDLE',ACTUAL='NOT_PUBLISHED',
            ACTION_TAKEN='KEEP_PREVIOUS_DOCUMENT'))
        print(json.dumps(receipt,ensure_ascii=False));return 1


if __name__=='__main__':raise SystemExit(main())
