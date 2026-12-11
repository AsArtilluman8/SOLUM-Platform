"""Small receipt checks for the bounded UE Editor Stage2 supplement."""
from collections import Counter
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))

from ue_stage2_supplement_inventory import (
    classify_mapget_change, crosscheck_enum_choices, inspect_system, link_current_programs,
    parse_solver_compiled_trace,
)
from ue_stage2_current_pin_map import shape_digest


def test_enum_choice_requires_exact_raw_index_value():
    choice = {'limit': 'ENUM_INDEX_TABLE_AND_OUTDATED_PIN_CHECK_NOT_EXPORTED',
              'enum': '/Game/E.E', 'raw': 'NewEnumerator1'}
    requirements = {'effects': [{'asset_path': '/Game/A.A', 'stages': [
        {'module_calls': [{'source_selection': {'static_choices': {'one': choice}}}]}]}]}
    table = {'/Game/E.E': [{'name': 'E::NewEnumerator1', 'index': 1, 'value': 1}]}
    assert crosscheck_enum_choices(requirements, table)['counts']['raw_index_value_unique_match'] == 1
    table['/Game/E.E'][0]['value'] = 2
    assert crosscheck_enum_choices(requirements, table)['counts']['raw_index_value_unresolved'] == 1


def test_noncompilable_emitter_stage_is_not_compile_failure():
    script = {'path': '/Game/X.X:S', 'version': 'A', 'usage': 'EmitterSpawnScript',
              'compilable': False, 'source_synchronized': False, 'compile_status': 'NCS_Unknown',
              'vm_fields': {}}
    counters = Counter()
    inspect_system({'system_path': '/Game/Barbar/X.X', 'status': 'OBSERVED',
                    'before': [script], 'after': [script]}, counters)
    assert counters[('Warrior', 'inlined_emitter_stages')] == 1
    assert counters[('Warrior', 'compilable')] == 0


def test_current_programs_link_exact_root_script_version_and_usage():
    requirements = {'effects': [{'asset_path': '/Game/A.A', 'stages': [
        {'script_key': '/Game/A.A:S@V', 'usage': 'SystemSpawnScript'}]}]}
    programs = [{'system_path': '/Game/A.A', 'path': '/Game/A.A:S', 'version': 'V',
                 'usage': 'SystemSpawnScript', 'compilable': True,
                 'source_synchronized': True, 'compile_status': 'NCS_UpToDate',
                 'code': {'LastHlslTranslation': {'bytes': 1, 'sha256': 'x'}}}]
    assert link_current_programs(requirements, programs) == {
        'compilable': 1, 'compiled_cpu_code': 1, 'compiled_gpu_code': 0, 'matched': 1}
    assert requirements['effects'][0]['stages'][0]['current_compiled_source']['supplement_program_index'] == 0


def test_fresh_compiler_solver_trace_prunes_drag_only_on_false():
    prefix = '//\tPin: /Solve Forces and Velocity/'
    first_literal = '//SetConstantByStaticVariable "/Solve Forces and Velocity/Logic OR (Static)->Result"\n'
    drag_literal = ('//SetConstantByStaticVariable '
                    '"/Solve Forces and Velocity/Map Get->Particles.DragLocalOffsetEnabled"\n')
    false = prefix + 'Logic OR (Static)->Result Value: 0\n' + first_literal + 'int Constant32 = 0;\n'
    assert parse_solver_compiled_trace(false)['drag_selector_status'] == 'PRUNED_BY_ROTATIONAL_FALSE'
    true = (prefix + 'Logic OR (Static)->Result Value: 1\n' +
            prefix + 'Map Get->Particles.DragLocalOffsetEnabled Value: Particles.DragLocalOffsetEnabled\n' +
            first_literal + 'int Constant32 = 1;\n' + drag_literal + 'int Constant33 = 0;\n')
    assert parse_solver_compiled_trace(true)['drag_static_value'] == 0
    try:
        parse_solver_compiled_trace(false + prefix +
                                    'Map Get->Particles.DragLocalOffsetEnabled Value: false\n')
    except ValueError as error:
        assert str(error) == 'SOLVER_COMPILED_DRAG_BRANCH_SHAPE_MISMATCH'
    else:
        raise AssertionError('unexpected dragged branch was accepted')


def test_graph_shape_ignores_regenerated_node_and_pin_guids_only():
    pin = {'key': '0:0', 'name': 'In', 'direction': 'INPUT', 'default_value': 'true',
           'linked_pin_keys': [], 'guid': 'OLD'}
    old = {'nodes': [{'index': 0, 'class': 'NiagaraNodeParameterMapSet', 'guid': 'OLD', 'pins': [pin]}]}
    current = {'nodes': [{'index': 0, 'class_name': 'NiagaraNodeParameterMapSet', 'guid': 'NEW',
                          'pins': [{**pin, 'guid': 'NEW'}]}]}
    assert shape_digest(old) == shape_digest(current)
    current['nodes'][0]['pins'][0]['default_value'] = 'false'
    assert shape_digest(old) != shape_digest(current)


def test_mapget_pair_order_is_not_a_live_semantic_change():
    ids = [f'{i:032X}' for i in range(1, 5)]
    pins = [{'key': f'4:{i}', 'direction': 'OUTPUT' if i % 2 == 0 else 'INPUT',
             'persistent_guid': ids[i]} for i in range(4)]
    old = {'pins': [{k: v for k, v in p.items() if k != 'persistent_guid'} for p in pins],
           'properties': {'PinOutputToPinDefaultPersistentId':
                          f'(({ids[0]}, {ids[1]}),({ids[2]}, {ids[3]}))'}}
    current = {'pins': pins, 'selected_native_properties': {'properties': [
        {'name': 'PinOutputToPinDefaultPersistentId',
         'value_ue_text': f'(({ids[2]}, {ids[3]}),({ids[0]}, {ids[1]}))'}]}}
    row = classify_mapget_change(old, current)
    assert row['class'] == 'PAIR_ORDER_ONLY'
    assert row['active_changed'] is False
    assert row['prior_pin_history_available'] is False


def test_mapget_prior_pin_history_must_not_be_invented():
    ids = [f'{i:032X}' for i in range(1, 5)]
    pins = [{'key': f'4:{i}', 'direction': 'OUTPUT' if i == 0 else 'INPUT',
             'persistent_guid': ids[i]} for i in range(4)]
    old = {'pins': [{k: v for k, v in p.items() if k != 'persistent_guid'} for p in pins],
           'properties': {'PinOutputToPinDefaultPersistentId': f'(({ids[0]}, {ids[1]}))'}}
    current = {'pins': pins, 'selected_native_properties': {'properties': [
        {'name': 'PinOutputToPinDefaultPersistentId',
         'value_ue_text': f'(({ids[0]}, {ids[2]}))'}]}}
    row = classify_mapget_change(old, current)
    assert row['class'] == 'CURRENT_PIN_LOOKUP_DIFFERENT_PRIOR_PIN_HISTORY_UNAVAILABLE'
    assert row['changed_live_keys'] == ['4:0']
