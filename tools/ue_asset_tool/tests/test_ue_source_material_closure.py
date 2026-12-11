"""Bounded structural checks; no shader compilation or visual parity claim."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))

from ue_source_material_closure import function_graph


def test_nested_function_and_cycles_do_not_hide_outputs():
    base = '/Game/F.F'
    nested = '/Game/G.G'
    objects = {
        base: {'class': '/Script/Engine.MaterialFunction', 'properties': {}, 'file': 'f.json'},
        nested: {'class': '/Script/Engine.MaterialFunction', 'properties': {}, 'file': 'g.json'},
        base + ':Out': {'class': '/Script/Engine.MaterialExpressionFunctionOutput',
                        'properties': {'OutputName': 'Result', 'A': base + ':Call'}, 'file': 'f.json'},
        base + ':Call': {'class': '/Script/Engine.MaterialExpressionMaterialFunctionCall',
                         'properties': {'MaterialFunction': nested,
                                        'Loop': base + ':Out'}, 'file': 'f.json'},
        base + ':Input': {'class': '/Script/Engine.MaterialExpressionFunctionInput',
                          'properties': {'InputName': 'UV', 'InputType': 'FunctionInput_Vector2'}, 'file': 'f.json'},
    }
    result = function_graph(base, objects)
    assert result['status'] == 'AUTHORED_FUNCTION_GRAPH_NOT_COMPILED_SELECTION'
    assert result['nested_functions'] == [nested]
    assert result['reachable_expressions'] == 2
    assert result['missing_objects'] == []
    assert result['inputs'][0]['name'] == 'UV'
    assert result['outputs'][0]['name'] == 'Result'


def test_absent_function_fails_closed():
    assert function_graph('/Game/Missing.Missing', {})['status'] == 'FUNCTION_OBJECT_NOT_EXPORTED'
