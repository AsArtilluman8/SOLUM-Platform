import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from ue_source_resource_inventory import material_requirements, references, event_requirements


def test_editor_only_inputs_not_deprecated_defaults():
    m = '/Game/M.M'
    editor, expression = m + ':EditorOnly', m + ':Multiply'
    objects = {m: {'class': '/Script/Engine.Material', 'file': 'p.json',
                  'properties': {'Opacity': '()', 'EditorOnlyData': editor}},
        editor: {'class': '/Script/Engine.MaterialEditorOnlyData', 'properties': {'Opacity': '(Expression=' + expression + ')'}},
        expression: {'class': '/Script/Engine.MaterialExpressionMultiply', 'properties': {'A': '()', 'B': '()'}}}
    result = material_requirements(m, objects)
    assert result['input_owner'] == editor
    assert result['expression_objects'] == [expression]
    assert result['status'] == 'AUTHORED_OUTPUT_REACHABILITY_NOT_COMPILED_SELECTION'


def test_missing_editor_data_not_legacy_fallback():
    m = '/Game/M.M'
    result = material_requirements(m, {m: {'class': '/Script/Engine.Material', 'file': 'p.json',
        'properties': {'Opacity': '(Constant=1.0)', 'EditorOnlyData': m + ':Missing'}}})
    assert result['authored_output_inputs'] == {}
    assert result['input_owner'] == m + ':Missing'
    assert result['missing_objects'] == [m + ':Missing']


def test_hyphen_resource_not_truncated():
    path = '/Engine/Functions/UVs/BoundingBoxBased_0-1_UVW.BoundingBoxBased_0-1_UVW'
    assert references("Function='/Script/Engine.MaterialFunction\'\"" + path + "\"\''") == [path]


def test_event_zero_source_means_self_not_missing():
    system = {'emitters': [{'id': 'ABCD', 'instance': '/Game/E.E:A', 'enabled': True,
        'selected_data': {'properties': [{'name': 'EventHandlerScriptProps',
            'value_ue_text': '((ExecutionMode=SpawnedParticles,SpawnNumber=3))'}]}}]}
    row = event_requirements(system)[0]
    assert row['source_id'] == 'ABCD' and row['source'] == '/Game/E.E:A'
    assert row['parameters']['MinSpawnNumber'] == '0'
    assert row['parameters']['UpdateAttributeInitialValues'] == 'True'


def test_event_unknown_source_not_replaced_by_self():
    system = {'emitters': [{'id': 'ABCD', 'instance': '/Game/E.E:A', 'enabled': True,
        'selected_data': {'properties': [{'name': 'EventHandlerScriptProps',
            'value_ue_text': '((SourceEmitterID=DEAD))'}]}}]}
    row = event_requirements(system)[0]
    assert row['source'] is None
    assert row['status'] == 'SOURCE_EVENT_HANDLE_NOT_EXPORTED'
