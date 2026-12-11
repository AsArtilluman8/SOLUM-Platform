import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from ue_stage2_particle_material_completion_contract import material_graph


def obj(path, cls, **values):
    return {'path': path, 'class': cls, 'properties': [
        {'name': name, 'value_ue_text': value} for name, value in values.items()]}


class MaterialClosureTest(unittest.TestCase):
    def fixture(self):
        return {'objects': [
            obj('/Game/M.M', '/Script/Engine.Material', EditorOnlyData="'/Game/M.M:Selected'"),
            obj('/Game/M.M:Dummy', '/Script/Engine.MaterialEditorOnlyData'),
            obj('/Game/M.M:Selected', '/Script/Engine.MaterialEditorOnlyData',
                Opacity="(Expression='/Game/M.M:Remap',Mask=1,MaskR=1)"),
            obj('/Game/M.M:Remap', '/Script/InterchangeImport.MaterialExpressionRemap',
                Input="(Expression='/Game/M.M:Switch')"),
            obj('/Game/M.M:Switch', '/Script/Engine.MaterialExpressionStaticSwitch',
                A="(Expression='/Game/M.M:A')", B="(Expression='/Game/M.M:B')"),
            obj('/Game/M.M:A', '/Script/Engine.MaterialExpressionConstant', R='0'),
            obj('/Game/M.M:B', '/Script/Engine.MaterialExpressionConstant', R='1'),
            obj('/Game/M.M:Unused', '/Script/Engine.MaterialExpressionScalarParameter')]}

    def test_selected_owner_not_first(self):
        result = material_graph(self.fixture(), '/Game/M.M')
        self.assertEqual(result['editor_owner'], '/Game/M.M:Selected')
        self.assertEqual(len(result['nodes']), 4)

    def test_non_engine_expression_retained(self):
        result = material_graph(self.fixture(), '/Game/M.M')
        self.assertIn('/Script/InterchangeImport.MaterialExpressionRemap', result['classes'])

    def test_conditional_branches_not_discarded(self):
        result = material_graph(self.fixture(), '/Game/M.M')
        self.assertEqual(sum(e['selection'] == 'CONDITIONAL' for e in result['edges']), 2)
        self.assertEqual(result['proof_credit'], 0)

    def test_authored_only_separate(self):
        self.assertEqual(material_graph(self.fixture(), '/Game/M.M')['authored_only'],
                         ['/Game/M.M:Unused'])

    def test_missing_expression_fails_closed(self):
        doc = self.fixture()
        doc['objects'] = [o for o in doc['objects'] if o['path'] != '/Game/M.M:B']
        with self.assertRaisesRegex(ValueError, 'REFERENCE_MISSING'):
            material_graph(doc, '/Game/M.M')

    def test_cycle_fails_closed(self):
        doc = self.fixture()
        doc['objects'][5] = obj('/Game/M.M:A', '/Script/Engine.MaterialExpressionReroute',
                               Input="(Expression='/Game/M.M:Remap')")
        with self.assertRaisesRegex(ValueError, 'EXPRESSION_CYCLE'):
            material_graph(doc, '/Game/M.M')

    def test_missing_selected_owner_no_dummy_fallback(self):
        doc = self.fixture()
        doc['objects'] = [o for o in doc['objects'] if o['path'] != '/Game/M.M:Selected']
        with self.assertRaisesRegex(ValueError, 'SELECTED_EDITOR_OWNER_MISSING'):
            material_graph(doc, '/Game/M.M')

    def test_function_input_array_preserves_all_producers(self):
        doc = self.fixture()
        doc['objects'][3] = obj('/Game/M.M:Remap',
            '/Script/Engine.MaterialExpressionMaterialFunctionCall',
            FunctionInputs="((Input=(Expression='/Game/M.M:A')),(Input=(Expression='/Game/M.M:B')))")
        result = material_graph(doc, '/Game/M.M')
        self.assertEqual({e['producer'] for e in result['edges']},
                         {'/Game/M.M:A', '/Game/M.M:B'})
        self.assertTrue(all(e['typed_array_binding'] == 'UNASSESSED' for e in result['edges']))


if __name__ == '__main__':
    unittest.main()
