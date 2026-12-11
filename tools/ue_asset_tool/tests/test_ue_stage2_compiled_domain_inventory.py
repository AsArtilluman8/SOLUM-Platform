"""Narrow parser checks for compiled UE metadata, not runtime parity."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from ue_stage2_compiled_domain_inventory import DI_BINDING, EXTERNAL_CALL, EVENT_READ, EVENT_WRITE


def test_exact_compiled_di_and_call_owner_pair():
    di = '((Name="NE.Layer.Curve",Type=(ClassStructOrEnum=/Script/CoreUObject.Class\'"/Script/Niagara.NiagaraDataInterfaceCurve"\',UnderlyingType=1)))'
    calls = '((Name="SampleCurve",OwnerName="NE.Layer.Curve",InputParamLocations=(False),NumOutputs=1))'
    assert DI_BINDING.findall(di) == [('NE.Layer.Curve', '/Script/Niagara.NiagaraDataInterfaceCurve')]
    assert EXTERNAL_CALL.findall(calls) == [('SampleCurve', 'NE.Layer.Curve')]


def test_event_dataset_name_not_payload_member_name():
    write = '((ID=(Name="LocationEvent"),Variables=((Name="Vector1Position",TypeDefHandle=(RegisteredTypeIndex=78)))))'
    read = '((Name="LocationEvent_V2"))'
    assert EVENT_WRITE.findall(write) == ['LocationEvent']
    assert EVENT_READ.findall(read) == ['LocationEvent_V2']
