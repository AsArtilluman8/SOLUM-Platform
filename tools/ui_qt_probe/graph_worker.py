#!/usr/bin/env python3
"""Host stdio adapter to the EXISTING GraphSession/compiler; no web UI/runtime."""
import hashlib
import json
from pathlib import Path
import sys
import copy
from functools import partial

worker_dir=Path(__file__).resolve().parent
# Bind-mounted harness paths differ from Termux's process namespace. Import
# through actual cwd when it is the same directory, preserving receipt keys.
if Path.cwd().samefile(worker_dir):worker_dir=Path.cwd().resolve()
sys.path.insert(0, str(worker_dir.parent))
import vfx_graph as graph_domain
from vfx_author import run as canonical_author
from vfx_graph import GraphError, catalogue, from_preset, loads
from vfx_graph_session import GraphSession
from graph_properties import describe,set_property,change_curve

def defaults(kind,ident):
    # Bounded frontend templates,not execution semantics. Same defaults as the
    # existing editor where available;compiler remains final authority.
    return copy.deepcopy(dict(Number=dict(value=1,unit='unitless'),Color=dict(rgba=[1,1,1,1]),
        Curve=dict(x=[0,1],y=[0,1],min=0,max=1,unit='unitless',domain='NORMALIZED_LIFETIME'),
        Emitter=dict(layer=ident,create=True),Size={},Opacity={},
        Renderer=dict(renderer='SPRITE'),Space=dict(space='WORLD'),
        Spawn=dict(shape='POINT',budget=32,lifetime=1,radius=0)).get(kind))


def initial_document(project):
    graph = from_preset(project, 'FIRE', 'qt.fire')
    graph['nodes'] += [
        dict(id='layer', kind='Emitter', params=dict(layer='fire_body')),
        dict(id='amount', kind='Number', params=dict(value=.7, unit='metres')),
        dict(id='offsetValue', kind='Number', params=dict(value=.2, unit='metres')),
        dict(id='size', kind='Size', params={}),
        dict(id='offset', kind='Position', params=dict(module_id='qt.offset', sources={
            axis: dict(kind='CONSTANT', value=0) for axis in ('y',)}))]
    graph['links'] += [{'from': a, 'to': b} for a,b in [
        ('source.out','layer.effect'),('layer.out','size.emitter'),
        ('amount.out','size.value'),('size.out','offset.emitter'),
        ('amount.out','offset.x'),('offsetValue.out','offset.z'),('offset.out','output.layers')]]
    graph['ui']['positions'] = dict(source=[20,120], layer=[255,120],
        amount=[255,370], offsetValue=[490,370],size=[490,120], offset=[725,120], output=[960,120])
    return graph


def main():
    project=Path(sys.argv[1]).resolve(strict=True)
    # Trusted host configuration only; run() rechecks source+artifact hashes.
    graph_domain.author_commands=partial(canonical_author,compiled_authoring=Path(sys.argv[2]))
    session=None
    draft=None;draft_revision=0
    rules={row['kind']:row for row in catalogue()['nodes']}
    def snapshot():
        graph=draft if draft is not None else session.document(); nodes=[]
        connected={end for link in graph['links'] for end in (link['from'],link['to'])}
        for index,node in enumerate(graph['nodes']):
            rule=rules[node['kind']];pins=[]
            for row,pin in enumerate(rule['inputs']):
                key=node['id']+'.'+pin['pin']
                pins.append(dict(id=key,label=pin['pin'],types=pin['types'],
                    unit=pin['unit'] or '',output=False,row=row,connected=key in connected,
                    multiple=pin['multiple']))
            if rule['output']:
                key=node['id']+'.out'
                pins.append(dict(id=key,label=rule['output'],types=[rule['output']],
                    unit=node.get('params',{}).get('unit',''),output=True,row=0,
                    connected=key in connected,multiple=False))
            x,y=graph.get('ui',{}).get('positions',{}).get(node['id'],[index*235,120])
            node_schema,node_values=describe(node)
            nodes.append(dict(id=node['id'],kind=node['kind'],label=node.get('label',node['kind']),
                x=x,y=y,pins=pins,params=node.get('params',{}),enabled=node.get('enabled',True),
                property_schema=node_schema,property_values=node_values))
        return dict(state=session.state(),nodes=nodes,links=graph['links'],
            draft=dict(active=draft is not None,revision=draft_revision,
                dirty=draft is not None and graph_domain.encode(draft)!=graph_domain.encode(session.document())),
            catalogue=[dict(kind=k,creatable=defaults(k,'preview')is not None)for k in rules if k not in ('Root','Output')],
            units=catalogue()['units'],
            compiled_sha256=hashlib.sha256(session.compiled()['document'].encode()).hexdigest(),
            render_status='NOT_CONNECTED_TO_FILAMENT',owner='EXISTING_GRAPH_SESSION')
    for raw in iter(lambda:sys.stdin.buffer.readline(1024*1024+1),b''):
        request={}
        try:
            if len(raw)>1024*1024:raise ValueError('REQUEST_BUDGET')
            request=loads(raw.decode('utf-8'))
            if not isinstance(request,dict):raise ValueError('REQUEST_OBJECT_REQUIRED')
            action=request.get('action')
            if action=='open':
                if session is None:session=GraphSession(project,initial_document(project))
            else:
                if session is None:raise ValueError('GRAPH_NOT_OPEN')
                revision=request.get('revision')
                if type(revision)is not int or revision!=session.revision:
                    raise ValueError('GRAPH_REVISION_CONFLICT')
                if type(request.get('draft_revision',0))is not int or request.get('draft_revision',0)!=draft_revision:
                    raise ValueError('GRAPH_DRAFT_REVISION_CONFLICT')
                graph=copy.deepcopy(draft)if draft is not None else session.document()
                def store(candidate):
                    nonlocal draft,draft_revision
                    graph_domain.encode(candidate) # byte/finite/nesting guard only,not compile.
                    if draft is not None:draft=candidate;draft_revision+=1
                    else:session.apply(candidate,revision)
                if action=='draft.begin':
                    if draft is not None:raise ValueError('GRAPH_DRAFT_ALREADY_OPEN')
                    draft=session.document();draft_revision+=1
                elif action=='draft.cancel':
                    if draft is None:raise ValueError('GRAPH_DRAFT_NOT_OPEN')
                    draft=None;draft_revision+=1
                elif action=='draft.apply':
                    if draft is None:raise ValueError('GRAPH_DRAFT_NOT_OPEN')
                    session.apply(draft,revision);draft=None;draft_revision+=1
                elif action=='draft.add':
                    if draft is None:raise ValueError('GRAPH_DRAFT_NOT_OPEN')
                    kind=request['kind'];params=defaults(kind,'preview')
                    if kind not in rules or params is None:raise ValueError('GRAPH_NODE_TEMPLATE_UNAVAILABLE')
                    if len(graph['nodes'])>=graph_domain.MAX_NODES:raise ValueError('GRAPH_NODE_BUDGET')
                    index=1
                    while 'draft'+str(index) in {n['id']for n in graph['nodes']}:index+=1
                    ident='draft'+str(index)
                    xy=[request.get('x',490),request.get('y',550)]
                    if not all(type(v)in(int,float)and abs(v)<=100000 for v in xy):raise ValueError('GRAPH_UI_COORDINATES')
                    graph['nodes'].append(dict(id=ident,kind=kind,params=defaults(kind,ident)))
                    graph.setdefault('ui',{}).setdefault('positions',{})[ident]=xy
                    store(graph)
                elif action=='draft.remove':
                    if draft is None:raise ValueError('GRAPH_DRAFT_NOT_OPEN')
                    node=next(n for n in graph['nodes']if n['id']==request['node'])
                    if node['kind']in('Root','Output'):raise ValueError('GRAPH_STRUCTURAL_NODE_PROTECTED')
                    graph['nodes']=[n for n in graph['nodes']if n['id']!=node['id']]
                    graph['links']=[e for e in graph['links']if e['from'].rsplit('.',1)[0]!=node['id'] and e['to'].rsplit('.',1)[0]!=node['id']]
                    graph.get('ui',{}).get('positions',{}).pop(node['id'],None);store(graph)
                elif action=='unit':
                    if draft is None:raise ValueError('GRAPH_DRAFT_NOT_OPEN')
                    node=next(n for n in graph['nodes']if n['id']==request['node'])
                    if node['kind']not in('Number','Curve')or request['unit']not in catalogue()['units']:raise ValueError('GRAPH_UNIT_INVALID')
                    node['params']['unit']=request['unit'];store(graph)
                elif action=='number':
                    node=next(n for n in graph['nodes'] if n['id']==request['node'])
                    if node['kind']!='Number' or type(request['value'])not in(int,float):
                        raise ValueError('NUMBER_NODE_REQUIRED')
                    node['params']['value']=request['value'];store(graph)
                elif action in('property','curve'):
                    if draft is None:raise ValueError('GRAPH_DRAFT_NOT_OPEN')
                    node=next(n for n in graph['nodes']if n['id']==request['node'])
                    if action=='property':set_property(node,request['field'],request['value'])
                    else:change_curve(node,request['operation'],request.get('index'))
                    store(graph)
                elif action=='move':
                    if request['node'] not in {n['id']for n in graph['nodes']}:raise ValueError('NODE_MISSING')
                    graph.setdefault('ui',{}).setdefault('positions',{})[request['node']]=[request['x'],request['y']]
                    store(graph)
                elif action=='connect':
                    source=request['from'];target=request['to']
                    node_id,pin_name=target.rsplit('.',1)
                    node=next(n for n in graph['nodes'] if n['id']==node_id)
                    pin=next(p for p in rules[node['kind']]['inputs'] if p['pin']==pin_name)
                    # Same single-producer replacement policy as GraphInteractions.
                    # Canonical compiler, not this UI adapter, validates types/units/cycles.
                    graph['links']=[e for e in graph['links'] if pin['multiple'] or e['to']!=target]
                    if not any(e['from']==source and e['to']==target for e in graph['links']):
                        graph['links'].append({'from':source,'to':target})
                    if pin_name in node.get('params',{}).get('sources',{}):node['params']['sources'].pop(pin_name)
                    store(graph)
                elif action=='disconnect':
                    graph['links']=[e for e in graph['links'] if not(e['from']==request['from'] and e['to']==request['to'])]
                    store(graph)
                elif action in ('undo','redo'):
                    if draft is not None:raise ValueError('GRAPH_DRAFT_APPLY_OR_CANCEL_FIRST')
                    getattr(session,action)(revision)
                elif action in ('save','load'):
                    if draft is not None:raise ValueError('GRAPH_DRAFT_APPLY_OR_CANCEL_FIRST')
                    getattr(session,action)('qt.vfxgraph',revision)
                else:raise ValueError('ACTION_UNKNOWN')
            response=dict(accepted=True,snapshot=snapshot(),reason='DRAFT_UPDATED_NOT_APPLIED'if draft is not None else 'OWNER_ACCEPTED')
        except (GraphError,ValueError,KeyError,StopIteration,OSError,TypeError,AttributeError) as error:
            receipt=getattr(error,'receipt',{}) or dict(OWNER='UI_GRAPH_HOST_ADAPTER',
                REASON_CODE=str(error)[:120] or type(error).__name__,
                INPUT_STATE=dict(action=request.get('action')if isinstance(request,dict)else 'INVALID_SHAPE'),
                EXPECTED='VALID_REVISIONED_CANONICAL_REQUEST',ACTUAL=str(error)[:240],
                ACTION_TAKEN='KEEP_PREVIOUS_SESSION_AND_COMPILED_DOCUMENT')
            response=dict(accepted=False,reason=receipt['REASON_CODE'],receipt=receipt,snapshot=snapshot()if session else {})
        print(json.dumps(response,ensure_ascii=False,allow_nan=False),flush=True)


if __name__=='__main__':main()
