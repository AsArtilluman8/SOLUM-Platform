#!/usr/bin/env python3
"""Typed empty native event-handler arrays, not absence of Blueprint/VFX events."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

import ue_stage2_emitter_stage_contract as scheduler
from ue_stage2_status_ready import derive,publish_version_proof,write_atomic

VERSION=scheduler.VERSION
COMMIT=scheduler.COMMIT
KEY="EMITTER_SIM_PROPERTY::EventHandlerScriptProps="
ARRAY_PATH="../../../Source/Runtime/CoreUObject/Private/UObject/PropertyArray.cpp"
ARRAY_SHA="9943604d8884b08ec23753e902c23effc1b6453cd1ff3d976cc616a50646eccc"
# Verified against pinned GitHub blob fb985e334b5bb215f4f9f6176f25c3e4fe720028.
HEADER_PATH="Source/Niagara/Classes/NiagaraEmitter.h"
HEADER_SHA="f60da2d166c022a1b4679dff5555bc486472a2821c753ccb97cc97c27e91610e"


def load_typed_systems(data,cache):
    manifest=json.loads((cache/"manifest.json").read_bytes())
    if manifest.get("schema")!=2 or manifest.get("source_sha256")!=data["authority"]["editor_export_archive_sha256"]:
        raise ValueError("EMPTY_EVENTS_EXPORT_CACHE_IDENTITY_CHANGED")
    expected={e["asset_path"] for e in data["effects"] if e["saved_engine"]==VERSION}
    systems={}
    for name,info in manifest["files"].items():
        if not name.startswith("systems/"):
            continue
        encoded=(cache/name).read_bytes()
        if len(encoded)!=info["compact_bytes"]:
            raise ValueError("EMPTY_EVENTS_CACHE_BYTES_CHANGED")
        body=gzip.decompress(encoded)
        system=json.loads(body)
        identity=system["system"]
        path=identity if isinstance(identity,str) else identity.get("path")
        if path in expected:
            if path in systems or system["status"]!="EXPORTED" or system["engine_version"]!="5.1.1-23901901+++UE5+Release-5.1":
                raise ValueError("EMPTY_EVENTS_SYSTEM_SOURCE_CHANGED")
            systems[path]=system
    if set(systems)!=expected:
        raise ValueError("EMPTY_EVENTS_SYSTEM_SCOPE_MISSING")
    return systems


def consumers(data,systems):
    effects=[e for e in data["effects"] if e["saved_engine"]==VERSION]
    row=data["stage2_active_dependency_worklist"]["items"][KEY]
    if row["kind"]!="EMITTER_SIM_PROPERTY" or data["stage2_native_source_batch"]["ue_commit"]!=COMMIT:
        raise ValueError("EMPTY_EVENTS_WORKLIST_SOURCE_CHANGED")
    result=[]
    for effect in effects:
        if effect["event_source_requirements"] or any(s["usage"]=="ParticleEventScript" for s in effect["stages"]):
            raise ValueError("EMPTY_EVENTS_SELECTED_EVENT_CONSUMER_EXISTS")
        native={m["instance"]:m for m in systems[effect["asset_path"]]["emitters"]}
        for emitter in effect["emitters"]:
            if not emitter["enabled"]:
                continue
            source=native.get(emitter["instance"])
            if not source or not source["enabled"] or source["selected_version"]!=emitter["selected_version"]:
                raise ValueError("EMPTY_EVENTS_TYPED_OWNER_CHANGED")
            props=[p for p in source["selected_data"]["properties"] if p["name"]=="EventHandlerScriptProps"]
            if (len(props)!=1 or props[0]["type"]!="TArray" or props[0]["array_index"]!=0
                    or props[0]["owner_type"]!="/Script/Niagara.VersionedNiagaraEmitterData"
                    or props[0]["value_ue_text"]!="" or emitter["simulation_properties"].get("EventHandlerScriptProps")!=""):
                raise ValueError("EMPTY_EVENTS_TYPED_ARRAY_NOT_PROVEN_EMPTY")
            result.append({"effect":effect["asset_path"],"owner":emitter["instance"],
                "selected_version":emitter["selected_version"],"handler_count":0})
    if not result or {r["effect"] for r in result}!={e["asset_path"] for e in effects if e["asset_path"] in row["effect_refs"]}:
        raise ValueError("EMPTY_EVENTS_CONSUMER_SCOPE_CHANGED")
    return result


def verify_source(root):
    for path,sha in ((ARRAY_PATH,ARRAY_SHA),(HEADER_PATH,HEADER_SHA)):
        if hashlib.sha256((root/path).read_bytes()).hexdigest()!=sha:
            raise ValueError("EMPTY_EVENTS_SOURCE_HASH_CHANGED:"+path)
    array=(root/ARRAY_PATH).read_text()
    section=scheduler.system.section(array,"void FArrayProperty::ExportTextInnerItem(","void FArrayProperty::")
    scheduler.system.ordered(section,"int32 Count = 0;","i<PropertySize","++Count;","Count == 1","ValueStr += TCHAR('(');","if ((Count > 0) && !bReadableForm)")
    if "GetEventHandlers() const { return EventHandlerScriptProps; }" not in (root/HEADER_PATH).read_text():
        raise ValueError("EMPTY_EVENTS_NATIVE_GETTER_CHANGED")
    scheduler.verify_source(root)


def build_proof(data,root,systems):
    verify_source(root)
    selected=consumers(data,systems)
    rule=scheduler.contract("EventHandlerScriptProps",selected)
    rule.update(inputs="Typed exported TArray<FNiagaraEventScriptProperties> from selected versioned emitter; existing event-generator properties independent",
        defaults_overrides="Property PRESENT with TArray type, exact native owner and arrayindex0; saved ExportText empty string. Missing/None/mismatchedtype is not emptyarray",
        branch="FArrayProperty ExportTextInnerItem Count starts0 and loop appends delimiters for each element; zero PropertySize leaves empty string. Native GetEventHandlers directly returns this array",
        ordering="Native Init NumEvents=GetEventHandlers.Num; EventExecContexts.SetNum(NumEvents); per-handler init/tick/event-spawn/execute loops iterate handler count. Zero handlers do not create event consumer contexts",
        time="No event-handler execution/spawn from this selected empty array; ordinary spawn/update/lifetime clocks unchanged",
        units="Native dynamic array element count0, not a zero particle count",
        space="No consumer coordinate transform from absent handler",
        rng="No handler RNG draws. Ordinary graph/particle RNG and event generators remain independent",
        state="Source handler list empty; does NOT imply EventInstanceData absent: spawn/update event generators can still allocate it",
        outputs="Zero selected particle-event HANDLERS/handler-spawn obligations for these typed arrays; normal effect remains active",
        side_effects="No source event consumer handler executions from empty list. Blueprint/timed/child events, collision and event generators are NOT suppressed or certified absent",
        resource_binding="Typed original export/cache -> selected emitter identity/version -> native getter/handler loops; no guessed default from missing field",
        typed_external_inputs="Later runtime mutation/hot replacement of handler array invalidates empty-source contract; host Blueprint and event generator behavior remain separate source owners")
    refs=["UE_COMMIT:"+COMMIT,"UE_SOURCE_SHA256:"+ARRAY_SHA,"UE_SOURCE_SHA256:"+HEADER_SHA,
          "UE_EDITOR_ARCHIVE:"+data["authority"]["editor_export_archive_sha256"]]
    publish_version_proof(data,KEY,VERSION,rule,refs,
        ["tools/ue_asset_tool/tests/test_ue_stage2_empty_events_contract.py"],"ue_stage2_empty_events_contract_v1")
    return derive(data)


def main():
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements",type=Path,required=True)
    parser.add_argument("--ue-source-root",type=Path,required=True)
    parser.add_argument("--export-cache",type=Path,required=True)
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args();raw=args.requirements.read_bytes();data=json.loads(raw)
    before=data["stage2_status_ready_v1"]["proven_effect_links"]
    result=build_proof(data,args.ue_source_root,load_typed_systems(data,args.export_cache))
    if args.write:write_atomic(args.requirements,raw,result)
    print(json.dumps({"written":args.write,"before":before,"after":result["stage2_status_ready_v1"]["proven_effect_links"],"runtime":"NOT_TESTED"}))


if __name__=="__main__":main()
