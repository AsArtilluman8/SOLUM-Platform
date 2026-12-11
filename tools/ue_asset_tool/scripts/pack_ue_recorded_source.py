"""Lossless supported-field bridge to SOLUM's existing particle owner.

No simulation, guessed renderer defaults, coordinate conversion or temporal-ID
interpolation. Unmapped attributes remain in original capture and are reported.
"""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import struct
from ue_runtime_capture_audit import decode_attribute


def field_schema(java):
    return {name: (int(width), kind or 'FLOAT') for name, width, kind in
        re.findall(r'\w+\("(Particles\.[^"]+)",(\d+)(?:,Kind\.(\w+))?\)', java)}


def text(out, value):
    raw = value.encode('utf-8')
    if not raw or len(raw) > 8192:
        raise ValueError('RECORDED_STRING_BOUND')
    out.extend(struct.pack('>I', len(raw))); out.extend(raw)


def source_bindings(metadata, namespace):
    """Join captured handle identity to retained authoritative namespace plan."""
    plan = namespace['plan']['emitters']; result = {}
    for captured in metadata['emitters']:
        handle = captured['emitter_handle'].replace('-', '').lower()
        matches = [(source, row) for source, row in plan.items()
            if row['handle_id'].replace('-', '').lower() == handle]
        if len(matches) != 1:
            raise ValueError('RECORDED_HANDLE_NAMESPACE_JOIN_UNAVAILABLE:'+handle)
        source, row = matches[0]; cache = captured.get('cache_emitter_name', captured['emitter_name'])
        if row['unique_emitter_name'] != cache or cache in result:
            raise ValueError('RECORDED_UNIQUE_EMITTER_NAMESPACE_MISMATCH:'+cache)
        result[cache] = source+'.EmitterUpdateScript'
    return result


def captured_renderer_bindings(metadata):
    """Recorded-only source identity from actual renderer UObject outers.

    This does not infer a live script body or compiled alias from display names.
    The existing SOLUM logical recorded key uses EmitterUpdateScript suffix;
    original native emitter/renderer paths and handle stay separately explicit.
    """
    bindings={};origins={};used=set()
    for emitter in metadata['emitters']:
        cache=emitter.get('cache_emitter_name',emitter['emitter_name'])
        outers={r['owner'].rsplit('.',1)[0] for r in emitter['renderers']}
        if len(outers)!=1:raise ValueError('RECORDED_NATIVE_EMITTER_OUTER_UNAVAILABLE:'+cache)
        original=next(iter(outers));handle=emitter['emitter_handle'].replace('-','').lower()
        if not original.startswith(metadata['system']+':') or not re.fullmatch('[0-9a-f]{32}',handle):
            raise ValueError('RECORDED_NATIVE_EMITTER_SOURCE_IDENTITY_INVALID')
        key=original.replace(':','.',1)+'.EmitterUpdateScript'
        if cache in bindings or key in used:raise ValueError('RECORDED_NATIVE_BINDING_AMBIGUOUS')
        used.add(key);bindings[cache]=key
        origins[cache]=dict(source_emitter_object=original,emitter_handle=handle,
            source_renderer_objects=[r['owner'] for r in emitter['renderers']],
            authority='ACTUAL_UE_RUNTIME_RENDERER_OUTER_AND_EMITTER_HANDLE',
            live_script_execution_certified=False)
    return bindings,origins


def pack_frames(frames, metadata, schema, legacy_layout=None, preserve_owner_clock=False):
    names = [e.get('cache_emitter_name', e['emitter_name']) for e in metadata['emitters']]
    if len(names) != len(set(names)):
        raise ValueError('RECORDED_EMITTER_AMBIGUOUS')
    # UE FName is case-insensitive but preserves display case. Only an
    # unambiguous ASCII case-only alias is admissible; never suffix/fuzzy match.
    aliases={};folded={}
    for name in names:
        if re.fullmatch('[A-Za-z0-9_]+',name):
            key=name.lower()
            if key in folded:raise ValueError('RECORDED_EMITTER_FNAME_AMBIGUOUS')
            folded[key]=name
    tracks = {name: [] for name in names}; unknown = {name: set() for name in names}
    digest = hashlib.sha256(); previous_time = -1.; previous_step = -1
    dispositions = dict(captured=0, complete_empty=0, same_source_tick=0)
    empty_cache_slots=0
    retained_bytes=0
    last_captured = None; last_tick = None; last_layout = None
    for frame in frames:
        digest.update(json.dumps(frame, sort_keys=True, separators=(',', ':')).encode())
        accepted=frame.get('cache_frame_accepted') is True
        if not accepted and not preserve_owner_clock and frame.get('component_complete') is not True:
            continue
        age = frame['world_time']; step = frame['step']
        if not math.isfinite(age) or age <= previous_time or step <= previous_step:
            raise ValueError('RECORDED_TIME_NOT_MONOTONIC')
        if preserve_owner_clock and step!=previous_step+1:
            raise ValueError('RECORDED_OWNER_SHARED_STEP_GAP')
        previous_time, previous_step = age, step
        if not accepted:
            # Death wins over same-tick: never retain dead particles.
            if frame.get('component_complete') is True:
                if frame.get('component_active') is not False or frame.get('emitters'):
                    raise ValueError('RECORDED_COMPLETE_STATE_CONTRADICTION')
                for name in names:tracks[name].append((age,step,0,[],b''))
                retained_bytes+=len(names)*32
                last_captured=None;last_tick=None;last_layout=None;dispositions['complete_empty']+=1
                continue
            if (frame.get('same_source_tick_as_last_capture') is True
                    and last_captured is not None and frame.get('source_tick_count')==last_tick
                    and frame.get('component_exists') is True):
                emitters=last_captured
                dispositions['same_source_tick']+=1
            else:raise ValueError('RECORDED_RUNNING_FRAME_REJECTED_NO_SOURCE_PROOF')
        else:
            emitters={}
            for emitter in frame['emitters']:
                if emitter['emitter_index']<0:continue
                name=emitter['emitter_name']
                # UE5.1 BeginWrite AddDefaulted(all handles); disabled/missing
                # emitter data returns before naming its slot (Helper.h193-201).
                # Accept only its provably empty layout, never an unknown layer.
                if name not in names and name=='None' and emitter['instances']==0 and not emitter['attributes']:
                    empty_cache_slots+=1;continue
                if name not in names and re.fullmatch('[A-Za-z0-9_]+',name) and name.lower() in folded:
                    original=name;name=folded[name.lower()];aliases[original]=name
                if name in emitters:raise ValueError('RECORDED_DUPLICATE_EMITTER')
                emitters[name]=emitter
            if set(emitters)!=set(names):raise ValueError('RECORDED_EMITTER_FRAME_UNAVAILABLE:'+json.dumps(dict(
                step=step,missing=sorted(set(names)-set(emitters)),unexpected=sorted(set(emitters)-set(names)))))
            last_captured=emitters;last_tick=frame.get('source_tick_count')
            last_layout=frame.get('attribute_layout',legacy_layout)
            dispositions['captured']+=1
        for name in names:
            if name not in emitters:
                raise ValueError('RECORDED_EMITTER_FRAME_UNAVAILABLE:'+name)
            emitter = emitters[name]; count = emitter['instances']
            if not isinstance(count, int) or count < 0 or count > 4096:
                raise ValueError('RECORDED_CAPACITY_BOUND:'+name)
            fields = []; values = []
            for attr in emitter['attributes']:
                original = attr['name']; field = original if original.startswith('Particles.') else 'Particles.'+original
                decoded = decode_attribute(attr, count, last_layout)
                if field not in schema:
                    unknown[name].add(original); continue
                width, kind = schema[field]
                integer_storage = kind in ('INT', 'BOOL')
                actual = attr['float_components']+attr['half_components']+attr['int_components']
                if width != actual or (integer_storage and attr['int_components'] != width) or (
                        not integer_storage and attr['int_components']):
                    raise ValueError('RECORDED_FIELD_TYPE_MISMATCH:'+field)
                lanes = decoded['int'] if integer_storage else decoded['float']+decoded['half']
                if any(not math.isfinite(v) for v in lanes):
                    raise ValueError('RECORDED_NONFINITE:'+field)
                fields.append(field); values.append((width, kind, lanes))
            if len(set(fields)) != len(fields):
                raise ValueError('RECORDED_DUPLICATE_FIELD')
            if not fields and count:
                raise ValueError('RECORDED_NO_SUPPORTED_FIELDS:'+name)
            stride = len(fields)*16; data = bytearray(count*stride)
            for i, (width, kind, lanes) in enumerate(values):
                for row in range(count):
                    struct.pack_into('<'+('i' if kind in ('INT','BOOL') else 'f')*width,
                        data, row*stride+i*16, *lanes[row*width:(row+1)*width])
            retained_bytes+=len(data)+32+sum(4+len(field.encode('utf-8')) for field in fields)
            if retained_bytes>32*1024*1024:
                raise ValueError('RECORDED_ASSET_MEMORY_BOUND')
            tracks[name].append((age, step, count, fields, data))
    out = bytearray(b'SVRP0001'); text(out, metadata['system']); text(out, digest.hexdigest())
    out.extend(struct.pack('>I', len(tracks)))
    for name, samples in tracks.items():
        if not samples:
            raise ValueError('RECORDED_EMPTY_TRACK:'+name)
        text(out, name); out.extend(struct.pack('>I', len(samples)))
        for age, step, count, fields, data in samples:
            out.extend(struct.pack('>dqII', age, step, count, len(fields)))
            for field in fields: text(out, field)
            out.extend(struct.pack('>I', len(data))); out.extend(data)
    if len(out) > 32*1024*1024:
        raise ValueError('RECORDED_ASSET_MEMORY_BOUND')
    return bytes(out), dict(mode='RECORDED_SOURCE_PLAYBACK', system=metadata['system'],
        tracks={n: len(s) for n, s in tracks.items()},
        unmapped_attributes={n: sorted(v) for n, v in unknown.items()},
        packet_sha256=hashlib.sha256(out).hexdigest(), bytes=len(out),
        canonical_frame_sha256=digest.hexdigest(),
        shared_clock_preserved=preserve_owner_clock, frame_dispositions=dispositions,
        empty_disabled_cache_slot_samples=empty_cache_slots,
        observed_emitter_aliases=aliases,
        emitter_alias_authority='UE5.1 NameTypes.h FName IsEqual IgnoreCase; unambiguous ASCII only',
        renderer_binding_parity='NOT_TESTED', temporal_identity='NOT_CERTIFIED',
        coordinates='UNCHANGED_UE_SOURCE_UNITS_EXISTING_CONSUMER_CONVERTS')


def pack_owner(capture_path, schema, output):
    """One existing provider per source component, not one per unique asset.

    Original emitter/asset IDs stay inside packets; the outer component identity
    keeps repeated assets separate. Poses are source data, not yet renderer proof.
    """
    metadata=json.loads(capture_path.read_text())
    if metadata['owner_gate']['status']!='PASS_OWNER_RECORDING_NOT_VISUAL_PARITY':
        raise ValueError('RECORDED_OWNER_SOURCE_GATE_REQUIRED')
    output.mkdir(parents=True,exist_ok=True)
    result=dict(schema='SOLUM_RECORDED_OWNER_PACK_V1',actor_class=metadata['actor_class'],
                capture_sha256=hashlib.sha256(capture_path.read_bytes()).hexdigest(),
                shared_steps=metadata['shared_steps'],components=[],
                runtime_admission='NOT_YET_BOUND',visual_parity='NOT_TESTED')
    identities=set();clock=None
    for component in metadata['component_tracks']:
        identity=component['instance_id']
        if not re.fullmatch(r'component_\d{4}',identity) or identity in identities:
            raise ValueError('RECORDED_OWNER_INSTANCE_AMBIGUOUS')
        identities.add(identity)
        path=capture_path.parent/'components'/identity/'frames.jsonl.gz'
        audit=metadata['trace_audit'][identity]
        from collect_ue_runtime_capture import validate_trace
        validate_trace(path.read_bytes(),audit)
        with gzip.open(path,'rt') as stream: frames=[json.loads(line) for line in stream]
        current_clock=[(f['step'],f['world_time']) for f in frames]
        if clock is None:clock=current_clock
        if current_clock!=clock or len(frames)!=metadata['shared_steps']:
            raise ValueError('RECORDED_OWNER_COMPONENT_CLOCK_MISMATCH')
        if any(f['instance_id']!=identity for f in frames):
            raise ValueError('RECORDED_OWNER_FRAME_INSTANCE_MISMATCH')
        packet,receipt=pack_frames(frames,component,schema,preserve_owner_clock=True)
        # V2 appends current component truth to the existing V1 track layout.
        # It is not a new renderer, simulation or resampled timeline.
        owned=bytearray(b'SVRP0002'+packet[8:]);text(owned,identity)
        owned.extend(struct.pack('>I',len(frames)))
        for frame in frames:
            exists=frame['component_exists'];active=frame['component_active'];complete=frame['component_complete']
            if any(type(v) is not bool for v in (exists,active,complete)):
                raise ValueError('RECORDED_OWNER_STATE_TYPE_INVALID')
            owned.extend(struct.pack('>???',exists,active,complete))
            if exists:
                pose=frame['component_pose'];values=pose['translation_cm']+pose['scale']+pose['quaternion_xyzw']
                if len(values)!=10 or any(not math.isfinite(v) for v in values):
                    raise ValueError('RECORDED_OWNER_SOURCE_POSE_INVALID')
                owned.extend(struct.pack('>10d',*values))
            elif active or not complete:raise ValueError('RECORDED_OWNER_MISSING_COMPONENT_STATE_INVALID')
        packet=bytes(owned);receipt.update(packet_format='SVRP0002',bytes=len(packet),
            packet_sha256=hashlib.sha256(packet).hexdigest())
        receipt['cache_to_source'],receipt['source_binding_origins']=captured_renderer_bindings(component)
        target=output/(identity+'.svrp');target.write_bytes(packet)
        poses=[{k:f[k] for k in ('step','world_time','component_exists','component_active',
                                 'component_complete','component_pose') if k in f} for f in frames]
        pose_path=output/(identity+'.poses.json');pose_path.write_text(json.dumps(poses,separators=(',',':'))+'\n')
        receipt.update(instance_id=identity,component_path=component['path'],
                       source_trace_sha256=audit['canonical_state_sha256'])
        (output/(identity+'.svrp.json')).write_text(json.dumps(receipt,indent=2)+'\n')
        result['components'].append(dict(instance_id=identity,name=component['name'],
            asset=component['system'],packet=str(target),packet_sha256=receipt['packet_sha256'],
            poses=str(pose_path),poses_sha256=hashlib.sha256(pose_path.read_bytes()).hexdigest(),
            tracks=receipt['tracks'],frame_dispositions=receipt['frame_dispositions'],
            local_emitters=[e.get('cache_emitter_name',e['emitter_name']) for e in component['emitters'] if e['local_space']],
            runtime_binding='REQUIRED_PER_COMPONENT;NO_IDENTITY_POSE_SUBSTITUTION'))
        (output/'owner_packet_manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def pack_catalog(index_path,capture_roots,schema,output):
    """Prepare independent existing recordings through the SAME SVRP contract.
    No guessed headers/poses, simulation or effect-specific lowering. A failed
    root remains in the manifest while unrelated roots continue. Cached packets
    require unchanged source metadata, compressed trace and field schema.
    """
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    manifest_path=output/'catalog_packet_manifest.json'
    index=json.loads(Path(index_path).read_text())
    schema_hash=hashlib.sha256(json.dumps(schema,sort_keys=True).encode()).hexdigest()
    result=dict(schema='solum.recorded-catalog-packets/v1',source_index=str(index_path),
        source_index_sha256=hashlib.sha256(Path(index_path).read_bytes()).hexdigest(),
        prepared=0,reused=0,rows=[],errors=[],pending=[],
        scope='RETAINED_RECORDED_PLAYBACK_NOT_AUTONOMOUS_NIAGARA_OR_VISUAL_PARITY')
    for root in index['roots']:
        folder=root.get('folder');asset=root.get('asset_path')
        try:
            if not isinstance(folder,str) or not re.fullmatch('[0-9a-f]{32}',folder):
                raise ValueError('RECORDED_CATALOG_FOLDER_INVALID')
            if root.get('status')=='FAILED':
                result['pending'].append(dict(asset=asset,reason='SOURCE_RECORDING_FAILED'));continue
            candidates=[]
            for base in capture_roots:
                directory=Path(base)/folder;header=directory/'capture.json'
                if not header.exists():continue
                if header.stat().st_size>16*1024*1024:raise ValueError('RECORDED_METADATA_SIZE_BOUND')
                metadata=json.loads(header.read_text())
                if metadata.get('system')!=asset or not metadata.get('emitters'):continue
                trace=directory/'frames.jsonl.gz'
                if trace.exists():candidates.append((header,trace,metadata))
            if not candidates:
                result['pending'].append(dict(asset=asset,reason='LOCAL_IDENTITY_HEADER_AND_TRACE_REQUIRED'));continue
            identities={m.get('canonical_state_sha256') for _,_,m in candidates}
            if len(identities)!=1 or None in identities:raise ValueError('RECORDED_CATALOG_TRACE_AMBIGUOUS')
            header,trace,metadata=candidates[0]
            inputs=dict(metadata=hashlib.sha256(header.read_bytes()).hexdigest(),
                compressed_trace=hashlib.sha256(trace.read_bytes()).hexdigest(),field_schema=schema_hash)
            target=output/(folder+'.svrp');receipt_path=output/(folder+'.svrp.json')
            if target.exists() and receipt_path.exists():
                receipt=json.loads(receipt_path.read_text())
                if (receipt.get('catalog_inputs')==inputs and receipt.get('system')==asset
                        and receipt.get('packet_sha256')==hashlib.sha256(target.read_bytes()).hexdigest()):
                    result['reused']+=1
                    result['rows'].append(dict(asset=asset,packet=str(target),receipt=str(receipt_path),status='VERIFIED_REUSE'))
                    manifest_path.write_text(json.dumps(result,indent=2)+'\n');continue
                raise ValueError('RECORDED_CATALOG_EXISTING_PACKET_DIFFERENT')
            # Validate the saved authority hash BEFORE publication. One bounded
            # source row at a time; pack_frames separately bounds retained data.
            def frames():
                digest=hashlib.sha256()
                with gzip.open(trace,'rb') as stream:
                    while True:
                        line=stream.readline(8*1024*1024+1)
                        if not line:break
                        if len(line)>8*1024*1024:raise ValueError('RECORDED_FRAME_SIZE_BOUND')
                        digest.update(line);yield json.loads(line)
                if digest.hexdigest()!=metadata['canonical_state_sha256']:
                    raise ValueError('RECORDED_TRACE_SOURCE_HASH_MISMATCH')
            packet,receipt=pack_frames(frames(),metadata,schema)
            receipt['cache_to_source'],receipt['source_binding_origins']=captured_renderer_bindings(metadata)
            receipt.update(catalog_inputs=inputs,source_metadata=str(header),source_trace=str(trace))
            if shutil.disk_usage(output).free-len(packet)<256*1024*1024:
                raise ValueError('RECORDED_STORAGE_FLOOR')
            target.write_bytes(packet);receipt_path.write_text(json.dumps(receipt,indent=2)+'\n')
            result['prepared']+=1
            result['rows'].append(dict(asset=asset,packet=str(target),receipt=str(receipt_path),status='PACKED_NOT_RENDERED'))
        except (OSError,ValueError,KeyError,TypeError) as error:
            result['errors'].append(dict(OWNER='RecordedCatalogPacker',REASON_CODE='RECORDED_ROOT_REJECT',
                INPUT_STATE=asset,EXPECTED='source-bound lossless supported-field packet',ACTUAL=str(error),
                ACTION_TAKEN='quarantine root; continue siblings'))
        manifest_path.write_text(json.dumps(result,indent=2)+'\n')
    result['status']='PARTIAL' if result['errors'] or result['pending'] else 'PACKED_NOT_RENDERED'
    manifest_path.write_text(json.dumps(result,indent=2)+'\n');return result


def main():
    p=argparse.ArgumentParser(); p.add_argument('--frames'); p.add_argument('--metadata')
    p.add_argument('--catalog-index',type=Path)
    p.add_argument('--capture-root',type=Path,action='append',default=[])
    p.add_argument('--owner-capture',type=Path)
    p.add_argument('--java', required=True); p.add_argument('--output', required=True); p.add_argument('--legacy-layout')
    p.add_argument('--namespace-bindings', help='Retained authoritative emitter handle/name join')
    a=p.parse_args()
    if a.catalog_index:
        result=pack_catalog(a.catalog_index,a.capture_root,field_schema(Path(a.java).read_text()),Path(a.output))
        print(json.dumps(dict(status=result['status'],prepared=result['prepared'],reused=result['reused'],
            errors=result['errors'],pending=len(result['pending']))));return
    if a.owner_capture:
        print(json.dumps(pack_owner(a.owner_capture,field_schema(Path(a.java).read_text()),Path(a.output))))
        return
    if not a.frames or not a.metadata:p.error('provide --owner-capture or --frames and --metadata')
    opener=gzip.open if a.frames.endswith('.gz') else open
    metadata=json.loads(Path(a.metadata).read_text())
    with opener(a.frames, 'rt') as stream:
        packet, receipt=pack_frames((json.loads(line) for line in stream), metadata,
            field_schema(Path(a.java).read_text()), a.legacy_layout)
    if a.namespace_bindings:
        receipt['cache_to_source']=source_bindings(metadata,json.loads(Path(a.namespace_bindings).read_text()))
        receipt['namespace_binding_sha256']=hashlib.sha256(Path(a.namespace_bindings).read_bytes()).hexdigest()
    # Generated binary/evidence, not source editing.
    Path(a.output).write_bytes(packet)
    Path(a.output+'.json').write_text(json.dumps(receipt, indent=2)+'\n')
    print(json.dumps(receipt))


if __name__ == '__main__': main()
