"""Native UI projection of the EXISTING GraphSession; no recipe/runtime owner.

The snapshot has UI node indexes; every intent resolves against its exact graph
revision before editing a stable node ID. Layout is view state, not VFX truth.
"""
import hashlib
import math
try:
    from .vfx_graph import catalogue
except ImportError:
    from vfx_graph import catalogue


class NativeStudioSession:
    def __init__(self,session,preview,parameters=None):
        self.session=session;self.preview=preview;self.parameters=dict(parameters or {})
        self.ids=[];self.bindings={};self.pins=[];self.revision=None;self.last_reject=None

    def _native(self,command,**payload):
        compiled=self.session.compiled();document=compiled['document'];revision=self.session.revision
        reply=self.preview._request(dict(command=command,revision=revision,
            document_sha256=hashlib.sha256(document.encode()).hexdigest(),**payload))
        self.preview._accept(reply,document,revision,advancing=True)
        return reply

    def synchronize(self):
        self.preview.synchronize(self.session.compiled()['document'],self.session.revision)

    def snapshot(self):
        self.synchronize();graph=self.session.document();compiled=self.session.compiled()
        nodes=[];ids=[];bindings={}
        for node in graph['nodes']:
            if not node.get('enabled',True):continue
            ids.append(node['id']);index=len(ids)-1;kind=node['kind'];value=minimum=maximum=0
            label=node.get('label',kind);typ=1
            if kind=='MaterialInstance' and node['id'] in self.parameters:
                parameter=self.parameters[node['id']]
                descriptor=compiled['materials'][node['id']]
                matches=[p for p in descriptor['parameters'] if p['id']==parameter and p['type']=='number']
                if len(matches)!=1:raise ValueError('NATIVE_UI_PARAMETER_BINDING_NOT_NUMERIC')
                p=matches[0];value=descriptor['effective_values'][parameter];minimum=p['min'];maximum=p['max'];typ=3
                bindings[index]=(node['id'],parameter,minimum,maximum)
            position=graph.get('ui',{}).get('positions',{}).get(node['id'],[index*210,0])
            # Display layout does not alter canonical graph or effect data.
            nodes.append(dict(id=node['id'],label=label,type=typ,
                x=position[0],y=position[1],value=value,min=minimum,max=maximum))
        rules={n['kind']:n for n in catalogue()['nodes']};pins=[];metadata=[]
        def pin_color(types):
            return 0 if any(t in ('number','curve') for t in types) else 2 if any(t in ('texture','mesh') for t in types) else 3 if any(t in ('material','color') for t in types) else 1
        for node in graph['nodes']:
            if node['id'] not in ids:continue
            rule=rules[node['kind']];owner=ids.index(node['id'])
            for row,pin in enumerate(rule['inputs']):
                pin_id=node['id']+'.'+pin['pin']
                pins.append(dict(id=pin_id,label=pin['pin'],node=owner,type=pin_color(pin['types']),direction=0,row=row))
                metadata.append(dict(id=pin_id,direction=0,multiple=pin['multiple']))
            if rule['output'] is not None:
                pin_id=node['id']+'.out'
                pins.append(dict(id=pin_id,label=rule['output'],node=owner,type=pin_color([rule['output']]),direction=1,row=0))
                metadata.append(dict(id=pin_id,direction=1,multiple=False))
        lookup={pin['id']:i for i,pin in enumerate(pins)};links=[]
        for link in graph['links']:
            if link['from'] in lookup and link['to'] in lookup:links.extend([lookup[link['from']],lookup[link['to']]])
        reply=self._native('ui_snapshot',nodes=nodes,pins=pins,links=links)
        self.ids=ids;self.bindings=bindings;self.pins=metadata;self.revision=self.session.revision
        return reply

    def pointer(self,x,y,down):
        if type(down)is not bool or not all(type(v)in(int,float) and math.isfinite(v) for v in (x,y)):
            raise ValueError('NATIVE_UI_POINTER_INVALID')
        return self._native('ui_pointer',x=x,y=y,down=down)

    def _apply_graph(self,graph):
        try:self.session.apply(graph,self.session.revision)
        except ValueError as error:
            receipt=getattr(error,'receipt',{});self.last_reject=receipt
            actual=receipt.get('ACTUAL',{})
            if receipt.get('REASON_CODE')=='GRAPH_TYPE_OR_UNIT_MISMATCH' and isinstance(actual,dict):
                expected=' / '.join(actual.get('expected',[]));kind=actual.get('actual','unknown')
                message=f'This input needs {expected}, not {kind}. Use a matching output.'
            else:message=receipt.get('REASON_CODE',str(error)).replace('_',' ').capitalize()
            try:self._native('ui_status',message=message[:256],rejected=True)
            except (ValueError,OSError):pass # preserve the canonical causal reject
            raise

    def apply_intent(self,intent):
        if (not isinstance(intent,list) or len(intent)!=5 or
                any(type(v)not in(int,float) or not math.isfinite(v) for v in intent)):
            raise ValueError('NATIVE_UI_INTENT_SHAPE')
        code,revision,index,value,other=intent
        if code==0:return False
        if any(v!=int(v) for v in (code,revision,index)) or (code!=9 and other!=int(other)):
            raise ValueError('NATIVE_UI_INTENT_INTEGER_FIELDS')
        if revision!=self.revision or revision!=self.session.revision:
            raise ValueError('NATIVE_UI_STALE_INTENT')
        if code in (1,3):
            if index not in self.bindings:raise ValueError('NATIVE_UI_PARAMETER_NOT_BOUND')
            node_id,parameter,minimum,maximum=self.bindings[index]
            graph=self.session.document();node=next(n for n in graph['nodes'] if n['id']==node_id)
            overrides=node['params'].setdefault('overrides',{})
            if code==3:overrides.pop(parameter,None)
            else:
                if not minimum<=value<=maximum:raise ValueError('NATIVE_UI_PARAMETER_RANGE')
                overrides[parameter]=value
            self._apply_graph(graph)
        elif code==2:
            if not (0<=index<len(self.pins) and 0<=other<len(self.pins)):
                raise ValueError('NATIVE_UI_PIN_NOT_BOUND')
            source=self.pins[int(index)];target=self.pins[int(other)]
            if source['direction']!=1 or target['direction']!=0:
                raise ValueError('NATIVE_UI_PIN_DIRECTION')
            graph=self.session.document();edge={'from':source['id'],'to':target['id']}
            if edge not in graph['links']:
                if not target['multiple']:graph['links']=[e for e in graph['links'] if e['to']!=target['id']]
                graph['links'].append(edge)
                # Type/unit/cycle/resource validity stays with the canonical compiler.
                self._apply_graph(graph)
        elif code==5:
            self.preview.control(self.session.compiled()['document'],self.session.revision,'restart');return True
        elif code==9:
            if not 0<=index<len(self.ids):raise ValueError('NATIVE_UI_LAYOUT_NODE_NOT_BOUND')
            graph=self.session.document()
            graph.setdefault('ui',{}).setdefault('positions',{})[self.ids[int(index)]]=[value,other]
            # GraphSession recognizes view-only edits: same compiled document,
            # no JVM recompile and no native component replacement/restart.
            self._apply_graph(graph)
        elif code==6:self.session.undo(self.session.revision)
        elif code==7:self.session.redo(self.session.revision)
        elif code==8:self.session.save('effect.vfxgraph',self.session.revision)
        else:
            # No fake continuous playback. The disabled Play button emits none.
            raise ValueError('NATIVE_UI_INTENT_CAPABILITY_UNAVAILABLE:'+str(int(code)))
        self.last_reject=None;self.synchronize()
        # Caller refreshes snapshot after accepting the edit. Until then stale
        # UI intents are rejected; this also permits an exact-age world capture.
        return True
