"""MCP -> actual C++ source runtime, isolated from Android/renderer/project files."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/mcp_server'))
import gameplay_tools
import solum_mcp_server as server

SOURCES = list((ROOT / 'apps/engine/src/main/cpp/creator').glob('*.h')) + [
    Path(__file__).resolve(), ROOT / 'tools/mcp_server/gameplay_tools.py',
    ROOT / 'tools/mcp_server/solum_mcp_server.py', ROOT / 'tools/creator_core/gameplay_preview.cpp',
    ROOT / 'apps/engine/src/main/cpp/matter/SolumMatterCore.h',
    ROOT / 'tools/creator_core/examples/counter.gameplay.json']
BEFORE = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCES}


class GameplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT / 'tools/creator_core/examples/counter.gameplay.json').read_text())

    def preview(self, actions, observe=None):
        return server.call_tool('gameplay.preview', dict(document=self.doc, dry_run=False,
            instances=[dict(alias='a', graph='Counter')], actions=actions,
            observe=observe if observe is not None else [dict(alias='a', variable='count'), dict(alias='a', variable='seconds')]))

    def test_dry_run_does_not_compile_or_execute(self):
        with patch.object(gameplay_tools, 'helper', side_effect=AssertionError('must_not_build')):
            result = server.call_tool('gameplay.validate', dict(document=self.doc))
        self.assertTrue(result['ok'])
        self.assertFalse(result['result']['executed'])
        self.assertFalse(result['result']['semantics_verified'])

    def test_instance_inspector_uses_native_exposure_not_public_access(self):
        document = copy.deepcopy(self.doc)
        document['version'] = 2
        for variable in document['graphs'][0]['variables']:
            variable['instanceEditable'] = variable['name'] == 'count'
        document['graphs'][0]['variables'][0]['access'] = 'PRIVATE'
        request = dict(document=document, dry_run=False,
            instances=[dict(alias='a', graph='Counter'), dict(alias='b', graph='Counter')],
            actions=[dict(op='inspect_instance', alias='a'),
                dict(op='configure_instance', alias='a', name='count', value=dict(type='INTEGER', value='25')),
                dict(op='inspect_instance', alias='a'), dict(op='inspect_instance', alias='b'),
                dict(op='reset_instance', alias='a', name='count'), dict(op='inspect_instance', alias='a')],
            observe=[])
        result = server.call_tool('gameplay.preview', request)
        self.assertTrue(result['ok'], result)
        receipts = result['result']['receipts']
        self.assertEqual([p['name'] for p in receipts[0]['properties']], ['count'])
        self.assertEqual(receipts[2]['properties'][0]['value'], dict(type='INTEGER', value='25'))
        self.assertTrue(receipts[2]['properties'][0]['overridden'])
        self.assertFalse(receipts[3]['properties'][0]['overridden'])
        self.assertFalse(receipts[5]['properties'][0]['overridden'])
        request['actions'] = [dict(op='configure_instance', alias='a', name='seconds',
            value=dict(type='FLOAT', value=5))]
        result = server.call_tool('gameplay.preview', request)
        self.assertFalse(result['ok'])
        self.assertEqual(result['result']['receipts'][0]['reason'], 'GAME_VARIABLE_NOT_INSTANCE_EDITABLE')

    def test_legacy_public_variables_remain_hidden_and_play_inspection_rejects(self):
        result = self.preview([dict(op='inspect_instance', alias='a'), dict(op='start', alias='a'),
            dict(op='inspect_instance', alias='a')], observe=[])
        self.assertFalse(result['ok'])
        receipts = result['result']['receipts']
        self.assertEqual(receipts[0]['properties'], [])
        self.assertEqual(receipts[2]['reason'], 'GAME_VARIABLE_CONFIG_STATE')

    def test_unknown_arguments_no_execution(self):
        with patch.object(gameplay_tools, 'helper', side_effect=AssertionError('must_not_build')):
            for key in ('path', 'endpoint', 'compiler', 'permissions'):
                self.assertFalse(server.call_tool('gameplay.validate', dict(document=self.doc, **{key: 'x'}))['ok'])

    def test_real_native_validation(self):
        result = server.call_tool('gameplay.validate', dict(document=self.doc, dry_run=False))
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['result']['proof'], 'OFFLINE_CPP_AUTHORING_NOT_ANDROID_WORLD')
        broken = copy.deepcopy(self.doc); broken['graphs'][0]['functions'][0]['nodes'][0]['out'] = 99
        result = server.call_tool('gameplay.validate', dict(document=broken, dry_run=False))
        self.assertFalse(result['ok'])
        self.assertEqual(result['result']['reason'], 'GAME_REGISTER_RANGE')

    def test_real_native_preview(self):
        result = self.preview([dict(op='start', alias='a'), dict(op='tick', alias='a', seconds=.25),
            dict(op='call', alias='a', name='add', args=[dict(type='INTEGER', value='4')])])
        self.assertTrue(result['ok'], result)
        observed = result['result']['observed']
        self.assertEqual(observed[0]['value'], dict(type='INTEGER', value='7'))
        self.assertEqual(observed[1]['value'], dict(type='FLOAT', value=.25))
        self.assertEqual(result['result']['receipts'][-1]['output'], dict(type='INTEGER', value='7'))

    def test_private_call_and_lifecycle_rejected(self):
        result = self.preview([dict(op='start', alias='a'), dict(op='call', alias='a', name='begin', args=[]),
                               dict(op='start', alias='a')])
        self.assertFalse(result['ok'])
        self.assertEqual([v['reason'] for v in result['result']['receipts']],
                         ['GAME_EXECUTED', 'GAME_PRIVATE_CALL', 'GAME_BEGINPLAY_ONCE'])

    def test_destroy_unavailable_observation(self):
        result = self.preview([dict(op='start', alias='a'), dict(op='destroy', alias='a')])
        self.assertFalse(result['ok'])
        self.assertIn('observed', result['result'], result)
        self.assertFalse(result['result']['observed'][0]['available'])
        self.assertEqual(result['result']['observed'][0]['reason'], 'GAME_INSTANCE_STALE')

    def test_batch_bounds(self):
        with patch.object(gameplay_tools, 'helper', side_effect=AssertionError('must_not_build')):
            self.assertFalse(self.preview([dict(op='start', alias='a')] * 65)['ok'])

    def test_existing_engine_owner_call_without_copied_formula(self):
        document = copy.deepcopy(self.doc)
        template = copy.deepcopy(document['graphs'][0]['functions'][0]['nodes'][1])
        host = dict(template, op='HOST_CALL', out=3, next=1, args=[0, 1, 2], name='matter.solid_mass')
        finish = dict(template, op='RETURN', args=[3], name='')
        function = dict(name='mass', access='PUBLIC', inputs=['STRING', 'FLOAT', 'BOOLEAN'],
                        output='FLOAT', registers=['STRING', 'FLOAT', 'BOOLEAN', 'FLOAT'], nodes=[host, finish])
        document['graphs'][0]['functions'].append(function)
        args = [dict(type='STRING', value='solum.metal.steel'), dict(type='FLOAT', value=.001),
                dict(type='BOOLEAN', value=True)]
        request = dict(document=document, dry_run=False, instances=[dict(alias='a', graph='Counter')],
                       actions=[dict(op='start', alias='a'), dict(op='call', alias='a', name='mass', args=args)],
                       observe=[])
        checked = server.call_tool('gameplay.preview', request)
        self.assertTrue(checked['ok'], checked)
        self.assertAlmostEqual(checked['result']['receipts'][1]['output']['value'], 7.85)
        bindings = {b['name']: b for b in checked['result']['hostBindings']}
        self.assertEqual(bindings['matter.solid_mass']['owner'], 'SolumMatterCore')
        self.assertEqual(bindings['matter.solid_mass']['inputs'], ['STRING', 'FLOAT', 'BOOLEAN'])
        args[2]['value'] = False
        checked = server.call_tool('gameplay.preview', request)
        self.assertFalse(checked['ok'])
        self.assertEqual(checked['result']['receipts'][1]['reason'],
                         'GAME_HOST_REJECTED:SolumMatterCore:SOLID_VOLUME_UNPROVEN')
        function['nodes'][0]['name'] = 'filesystem.arbitrary_function'
        checked = server.call_tool('gameplay.preview', request)
        self.assertFalse(checked['ok'])
        self.assertEqual(checked['result']['reason'], 'GAME_HOST_BINDING_MISSING')

    def test_distinct_instance_overrides_and_group_activation(self):
        document = copy.deepcopy(self.doc)
        document['graphs'][0]['events'].pop('BeginPlay')  # No authored reset of the property in this fixture.
        result = server.call_tool('gameplay.preview', dict(document=document, dry_run=False,
            instances=[dict(alias='a', graph='Counter'), dict(alias='b', graph='Counter')],
            actions=[dict(op='configure', alias='a', name='count', value=dict(type='INTEGER', value='50')),
                     dict(op='configure', alias='b', name='count', value=dict(type='INTEGER', value='100')),
                     dict(op='start_all', aliases=['a', 'b'])],
            observe=[dict(alias='a', variable='count'), dict(alias='b', variable='count')]))
        self.assertTrue(result['ok'], result)
        self.assertEqual([value['value']['value'] for value in result['result']['observed']], ['50', '100'])

    def test_prepared_dispatcher_real_native_delivery_and_unsubscribe(self):
        document = copy.deepcopy(self.doc)
        graph = document['graphs'][0]
        graph['events'] = {'Receive': 'receive', 'Emit': 'emit'}
        graph['dispatchers'] = {'Signal': ['INTEGER']}
        template = copy.deepcopy(graph['functions'][0]['nodes'][1])
        graph['functions'].append(dict(name='receive', access='PRIVATE', inputs=['INTEGER'], output='VOID',
            registers=['INTEGER'], nodes=[dict(template, op='WRITE', name='count', args=[0])]))
        graph['functions'].append(dict(name='emit', access='PRIVATE', inputs=['INTEGER'], output='VOID',
            registers=['INTEGER'], nodes=[dict(template, op='EMIT', name='Signal', args=[0])]))
        def emit(value):
            return dict(op='send', alias='a', name='Emit', args=[dict(type='INTEGER', value=str(value))])
        result = server.call_tool('gameplay.preview', dict(document=document, dry_run=False,
            instances=[dict(alias='a', graph='Counter'), dict(alias='b', graph='Counter')],
            actions=[dict(op='subscribe', source='a', dispatcher='Signal', target='b', event='Receive', subscription='s'),
                     dict(op='start_all', aliases=['a', 'b']), emit(42),
                     dict(op='unsubscribe', subscription='s'), emit(99)],
            observe=[dict(alias='b', variable='count')]))
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['result']['observed'][0]['value']['value'], '42')


if __name__ == '__main__':
    result = unittest.main(exit=False).result
    after = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in SOURCES}
    valid = result.wasSuccessful() and BEFORE == after
    output = ROOT / '_work/creator_core_checks/mcp'
    output.mkdir(parents=True, exist_ok=True)
    receipt = dict(owner='GameplayMCP', status='PASS' if valid else 'FAIL',
        tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
        complete_suite=result.testsRun == unittest.defaultTestLoader.loadTestsFromTestCase(GameplayTests).countTestCases(),
        source_sha256=BEFORE, source_unchanged=BEFORE == after,
        proof='OFFLINE_MCP_TO_CANONICAL_CPP_NOT_ANDROID_WORLD', apk_build=False)
    (output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    raise SystemExit(0 if valid else 1)
