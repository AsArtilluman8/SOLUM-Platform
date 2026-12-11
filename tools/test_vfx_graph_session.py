"""Graph source transactions and persistence; no native visual acceptance claim."""
import copy
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
try:
    from . import vfx_graph_session as sessions
    from .vfx_graph import GraphError,from_preset,lower,execute,encode
except ImportError:
    import vfx_graph_session as sessions
    from vfx_graph import GraphError,from_preset,lower,execute,encode


class GraphSessionTests(unittest.TestCase):
    def test_real_save_reopen_undo_redo_and_stale_no_mutation(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);graph=from_preset(root,'FIRE');session=sessions.GraphSession(root,graph)
            original=session.compiled()['document'];current=session.document()
            current['nodes'] += [dict(id='emitter',kind='Emitter',params=dict(layer='fire_body')),
                dict(id='color',kind='Color',params=dict(rgba=[.1,.4,1,.8])),dict(id='tint',kind='Tint',params={})]
            current['links'] += [{'from':'source.out','to':'emitter.effect'}, {'from':'emitter.out','to':'tint.emitter'},
                {'from':'color.out','to':'tint.value'}, {'from':'tint.out','to':'output.layers'}]
            session.apply(current,1);changed=session.compiled()['document'];self.assertNotEqual(original,changed)
            session.undo(2);self.assertEqual(session.compiled()['document'],original)
            session.redo(3);self.assertEqual(session.compiled()['document'],changed)
            revision=session.revision;session.save('effect.vfxgraph',revision)
            reopened=sessions.GraphSession(root,session.document());reopened.load('effect.vfxgraph',1)
            self.assertEqual(reopened.compiled()['document'],changed)
            snapshot=encode(session.document());state=session.state()
            with self.assertRaisesRegex(GraphError,'GRAPH_REVISION_CONFLICT'):session.apply(graph,1)
            bad=session.document();bad['nodes'][1]['kind']='UNSUPPORTED'
            with self.assertRaises(GraphError):session.apply(bad,revision)
            self.assertEqual(encode(session.document()),snapshot);self.assertEqual(session.state(),state)
            self.assertEqual(session.compiled()['document'],changed)

    def test_layout_edits_reuse_backend_history_is_bounded_and_detached(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);graph=from_preset(root,'SMOKE');session=sessions.GraphSession(root,graph)
            native=session.compiled()['document']
            with patch.object(sessions,'execute',side_effect=AssertionError('UI move launched backend')):
                for n in range(40):
                    doc=session.document();doc['ui']['positions']['source']=[n+100,180]
                    session.apply(doc,session.revision)
                session.undo(session.revision);session.redo(session.revision)
            self.assertEqual(session.state()['undo_depth'],32);self.assertEqual(session.compiled()['document'],native)
            view=session.document();view['nodes'].clear();self.assertTrue(session.document()['nodes'])
            result=session.compiled();result['inspection']['layers'].clear();self.assertTrue(session.compiled()['inspection']['layers'])

    def test_external_file_conflict_and_save_failure_preserve_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);session=sessions.GraphSession(root,from_preset(root,'SMOKE'))
            (root/'existing.vfxgraph').write_text('user file')
            with self.assertRaisesRegex(GraphError,'GRAPH_SAVE_FILE_CONFLICT'):session.save('existing.vfxgraph',1)
            self.assertEqual((root/'existing.vfxgraph').read_text(),'user file')
            session.save('own.vfxgraph',1);original=(root/'own.vfxgraph').read_bytes();state=session.state()
            with patch.object(sessions.os,'replace',side_effect=OSError('fixture failure')):
                with self.assertRaisesRegex(GraphError,'GRAPH_SAVE_FAILED'):session.save('own.vfxgraph',1)
            self.assertEqual((root/'own.vfxgraph').read_bytes(),original);self.assertEqual(session.state(),state)
            self.assertFalse(list(root.glob('.vfx-graph-*')))
            (root/'own.vfxgraph').write_text('external modification')
            with self.assertRaisesRegex(GraphError,'GRAPH_SAVE_FILE_CONFLICT'):session.save('own.vfxgraph',1)
            with self.assertRaises(GraphError):session.load('own.vfxgraph',1)
            self.assertEqual(session.state(),state)
            with self.assertRaisesRegex(GraphError,'GRAPH_SAVE_PATH_ESCAPE'):session.save('../outside',1)

    def test_disabled_nodes_persist_but_cannot_feed_active_graph(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);graph=from_preset(root,'FIRE')
            graph['nodes'].append(dict(id='draft',kind='Number',params={},enabled=False))
            session=sessions.GraphSession(root,graph);session.save('draft.vfxgraph',1)
            restored=sessions.GraphSession(root,session.document());restored.load('draft.vfxgraph',1)
            self.assertFalse(restored.document()['nodes'][-1]['enabled'])
            graph['links'].append({'from':'draft.out','to':'output.layers'})
            with self.assertRaisesRegex(GraphError,'GRAPH_DISABLED_INPUT'):session.apply(graph,1)

    def test_changed_resource_payload_rejects_save_without_overwriting_graph(self):
        from PIL import Image
        try:
            from .vfx_author import run
        except ImportError:
            from vfx_author import run
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);Image.new('RGBA',(8,8),(255,0,0,255)).save(root/'color.png')
            rows=run(root,dict(schema='solum.vfx.commands/v1',commands=[
                dict(op='resource.texture',path='color.png',alias='own.color',data=False),
                dict(op='resources.save',path='resources.svfxpack',provenance='Own graph resource fixture'),
                dict(op='pack.open',path='resources.svfxpack'),dict(op='layer.add',id='custom'),
                dict(op='layer.texture',id='custom',texture='@own.color',columns=1,rows=1),
                dict(op='save',path='base.svfx')]))['results']
            self.assertTrue(all(r['status']=='PASS' for r in rows),rows)
            graph=from_preset(root,'SMOKE')
            graph['nodes'][0]['params']=dict(file='base.svfx',sha256=hashlib.sha256((root/'base.svfx').read_bytes()).hexdigest(),
                pack=dict(file='resources.svfxpack',sha256=hashlib.sha256((root/'resources.svfxpack').read_bytes()).hexdigest()))
            session=sessions.GraphSession(root,graph);session.save('effect.vfxgraph',1)
            before=(root/'effect.vfxgraph').read_bytes();state=session.state()
            Image.new('RGBA',(8,8),(0,255,0,255)).save(root/'color.png')
            with self.assertRaisesRegex(GraphError,'GRAPH_BACKEND_REJECTED'):session.save('effect.vfxgraph',1)
            self.assertEqual((root/'effect.vfxgraph').read_bytes(),before);self.assertEqual(session.state(),state)
