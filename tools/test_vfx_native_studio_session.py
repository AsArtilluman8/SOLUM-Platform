"""Intent ownership guards only; target E2E separately proves physical execution."""
import copy
import unittest
from unittest.mock import Mock
from .vfx_native_studio_session import NativeStudioSession


class NativeStudioSessionTests(unittest.TestCase):
    def setUp(self):
        self.session=Mock();self.session.revision=7
        self.graph=dict(nodes=[dict(id='material',kind='MaterialInstance',params=dict(overrides={}))])
        self.session.document.side_effect=lambda:copy.deepcopy(self.graph)
        self.session.compiled.return_value=dict(document='canonical')
        self.preview=Mock();self.ui=NativeStudioSession(self.session,self.preview)
        self.ui.ids=['material'];self.ui.bindings={0:('material','dissolve',0,1)};self.ui.revision=7

    def test_scalar_and_reset_use_only_existing_session(self):
        self.ui.apply_intent([1,7,0,.8,-1])
        graph,revision=self.session.apply.call_args.args
        self.assertEqual(revision,7);self.assertEqual(graph['nodes'][0]['params']['overrides'],dict(dissolve=.8))
        self.graph['nodes'][0]['params']['overrides']=dict(dissolve=.6)
        self.ui.apply_intent([3,7,0,0,-1])
        graph,_=self.session.apply.call_args.args
        self.assertEqual(graph['nodes'][0]['params']['overrides'],{})

    def test_stale_unbound_nonfinite_range_and_unknown_intents_never_write(self):
        for intent in ([1,6,0,.5,-1],[1,7,3,.5,-1],[1,7,0,2,-1],
                       [1,7,0,float('nan'),-1],[1.5,7,0,.5,-1],[2,7,0,0,1]):
            with self.assertRaises(ValueError):self.ui.apply_intent(intent)
        self.session.apply.assert_not_called();self.preview.synchronize.assert_not_called()

    def test_noop_and_pointer_reject_do_not_contact_native(self):
        self.assertFalse(self.ui.apply_intent([0,7,-1,0,-1]))
        for x,y,down in ((float('inf'),0,True),(0,0,'yes')):
            with self.assertRaises(ValueError):self.ui.pointer(x,y,down)
        self.preview._request.assert_not_called()

    def test_undo_redo_save_remain_canonical_session_calls(self):
        for code in (6,7,8):self.ui.apply_intent([code,7,-1,0,-1])
        self.session.undo.assert_called_once_with(7);self.session.redo.assert_called_once_with(7)
        self.session.save.assert_called_once_with('effect.vfxgraph',7)

    def test_snapshot_has_schema_pins_not_node_level_placeholders(self):
        self.graph=dict(nodes=[dict(id='root',kind='Root',params={}),
            dict(id='emitter',kind='Emitter',params={}),dict(id='binding',kind='MaterialBinding',params={}),
            dict(id='output',kind='Output',params={})],links=[
                {'from':'root.out','to':'emitter.effect'},
                {'from':'emitter.out','to':'binding.emitter'},
                {'from':'binding.out','to':'output.layers'},
                {'from':'root.out','to':'output.effect'}])
        self.ui.snapshot();payload=self.preview._request.call_args.args[0]
        pins={p['id']:p for p in payload['pins']}
        self.assertNotIn('root.effect',pins);self.assertNotIn('output.out',pins)
        self.assertEqual(pins['binding.emitter']['row'],0)
        self.assertEqual(pins['binding.material']['row'],1)
        self.assertEqual(pins['binding.material']['direction'],0)
        self.assertEqual(pins['root.out']['direction'],1)
        self.assertEqual(len(payload['links']),8)
        self.assertTrue(next(p for p in self.ui.pins if p['id']=='output.layers')['multiple'])

    def test_exact_pin_connection_replaces_only_single_destination(self):
        self.graph['links']=[{'from':'old.out','to':'binding.material'},
                             {'from':'root.out','to':'output.effect'}]
        self.ui.pins=[dict(id='new.out',direction=1,multiple=False),
                      dict(id='binding.material',direction=0,multiple=False)]
        self.ui.apply_intent([2,7,0,0,1])
        graph,_=self.session.apply.call_args.args
        self.assertEqual(graph['links'],[{'from':'root.out','to':'output.effect'},
                                       {'from':'new.out','to':'binding.material'}])

    def test_rejected_connection_reports_canonical_reason_without_publish(self):
        from .vfx_graph import GraphError
        self.graph['links']=[]
        self.ui.pins=[dict(id='material.out',direction=1,multiple=False),
                      dict(id='binding.emitter',direction=0,multiple=False)]
        self.session.apply.side_effect=GraphError('GRAPH_TYPE_OR_UNIT_MISMATCH','binding',
            dict(actual='material',expected=['emitter']))
        with self.assertRaises(GraphError):self.ui.apply_intent([2,7,0,0,1])
        payload=self.preview._request.call_args.args[0]
        self.assertEqual(payload['command'],'ui_status');self.assertTrue(payload['rejected'])
        self.assertIn('emitter, not material',payload['message'])
        self.assertEqual(self.ui.last_reject['REASON_CODE'],'GRAPH_TYPE_OR_UNIT_MISMATCH')
        self.preview.synchronize.assert_not_called()

    def test_multi_input_appends_and_wrong_direction_never_writes(self):
        self.graph['links']=[{'from':'other.out','to':'output.layers'}]
        self.ui.pins=[dict(id='binding.out',direction=1,multiple=False),
                      dict(id='output.layers',direction=0,multiple=True)]
        self.ui.apply_intent([2,7,0,0,1])
        self.assertEqual(len(self.session.apply.call_args.args[0]['links']),2)
        self.session.apply.reset_mock()
        with self.assertRaisesRegex(ValueError,'PIN_DIRECTION'):self.ui.apply_intent([2,7,1,0,0])
        self.session.apply.assert_not_called()

    def test_layout_release_preserves_fractional_coordinates_and_uses_session(self):
        self.ui.apply_intent([9,7,0,20.5,10.25])
        graph,revision=self.session.apply.call_args.args
        self.assertEqual(revision,7)
        self.assertEqual(graph['ui']['positions']['material'],[20.5,10.25])
        self.assertEqual(graph['nodes'],self.graph['nodes'])


if __name__=='__main__':unittest.main()
