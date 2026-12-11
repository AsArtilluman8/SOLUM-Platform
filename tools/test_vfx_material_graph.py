"""Master -> canonical graph commands. Native visual acceptance is separate."""
import copy
import hashlib
from pathlib import Path
import tempfile
import unittest
from .test_vfx_material_assets import master,raw
from .test_vfx_graph import size_graph,link
from .vfx_graph import lower,execute,from_preset,GraphError
from .vfx_graph_session import GraphSession
from .vfx_author import run


def bind(doc,root,overrides=None,source_master=None):
    source=root/'flow.material.json';source.write_bytes(raw(source_master or master()))
    doc['nodes']=[n for n in doc['nodes'] if n['id'] not in ('amount','size')]
    doc['nodes'] += [dict(id='material',kind='MaterialInstance',params=dict(file=source.name,
        sha256=hashlib.sha256(source.read_bytes()).hexdigest(),overrides=overrides or {})),
        dict(id='binding',kind='MaterialBinding',params={})]
    doc['links']=[link('source.out','emitter.effect'),link('source.out','output.effect'),
        link('emitter.out','binding.emitter'),link('material.out','binding.material'),link('binding.out','output.layers')]
    return doc


class MaterialGraphTests(unittest.TestCase):
    def test_master_lifetime_curve_matches_exact_existing_canonical_source(self):
        m=master();m['parameters'].append(dict(id='fade',label='Плавное исчезновение',description='Нормализованная жизнь.',
            type='curve',unit='unitless',min=0,max=1,default=dict(domain='NORMALIZED_LIFETIME',times=[0,.09,.7,1],values=[0,1,.5,0])))
        m['functions'].append(dict(kind='LifetimeCurve',inputs=dict(field='opacity',curve={'parameter':'fade'},gain=.8)))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'SMOKE')
            doc['nodes'].append(dict(id='emitter',kind='Emitter',params=dict(layer='smoke_body')))
            doc=bind(doc,root,source_master=m);actual=execute(lower(doc,root),root)
            direct=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='load',path=doc['nodes'][0]['params']['file']),
                dict(op='material.flow_velocity',id='smoke_body',u=.4,v=0),
                dict(op='material.erosion',id='smoke_body',mask='effekseer_cc0.noise03',scale_u=1,scale_v=1,scroll_u=0,scroll_v=0,invert=False),
                dict(op='material.source',id='smoke_body',field='opacity',kind='CURVE_OVER_LIFETIME',times=[0,.09,.7,1],values=[0,.8,.4,0]),
                dict(op='export')]))['results'][-1]['document']
            self.assertEqual(actual['document'],direct)
    def test_color_module_precedence_is_visible_not_claimed_as_material_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            rows=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='layer.add',id='surface'),dict(op='inspect'),
                dict(op='module.add',id='surface',module_id='color.authority',type='COLOR_OVER_LIFETIME',x=1,y=0,z=0,value=1),
                dict(op='inspect')]))['results']
            self.assertTrue(all(r['status']=='PASS' for r in rows))
            target=lambda row:next(l for l in row['layers'] if l['id']=='surface')['material_binding_state']
            self.assertEqual(target(rows[1])['color_owner'],'MATERIAL_COLOR_SOURCE')
            self.assertEqual(target(rows[3])['color_owner'],'COLOR_MODULE_OVERRIDES_MATERIAL')
    def test_bundled_master_enables_its_flow_and_erosion_dependencies(self):
        from .vfx_material_assets import bundled_masters,import_bundled_master
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'SMOKE')
            item=next(m for m in bundled_masters() if m['master_id']=='material.flow_erosion')
            ref=import_bundled_master(root,item['name'],item['master_sha256'])
            doc['nodes'] += [dict(id='emitter',kind='Emitter',params=dict(layer='smoke_body')),
                dict(id='material',kind='MaterialInstance',params=ref),dict(id='binding',kind='MaterialBinding',params={})]
            doc['links'] += [link('source.out','emitter.effect'),link('emitter.out','binding.emitter'),
                link('material.out','binding.material'),link('binding.out','output.layers')]
            session=GraphSession(root,doc);layer=session.compiled()['inspection']['layers'][0]
            self.assertEqual(layer['material_binding_state']['flow'],'FLOW_TIME_DEPENDENT')
            self.assertEqual(layer['material_binding_state']['erosion'],'EROSION_NONZERO_THRESHOLD')
            changed=session.document();changed['nodes'][-2]['params']['overrides']={'flow_strength':0,'dissolve':0}
            session.apply(changed,session.revision);states=session.compiled()['inspection']['layers'][0]['material_binding_state']
            self.assertEqual(states['flow'],'FLOW_DISABLED')
            self.assertEqual(states['erosion'],'EROSION_BYPASSED_THRESHOLD_ZERO')

    def test_all_bundled_surfaces_compile_and_roundtrip_through_existing_owners(self):
        from .vfx_material_assets import bundled_masters,import_bundled_master
        for item in bundled_masters():
            with self.subTest(master=item['master_id']),tempfile.TemporaryDirectory() as temp:
                root=Path(temp);doc=from_preset(root,'SMOKE')
                ref=import_bundled_master(root,item['name'],item['master_sha256'])
                doc['nodes'] += [dict(id='emitter',kind='Emitter',params=dict(layer='smoke_body')),
                    dict(id='material',kind='MaterialInstance',params=ref),dict(id='binding',kind='MaterialBinding',params={})]
                doc['links'] += [link('source.out','emitter.effect'),link('emitter.out','binding.emitter'),
                    link('material.out','binding.material'),link('binding.out','output.layers')]
                session=GraphSession(root,doc);compiled=session.compiled()
                self.assertEqual(compiled['materials']['material']['master_id'],item['master_id'])
                session.save('surface.graph.json',session.revision);session.load('surface.graph.json',session.revision)
                self.assertEqual(session.compiled()['document'],compiled['document'])
                material=compiled['inspection']['layers'][0]['material']
                if item['master_id']=='material.hdr_density_ramp':
                    self.assertEqual(material['features']['emissionMode'],'DENSITY_RGB')
    def test_typed_lowering_tracks_dependency_and_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=bind(size_graph(root),root,dict(speed=.7));plan=lower(doc,root)
            commands=plan.commands
            self.assertEqual(next(c for c in commands if c['op']=='material.flow_velocity')['u'],.7)
            self.assertIn(str(root/'flow.material.json'),[p for p,_ in plan.inputs])
            (root/'flow.material.json').write_bytes(raw(master())+b' ')
            with self.assertRaisesRegex(GraphError,'INPUT_CHANGED'):lower(doc,root)
            with self.assertRaisesRegex(GraphError,'INPUT_CHANGED_BEFORE_EXECUTION'):execute(plan,root)

    def test_bad_reference_and_override_are_node_specific(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=bind(size_graph(root),root,dict(speed=20))
            with self.assertRaises(GraphError) as error:lower(doc,root)
            self.assertEqual(error.exception.receipt['INPUT_STATE']['node_id'],'material')
            self.assertIn('MATERIAL_ASSET_REJECTED',str(error.exception))
            doc['nodes'][-2]['params']['file']='../outside.json'
            with self.assertRaisesRegex(GraphError,'INPUT_PATH_ESCAPE'):lower(doc,root)

    def test_real_canonical_execution_history_and_reopen(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);doc=from_preset(root,'FIRE')
            doc['nodes'].append(dict(id='emitter',kind='Emitter',params=dict(layer='fire_body')))
            doc=bind(doc,root);session=GraphSession(root,doc);before=session.compiled()
            self.assertEqual(before['materials']['material']['effective_values']['speed'],.4)
            direct=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='load',path=doc['nodes'][0]['params']['file']),
                dict(op='material.flow_velocity',id='fire_body',u=.4,v=0),
                dict(op='material.erosion',id='fire_body',mask='effekseer_cc0.noise03',scale_u=1,
                    scale_v=1,scroll_u=0,scroll_v=0,invert=False),dict(op='export')]))
            self.assertEqual(before['document'],direct['results'][-1]['document'])
            candidate=copy.deepcopy(doc);candidate['nodes'][-2]['params']['overrides']={'speed':1.2}
            session.apply(candidate,session.revision);changed=session.compiled()['document']
            self.assertNotEqual(before['document'],changed)
            session.undo(session.revision);self.assertEqual(before['document'],session.compiled()['document'])
            session.redo(session.revision);session.save('instance.graph.json',session.revision)
            session.load('instance.graph.json',session.revision)
            self.assertEqual(changed,session.compiled()['document'])
            session.apply(doc,session.revision)
            self.assertEqual(before['document'],session.compiled()['document'])


if __name__=='__main__':unittest.main()
