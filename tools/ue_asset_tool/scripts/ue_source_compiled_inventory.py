#!/usr/bin/env python3
"""Read existing Editor CachedScriptVM records; never compile or infer freshness.

UE ExportText stores nested structs and quoted escaped HLSL. Split only at top
level, preserve unknown values, and keep stale cached code distinct from the
current source graph. This is a Stage2 diagnostic, not a VM/translator.
"""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import tarfile

from ue_source_behavior_cache import props, read_cached, UE_COMMIT


def items(text):
    if not text.startswith("(") or not text.endswith(")"):
        raise ValueError("EXPECTED_UE_CONTAINER")
    start, depth, quote, escape = 1, 0, False, False
    result = []
    for i in range(1, len(text) - 1):
        c = text[i]
        if quote:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                quote = False
        elif c == '"':
            quote = True
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth < 0:
                raise ValueError("UNBALANCED_UE_CONTAINER")
        elif c == ',' and depth == 0:
            result.append(text[start:i].strip())
            start = i + 1
    if depth or quote or escape:
        raise ValueError("UNTERMINATED_UE_CONTAINER")
    if text[start:-1].strip():
        result.append(text[start:-1].strip())
    return result


def fields(text):
    result = {}
    for item in items(text):
        key, separator, value = item.partition('=')
        if not separator or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', key) or key in result:
            raise ValueError("INVALID_OR_DUPLICATE_UE_FIELD:" + key[:100])
        result[key] = value
    return result


def string(text):
    # JSON and UE use these common escapes. Reject unfamiliar escapes instead
    # of silently corrupting code or accepting it as an empty string.
    if not text.startswith('"'):
        raise ValueError("EXPECTED_UE_QUOTED_STRING")
    return json.loads(text)


def current_particle_attributes(system, emitter, sim_target):
    """Replay the *selected fresh compiler* attribute union, not particle State.

    UE5.1 NiagaraEmitter.cpp GatherCompiledParticleAttributes: CPU Update then
    Spawn.AddUnique(Name,Type); GPU Compute only. Native physical offsets and
    current host stores remain separate inputs. Opaque registration handles
    are retained, never treated as portable type enums.
    """
    if sim_target not in ('CPUSim', 'GPUComputeSim'):
        raise ValueError('CURRENT_DATASET_SIM_TARGET_UNSUPPORTED')
    if not emitter.startswith(system['system_path'] + ':'):
        raise ValueError('CURRENT_DATASET_EMITTER_OWNER_MISMATCH')
    programs=[p for p in system['after'] if p['path'].rsplit('.',1)[0]==emitter]
    usages=(('ParticleUpdateScript',),('ParticleSpawnScript','ParticleSpawnScriptInterpolated')) \
        if sim_target=='CPUSim' else (('ParticleGPUComputeScript',),)
    selected=[]
    for choices in usages:
        matches=[p for p in programs if p['usage'] in choices]
        if len(matches)!=1:
            raise ValueError('CURRENT_DATASET_SELECTED_SCRIPT_AMBIGUOUS:'+emitter+':'+','.join(choices))
        p=matches[0]
        if p.get('compilable') is not True or p.get('source_synchronized') is not True \
                or p.get('compile_status')!='NCS_UpToDate':
            raise ValueError('CURRENT_DATASET_SCRIPT_NOT_FRESH:'+p['path'])
        if not re.fullmatch('[A-Fa-f0-9]{32}',p.get('version','')):
            raise ValueError('CURRENT_DATASET_SCRIPT_VERSION_MISSING')
        selected.append(p)
    variables=[];seen=set();names={};proofs=[]
    for p in selected:
        vm=p['vm_fields']
        if 'Attributes' not in vm:
            raise ValueError('CURRENT_DATASET_ATTRIBUTES_UNAVAILABLE:'+p['path'])
        code={k:v for k,v in vm.items() if k in ('LastHlslTranslation','LastHlslTranslationGPU') and v}
        proofs.append(dict(path=p['path'],version=p['version'],usage=p['usage'],
            source_synchronized=True,compile_status=p['compile_status'],
            attributes_sha256=hashlib.sha256(vm['Attributes'].encode()).hexdigest(),
            code_sha256={k:hashlib.sha256(v.encode()).hexdigest() for k,v in code.items()}))
        hlsl_definitions=[]
        for variant,source in code.items():
            clean=re.sub(r'/\*.*?\*/|//[^\n]*','',source,flags=re.S)
            definitions={m.group(1):m.group(2) for m in re.finditer(
                r'(?m)^\s*struct\s+(FParamMap\w+)\s*\{([^{}]*)\}\s*;',clean)}
            hlsl_definitions.append((variant,definitions))
        for raw in items(vm['Attributes']):
            value=fields(raw);name=string(value['Name'])
            type_handle=value.get('TypeDefHandle')
            if type_handle is not None and not re.fullmatch(r'\(RegisteredTypeIndex=-?\d+\)',type_handle):
                raise ValueError('CURRENT_DATASET_TYPE_HANDLE_SHAPE_UNSUPPORTED')
            # Array element defaults use FNiagaraVariableBase(): GetVec4Def.
            # The embedded handle is not a default INDEX_NONE in this context.
            type_identity=type_handle if type_handle is not None else 'NATIVE_DEFAULT_VEC4'
            key=(name,type_identity)
            if key in seen:continue
            seen.add(key)
            if name in names and names[name]!=type_identity:
                raise ValueError('CURRENT_DATASET_SAME_NAME_MULTIPLE_TYPES:'+name)
            names[name]=type_identity
            # Native array order is part of the eventual BuildLayout input.
            hlsl_types=set()
            type_refs=[]
            for variant,definitions in hlsl_definitions:
                for root,body in definitions.items():
                    if not re.fullmatch(r'FParamMap\d+_Particles',root):continue
                    kind=root
                    for part in name.split('.'):
                        matches=re.findall(r'(?m)^\s*(\w+)\s+'+re.escape(part)+r'\s*;',definitions.get(kind,''))
                        if len(matches)!=1:kind=None;break
                        kind=matches[0]
                    if kind is not None:
                        hlsl_types.add(kind);type_refs.append(dict(variant=variant,struct=root,type=kind))
            variables.append(dict(name=name,type_handle=type_handle,
                native_default_type='FLOAT4' if type_handle is None else None,
                compiled_hlsl_types=sorted(hlsl_types),compiled_hlsl_type_refs=type_refs,
                originating_script=p['path']+'@'+p['version']))
    return dict(emitter=emitter,sim_target=sim_target,variables=variables,
        selected_programs=proofs,status='FRESH_COMPILED_ATTRIBUTE_UNION_NOT_NATIVE_LAYOUT',
        native_layout='UNAVAILABLE',physical_execution='UNVERIFIED')


def inspect(properties):
    vm = fields(properties.get('CachedScriptVM', '()'))
    cached = fields(properties.get('CachedScriptVMId', '()'))
    versions = [fields(v) for v in items(properties.get('VersionData', '()'))]
    generated = [fields(v.get('LastGeneratedVMId', '()')) for v in versions]
    code = {key: string(vm[key]) for key in ('LastHlslTranslation', 'LastHlslTranslationGPU',
                                           'LastAssemblyTranslation') if key in vm}
    # Equality here is stored evidence only. The exporter did not invoke
    # AreScriptAndSourceSynchronized, so even equality is not a live receipt.
    cached_normal = compilation_id(cached, nested=False)
    generated_normal = [compilation_id(value, nested=True) for value in generated]
    matches = [i for i, value in enumerate(generated_normal) if generated[i] and value == cached_normal]
    state = ('STORED_IDS_EQUAL_LIVE_SYNC_NOT_RECORDED' if matches else
             'STORED_IDS_DIFFER' if any(generated) else 'CURRENT_COMPILE_ID_NOT_AVAILABLE')
    return {'cached_id': cached, 'generated_ids': generated, 'stored_id_status': state,
            'id_comparison': [{'version_index': i, 'differing_fields': sorted(k for k in cached_normal
                if cached_normal[k] != value[k])} for i, value in enumerate(generated_normal)],
            'last_compile_status': vm.get('LastCompileStatus', 'NOT_EXPORTED'),
            'compiler_version_id': cached.get('CompilerVersionID'),
            'usage': properties.get('Usage'), 'bytecode_present': 'ByteCode' in vm,
            'compiled_fields': sorted(vm), 'code': code,
            'freshness': 'NOT_PROVEN_BY_EXPORT',
            'source_rule': 'NiagaraScript.cpp:2339 AreScriptAndSourceSynchronized computes a fresh ID, not just LastCompileStatus'}


def compilation_id(value, nested):
    # Native exporter uses ExportTextItem_Direct with no Defaults. Nested array
    # structs instead receive initialized defaults (PropertyArray.cpp:505-570).
    # Thus omitted top-level bool == false; omitted VersionData nested RI flag
    # == true from NiagaraScript.h FNiagaraVMExecutableDataId constructor.
    # Compare ONLY fields used by NiagaraScript.cpp:702 operator==.
    zero = '0' * 32
    defaults = {'CompilerVersionID': zero, 'ScriptUsageType': 'Function',
        'ScriptUsageTypeID': zero, 'ScriptVersionID': zero,
        'bUsesRapidIterationParams': 'True' if nested else 'False',
        'bDisableDebugSwitches': 'False', 'bInterpolatedSpawn': 'False',
        'bRequiresPersistentIDs': 'False', 'BaseScriptCompileHash': '()',
        'ReferencedCompileHashes': '()', 'AdditionalDefines': '()', 'AdditionalVariables': '()'}
    return {k: value.get(k, v) for k, v in defaults.items()}


def run(export_dir, cache, requirements):
    index = json.loads((export_dir / 'index.json').read_text())
    wanted = {s['script_key'].rsplit('@', 1)[0] for e in requirements['effects'] for s in e['stages']}
    selected = {index['packages'][p.split('.', 1)[0]]['file'] for p in wanted}
    archive = export_dir / 'ue_editor_all50_export.tar.gz'
    with archive.open('rb') as f:
        source_hash = hashlib.file_digest(f, 'sha256').hexdigest()
    if source_hash != requirements['authority']['editor_export_archive_sha256']:
        raise ValueError('COMPILED_SOURCE_HASH_MISMATCH')
    marker = cache / 'index.json'
    old = json.loads(marker.read_text()) if marker.exists() else None
    schema = 1
    if old and (old.get('source_sha256') != source_hash or old.get('schema') != schema):
        raise ValueError('COMPILED_CACHE_IDENTITY_MISMATCH')
    if old and old.get('complete') and all((cache / s['file']).is_file() for s in old['scripts'].values()):
        result = old
        # Re-evaluate a small saved record, never rescan the archive for a
        # diagnostic interpretation change. Raw/source provenance is unchanged.
        for entry in result['scripts'].values():
            record = read_cached(cache / entry['file'])
            analysis = inspect(record['source_properties'])
            entry.update({k: v for k, v in analysis.items() if k != 'code'})
            record.update(analysis, analysis_version=2)
            compressed = gzip.compress(json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode(),
                                       compresslevel=3, mtime=0)
            (cache / entry['file']).write_bytes(compressed)
            entry['sha256'] = hashlib.sha256(compressed).hexdigest()
        result['analysis_version'] = 2
        result['bytes'] = sum((cache / e['file']).stat().st_size for e in result['scripts'].values())
        marker.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    else:
        result = {'schema': schema, 'source_sha256': source_hash, 'source_commit': UE_COMMIT,
                  'scripts': {}, 'complete': False}
        total = 0
        with tarfile.open(archive, 'r|gz') as stream:
            for member in stream:
                name = member.name.removeprefix('export/')
                if name not in selected or not member.isfile():
                    continue
                raw = stream.extractfile(member).read()
                package = json.loads(raw)
                for obj in package.get('objects', []):
                    if obj.get('path') not in wanted or obj.get('class') != '/Script/Niagara.NiagaraScript':
                        continue
                    p = props(obj)
                    try:
                        record = inspect(p)
                    except (ValueError, TypeError) as error:
                        record = {'freshness': 'UNKNOWN', 'parse_error': str(error), 'code': {}}
                    record.update(path=obj['path'], source_member=name,
                                  source_member_sha256=hashlib.sha256(raw).hexdigest(),
                                  source_properties=p)
                    filename = hashlib.sha256(obj['path'].encode()).hexdigest() + '.json.gz'
                    compressed = gzip.compress(json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode(),
                                               compresslevel=3, mtime=0)
                    total += len(compressed)
                    if total > 150 * 1024 * 1024:
                        raise ValueError('COMPILED_CACHE_EXCEEDS_150MIB')
                    cache.mkdir(parents=True, exist_ok=True)
                    (cache / filename).write_bytes(compressed)
                    summary = {k: v for k, v in record.items() if k not in ('source_properties', 'code')}
                    summary.update(file=filename, sha256=hashlib.sha256(compressed).hexdigest(),
                        code_bytes={k: len(v.encode()) for k, v in record['code'].items()},
                        code_sha256={k: hashlib.sha256(v.encode()).hexdigest() for k, v in record['code'].items()})
                    result['scripts'][obj['path']] = summary
                print(json.dumps({'package': package.get('package'), 'scripts': len(result['scripts']), 'bytes': total}), flush=True)
        result.update(complete=True, bytes=total, missing=sorted(wanted - set(result['scripts'])))
        cache.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    counters = Counter()
    for effect in requirements['effects']:
        summaries = []
        for stage in effect['stages']:
            path = stage['script_key'].rsplit('@', 1)[0]
            s = result['scripts'].get(path, {})
            item = {'owner': stage['owner'], 'usage': stage['usage'], 'script': path,
                    'compiled_cache_file': str(cache / s['file']) if s else None,
                    **{k: s.get(k) for k in ('code_bytes', 'code_sha256', 'stored_id_status', 'last_compile_status',
                                            'compiler_version_id', 'freshness', 'parse_error')}}
            summaries.append(item)
            counters[s.get('stored_id_status', 'SCRIPT_NOT_PARSED')] += 1
            counters['HLSL_PRESENT' if s.get('code_bytes', {}).get('LastHlslTranslation', 0) else 'NO_HLSL'] += 1
            if s.get('code_bytes', {}).get('LastHlslTranslationGPU', 0):
                counters['GPU_HLSL_PRESENT'] += 1
        effect['saved_compiled_source'] = summaries
    requirements['stage2_saved_compiled_batch'] = {'index': str(marker), 'source_sha256': source_hash,
        'counts': dict(counters), 'missing_scripts': result.get('missing'),
        'interpretation': 'Cached selected code is available evidence, NOT automatically current Editor execution truth; verify compilation identity'}
    return requirements, dict(counters)


def main():
    p = argparse.ArgumentParser(__doc__)
    p.add_argument('--export-dir', required=True, type=Path)
    p.add_argument('--cache', required=True, type=Path)
    p.add_argument('--requirements', required=True, type=Path)
    args = p.parse_args()
    result, counts = run(args.export_dir, args.cache, json.loads(args.requirements.read_text()))
    temporary = args.requirements.with_suffix('.json.pending')
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(args.requirements)
    print(json.dumps(counts, sort_keys=True))


if __name__ == '__main__':
    main()
