"""UI field descriptions for existing graph params,not another compiler/runtime.

Ranges/choices follow vfx_graph.lower and SolumVfxSystem enums. Numeric spans
outside semantic constraints are UI hints only;canonical Apply is authoritative.
"""
import math
from vfx_graph import UNITS


def describe(node):
    kind=node['kind'];p=node.get('params',{});fields=[];values={}
    def field(key,label,typ,value,**extra):
        fields.append(dict(id=node['id']+':'+key,field=key,label=label,type=typ,**extra))
        values[node['id']+':'+key]=value
    def number(key,label,value,unit='',integer=False,**extra):
        field(key,label,'number',value,min=extra.get('semantic_min',0 if extra.get('semantic_positive')else min(-100,value)),max=extra.get('semantic_max',max(100,value)),
              step=1 if integer else 0,unit=unit,presentations=['number'],integer=integer,**extra)
    def choice(key,label,value,options):field(key,label,'enum',value,choices=[dict(id=v,label=v)for v in options])
    field('@enabled','Нода включена','bool',node.get('enabled',True),readOnly=kind in('Root','Output'),readOnlyReason='Структурная нода графа')
    if kind=='Number':
        number('value','Значение',p['value']);choice('unit','Единицы',p.get('unit','unitless'),UNITS)
    elif kind=='Color':
        for i,name in enumerate(('R','G','B','A')):number('rgba.'+str(i),name,p['rgba'][i],semantic_min=0,semantic_max=1)
    elif kind=='Curve':
        number('min','Минимум',p['min']);number('max','Максимум',p['max'])
        choice('unit','Единицы',p['unit'],UNITS)
        choice('domain','Ось времени',p['domain'],('NORMALIZED_LIFETIME','NORMALIZED_PATH'))
    elif kind=='Emitter':
        field('layer','ID слоя','text',p['layer']);field('create','Создать новый слой','bool',p.get('create',False))
    elif kind=='Spawn':
        choice('shape','Форма рождения',p['shape'],('POINT','LINE','BOX','SPHERE','SHELL','HEMISPHERE','CONE','RING','DISC','MESH_SURFACE','MESH_VOLUME_SDF','BRANCHED_LINE'))
        number('budget','Количество частиц',p['budget'],integer=True,semantic_min=1)
        number('lifetime','Время жизни',p['lifetime'],'с',semantic_positive=True)
        number('radius','Радиус',p['radius'],'м',semantic_min=0)
    elif kind=='Renderer':choice('renderer','Отрисовка',p['renderer'],('SPRITE','FLIPBOOK','RIBBON','MESH','BEAM_LINE','LIGHT','DECAL_HOOK','VOLUME_HOOK'))
    elif kind=='Space':choice('space','Пространство',p['space'],('WORLD','ENTITY','SOCKET','PARENT','EVENT'))
    elif kind in('Position','Velocity','Drag'):
        field('module_id','ID модуля','text',p['module_id'])
        field('module_enabled','Модуль включён','bool',p.get('module_enabled',True))
        for slot,source in p.get('sources',{}).items():
            if source.get('kind')=='CONSTANT':number('sources.'+slot+'.value',slot.upper(),source['value'],'м/с'if kind=='Velocity'else'1/с'if kind=='Drag'else'м')
    # Resource/material IDs are references,not arbitrary paths or fake thumbnails.
    elif kind in('Texture','Mesh'):
        field('resource','ID ресурса','text',p.get('resource',''),readOnly=True,readOnlyReason='Выбор ресурса ещё не подключён')
    return fields,values


def set_property(node,key,value):
    fields,_=describe(node)
    field=next((f for f in fields if f['field']==key),None)
    if field is None and node['kind']=='Curve' and key[:2]in('x.','y.'):
        axis,index=key.split('.');index=int(index)
        if not 0<=index<len(node['params'][axis]):raise ValueError('CURVE_KEY_MISSING')
        if axis=='x' and index in(0,len(node['params']['x'])-1):raise ValueError('CURVE_ENDPOINT_TIME_READONLY')
        field=dict(type='number',semantic_min=0,semantic_max=1)
    if field is None or field.get('readOnly'):raise ValueError('GRAPH_PROPERTY_READONLY_OR_UNKNOWN')
    typ=field['type']
    if typ=='number':
        if type(value)not in(int,float)or not math.isfinite(value):raise ValueError('GRAPH_PROPERTY_NUMBER')
        if value<field.get('semantic_min',-math.inf)or value>field.get('semantic_max',math.inf)or(field.get('semantic_positive')and value<=0):raise ValueError('GRAPH_PROPERTY_RANGE')
        if field.get('integer'):
            if value!=int(value):raise ValueError('GRAPH_PROPERTY_INTEGER')
            value=int(value)
    elif typ=='bool':
        if type(value)is not bool:raise ValueError('GRAPH_PROPERTY_BOOL')
    elif typ=='enum':
        if value not in [c['id']for c in field['choices']]:raise ValueError('GRAPH_PROPERTY_ENUM')
    elif typ=='text':
        if not isinstance(value,str)or len(value)>256:raise ValueError('GRAPH_PROPERTY_TEXT')
    if key=='@enabled':node['enabled']=value;return
    parts=key.split('.');target=node['params']
    for part in parts[:-1]:target=target[int(part)]if isinstance(target,list)else target[part]
    last=parts[-1]
    target[int(last)if isinstance(target,list)else last]=value


def change_curve(node,action,index):
    if node['kind']!='Curve':raise ValueError('CURVE_NODE_REQUIRED')
    p=node['params'];x=p['x'];y=p['y']
    if action=='add':
        if len(x)>=256:raise ValueError('CURVE_KEY_BUDGET')
        at=max(range(1,len(x)),key=lambda i:x[i]-x[i-1])
        if x[at]<=x[at-1]:raise ValueError('CURVE_KEYS_NOT_ORDERED')
        x.insert(at,(x[at]+x[at-1])/2);y.insert(at,(y[at]+y[at-1])/2)
    elif action=='remove':
        if type(index)is not int or not 0<index<len(x)-1:raise ValueError('CURVE_ENDPOINT_PROTECTED')
        x.pop(index);y.pop(index)
    else:raise ValueError('CURVE_ACTION_UNKNOWN')
