"""Graph semantics and canonical API lowering, not Graph UI/GPU quality proof."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
try:
    from .vfx_graph import GraphError,SCHEMA,lower,execute,encode,loads,from_preset
    from .vfx_author import run
except ImportError:
    from vfx_graph import GraphError,SCHEMA,lower,execute,encode,loads,from_preset
    from vfx_author import run


def link(a,b):return {'from':a,'to':b}


def size_graph(root):
    source=root/'base.svfx';source.write_text('host-only source snapshot')
    return dict(schema=SCHEMA,id='test',output='output',nodes=[
        dict(id='source',kind='Root',params=dict(file='base.svfx',sha256=hashlib.sha256(source.read_bytes()).hexdigest())),
        dict(id='emitter',kind='Emitter',params=dict(layer='smoke_body')),
        dict(id='amount',kind='Number',params=dict(value=.8,unit='metres')),
        dict(id='size',kind='Size',params={}),dict(id='output',kind='Output',params={})],links=[
            link('source.out','emitter.effect'),link('emitter.out','size.emitter'),
            link('amount.out','size.value'),link('size.out','output.layers'),link('source.out','output.effect')])


class GraphTests(unittest.TestCase):
    def test_emitter_module_edits_use_existing_stack_commands_and_document_transactions(self):
        try:from .vfx_graph_session import GraphSession
        except ImportError:from vfx_graph_session import GraphSession
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'FIRE');session=GraphSession(root,doc)
            baseline=session.compiled()['document']
            edits=[dict(action='add',module_id='edit.a',type='POSITION_OFFSET',x=0,y=0,z=0,value=0),
                dict(action='add',module_id='edit.b',type='POSITION_OFFSET',x=.1,y=0,z=0,value=0),
                dict(action='set',module_id='edit.a',type='POSITION_OFFSET',x=.2,y=0,z=0,value=0),
                dict(action='source',module_id='edit.a',slot='x',source=dict(kind='NOISE',min=.2,max=.3,frequency=1)),
                dict(action='enabled',module_id='edit.a',enabled=False),dict(action='move',module_id='edit.b',delta=-1),
                dict(action='remove',module_id='edit.b')]
            doc['nodes'].append(dict(id='emitter',kind='Emitter',params=dict(layer='fire_body',module_edits=edits)))
            doc['links'] += [link('source.out','emitter.effect'),link('emitter.out','output.layers')]
            direct=[dict(op='load',path=doc['nodes'][0]['params']['file']),
                dict(op='module.add',id='fire_body',module_id='edit.a',type='POSITION_OFFSET',x=0,y=0,z=0,value=0),
                dict(op='module.add',id='fire_body',module_id='edit.b',type='POSITION_OFFSET',x=.1,y=0,z=0,value=0),
                dict(op='module.set',id='fire_body',module_id='edit.a',type='POSITION_OFFSET',x=.2,y=0,z=0,value=0),
                dict(op='module.source',id='fire_body',module_id='edit.a',slot='x',kind='NOISE',min=.2,max=.3,frequency=1),
                dict(op='module.enabled',id='fire_body',module_id='edit.a',enabled=False),
                dict(op='module.move',id='fire_body',module_id='edit.b',delta=-1),
                dict(op='module.remove',id='fire_body',module_id='edit.b'),dict(op='export')]
            expected=run(root,dict(schema='solum.vfx.commands/v1',commands=direct))['results'][-1]['document']
            session.apply(doc,session.revision);self.assertEqual(session.compiled()['document'],expected)
            previous=session.state();invalid=copy.deepcopy(doc)
            invalid['nodes'][-1]['params']['module_edits'].append(dict(action='remove',module_id='missing'))
            with self.assertRaisesRegex(GraphError,'GRAPH_BACKEND_REJECTED'):session.apply(invalid,session.revision)
            self.assertEqual(session.state(),previous);self.assertEqual(session.compiled()['document'],expected)
            session.undo(session.revision);self.assertEqual(session.compiled()['document'],baseline)
            session.redo(session.revision);session.save('module.edits',session.revision)
            session.undo(session.revision);session.load('module.edits',session.revision)
            self.assertEqual(session.compiled()['document'],expected)

    def test_module_edit_schema_budget_and_multiple_writer_rejection(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=size_graph(root);emitter=doc['nodes'][1]
            for edits in [None,[dict(action='load',module_id='x')],
                    [dict(action='remove',module_id='x',path='outside')],
                    [dict(action='move',module_id='x',delta=0)],
                    [dict(action='enabled',module_id='x',enabled='true')],
                    [dict(action='remove',module_id='x')]*33]:
                emitter['params']['module_edits']=edits
                with self.assertRaises(GraphError):lower(doc,root)
            emitter['params']['module_edits']=[dict(action='remove',module_id='same')]
            doc['nodes'].append(dict(id='other',kind='Emitter',params=dict(layer='smoke_body',
                module_edits=[dict(action='remove',module_id='same')])))
            doc['links'] += [link('source.out','other.effect'),link('other.out','output.layers')]
            with self.assertRaisesRegex(GraphError,'GRAPH_FIELD_MULTIPLE_WRITERS'):lower(doc,root)

    def test_module_mute_is_runtime_state_not_disconnected_graph_node(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'FIRE')
            doc['nodes'] += [dict(id='emitter',kind='Emitter',params=dict(layer='fire_body')),
                dict(id='motion',kind='Position',params=dict(module_id='muted.offset',module_enabled=False,
                    sources={k:dict(kind='CONSTANT',value=.2) for k in ('x','y','z')}))]
            doc['links'] += [link('source.out','emitter.effect'),link('emitter.out','motion.emitter'),
                link('motion.out','output.layers')]
            compiled=execute(lower(doc,root),root)
            module=next(m for layer in compiled['inspection']['layers'] if layer['id']=='fire_body'
                for m in layer['module_stack'] if m['id']=='muted.offset')
            self.assertFalse(module['enabled']);self.assertEqual(module['stage'],'INITIALIZE')
            self.assertEqual(module['source_kinds'],dict(x='CONSTANT',y='CONSTANT',z='CONSTANT',value='CONSTANT'))
            doc['nodes'][-1]['params']['module_enabled']='false'
            with self.assertRaisesRegex(GraphError,'GRAPH_BOOLEAN'):lower(doc,root)

    def test_inline_size_opacity_sources_use_canonical_owners_and_keep_renderer_contract(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'FIRE')
            size=dict(kind='NOISE',min=.2,max=.8,frequency=2)
            opacity=dict(kind='CURVE_OVER_LIFETIME',times=[0,.2,1],values=[0,1,0],
                interpolation='CUBIC',arrive=[0,0,0],leave=[0,0,0])
            doc['nodes'] += [dict(id='emitter',kind='Emitter',params=dict(layer='fire_body')),
                dict(id='size',kind='Size',params=dict(sources=dict(value=size))),
                dict(id='opacity',kind='Opacity',params=dict(sources=dict(value=opacity)))]
            doc['links'] += [link('source.out','emitter.effect'),link('emitter.out','size.emitter'),
                link('size.out','opacity.emitter'),link('opacity.out','output.layers')]
            actual=execute(lower(doc,root),root)['document']
            expected=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='load',path=doc['nodes'][0]['params']['file']),
                dict(op='layer.size_source',id='fire_body',**size),
                dict(op='material.source',id='fire_body',field='opacity',**opacity),dict(op='export')]))['results'][-1]['document']
            self.assertEqual(actual,expected)
            doc['nodes'][-2]['kind']='MeshScale'
            with self.assertRaisesRegex(GraphError,'GRAPH_RENDERER_QUANTITY_MISMATCH'):execute(lower(doc,root),root)

    def test_inline_motion_sources_preserve_existing_api_document_and_atomic_history(self):
        try:from .vfx_graph_session import GraphSession
        except ImportError:from vfx_graph_session import GraphSession
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'FIRE');session=GraphSession(root,doc)
            baseline=session.compiled()['document']
            sources=dict(x=dict(kind='RANDOM_RANGE',min=-1,max=1),
                y=dict(kind='NOISE',min=0,max=2,frequency=3),
                z=dict(kind='SIMPLE_FORMULA',formula='HALF_SINE',scale=2,bias=0,frequency=1))
            doc['nodes'] += [dict(id='emitter',kind='Emitter',params=dict(layer='fire_body')),
                dict(id='motion',kind='Velocity',params=dict(module_id='studio.motion',sources=sources)),
                dict(id='drag',kind='Drag',params=dict(module_id='studio.drag',sources=dict(
                    value=dict(kind='CURVE_OVER_LIFETIME',times=[0,.4,1],values=[0,2,0])))),
                dict(id='position',kind='Position',params=dict(module_id='studio.position',sources={
                    k:dict(kind='CONSTANT',value=v) for k,v in zip(('x','y','z'),(0,.2,0))}))]
            doc['links'] += [link('source.out','emitter.effect'),link('emitter.out','motion.emitter'),
                link('motion.out','drag.emitter'),link('drag.out','position.emitter'),link('position.out','output.layers')]
            direct=[dict(op='load',path=doc['nodes'][0]['params']['file'])]
            for module,typ,specs in [('studio.motion','INITIAL_VELOCITY',sources),
                    ('studio.drag','DRAG',doc['nodes'][-2]['params']['sources']),
                    ('studio.position','POSITION_OFFSET',doc['nodes'][-1]['params']['sources'])]:
                direct.append(dict(op='module.add',id='fire_body',module_id=module,type=typ,x=0,y=0,z=0,value=0))
                for slot,spec in specs.items():direct.append(dict(op='module.source',id='fire_body',module_id=module,slot=slot,**spec))
            direct.append(dict(op='export'))
            expected=run(root,dict(schema='solum.vfx.commands/v1',commands=direct))['results'][-1]['document']
            session.apply(doc,session.revision);self.assertEqual(session.compiled()['document'],expected)
            before=session.state();invalid=copy.deepcopy(doc)
            invalid['nodes'][-2]['params']['sources']['value']['times']=[0,.8,.4]
            with self.assertRaisesRegex(GraphError,'GRAPH_BACKEND_REJECTED'):session.apply(invalid,session.revision)
            self.assertEqual(session.state(),before);self.assertEqual(session.compiled()['document'],expected)
            session.undo(session.revision);self.assertEqual(session.compiled()['document'],baseline)
            session.redo(session.revision);self.assertEqual(session.compiled()['document'],expected)
            session.save('inline.motion',session.revision)
            session.undo(session.revision);session.load('inline.motion',session.revision)
            self.assertEqual(session.compiled()['document'],expected)

    def test_inline_source_conflict_schema_and_catalogue(self):
        try:from .vfx_graph import catalogue
        except ImportError:from vfx_graph import catalogue
        rule=next(n for n in catalogue()['nodes'] if n['kind']=='Drag')
        pin=next(p for p in rule['inputs'] if p['pin']=='value')
        self.assertTrue(pin['inline_source']);self.assertFalse(pin['required'])
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=size_graph(root)
            doc['nodes'][2]['params']['unit']='per_second'
            doc['nodes'][3]=dict(id='size',kind='Drag',params=dict(module_id='drag',sources={
                'value':dict(kind='CONSTANT',value=.2)}))
            with self.assertRaisesRegex(GraphError,'GRAPH_INPUT_MULTIPLE_PRODUCERS'):lower(doc,root)
            doc['nodes'].pop(2);doc['links'].pop(2)
            for spec in [dict(kind='CONSTANT',value=True),dict(kind='CONSTANT',value=1,op='load'),
                    dict(kind='WORLD_VALUE',value=1),dict(kind='NOISE',min=0,max=1),
                    dict(kind='CONSTANT',value='one')]:
                doc['nodes'][2]['params']['sources']['value']=spec
                with self.assertRaisesRegex(GraphError,'GRAPH_PARAMETER_SOURCE_SCHEMA'):lower(doc,root)

    def test_motion_curves_lower_to_existing_module_sources_and_reject_wrong_domain(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for kind,unit in [('Velocity','metres_per_second'),('Position','metres'),('Drag','per_second')]:
                doc=size_graph(root)
                doc['nodes'][2]=dict(id='amount',kind='Curve',params=dict(
                    x=[0,.3,1],y=[0,1,.5],min=0,max=2,unit=unit,domain='NORMALIZED_LIFETIME'))
                doc['nodes'][3]=dict(id='size',kind=kind,params=dict(module_id='authored.motion'))
                if kind!='Drag':
                    doc['links'][2]=link('amount.out','size.x')
                    doc['nodes'].append(dict(id='zero',kind='Number',params=dict(value=0,unit=unit)))
                    doc['links'] += [link('zero.out','size.y'),link('zero.out','size.z')]
                plan=lower(doc,root)
                source=next(c for c in plan.commands if c['op']=='module.source')
                self.assertEqual(source,dict(op='module.source',id='smoke_body',module_id='authored.motion',
                    slot='value' if kind=='Drag' else 'x',kind='CURVE_OVER_LIFETIME',
                    times=[0,.3,1],values=[0,2,1],interpolation='LINEAR'))
                doc['nodes'][2]['params']['domain']='NORMALIZED_PATH'
                with self.assertRaisesRegex(GraphError,'GRAPH_CURVE_TARGET_DOMAIN'):lower(doc,root)

    def test_motion_curve_session_uses_canonical_document_history_and_reopen(self):
        try:from .vfx_graph_session import GraphSession
        except ImportError:from vfx_graph_session import GraphSession
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'FIRE')
            session=GraphSession(root,doc);baseline=session.compiled()['document']
            doc['nodes'] += [dict(id='emitter',kind='Emitter',params=dict(layer='fire_body')),
                dict(id='curve',kind='Curve',params=dict(x=[0,.4,1],y=[0,1,0],min=0,max=2,
                    unit='per_second',domain='NORMALIZED_LIFETIME')),
                dict(id='drag',kind='Drag',params=dict(module_id='studio.drag'))]
            doc['links'] += [link('source.out','emitter.effect'),link('emitter.out','drag.emitter'),
                link('curve.out','drag.value'),link('drag.out','output.layers')]
            expected=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='load',path=doc['nodes'][0]['params']['file']),
                dict(op='module.add',id='fire_body',module_id='studio.drag',type='DRAG',x=0,y=0,z=0,value=0),
                dict(op='module.source',id='fire_body',module_id='studio.drag',slot='value',
                    kind='CURVE_OVER_LIFETIME',times=[0,.4,1],values=[0,2,0],interpolation='LINEAR'),
                dict(op='export')]))['results'][-1]['document']
            session.apply(doc,session.revision)
            self.assertEqual(session.compiled()['document'],expected)
            previous=session.state();invalid=copy.deepcopy(doc)
            invalid['nodes'][-2]['params']['min']=-1
            with self.assertRaisesRegex(GraphError,'GRAPH_CURVE_TARGET_RANGE'):
                session.apply(invalid,session.revision)
            self.assertEqual(session.state(),previous)
            self.assertEqual(session.compiled()['document'],expected)
            session.undo(session.revision);self.assertEqual(session.compiled()['document'],baseline)
            session.redo(session.revision);self.assertEqual(session.compiled()['document'],expected)
            session.save('motion',session.revision)
            session.undo(session.revision);session.load('motion',session.revision)
            self.assertEqual(session.compiled()['document'],expected)

    def test_flow_channel_velocity_lowers_through_same_material_owner(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=size_graph(root)
            doc['nodes'][2]['params']=dict(value=.04,unit='unitless')
            doc['nodes'][3]=dict(id='size',kind='Channel',params=dict(channel='FLOW',flow_speed_u=.14,flow_speed_v=-.08))
            doc['nodes'].append(dict(id='flow',kind='Texture',params=dict(resource='effekseer_cc0.flow03')))
            doc['links'][2]=link('amount.out','size.strength');doc['links'].append(link('flow.out','size.texture'))
            command=next(c for c in lower(doc,root).commands if c['op']=='material.flow_velocity')
            self.assertEqual(command,dict(op='material.flow_velocity',id='smoke_body',u=.14,v=-.08))
            doc['nodes'][3]['params']['flow_speed_u']=9
            with self.assertRaisesRegex(GraphError,'GRAPH_FLOW_VELOCITY'):lower(doc,root)
            doc['nodes'][3]['params']['flow_speed_u']=.14;doc['nodes'][3]['params']['channel']='NORMAL'
            with self.assertRaisesRegex(GraphError,'GRAPH_FLOW_VELOCITY'):lower(doc,root)

    def test_emission_rgb_uses_canonical_mode_command_and_rejects_other_channels(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=size_graph(root)
            doc['nodes'][2]['params']=dict(value=4,unit='unitless')
            doc['nodes'][3]=dict(id='size',kind='Channel',params=dict(channel='EMISSIVE',emission_mode='DENSITY_RGB'))
            doc['nodes'].append(dict(id='ramp',kind='Texture',params=dict(resource='effekseer_cc0.gradient01')))
            doc['links'][2]=link('amount.out','size.strength')
            doc['links'].append(link('ramp.out','size.texture'))
            commands=lower(doc,root).commands
            mode=next(c for c in commands if c['op']=='material.emission_mode')
            self.assertEqual(mode,dict(op='material.emission_mode',id='smoke_body',mode='DENSITY_RGB'))
            self.assertLess(next(i for i,c in enumerate(commands) if c['op']=='material.channel'),commands.index(mode))
            doc['nodes'][3]['params']['emission_mode']='SCALAR'
            commands=lower(doc,root).commands
            self.assertLess(next(i for i,c in enumerate(commands) if c['op']=='material.emission_mode'),
                            next(i for i,c in enumerate(commands) if c['op']=='material.channel'))
            doc['nodes'][3]['params']['channel']='NORMAL'
            with self.assertRaisesRegex(GraphError,'GRAPH_EMISSION_MODE'):lower(doc,root)

    def test_emission_rgb_graph_executes_to_same_document_as_direct_commands(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'FIRE')
            doc['nodes'] += [dict(id='emitter',kind='Emitter',params=dict(layer='fire_body')),
                dict(id='ramp',kind='Texture',params=dict(resource='effekseer_cc0.gradient01')),
                dict(id='weight',kind='Number',params=dict(value=4,unit='unitless')),
                dict(id='emission',kind='Channel',params=dict(channel='EMISSIVE',emission_mode='DENSITY_RGB'))]
            doc['links'] += [link('source.out','emitter.effect'),link('emitter.out','emission.emitter'),
                link('ramp.out','emission.texture'),link('weight.out','emission.strength'),link('emission.out','output.layers')]
            actual=execute(lower(doc,root),root)
            expected=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='load',path=doc['nodes'][0]['params']['file']),
                dict(op='material.channel',id='fire_body',channel='EMISSIVE',resource='effekseer_cc0.gradient01',strength=4),
                dict(op='material.emission_mode',id='fire_body',mode='DENSITY_RGB'),dict(op='export')]))['results'][-1]['document']
            self.assertEqual(actual['document'],expected)
            self.assertTrue(expected.startswith('solum.vfx.authoring/v2\n'))
            source=root/'rgb.svfx';source.write_text(expected)
            doc['nodes'][0]['params']=dict(file=source.name,sha256=hashlib.sha256(source.read_bytes()).hexdigest())
            for node in doc['nodes']:
                if node['id']=='ramp':node['params']['resource']='none'
                if node['id']=='weight':node['params']['value']=0
                if node['id']=='emission':node['params']['emission_mode']='SCALAR'
            disabled=execute(lower(doc,root),root)
            self.assertTrue(disabled['document'].startswith('solum.vfx.authoring/v1\n'))

    def test_typed_lowering_detached_plan_and_json_roundtrip(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=size_graph(root);plan=lower(doc,root)
            self.assertEqual([c['op'] for c in plan.commands],['load','layer.require','layer.size','validate','export','inspect'])
            doc['nodes'][2]['params']['value']=12
            self.assertEqual(plan.commands[2]['value'],.8)
            exposed=plan.commands;exposed[2]['value']=30
            self.assertEqual(plan.commands[2]['value'],.8)
            self.assertEqual(lower(loads(encode(doc)),root).commands[2]['value'],12)

    def test_unit_type_and_domain_mismatches_have_node_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=size_graph(root)
            doc['nodes'][2]['params']['unit']='seconds'
            with self.assertRaises(GraphError) as error:lower(doc,root)
            self.assertEqual(error.exception.receipt['INPUT_STATE']['node_id'],'size')
            self.assertEqual(error.exception.receipt['REASON_CODE'],'GRAPH_TYPE_OR_UNIT_MISMATCH')
            doc['nodes'][2]=dict(id='amount',kind='Curve',params=dict(x=[0,1],y=[0,1],min=0,max=2,unit='metres',domain='NORMALIZED_PATH'))
            with self.assertRaisesRegex(GraphError,'GRAPH_CURVE_TARGET_DOMAIN'):lower(doc,root)
            doc['nodes'][2]['params']['domain']='NORMALIZED_LIFETIME'
            self.assertEqual(lower(doc,root).commands[2]['op'],'gesture')

    def test_cycles_duplicate_links_missing_pins_and_unknown_fields_reject(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);original=size_graph(root)
            variants=[]
            d=copy.deepcopy(original);d['links'].append(d['links'][0]);variants.append((d,'GRAPH_DUPLICATE_LINK'))
            d=copy.deepcopy(original);d['links'][2]=link('amount.out','size.unknown');variants.append((d,'GRAPH_PIN_UNKNOWN'))
            d=copy.deepcopy(original);d['nodes'][3]['params']['hidden']='code';variants.append((d,'GRAPH_PARAMETER_SCHEMA'))
            d=copy.deepcopy(original);d['links'][1]=link('size.out','size.emitter');variants.append((d,'GRAPH_CYCLE'))
            d=copy.deepcopy(original);d['links'].pop(2);d['nodes']=[n for n in d['nodes'] if n['id']!='amount'];variants.append((d,'GRAPH_INPUT_REQUIRED'))
            d=copy.deepcopy(original);d['nodes'][2]['params']['value']=float('nan');variants.append((d,'GRAPH_NONFINITE'))
            for doc,reason in variants:
                with self.subTest(reason=reason):
                    with self.assertRaisesRegex(GraphError,reason):lower(doc,root)

    def test_input_hash_escape_and_ui_only_semantics(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=size_graph(root);first=lower(doc,root)
            doc['ui']=dict(positions={'size':[200,400]});doc['nodes'][3]['label']='Readable label'
            second=lower(doc,root)
            self.assertEqual(first.commands,second.commands);self.assertNotEqual(first.graph_sha256,second.graph_sha256)
            (root/'base.svfx').write_text('changed')
            with self.assertRaisesRegex(GraphError,'GRAPH_INPUT_CHANGED'):lower(doc,root)
            doc['nodes'][0]['params']['file']='../outside.svfx'
            with self.assertRaisesRegex(GraphError,'GRAPH_INPUT_PATH_ESCAPE'):lower(doc,root)
            with self.assertRaisesRegex(GraphError,'GRAPH_INPUT_CHANGED_BEFORE_EXECUTION'):execute(first,root)

    def test_unordered_multiple_writers_reject(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=size_graph(root)
            doc['nodes'].append(dict(id='size2',kind='Size',params={}))
            doc['links'] += [link('emitter.out','size2.emitter'),link('amount.out','size2.value'),link('size2.out','output.layers')]
            with self.assertRaisesRegex(GraphError,'GRAPH_FIELD_MULTIPLE_WRITERS'):lower(doc,root)

    def test_real_graph_output_equals_independent_canonical_commands(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'SMOKE','smoke.graph')
            source=doc['nodes'][0]['params']['file']
            fixture=size_graph(root)
            doc['nodes']+=fixture['nodes'][1:4]
            doc['links']+=fixture['links'][:4]
            plan=lower(doc,root);actual=execute(plan,root)
            expected=run(root,dict(schema='solum.vfx.commands/v1',commands=[dict(op='load',path=source),
                dict(op='layer.require',id='smoke_body'),dict(op='layer.size',id='smoke_body',value=.8),
                dict(op='validate'),dict(op='export')]))['results'][-1]['document']
            self.assertEqual(actual['document'],expected);self.assertEqual(actual['runtime_visual_status'],'NOT_RUN')
            doc['nodes']=[dict(id='size',kind='Renderer',params=dict(renderer='VOLUME_HOOK')) if n['id']=='size' else n for n in doc['nodes']]
            doc['links']=[edge for edge in doc['links'] if edge['to']!='size.value']
            doc['nodes']=[node for node in doc['nodes'] if node['id']!='amount']
            with self.assertRaises(GraphError) as error:execute(lower(doc,root),root)
            self.assertEqual(error.exception.receipt['INPUT_STATE']['node_id'],'size')
            self.assertEqual(error.exception.receipt['REASON_CODE'],'GRAPH_BACKEND_REJECTED')
            self.assertIn('RENDERER_HOOK_NOT_EXECUTABLE',error.exception.receipt['ACTUAL']['REASON_CODE'])

    def test_duplicate_json_keys_reject(self):
        with self.assertRaisesRegex(GraphError,'GRAPH_DUPLICATE_JSON_KEY'):loads('{"schema":"x","schema":"y"}')
        with self.assertRaisesRegex(GraphError,'GRAPH_UTF8_INVALID'):encode(dict(label='\ud800'))
        with self.assertRaisesRegex(GraphError,'GRAPH_NESTING_LIMIT'):loads('['*2000+']'*2000)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=size_graph(root);doc['nodes'][2]['params']['value']=10**400
            with self.assertRaisesRegex(GraphError,'GRAPH_NUMBER_OR_UNIT'):lower(doc,root)

    def test_velocity_node_replaces_existing_module_through_same_api(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'SMOKE')
            doc['nodes'] += [dict(id='emitter',kind='Emitter',params=dict(layer='smoke_body')),
                dict(id='velocity',kind='Velocity',params=dict(module_id='buoyancy',replace=True))]
            doc['links'] += [link('source.out','emitter.effect'),link('emitter.out','velocity.emitter'),link('velocity.out','output.layers')]
            for axis,value in [('x',0),('y',.9),('z',0)]:
                doc['nodes'].append(dict(id=axis,kind='Number',params=dict(value=value,unit='metres_per_second')))
                doc['links'].append(link(axis+'.out','velocity.'+axis))
            actual=execute(lower(doc,root),root)
            expected=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='load',path=doc['nodes'][0]['params']['file']),
                dict(op='module.set',id='smoke_body',module_id='buoyancy',type='INITIAL_VELOCITY',x=0,y=.9,z=0,value=0),
                dict(op='export')]))['results'][-1]['document']
            self.assertEqual(actual['document'],expected)

    def test_mesh_scale_and_metre_size_are_not_interchangeable(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'SURFACE_REACTION')
            doc['nodes'] += [dict(id='emitter',kind='Emitter',params=dict(layer='stone_chips')),
                dict(id='amount',kind='Number',params=dict(value=.8,unit='metres')),dict(id='size',kind='Size',params={})]
            doc['links'] += [link('source.out','emitter.effect'),link('emitter.out','size.emitter'),
                link('amount.out','size.value'),link('size.out','output.layers')]
            with self.assertRaisesRegex(GraphError,'GRAPH_RENDERER_QUANTITY_MISMATCH'):execute(lower(doc,root),root)
            doc['nodes'][-1]['kind']='MeshScale';doc['nodes'][-2]['params']['unit']='unitless'
            self.assertEqual(execute(lower(doc,root),root)['status'],'GRAPH_COMPILED')

    def test_at_age_binding_target_dependency_and_seconds_type(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'FIRE')
            doc['nodes'][1]['params']['keep_selected']=True
            doc['nodes'] += [dict(id='parent',kind='Emitter',params=dict(layer='own.parent',create=True)),
                dict(id='child',kind='Emitter',params=dict(layer='own.child',create=True)),
                dict(id='delay',kind='Number',params=dict(value=.3,unit='seconds')),
                dict(id='event',kind='AtAge',params=dict(event_id='after_charge',action='SPAWN_CHILD'))]
            doc['links'] += [link('source.out','parent.effect'),link('source.out','child.effect'),
                link('parent.out','event.emitter'),link('child.out','event.target'),link('delay.out','event.seconds'),link('event.out','output.layers')]
            result=execute(lower(doc,root),root)
            self.assertEqual({r['id'] for r in result['inspection']['layers']},{'own.parent','own.child'})
            self.assertIn('after_charge',result['document'])
            doc['nodes'][-2]['params']['unit']='metres'
            with self.assertRaisesRegex(GraphError,'GRAPH_TYPE_OR_UNIT_MISMATCH'):lower(doc,root)
