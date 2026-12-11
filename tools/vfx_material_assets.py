"""Cold reusable material masters/instances over existing canonical commands.

This is an authoring function library, NOT a shader graph/interpreter. Master
defaults and explicit instance overrides are authored source; emitted commands
and the resulting native MaterialDefinition are derived. No per-effect branches.
Effekseer parameter descriptions/defaults and separate image/value semantics were
studied as design references; no Effekseer runtime/compiler code is copied.
"""
import hashlib
import json
import math
import re
from pathlib import Path

SCHEMA = 'solum.vfx.material-master/v1'
IDENTIFIER = re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,63}\Z')
RESOURCE_IDENTIFIER = re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,255}\Z')
MAX_BYTES = 64 * 1024
# These are existing commands, not new shader operations. Structural Surface is
# deliberately separate from dynamic Scalar inputs and image feature channels.
FUNCTIONS = {
    'Surface': ('material.surface', {'texture','columns','rows','blend','lighting','lighting_emission'}),
    'Tint': ('material.color', {'r','g','b','a'}),
    'Gradient': ('material.gradient', {'start','end'}),
    'Scalar': ('material.scalar', {'field','value'}),
    'LifetimeCurve': ('material.source', {'field','curve','gain'}),
    'Channel': ('material.channel', {'channel','resource','strength'}),
    'EmissionMode': ('material.emission_mode', {'mode'}),
    'FlowVelocity': ('material.flow_velocity', {'u','v'}),
    'Erosion': ('material.erosion', {'mask','scale_u','scale_v','scroll_u','scroll_v','invert'}),
}
SLOT_TYPES = {
    'Surface': dict(texture=('texture','resource_id'), lighting_emission=('number','linear_hdr')),
    'Tint': dict(r=('number','linear_hdr'),g=('number','linear_hdr'),b=('number','linear_hdr'),a=('number','unitless')),
    'Gradient': dict(start=('color','linear_hdr'),end=('color','linear_hdr')),
    'Channel': dict(resource=('texture','resource_id'),strength=('number','unitless')),
    'FlowVelocity': dict(u=('number','uv_per_second'),v=('number','uv_per_second')),
    'Erosion': dict(mask=('texture','resource_id'),scale_u=('number','unitless'),scale_v=('number','unitless'),
                    scroll_u=('number','uv_per_second'),scroll_v=('number','uv_per_second'),invert=('boolean','boolean')),
}


class MaterialAssetError(ValueError):
    def __init__(self, reason, item='MASTER'):
        self.receipt = dict(OWNER='VFX_MATERIAL_ASSET_COMPILER', REASON_CODE=reason,
            INPUT_STATE=dict(item=item), EXPECTED='TYPED_BOUNDED_MATERIAL_INSTANCE',
            ACTUAL='AUTHORING_ASSET_REJECTED', ACTION_TAKEN='KEEP_PREVIOUS_DOCUMENT')
        super().__init__(reason+':'+item)


def bundled_masters():
    """Small vetted authoring library, not a recursive project/phone scan."""
    files=sorted(Path(__file__).with_name('vfx_materials').glob('*.material.json'))
    if len(files)>16:fail('MATERIAL_LIBRARY_BUDGET')
    result=[]
    for file in files:
        if file.is_symlink():fail('MATERIAL_LIBRARY_SYMLINK')
        with file.open('rb') as stream:raw=stream.read(MAX_BYTES+1)
        item=compile_instance(raw,{},'library.validation')
        result.append(dict(name=file.name.removesuffix('.material.json'),**{key:item[key] for key in
            ('label','description','master_id','master_revision','master_sha256','parameters','effective_values')}))
    return result


def import_bundled_master(project,name,expected_sha):
    """Create an immutable, confined project source; never overwrite user data."""
    if not identity(name):fail('MATERIAL_LIBRARY_NAME')
    item=next((item for item in bundled_masters() if item['name']==name),None)
    if item is None or item['master_sha256']!=expected_sha:fail('MATERIAL_LIBRARY_CHANGED_OR_UNKNOWN')
    source=Path(__file__).with_name('vfx_materials')/(name+'.material.json')
    with source.open('rb') as stream:raw=stream.read(MAX_BYTES+1)
    if hashlib.sha256(raw).hexdigest()!=expected_sha:fail('MATERIAL_LIBRARY_CHANGED_DURING_IMPORT')
    project=Path(project).resolve(strict=True);directory=project/'.graph_inputs'
    if directory.is_symlink():fail('MATERIAL_IMPORT_PATH_ESCAPE')
    directory.mkdir(exist_ok=True)
    if project not in directory.resolve().parents:fail('MATERIAL_IMPORT_PATH_ESCAPE')
    target=directory/(expected_sha+'.material.json')
    if target.is_symlink():fail('MATERIAL_IMPORT_PATH_ESCAPE')
    try:
        with target.open('xb') as out:out.write(raw)
    except FileExistsError:
        with target.open('rb') as stream:existing=stream.read(MAX_BYTES+1)
        if existing!=raw:fail('MATERIAL_IMPORT_EXISTING_FILE_CONFLICT')
    return dict(file=str(target.relative_to(project)),sha256=expected_sha,overrides={})


def fail(reason, item='MASTER'):
    raise MaterialAssetError(reason, item)


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result: fail('MATERIAL_DUPLICATE_JSON_KEY', key)
        result[key] = value
    return result


def number(value):
    try:
        return type(value) in (int,float) and math.isfinite(value) and abs(value)<=3.402823466e38
    except OverflowError:
        return False


def identity(value):
    return isinstance(value,str) and bool(IDENTIFIER.fullmatch(value))


def resource_identity(value):
    # Content-addressed resource IDs include an alias plus a full SHA256. They
    # are not short entity/parameter names and must not be truncated to64chars.
    return isinstance(value,str) and bool(RESOURCE_IDENTIFIER.fullmatch(value))


def color(value):
    return (isinstance(value,list) and len(value)==4 and all(number(v) and 0<=v<=64 for v in value[:3])
            and number(value[3]) and 0<=value[3]<=1)


def lifetime_curve(value,lo,hi):
    if (not isinstance(value,dict) or set(value)!={'domain','times','values'}
            or value['domain']!='NORMALIZED_LIFETIME'):return False
    times=value['times'];values=value['values']
    return (isinstance(times,list) and isinstance(values,list) and 2<=len(times)<=256
            and len(times)==len(values) and all(number(t) and 0<=t<=1 for t in times)
            and times[0]==0 and times[-1]==1 and all(a<b for a,b in zip(times,times[1:]))
            and all(number(v) and lo<=v<=hi for v in values))


def read_master(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_BYTES: fail('MATERIAL_MASTER_BYTE_BUDGET')
    try:
        data=json.loads(raw.decode('utf-8'),object_pairs_hook=unique,
                        parse_constant=lambda _:fail('MATERIAL_NONFINITE'))
    except (UnicodeError,json.JSONDecodeError,RecursionError):
        fail('MATERIAL_MASTER_JSON_INVALID')
    if (not isinstance(data,dict) or set(data)!={'schema','id','revision','label','description','parameters','functions'}
            or data['schema']!=SCHEMA or not identity(data['id'])
            or type(data['revision'])is not int or not 1<=data['revision']<=2**53-1):
        fail('MATERIAL_MASTER_SCHEMA')
    for name,limit in (('label',80),('description',512)):
        if not isinstance(data[name],str) or not 1<=len(data[name])<=limit:
            fail('MATERIAL_MASTER_DESCRIPTION',name)
    params=data['parameters'];functions=data['functions']
    if not isinstance(params,list) or not 1<=len(params)<=24: fail('MATERIAL_PARAMETER_BUDGET')
    if not isinstance(functions,list) or not 1<=len(functions)<=16: fail('MATERIAL_FUNCTION_BUDGET')
    names=set()
    for parameter in params:
        if not isinstance(parameter,dict): fail('MATERIAL_PARAMETER_SCHEMA')
        required={'id','label','description','type','unit','default'}
        if (set(parameter)-required-{'min','max'} or required-set(parameter)
                or not identity(parameter['id']) or parameter['id'] in names):
            fail('MATERIAL_PARAMETER_SCHEMA')
        names.add(parameter['id'])
        for field,limit in (('label',80),('description',256)):
            if not isinstance(parameter[field],str) or not 1<=len(parameter[field])<=limit:
                fail('MATERIAL_PARAMETER_DESCRIPTION',parameter['id'])
        validate_value(parameter,parameter['default'])
    return data


def validate_value(parameter,value):
    name=parameter['id'];kind=parameter['type'];unit=parameter['unit']
    if kind=='number':
        lo=parameter.get('min');hi=parameter.get('max')
        if (unit not in ('unitless','uv_per_second','seconds','linear_hdr') or not number(lo)
                or not number(hi) or lo>hi or not number(value) or not lo<=value<=hi):
            fail('MATERIAL_PARAMETER_NUMBER_RANGE_OR_UNIT',name)
    elif kind=='texture':
        if ('min' in parameter or 'max' in parameter or unit!='resource_id'
                or not resource_identity(value)):
            fail('MATERIAL_PARAMETER_TEXTURE_TYPE',name)
    elif kind=='boolean':
        if 'min' in parameter or 'max' in parameter or unit!='boolean' or type(value)is not bool:
            fail('MATERIAL_PARAMETER_BOOLEAN_TYPE',name)
    elif kind=='color':
        if 'min' in parameter or 'max' in parameter or unit!='linear_hdr' or not color(value):
            fail('MATERIAL_PARAMETER_COLOR_TYPE',name)
    elif kind=='curve':
        lo=parameter.get('min');hi=parameter.get('max')
        if (unit not in ('unitless','linear_hdr') or not number(lo) or not number(hi)
                or lo>hi or not lifetime_curve(value,lo,hi)):
            fail('MATERIAL_PARAMETER_LIFETIME_CURVE',name)
    else:
        fail('MATERIAL_PARAMETER_TYPE_UNSUPPORTED',name)


def compile_instance(raw, overrides, layer):
    """Pure deterministic lowering; backend still admits resources/capabilities.

    An absent override inherits the parent's default. Reset is removing that key,
    not copying the current default into an override. GraphSession owns history.
    """
    master=read_master(raw)
    if not identity(layer): fail('MATERIAL_TARGET_LAYER_ID')
    if not isinstance(overrides,dict) or len(overrides)>24: fail('MATERIAL_OVERRIDE_SCHEMA')
    parameters={p['id']:p for p in master['parameters']}
    if set(overrides)-set(parameters): fail('MATERIAL_OVERRIDE_UNKNOWN_PARAMETER')
    values={}
    for name,parameter in parameters.items():
        value=overrides.get(name,parameter['default'])
        validate_value(parameter,value)
        values[name]=value
    commands=[];used=set()
    for index,function in enumerate(master['functions']):
        item=str(index)
        if not isinstance(function,dict) or set(function)!={'kind','inputs'}:
            fail('MATERIAL_FUNCTION_SCHEMA',item)
        if not isinstance(function['kind'],str): fail('MATERIAL_FUNCTION_SCHEMA',item)
        entry=FUNCTIONS.get(function['kind'])
        if entry is None: fail('MATERIAL_FUNCTION_UNSUPPORTED',item)
        op,fields=entry;inputs=function['inputs']
        if not isinstance(inputs,dict) or set(inputs)!=fields: fail('MATERIAL_FUNCTION_INPUTS',item)
        slots=dict(SLOT_TYPES.get(function['kind'],{}))
        if function['kind'] in ('Scalar','LifetimeCurve'):
            field=inputs['field']
            if field not in ('opacity','dissolve','edgeSoftness','emissive'):
                fail('MATERIAL_SCALAR_TARGET_UNSUPPORTED',item)
            unit='linear_hdr' if field=='emissive' else 'unitless'
            if function['kind']=='Scalar':slots['value']=('number',unit)
            else:slots.update(curve=('curve',unit),gain=('number','unitless'))
        command=dict(op=op,id=layer)
        for key,value in inputs.items():
            if isinstance(value,dict):
                if set(value)!={'parameter'} or not identity(value['parameter']) or value['parameter'] not in values:
                    fail('MATERIAL_FUNCTION_PARAMETER_REFERENCE',item)
                name=value['parameter'];used.add(name);value=values[name]
                if key not in slots or (parameters[name]['type'],parameters[name]['unit'])!=slots[key]:
                    fail('MATERIAL_FUNCTION_PARAMETER_TYPE_OR_UNIT',name)
            if slots.get(key,('',))[0]=='color':
                if not color(value):fail('MATERIAL_FUNCTION_COLOR_TYPE',item+'.'+key)
            elif slots.get(key,('',))[0]=='curve':
                if not lifetime_curve(value,-3.402823466e38,3.402823466e38):
                    fail('MATERIAL_FUNCTION_LIFETIME_CURVE_TYPE',item+'.'+key)
            elif not isinstance(value,(str,bool,int,float)) or (type(value) in (int,float) and not number(value)):
                fail('MATERIAL_FUNCTION_LITERAL_TYPE',item)
            # No file paths, scripts or unbounded blobs cross this source boundary.
            string_limit=256 if slots.get(key,('',))[0]=='texture' else 128
            if isinstance(value,str) and (len(value)>string_limit or any(c in value for c in '\r\n\t')):
                fail('MATERIAL_FUNCTION_LITERAL_BUDGET',item)
            command[key]=value
        if function['kind']=='Surface':
            if (any(type(command[k])is not int or not 1<=command[k]<=16 for k in ('columns','rows'))
                    or command['blend'] not in ('ADDITIVE','ALPHA','OPAQUE')
                    or command['lighting'] not in ('UNLIT','SCENE_LIT')):
                fail('MATERIAL_SURFACE_STRUCTURE',item)
        if function['kind']=='EmissionMode' and command['mode'] not in ('SCALAR','DENSITY_RGB'):
            fail('MATERIAL_EMISSION_MODE',item)
        if function['kind']=='Channel' and command['channel'] not in ('OPACITY','EMISSIVE','ALPHA_REMAP','NORMAL','FLOW'):
            fail('MATERIAL_CHANNEL_NAME',item)
        for key,(kind,_) in slots.items():
            value=command[key]
            if ((kind=='number' and not number(value)) or (kind=='texture' and not resource_identity(value))
                    or (kind=='boolean' and type(value)is not bool)):
                fail('MATERIAL_FUNCTION_INPUT_TYPE',item+'.'+key)
        # Canonical feature slots encode disabled as (none, 0), never a bound
        # resource with zero weight. Preserve the authored resource in the master
        # so raising the instance's weight restores it without a second source.
        if function['kind']=='Channel' and command['strength']==0:
            command['resource']='none'
        if function['kind']=='LifetimeCurve':
            source=command.pop('curve');gain=command.pop('gain')
            values=[v*gain for v in source['values']]
            maximum=64 if command['field']=='emissive' else 1
            if not 0<=gain<=64 or not all(number(v) and 0<=v<=maximum for v in values):
                fail('MATERIAL_LIFETIME_CURVE_TARGET_RANGE',item)
            command.update(kind='CURVE_OVER_LIFETIME',times=source['times'],values=values)
        commands.append(command)
    if used!=set(parameters): fail('MATERIAL_PARAMETER_UNUSED')
    # Detach callers from the compiled candidate, including exported UI metadata.
    return json.loads(json.dumps(dict(schema='solum.vfx.material-instance-plan/v1',
        master_id=master['id'],master_revision=master['revision'],master_sha256=hashlib.sha256(raw).hexdigest(),
        label=master['label'],description=master['description'],
        parameters=master['parameters'],overrides=overrides,effective_values=values,commands=commands,
        runtime_visual_status='NOT_RUN'),allow_nan=False))
