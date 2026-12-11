"""Bounded reuse of serialized emitter identity, not a fabricated capture.

Read only NiagaraEmitter property exports with the existing strict package
reader. No graph/VM/texture decoding, simulation, Editor job or name guessing.
The original input manifest SHA is mandatory for every independent root.
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import time

from ueassettool.package import UnrealPackage
from ueassettool.properties import PropertyParser
from ueassettool.errors import UEAssetError
from stage_imported_vfx_layer import digest_file


def extract_aliases(path, expected_sha):
    path=Path(path)
    size=path.stat().st_size
    if size>32*1024*1024:
        raise ValueError('SOURCE_ALIAS_INPUT_SIZE_BUDGET:'+str(size))
    if digest_file(path)!=expected_sha:
        raise ValueError('SOURCE_ALIAS_INPUT_HASH_MISMATCH')
    result={}
    with UnrealPackage(path,hash_export_payloads=False,read_dependency_maps=False) as package:
        parser=PropertyParser(package)
        for index,export in enumerate(package.exports,1):
            if export.class_name!='NiagaraEmitter':continue
            if export.serial_size>2*1024*1024:raise ValueError('SOURCE_ALIAS_EMITTER_PROPERTY_BUDGET')
            decoded=parser.parse_export(index)
            values=[p for p in decoded['properties'] if p['name']=='UniqueEmitterName']
            if len(values)!=1 or values[0]['decode_status']!='decoded' or values[0]['type']['name']!='StrProperty':
                raise ValueError('SOURCE_ALIAS_TYPED_SERIALIZED_VALUE_UNAVAILABLE')
            value=values[0]['value']
            if not isinstance(value,str) or not value or len(value)>256:
                raise ValueError('SOURCE_ALIAS_STRING_INVALID')
            result[package.object_path(index)]=dict(value=value,raw=values[0]['raw'],
                serialized_type='StrProperty',authority='UE51_UNIQUE_INSTANCE_NAME_DELEGATES_SERIALIZED_EMITTER_UNIQUE_NAME')
    return result


def collect(ledger_path,input_manifest_path,package_index_path,output):
    ledger_path,input_manifest_path,package_index_path,output=map(Path,(ledger_path,input_manifest_path,package_index_path,output))
    ledger=json.loads(ledger_path.read_text());manifest=json.loads(input_manifest_path.read_text())
    catalog=json.loads(package_index_path.read_text());inputs={r['asset_path']:r for r in manifest['roots']}
    sources={}
    for row in catalog['packages']:
        sources.setdefault(row['package_name'],[]).append(row)
    previous=json.loads(output.read_text()) if output.exists() else {}
    producer_sha=digest_file(Path(__file__))
    if previous.get('producer_sha256')!=producer_sha:previous={}
    existing={r['asset']:r for r in previous.get('rows',[])}
    rows=[];failures=[];start=time.monotonic();checked=0;reused=0
    def save():
        result=dict(schema='solum.recorded-source-alias-reuse/v1',rows=rows,failures=failures,
            producer_sha256=producer_sha,
            checked=checked,reused=reused,provenance={str(p):digest_file(p) for p in
                (ledger_path,input_manifest_path,package_index_path)},
            scope='Serialized identity only, NOT native capture header/current context/visual parity',
            elapsed_seconds=round(time.monotonic()-start,3))
        temporary=output.with_suffix('.tmp');temporary.write_text(json.dumps(result,indent=2)+'\n');temporary.replace(output)
        return result
    for row in ledger['rows']:
        asset=row['asset']
        try:
            original=inputs[asset];package=asset.rsplit('.',1)[0]
            # Input preparation relocates Portal/Heal into their declared
            # Content prefixes. Byte identity, not a guessed /Game prefix,
            # binds the original catalogued UObject package to that input.
            candidates=[s for s in catalog['packages'] if s['sha256']==original['source_sha256']]
            if len(candidates)!=1:raise ValueError('SOURCE_ALIAS_ORIGINAL_PACKAGE_JOIN_UNAVAILABLE')
            source=candidates[0];path=Path(source['absolute_path'])
            prior=existing.get(asset)
            cache=Path(row['source_renderer_evidence']['path']);cache_sha=digest_file(cache)
            if (prior and prior.get('source_sha256')==original['source_sha256']
                    and prior.get('source_cache_sha256')==cache_sha and prior.get('status')=='SERIALIZED_ALIASES_MATCHED_NOT_NATIVE_HEADER'
                    and digest_file(path)==original['source_sha256']):
                rows.append(prior);reused+=1;save();continue
            aliases=extract_aliases(path,original['source_sha256'])
            old_package=source['package_name'];relocated={}
            for object_path,value in aliases.items():
                if not object_path.startswith(old_package+'.'):
                    raise ValueError('SOURCE_ALIAS_ORIGINAL_OUTER_NOT_BOUND')
                relocated[package+object_path[len(old_package):]]=value
            aliases=relocated
            source_data=json.loads(gzip.decompress(cache.read_bytes()))
            if source_data['system']['path']!=asset:raise ValueError('SOURCE_ALIAS_EDITOR_ROOT_IDENTITY_MISMATCH')
            joined=[];seen=set()
            for emitter in source_data['emitters']:
                if emitter['enabled'] is not True:continue
                # The existing source IR uses dots instead of the UObject
                # subobject colon. No suffix, fuzzy or display-name matching.
                identity=emitter['instance'].replace(':','.',1)
                if identity not in aliases:raise ValueError('SOURCE_ALIAS_SELECTED_OBJECT_NOT_FOUND:'+identity)
                value=aliases[identity]['value'];folded=value.lower()
                if not value.isascii():raise ValueError('SOURCE_ALIAS_NONASCII_FNAME_SCOPE_UNASSESSED')
                if folded in seen:raise ValueError('SOURCE_ALIAS_FNAME_DUPLICATE')
                if not re.fullmatch('[0-9a-fA-F]{32}',emitter['id']):raise ValueError('SOURCE_ALIAS_HANDLE_INVALID')
                seen.add(folded);joined.append(dict(source_object=emitter['instance'],emitter_handle=emitter['id'],
                    cache_emitter_name=value,serialized_evidence=aliases[identity]))
            rows.append(dict(asset=asset,folder=row['folder'],source_path=str(path),source_sha256=original['source_sha256'],
                source_cache_sha256=cache_sha,source_saved_engine=original['saved_engine'],aliases=joined,
                status='SERIALIZED_ALIASES_MATCHED_NOT_NATIVE_HEADER'))
            checked+=1
        except (ValueError,KeyError,TypeError,OSError,UEAssetError) as error:
            failures.append(dict(OWNER='RecordedSourceAlias',REASON_CODE='SERIALIZED_ALIAS_REUSE_REJECTED',
                INPUT_STATE=asset,EXPECTED='Exact original input hash + selected emitter typed UniqueEmitterName',
                ACTUAL=str(error),ACTION_TAKEN='QUARANTINE_ROOT_CONTINUE_INDEPENDENT_ROOTS'))
        save()
    return save()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('ledger','input-manifest','package-index','output'):p.add_argument('--'+name,required=True)
    a=p.parse_args();result=collect(a.ledger,a.input_manifest,a.package_index,a.output)
    print(json.dumps({k:result[k] for k in ('checked','reused','elapsed_seconds')}|dict(failures=len(result['failures']))))
