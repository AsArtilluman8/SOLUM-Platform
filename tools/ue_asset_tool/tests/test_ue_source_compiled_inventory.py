"""Tests parser mechanics only, not Niagara compiler/execution equivalence."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from ue_source_compiled_inventory import fields, items, inspect, compilation_id, current_particle_attributes


def _current_system():
    root='/Game/Test.Test';emitter=root+':Emitter'
    def program(usage, suffix, attributes):
        return dict(path=emitter+'.'+suffix,usage=usage,version='A'*32,
            compilable=True,source_synchronized=True,compile_status='NCS_UpToDate',
            vm_fields=dict(Attributes=attributes,LastHlslTranslation='current source'))
    return dict(system_path=root,after=[
        program('ParticleUpdateScript','Update','((Name="B"),(Name="A",TypeDefHandle=(RegisteredTypeIndex=73)))'),
        program('ParticleSpawnScriptInterpolated','Spawn','((Name="C"),(Name="B",VarData=(9,9,9,9)))'),
        program('ParticleGPUComputeScript','Compute','((Name="D"))')]),emitter


def test_current_cpu_union_and_gpu_selection_not_particle_presence():
    system,emitter=_current_system()
    result=current_particle_attributes(system,emitter,'CPUSim')
    assert [r['name'] for r in result['variables']]==['B','A','C']
    assert result['variables'][0]['native_default_type']=='FLOAT4'
    assert result['variables'][1]['type_handle']=='(RegisteredTypeIndex=73)'
    assert result['variables'][1]['native_default_type'] is None
    assert [r['name'] for r in current_particle_attributes(system,emitter,'GPUComputeSim')['variables']]==['D']
    assert result['native_layout']=='UNAVAILABLE'


def test_current_dataset_rejects_stale_versions_and_ambiguous_names():
    system,emitter=_current_system()
    system['after'][0]['source_synchronized']=False
    try:current_particle_attributes(system,emitter,'CPUSim')
    except ValueError as error:assert 'NOT_FRESH' in str(error)
    else:assert False


def test_compiled_particle_types_are_struct_scoped_not_registered_id_guesses():
    system,emitter=_current_system()
    system['after'][0]['vm_fields']['LastHlslTranslation']='''
// struct FParamMap0_Particles { int A; };
struct FParamMap0_Emitter { int A; };
struct FParamMap0_Particles
{
    float A;
    float4 B;
};
'''
    result=current_particle_attributes(system,emitter,'CPUSim')
    by_name={v['name']:v for v in result['variables']}
    assert by_name['A']['compiled_hlsl_types']==['float']
    assert by_name['B']['compiled_hlsl_types']==['float4']
    assert by_name['A']['native_default_type'] is None
    assert by_name['C']['compiled_hlsl_types']==[]
    system,emitter=_current_system()
    system['after'][1]['vm_fields']['Attributes']='((Name="B",TypeDefHandle=(RegisteredTypeIndex=73)))'
    try:current_particle_attributes(system,emitter,'CPUSim')
    except ValueError as error:assert 'MULTIPLE_TYPES' in str(error)
    else:assert False


def test_nested_text_and_escaped_code():
    # Use an unambiguous valid JSON escaped string as UE common escaped subset.
    import json
    text = '(A=(B=(1,2)),Code=' + json.dumps('if (a,b) {\n"quoted"; }') + ',Z=1)'
    f = fields(text)
    assert fields(f['A'])['B'] == '(1,2)'
    assert json.loads(f['Code']) == 'if (a,b) {\n"quoted"; }'
    assert f['Z'] == '1'


def test_malformed_text_rejected():
    for text in ['(A="unterminated)', '(A=(1,2)', '(A=1,A=2)']:
        try:
            fields(text)
        except ValueError:
            continue
        assert False, text


def test_up_to_date_alone_not_freshness():
    r = inspect({'CachedScriptVM': '(LastCompileStatus=NCS_UpToDate,LastHlslTranslation="code")'})
    assert r['freshness'] == 'NOT_PROVEN_BY_EXPORT'
    assert r['stored_id_status'] == 'CURRENT_COMPILE_ID_NOT_AVAILABLE'


def test_stored_ids_equal_not_live_sync():
    r = inspect({'CachedScriptVMId': '(CompilerVersionID=ABCD)',
                 'VersionData': '((LastGeneratedVMId=(CompilerVersionID=ABCD,bUsesRapidIterationParams=False)))'})
    assert r['stored_id_status'] == 'STORED_IDS_EQUAL_LIVE_SYNC_NOT_RECORDED'
    assert r['freshness'] == 'NOT_PROVEN_BY_EXPORT'


def test_nested_struct_defaults_not_false_mismatch():
    a = compilation_id({'CompilerVersionID': 'ABCD', 'ScriptVersionID': '0'*32}, False)
    b = compilation_id({'CompilerVersionID': 'ABCD', 'bUsesRapidIterationParams': 'False'}, True)
    assert a == b
    b = compilation_id({'CompilerVersionID': 'ABCD'}, True)
    assert a != b
