"""Cold typed VFX Graph front-end. Existing AuthoringApi/compiler owns execution.

Graph is editable source; .svfx export is derived, never an independently edited
second truth. Root references a hash-bound immutable native input snapshot.
No Python expressions, shaders or particle loops execute from user graph data.
"""
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re
try:
    from .vfx_author import run as author_commands
except ImportError:
    from vfx_author import run as author_commands

SCHEMA='solum.vfx.graph/v1'
MAX_NODES=64
MAX_LINKS=128
MAX_BYTES=1024*1024
ID=re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,63}\Z')
UNITS=('unitless','metres','seconds','metres_per_second','metres_per_second_squared','radians','per_second')
KINDS=('Root','Emitter','Number','Color','Curve','Texture','Mesh','Size','MeshScale','Opacity','RibbonWidth','Tint',
       'TextureBinding','MeshBinding','Renderer','Space','Spawn','Channel','Velocity','Position','Drag','AtAge','OnCollision',
       'MaterialInstance','MaterialBinding','Output')
INPUTS={
    'Emitter':{'effect':(('effect',),None)},
    'Size':{'emitter':(('emitter',),None),'value':(('number','curve'),'metres')},
    'MeshScale':{'emitter':(('emitter',),None),'value':(('number','curve'),'unitless')},
    'Opacity':{'emitter':(('emitter',),None),'value':(('number','curve'),'unitless')},
    'RibbonWidth':{'emitter':(('emitter',),None),'value':(('number','curve'),'unitless')},
    'Tint':{'emitter':(('emitter',),None),'value':(('color',),None)},
    'TextureBinding':{'emitter':(('emitter',),None),'texture':(('texture',),None)},
    'MeshBinding':{'emitter':(('emitter',),None),'mesh':(('mesh',),None)},
    'Renderer':{'emitter':(('emitter',),None)},'Space':{'emitter':(('emitter',),None)},'Spawn':{'emitter':(('emitter',),None)},
    'Channel':{'emitter':(('emitter',),None),'texture':(('texture',),None),'strength':(('number',),'unitless')},
    'Velocity':{'emitter':(('emitter',),None),**{key:(('number','curve'),'metres_per_second') for key in ('x','y','z')}},
    'Position':{'emitter':(('emitter',),None),**{key:(('number','curve'),'metres') for key in ('x','y','z')}},
    'Drag':{'emitter':(('emitter',),None),'value':(('number','curve'),'per_second')},
    'AtAge':{'emitter':(('emitter',),None),'target':(('emitter',),None),'seconds':(('number',),'seconds')},
    'OnCollision':{'emitter':(('emitter',),None),'target':(('emitter',),None)},
    'MaterialBinding':{'emitter':(('emitter',),None),'material':(('material',),None)},
    'Output':{'effect':(('effect',),None),'layers':(('emitter',),None)}
}
OUTPUTS={'Root':'effect','Number':'number','Curve':'curve','Color':'color','Texture':'texture','Mesh':'mesh',
         'MaterialInstance':'material','Output':None}
INLINE_SLOTS={'Velocity':('x','y','z'),'Position':('x','y','z'),'Drag':('value',),
              'Size':('value',),'MeshScale':('value',),'Opacity':('value',)}
SOURCE_FIELDS={
    'CONSTANT':('value',), 'RANDOM_RANGE':('min','max'),
    'NOISE':('min','max','frequency'),
    'SIMPLE_FORMULA':('formula','scale','bias','frequency'),
    'CURVE_OVER_LIFETIME':('times','values','interpolation','arrive','leave')}
MODULE_EDIT_FIELDS={'add':('type','x','y','z','value'),'set':('type','x','y','z','value'),
                    'remove':(),'enabled':('enabled',),'move':('delta',),'source':('slot','source')}


def catalogue():
    """UI/agent pin metadata from the exact type table consumed by the compiler."""
    return dict(schema='solum.vfx.graph-catalogue/v1',units=list(UNITS),
        nodes=[dict(kind=kind,output=OUTPUTS.get(kind,'emitter'),
                    inputs=[dict(pin=pin,types=list(types),unit=unit,
                                 multiple=kind=='Output' and pin=='layers',required=not(kind=='Output' and pin=='layers' or pin in INLINE_SLOTS.get(kind,())),
                                 inline_source=pin in INLINE_SLOTS.get(kind,()))
                            for pin,(types,unit) in INPUTS.get(kind,{}).items()]) for kind in KINDS],
        parameter_sources={k:list(v) for k,v in SOURCE_FIELDS.items()},
        emitter_module_edits={k:['module_id',*v] for k,v in MODULE_EDIT_FIELDS.items()},
        execution='LOWERS_TO_CANONICAL_AUTHORING_API',particle_interpreter=False)


class GraphError(ValueError):
    def __init__(self,reason,node='GRAPH',actual='INVALID_GRAPH'):
        self.receipt=dict(status='REJECTED',OWNER='VFX_GRAPH_COMPILER',REASON_CODE=reason,
                          INPUT_STATE=dict(node_id=node),EXPECTED='TYPED_BOUNDED_CANONICAL_EFFECT',
                          ACTUAL=actual,ACTION_TAKEN='KEEP_PREVIOUS_GRAPH_AND_RUNTIME')
        super().__init__(reason+':'+node)


def fail(reason,node='GRAPH',actual='INVALID_GRAPH'):
    raise GraphError(reason,node,actual)


def finite(v):
    try:return type(v) in (int,float) and math.isfinite(v) and abs(v)<=3.402823466e38
    except OverflowError:return False


def inline_sources(node,kind,parameters,incoming):
    """Bounded descriptors only; numerical source meaning stays in canonical API."""
    sources=parameters.get('sources',{})
    if not isinstance(sources,dict) or set(sources)-set(INLINE_SLOTS[kind]):fail('GRAPH_MODULE_SOURCE_SLOT',node)
    for slot,spec in sources.items():
        if incoming.get(slot):fail('GRAPH_INPUT_MULTIPLE_PRODUCERS',node,slot)
        validate_source(node,slot,spec)
    return sources


def validate_source(node,slot,spec):
    if not isinstance(spec,dict) or not isinstance(spec.get('kind'),str):fail('GRAPH_PARAMETER_SOURCE_SCHEMA',node,slot)
    fields=SOURCE_FIELDS.get(spec['kind'])
    if fields is None or set(spec)-({'kind'}|set(fields)):fail('GRAPH_PARAMETER_SOURCE_SCHEMA',node,slot)
    required=set(fields)-({'interpolation','arrive','leave'} if spec['kind']=='CURVE_OVER_LIFETIME' else set())
    if required-set(spec):fail('GRAPH_PARAMETER_SOURCE_SCHEMA',node,slot)
    if any(not finite(v) for k,v in spec.items() if k not in ('kind','formula','times','values','interpolation','arrive','leave')):
        fail('GRAPH_PARAMETER_SOURCE_SCHEMA',node,slot)
    for key in ('times','values','arrive','leave'):
        if key in spec and (not isinstance(spec[key],list) or not 2<=len(spec[key])<=256 or not all(finite(v) for v in spec[key])):
            fail('GRAPH_PARAMETER_SOURCE_SCHEMA',node,slot)
    for key in ('formula','interpolation'):
        if key in spec and not isinstance(spec[key],str):fail('GRAPH_PARAMETER_SOURCE_SCHEMA',node,slot)


def ident(value,node='GRAPH'):
    if not isinstance(value,str) or not ID.fullmatch(value):fail('GRAPH_ID_INVALID',node)
    return value


def project_input(project,name,expected,node):
    if not isinstance(name,str) or not name or Path(name).is_absolute() or '..' in Path(name).parts:
        fail('GRAPH_INPUT_PATH_ESCAPE',node)
    file=(project/name).resolve()
    if project not in file.parents or not file.is_file():fail('GRAPH_INPUT_MISSING_OR_ESCAPE',node)
    if file.stat().st_size>4*1024*1024:fail('GRAPH_SOURCE_BYTE_BUDGET',node)
    if not isinstance(expected,str) or not re.fullmatch('[0-9a-f]{64}',expected):fail('GRAPH_INPUT_SHA_REQUIRED',node)
    with file.open('rb') as stream:raw=stream.read(4*1024*1024+1)
    if len(raw)>4*1024*1024 or hashlib.sha256(raw).hexdigest()!=expected:fail('GRAPH_INPUT_CHANGED',node)
    return file


def _unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:fail('GRAPH_DUPLICATE_JSON_KEY')
        result[key]=value
    return result


def _depth_limit(text):
    # Independent of interpreter recursion settings, before decoding allocations.
    depth=0;quoted=False;escaped=False
    for char in text:
        if quoted:
            if escaped:escaped=False
            elif char=='\\':escaped=True
            elif char=='"':quoted=False
        elif char=='"':quoted=True
        elif char in '[{':
            depth+=1
            if depth>64:fail('GRAPH_NESTING_LIMIT')
        elif char in ']}':depth-=1


def loads(text):
    if not isinstance(text,str):fail('GRAPH_DOCUMENT_BYTE_BUDGET')
    try:size=len(text.encode('utf-8'))
    except UnicodeEncodeError:fail('GRAPH_UTF8_INVALID')
    if size>MAX_BYTES:fail('GRAPH_DOCUMENT_BYTE_BUDGET')
    _depth_limit(text)
    try:return json.loads(text,object_pairs_hook=_unique,parse_constant=lambda _:fail('GRAPH_NONFINITE'))
    except RecursionError:fail('GRAPH_NESTING_LIMIT')
    except json.JSONDecodeError as error:fail('GRAPH_JSON_INVALID',actual=str(error))


def encode(document):
    try:
        text=json.dumps(document,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':'))+'\n'
        text.encode('utf-8');_depth_limit(text);return text
    except UnicodeEncodeError:fail('GRAPH_UTF8_INVALID')
    except RecursionError:fail('GRAPH_NESTING_LIMIT')
    except (ValueError,TypeError):fail('GRAPH_NONFINITE_OR_UNSERIALIZABLE')


@dataclass(frozen=True)
class Value:
    kind: str
    data: object
    unit: str='unitless'


@dataclass(frozen=True)
class Plan:
    command_json: str
    origins: tuple
    graph_sha256: str
    inputs: tuple
    constraints: tuple
    material_json: str='{}'

    @property
    def commands(self):
        # Inspection callers cannot mutate the plan after its source hash was fixed.
        return tuple(json.loads(self.command_json))


def lower(document,project):
    """Validate entire active graph and produce only whitelisted authoring commands."""
    canonical=encode(document)
    if len(canonical.encode())>MAX_BYTES:fail('GRAPH_DOCUMENT_BYTE_BUDGET')
    document=loads(canonical)  # Detach caller-owned dictionaries/curve arrays.
    if not isinstance(document,dict) or set(document)-{'schema','id','nodes','links','output','ui'} or document.get('schema')!=SCHEMA:
        fail('GRAPH_SCHEMA')
    ident(document.get('id'));project=Path(project).resolve(strict=True)
    rows=document.get('nodes');edges=document.get('links')
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_NODES:fail('GRAPH_NODE_BUDGET')
    if not isinstance(edges,list) or len(edges)>MAX_LINKS:fail('GRAPH_LINK_BUDGET')
    nodes={}
    for row in rows:
        if not isinstance(row,dict) or set(row)-{'id','kind','params','label','enabled'}:fail('GRAPH_NODE_SCHEMA')
        name=ident(row.get('id'))
        if name in nodes:fail('GRAPH_DUPLICATE_NODE',name)
        if row.get('kind') not in KINDS or not isinstance(row.get('params',{}),dict):fail('GRAPH_NODE_KIND_OR_PARAMS',name)
        if type(row.get('enabled',True))is not bool:fail('GRAPH_BOOLEAN',name)
        if 'label' in row and (not isinstance(row['label'],str) or len(row['label'])>80):fail('GRAPH_LABEL_BUDGET',name)
        nodes[name]=row
    output=ident(document.get('output'))
    if output not in nodes or nodes[output]['kind']!='Output' or not nodes[output].get('enabled',True):fail('GRAPH_OUTPUT_REQUIRED',output)
    active={key for key,value in nodes.items() if value.get('enabled',True)}
    if sum(nodes[n]['kind']=='Root' for n in active)!=1 or sum(nodes[n]['kind']=='Output' for n in active)!=1:fail('GRAPH_SINGLE_ROOT_OUTPUT_REQUIRED')
    ui=document.get('ui',{})
    if not isinstance(ui,dict) or set(ui)-{'positions'}:fail('GRAPH_UI_SCHEMA')
    positions=ui.get('positions',{})
    if not isinstance(positions,dict) or set(positions)-set(nodes):fail('GRAPH_UI_NODE_REFERENCE')
    for key,xy in positions.items():
        if not isinstance(xy,list) or len(xy)!=2 or not all(finite(v) and abs(v)<=100000 for v in xy):fail('GRAPH_UI_COORDINATES',key)
    incoming={name:{} for name in nodes};seen=set()
    for edge in edges:
        if not isinstance(edge,dict) or set(edge)!={'from','to'}:fail('GRAPH_LINK_SCHEMA')
        ends=[]
        for key in ('from','to'):
            value=edge[key]
            if not isinstance(value,str) or '.' not in value:fail('GRAPH_LINK_ENDPOINT')
            name,pin=value.rsplit('.',1)
            if name not in nodes:fail('GRAPH_LINK_NODE_MISSING',name)
            ends.append((name,pin))
        (src,sp),(dst,dp)=ends
        if sp!='out' or nodes[src]['kind']=='Output' or dp not in INPUTS.get(nodes[dst]['kind'],{}):fail('GRAPH_PIN_UNKNOWN',dst)
        if (src,dst,dp) in seen:fail('GRAPH_DUPLICATE_LINK',dst)
        seen.add((src,dst,dp));refs=incoming[dst].setdefault(dp,[])
        if refs and not(nodes[dst]['kind']=='Output' and dp=='layers'):fail('GRAPH_INPUT_MULTIPLE_PRODUCERS',dst)
        refs.append(src)
    order=[];visiting=set();visited=set()
    def visit(name):
        if name not in active:fail('GRAPH_DISABLED_INPUT',name)
        if name in visiting:fail('GRAPH_CYCLE',name)
        if name in visited:return
        visiting.add(name)
        for port in sorted(incoming[name]):
            for src in sorted(incoming[name][port]):visit(src)
        visiting.remove(name);visited.add(name);order.append(name)
    visit(output)
    if active!=visited:fail('GRAPH_UNCONNECTED_NODE',sorted(active-visited)[0])
    results={};ops=[];origins=[];inputs=[];writers=set();constraints=[];materials={}
    def emit(node,op,**values):ops.append(dict(op=op,**values));origins.append(node)
    def params(node,allowed,required=()):
        p=nodes[node].get('params',{})
        if set(p)-set(allowed) or set(required)-set(p):fail('GRAPH_PARAMETER_SCHEMA',node)
        return p
    def get(node,pin,kind,unit=None):
        rule=INPUTS[nodes[node]['kind']][pin]
        if (kind,unit)!=rule:raise AssertionError('Graph implementation/catalogue drift:'+nodes[node]['kind']+'.'+pin)
        links=incoming[node].get(pin,[])
        if len(links)!=1:fail('GRAPH_INPUT_REQUIRED',node,pin)
        value=results[links[0]]
        if value.kind not in kind or (unit is not None and value.unit!=unit):
            fail('GRAPH_TYPE_OR_UNIT_MISMATCH',node,dict(pin=pin,actual=value.kind,unit=value.unit,expected=kind,expected_unit=unit))
        return value
    def write(node,layer,field):
        if (layer,field) in writers:fail('GRAPH_FIELD_MULTIPLE_WRITERS',node,layer+'.'+field)
        writers.add((layer,field))
    for name in order:
        kind=nodes[name]['kind'];value=None
        if kind=='Root':
            p=params(name,('file','sha256','pack'),('file','sha256'))
            file=project_input(project,p['file'],p['sha256'],name);inputs.append((str(file),p['sha256']))
            if p.get('pack') is not None:
                pack=p['pack']
                if not isinstance(pack,dict) or set(pack)!={'file','sha256'}:fail('GRAPH_PACK_SCHEMA',name)
                resource=project_input(project,pack['file'],pack['sha256'],name);inputs.append((str(resource),pack['sha256']))
                emit(name,'pack.open',path=pack['file'])
            emit(name,'load',path=p['file']);value=Value('effect',name)
        elif kind=='Number':
            p=params(name,('value','unit'),('value',));unit=p.get('unit','unitless')
            if unit not in UNITS or not finite(p['value']):fail('GRAPH_NUMBER_OR_UNIT',name)
            value=Value('number',p['value'],unit)
        elif kind=='Color':
            p=params(name,('rgba',),('rgba',));rgba=p['rgba']
            if not isinstance(rgba,list) or len(rgba)!=4 or not all(finite(v) and 0<=v<=1 for v in rgba):fail('GRAPH_COLOR',name)
            value=Value('color',tuple(rgba))
        elif kind=='Curve':
            p=params(name,('x','y','min','max','unit','domain'),('x','y','min','max','unit','domain'))
            if p['unit'] not in UNITS or p['domain'] not in ('NORMALIZED_LIFETIME','NORMALIZED_PATH'):fail('GRAPH_CURVE_DOMAIN',name)
            x,y=p['x'],p['y']
            if not isinstance(x,list) or not isinstance(y,list) or not 2<=len(x)<=256 or len(x)!=len(y):fail('GRAPH_CURVE_KEYS',name)
            if not all(finite(v) and 0<=v<=1 for v in x+y) or x[0]!=0 or x[-1]!=1 or any(b<=a for a,b in zip(x,x[1:])):fail('GRAPH_CURVE_KEYS',name)
            if not finite(p['min']) or not finite(p['max']) or p['min']>=p['max']:fail('GRAPH_CURVE_RANGE',name)
            value=Value('curve',p,p['unit'])
        elif kind in ('Texture','Mesh'):
            p=params(name,('resource',),('resource',));resource=p['resource']
            if not isinstance(resource,str) or not resource or len(resource)>256 or resource.startswith('@'):fail('GRAPH_RESOURCE_ID',name)
            value=Value(kind.lower(),resource)
        elif kind=='MaterialInstance':
            p=params(name,('file','sha256','overrides'),('file','sha256'))
            file=project_input(project,p['file'],p['sha256'],name)
            inputs.append((str(file),p['sha256']))
            try:
                try:from .vfx_material_assets import compile_instance,MaterialAssetError,MAX_BYTES as material_limit
                except ImportError:from vfx_material_assets import compile_instance,MaterialAssetError,MAX_BYTES as material_limit
                with file.open('rb') as stream:raw=stream.read(material_limit+1)
                # Validate drafts before binding, even if the graph targets a layer later.
                checked=compile_instance(raw,p.get('overrides',{}),'validation.target')
            except MaterialAssetError as error:fail('GRAPH_MATERIAL_ASSET_REJECTED',name,error.receipt)
            materials[name]={key:checked[key] for key in
                ('label','description','master_id','master_revision','master_sha256','parameters','overrides','effective_values')}
            value=Value('material',checked)
        elif kind=='Emitter':
            p=params(name,('layer','create','module_edits'),('layer',));get(name,'effect',('effect',));layer=ident(p['layer'],name)
            create=p.get('create',False)
            if type(create)is not bool:fail('GRAPH_BOOLEAN',name)
            edits=p.get('module_edits',[])
            if not isinstance(edits,list) or len(edits)>32:fail('GRAPH_MODULE_EDIT_BUDGET',name)
            emit(name,'layer.add' if create else 'layer.require',id=layer);touched=set()
            for edit in edits:
                if not isinstance(edit,dict) or not isinstance(edit.get('action'),str):fail('GRAPH_MODULE_EDIT_SCHEMA',name)
                action=edit['action'];fields=MODULE_EDIT_FIELDS.get(action)
                if fields is None or set(edit)!=({'action','module_id'}|set(fields)):fail('GRAPH_MODULE_EDIT_SCHEMA',name)
                module=ident(edit['module_id'],name)
                if module not in touched:write(name,layer,'module:'+module);touched.add(module)
                values={key:edit[key] for key in fields}
                if action in ('add','set'):
                    if not isinstance(values['type'],str) or not all(finite(values[k]) for k in ('x','y','z','value')):
                        fail('GRAPH_MODULE_EDIT_SCHEMA',name)
                if action=='enabled' and type(values['enabled'])is not bool:fail('GRAPH_BOOLEAN',name)
                if action=='move' and (type(values['delta'])is not int or values['delta'] not in (-1,1)):
                    fail('GRAPH_MODULE_EDIT_MOVE',name)
                if action=='source':
                    if values['slot'] not in ('x','y','z','value'):fail('GRAPH_MODULE_SOURCE_SLOT',name)
                    validate_source(name,values['slot'],values['source'])
                    values=dict(slot=values['slot'],**values['source'])
                emit(name,'module.'+action,id=layer,module_id=module,**values)
            value=Value('emitter',layer)
        elif kind=='Output':
            p=params(name,('keep_selected',));get(name,'effect',('effect',));selected=[]
            for node in sorted(incoming[name].get('layers',[])):
                layer=results[node]
                if layer.kind!='emitter':fail('GRAPH_TYPE_OR_UNIT_MISMATCH',name,'layers')
                if layer.data not in selected:selected.append(layer.data)
            keep=p.get('keep_selected',False)
            if type(keep)is not bool:fail('GRAPH_BOOLEAN',name)
            if keep:
                # Event targets are reachable emitter dependencies even when only
                # the parent flow is wired directly to Output.layers.
                for result in results.values():
                    if result.kind=='emitter' and result.data not in selected:selected.append(result.data)
                if not selected:fail('GRAPH_KEEP_REQUIRES_LAYERS',name)
                emit(name,'layers.keep',ids=selected)
            emit(name,'validate');emit(name,'export');emit(name,'inspect');value=Value('output',None)
        else:
            layer=get(name,'emitter',('emitter',)).data;value=Value('emitter',layer)
            if kind=='MaterialBinding':
                params(name,());instance=get(name,'material',('material',)).data
                for command in instance['commands']:
                    op=command['op']
                    fields={'material.surface':('texture','blend','lighting'),'material.color':('color',),'material.gradient':('color',),
                        'material.flow_velocity':('flow_velocity',),'material.erosion':('erosion',),
                        'material.emission_mode':('emission_mode',)}.get(op)
                    if fields is None:
                        fields=('channel:'+command['channel'],) if op=='material.channel' else (command['field'],)
                    for field in fields:write(name,layer,field)
                    emit(name,op,**{key:(layer if key=='id' else value) for key,value in command.items() if key!='op'})
            elif kind in ('Size','MeshScale','Opacity'):
                p=params(name,('sources',));unit='metres' if kind=='Size' else 'unitless'
                inline=inline_sources(name,kind,p,incoming[name])
                parameter=None if 'value' in inline else get(name,'value',('number','curve'),unit)
                write(name,layer,'size' if kind!='Opacity' else 'opacity')
                if kind!='Opacity':constraints.append((name,layer,'MESH' if kind=='MeshScale' else 'NOT_MESH'))
                if parameter is None:
                    if kind=='Opacity':emit(name,'material.source',id=layer,field='opacity',**inline['value'])
                    else:emit(name,'layer.size_source',id=layer,**inline['value'])
                    results[name]=value
                    continue
                if parameter.kind=='number':
                    if kind=='Opacity' and not 0<=parameter.data<=1:fail('GRAPH_OPACITY_RANGE',name)
                    if kind!='Opacity' and parameter.data<=0:fail('GRAPH_SIZE_RANGE',name)
                elif parameter.data['min']<0 or (kind=='Opacity' and parameter.data['max']>1):fail('GRAPH_CURVE_TARGET_RANGE',name)
                if parameter.kind=='number':
                    if kind!='Opacity':emit(name,'layer.size',id=layer,value=parameter.data)
                    else:emit(name,'material.scalar',id=layer,field='opacity',value=parameter.data)
                else:
                    p=parameter.data
                    if p['domain']!='NORMALIZED_LIFETIME':fail('GRAPH_CURVE_TARGET_DOMAIN',name)
                    emit(name,'gesture',id=layer,target='SIZE' if kind!='Opacity' else 'OPACITY',curve_id=name,
                         x=p['x'],y=p['y'],min=p['min'],max=p['max'],smoothing=0,max_deviation=0)
            elif kind=='RibbonWidth':
                params(name,());parameter=get(name,'value',('number','curve'),'unitless');write(name,layer,'ribbon_width')
                if parameter.kind=='curve':
                    p=parameter.data
                    if p['domain']!='NORMALIZED_PATH':fail('GRAPH_CURVE_TARGET_DOMAIN',name)
                else:
                    number=parameter.data
                    if not 0<=number<=64:fail('GRAPH_WIDTH_PROFILE_RANGE',name)
                    p=dict(x=[0,1],y=[0,0],min=number,max=number+1)
                emit(name,'gesture',id=layer,target='RIBBON_WIDTH',curve_id=name,x=p['x'],y=p['y'],min=p['min'],max=p['max'],smoothing=0,max_deviation=0)
            elif kind=='Tint':
                params(name,());rgba=get(name,'value',('color',)).data;write(name,layer,'color')
                emit(name,'material.color',id=layer,r=rgba[0],g=rgba[1],b=rgba[2],a=rgba[3])
            elif kind=='TextureBinding':
                p=params(name,('columns','rows'),('columns','rows'));texture=get(name,'texture',('texture',)).data
                if any(type(v)is not int or not 1<=v<=16 for v in (p['columns'],p['rows'])):fail('GRAPH_ATLAS_GRID',name)
                write(name,layer,'texture');emit(name,'layer.texture',id=layer,texture=texture,columns=p['columns'],rows=p['rows'])
            elif kind=='MeshBinding':
                params(name,());mesh=get(name,'mesh',('mesh',)).data;write(name,layer,'mesh');emit(name,'layer.mesh',id=layer,mesh=mesh)
            elif kind=='Renderer':
                p=params(name,('renderer',),('renderer',))
                if not isinstance(p['renderer'],str):fail('GRAPH_RENDERER_NAME',name)
                write(name,layer,'renderer');emit(name,'layer.renderer',id=layer,renderer=p['renderer'])
            elif kind=='Space':
                p=params(name,('space',),('space',))
                if not isinstance(p['space'],str):fail('GRAPH_SPACE_NAME',name)
                write(name,layer,'space');emit(name,'layer.space',id=layer,space=p['space'])
            elif kind=='Spawn':
                p=params(name,('shape','budget','lifetime','radius'),('shape','budget','lifetime','radius'))
                if not isinstance(p['shape'],str) or type(p['budget'])is not int or not finite(p['lifetime']) or not finite(p['radius']):fail('GRAPH_SPAWN_INPUT',name)
                write(name,layer,'spawn');emit(name,'layer.spawn',id=layer,shape=p['shape'])
                emit(name,'layer.emission',id=layer,budget=p['budget'],lifetime=p['lifetime'],radius=p['radius'])
            elif kind=='Channel':
                p=params(name,('channel','emission_mode','flow_speed_u','flow_speed_v'),('channel',))
                if not isinstance(p['channel'],str):fail('GRAPH_CHANNEL_NAME',name)
                mode=p.get('emission_mode')
                if 'emission_mode' in p and (p['channel']!='EMISSIVE' or mode not in ('SCALAR','DENSITY_RGB')):
                    fail('GRAPH_EMISSION_MODE',name)
                flow_keys={'flow_speed_u','flow_speed_v'}&set(p)
                if flow_keys and (flow_keys!={'flow_speed_u','flow_speed_v'} or p['channel']!='FLOW'
                        or not all(finite(p[k]) and -8<=p[k]<=8 for k in flow_keys)):
                    fail('GRAPH_FLOW_VELOCITY',name)
                texture=get(name,'texture',('texture',)).data
                strength=get(name,'strength',('number',),'unitless').data;write(name,layer,'channel:'+p['channel'])
                # Leaving RGB must disable its sampler requirement BEFORE removing
                # the channel; entering RGB needs that valid sampler installed first.
                if mode=='SCALAR':emit(name,'material.emission_mode',id=layer,mode=mode)
                emit(name,'material.channel',id=layer,channel=p['channel'],resource=texture,strength=strength)
                if flow_keys:
                    write(name,layer,'flow_velocity')
                    emit(name,'material.flow_velocity',id=layer,u=p['flow_speed_u'],v=p['flow_speed_v'])
                if mode=='DENSITY_RGB':emit(name,'material.emission_mode',id=layer,mode=mode)
            elif kind in ('Velocity','Position','Drag'):
                p=params(name,('module_id','replace','sources','module_enabled'),('module_id',));module=ident(p['module_id'],name)
                replace=p.get('replace',False)
                if type(replace)is not bool:fail('GRAPH_BOOLEAN',name)
                module_enabled=p.get('module_enabled',True)
                if type(module_enabled)is not bool:fail('GRAPH_BOOLEAN',name)
                inline=inline_sources(name,kind,p,incoming[name])
                write(name,layer,'module:'+module)
                if kind in ('Velocity','Position'):
                    unit='metres_per_second' if kind=='Velocity' else 'metres'
                    sources={pin:get(name,pin,('number','curve'),unit) for pin in ('x','y','z') if pin not in inline}
                    xyz=[sources[pin].data if pin in sources and sources[pin].kind=='number' else 0 for pin in ('x','y','z')];scalar=0
                    module_type='INITIAL_VELOCITY' if kind=='Velocity' else 'POSITION_OFFSET'
                else:
                    sources={} if 'value' in inline else {'value':get(name,'value',('number','curve'),'per_second')}
                    xyz=[0,0,0];scalar=sources['value'].data if 'value' in sources and sources['value'].kind=='number' else 0;module_type='DRAG'
                emit(name,'module.set' if replace else 'module.add',id=layer,module_id=module,type=module_type,x=xyz[0],y=xyz[1],z=xyz[2],value=scalar)
                for slot,spec in inline.items():emit(name,'module.source',id=layer,module_id=module,slot=slot,**spec)
                for slot,source in sources.items():
                    if source.kind!='curve':continue
                    curve=source.data
                    if curve['domain']!='NORMALIZED_LIFETIME':fail('GRAPH_CURVE_TARGET_DOMAIN',name)
                    values=[curve['min']+(curve['max']-curve['min'])*v for v in curve['y']]
                    if not all(finite(v) for v in values):fail('GRAPH_CURVE_TARGET_RANGE',name)
                    if kind=='Drag' and min(values)<0:fail('GRAPH_CURVE_TARGET_RANGE',name)
                    emit(name,'module.source',id=layer,module_id=module,slot=slot,
                         kind='CURVE_OVER_LIFETIME',times=curve['x'],values=values,interpolation='LINEAR')
                if not module_enabled:emit(name,'module.enabled',id=layer,module_id=module,enabled=False)
            elif kind in ('AtAge','OnCollision'):
                p=params(name,('event_id','action'),('event_id','action'));event=ident(p['event_id'],name)
                target=get(name,'target',('emitter',)).data
                if p['action'] not in ('SPAWN_CHILD','ENABLE_LAYER','DISABLE_LAYER'):fail('GRAPH_EVENT_ACTION_UNSUPPORTED',name)
                if p['action']=='SPAWN_CHILD' and target==layer:fail('GRAPH_EVENT_SELF_SPAWN',name)
                threshold=get(name,'seconds',('number',),'seconds').data if kind=='AtAge' else 0
                if threshold<0:fail('GRAPH_EVENT_NEGATIVE_AGE',name)
                write(name,layer,'event:'+event)
                emit(name,'event.bind',id=layer,event_id=event,trigger='ON_AGE' if kind=='AtAge' else 'ON_COLLISION',
                     action=p['action'],target=target,threshold=threshold)
        results[name]=value
    if len(ops)>128:fail('GRAPH_COMMAND_BUDGET')
    return Plan(json.dumps(ops,allow_nan=False),tuple(origins),hashlib.sha256(canonical.encode()).hexdigest(),tuple(inputs),tuple(constraints),json.dumps(materials,allow_nan=False))


def verify_inputs(plan):
    for path,sha in plan.inputs:
        file=Path(path)
        if not file.is_file() or str(file.resolve())!=path:fail('GRAPH_INPUT_CHANGED_BEFORE_EXECUTION')
        with file.open('rb') as stream:raw=stream.read(4*1024*1024+1)
        if len(raw)>4*1024*1024 or hashlib.sha256(raw).hexdigest()!=sha:
            fail('GRAPH_INPUT_CHANGED_BEFORE_EXECUTION')


def execute(plan,project):
    verify_inputs(plan)
    commands=plan.commands
    try:response=author_commands(project,dict(schema='solum.vfx.commands/v1',commands=list(commands)))
    except (OSError,ValueError) as error:fail('GRAPH_ADAPTER_FAILED',actual=str(error)[:512])
    if not isinstance(response.get('results'),list):fail('GRAPH_BACKEND_RESULT_SCHEMA')
    for index,row in enumerate(response['results']):
        if not isinstance(row,dict) or row.get('status')!='PASS':
            fail('GRAPH_BACKEND_REJECTED',plan.origins[index] if index<len(plan.origins) else 'GRAPH',row)
    if len(response['results'])!=len(commands):fail('GRAPH_BACKEND_RESULT_COUNT',actual=dict(expected=len(commands),actual=len(response['results'])))
    exported=[r['document'] for r in response['results'] if 'document' in r]
    if len(exported)!=1:fail('GRAPH_EXPORT_MISSING')
    renderers={layer['id']:layer['renderer'] for layer in response['results'][-1]['layers']}
    for node,layer,requirement in plan.constraints:
        mesh=renderers.get(layer)=='MESH'
        if (requirement=='MESH')!=mesh:fail('GRAPH_RENDERER_QUANTITY_MISMATCH',node,
            dict(layer=layer,renderer=renderers.get(layer),quantity='unitless mesh scale' if requirement=='MESH' else 'metre half-extent'))
    verify_inputs(plan)  # Reject source/pack changes during the downstream transaction.
    return dict(status='GRAPH_COMPILED',graph_sha256=plan.graph_sha256,document=exported[0],
                inspection=response['results'][-1],runtime_visual_status='NOT_RUN',
                materials=json.loads(plan.material_json),
                adapter_source_sha256=response['adapter_source_sha256'])


def from_preset(project,archetype,graph_id='effect'):
    """Capture template once as immutable .svfx input, not a mutable preset name."""
    project=Path(project).resolve(strict=True);ident(graph_id)
    response=author_commands(project,dict(schema='solum.vfx.commands/v1',commands=[
        dict(op='create',archetype=archetype),dict(op='export')]))['results']
    if any(row['status']!='PASS' for row in response):fail('GRAPH_TEMPLATE_REJECTED',actual=response)
    raw=response[-1]['document'].encode('utf-8');sha=hashlib.sha256(raw).hexdigest()
    directory=(project/'.graph_inputs').resolve()
    if project not in directory.parents:fail('GRAPH_INPUT_PATH_ESCAPE')
    directory.mkdir(exist_ok=True);file=directory/(sha+'.svfx')
    try:
        with file.open('xb') as out:out.write(raw)
    except FileExistsError:
        project_input(project,str(file.relative_to(project)),sha,'source')
    return dict(schema=SCHEMA,id=graph_id,nodes=[
        dict(id='source',kind='Root',params=dict(file=str(file.relative_to(project)),sha256=sha)),
        dict(id='output',kind='Output',params={})],links=[{'from':'source.out','to':'output.effect'}],output='output',
        ui=dict(positions={'source':[60,180],'output':[600,180]}))
