"""Source-state decode and layer inventory, NOT visual/behavior parity."""
import base64
import struct


def decode_attribute(attribute, count, layout):
    if layout not in ('PARTICLE_AOS_V2', 'UE51_COMPONENT_SOA_V1'):
        raise ValueError('ATTRIBUTE_LAYOUT_UNAVAILABLE')
    if not isinstance(count, int) or count < 0:
        raise ValueError('PARTICLE_COUNT_INVALID')
    result = {}
    for kind, field, width, fmt in (
        ('float', 'float32_le_aos_base64', 'float_components', 'f'),
        ('half', 'float16_le_aos_base64', 'half_components', 'e'),
        ('int', 'int32_le_aos_base64', 'int_components', 'i')):
        components = attribute[width]
        if not isinstance(components, int) or components < 0 or components > 256:
            raise ValueError('ATTRIBUTE_COMPONENT_COUNT_INVALID')
        raw = base64.b64decode(attribute[field], validate=True)
        if len(raw) != count * components * struct.calcsize(fmt):
            raise ValueError('ATTRIBUTE_SHAPE_INVALID')
        values = [item[0] for item in struct.iter_unpack('<'+fmt, raw)]
        if layout == 'UE51_COMPONENT_SOA_V1':
            values = [values[c*count+p] for p in range(count) for c in range(components)]
        result[kind] = values
    return result


def recover_completed_empty_tail(native, audit, tail, accepted_frames):
    """Derived trace classification; never rewrite original native validity."""
    n = native.get('frames_written', 0)
    proven = (native.get('status') == 'CAPTURE_INCOMPLETE' and
        native.get('completed_before_horizon') is True and native.get('cache_valid') is False and
        native.get('failures') == [] and n > 0 and n % 30 == 0 and
        native.get('native_cache_chunks') == n // 30 and accepted_frames == n and
        audit.get('frames') == n + 1 and audit.get('rejected_frames') == 1 and
        audit.get('typed_issues') == [] and audit.get('layouts') == ['PARTICLE_AOS_V2'] and
        tail.get('cache_frame_accepted') is False and tail.get('component_complete') is True)
    return dict(status='STATE_RECOVERED_EMPTY_TAIL_METADATA_BUG' if proven else 'RECOVERY_NOT_PROVEN',
        original_native_cache_valid=native.get('cache_valid'),
        reason='SAVED_CHUNKS_AND_COMPLETE_TRACE_PRECEDE_EMPTY_FINAL_CACHE' if proven else 'EMPTY_TAIL_PRECONDITIONS_NOT_MET',
        native_final_chunk_valid=False if proven else 'UNKNOWN', visual_parity='NOT_TESTED',
        data_interface_parity='NOT_CERTIFIED_BY_TRACE_RECOVERY')


def audit_frames(frames, metadata, legacy_layout=None):
    """Legacy layout must come from verified capture source, never a guessed label."""
    expected = {}
    issues = []
    for emitter in metadata:
        name = emitter.get('cache_emitter_name', emitter['emitter_name'])
        if name in expected:
            issues.append('AMBIGUOUS_EMITTER_METADATA:'+name)
        expected[name] = emitter
    seen = {}; last_step = -1; frame_count = 0; rejected = 0; layouts = set()
    for frame in frames:
        frame_count += 1
        step = frame['step']
        if step <= last_step:
            if len(issues) < 64: issues.append('NONMONOTONIC_FRAME_STEP')
        last_step = step
        if not frame.get('cache_frame_accepted'):
            rejected += 1
        layout = frame.get('attribute_layout', legacy_layout)
        layouts.add(str(layout))
        for emitter in frame.get('emitters', []):
            if emitter['emitter_index'] < 0: continue
            name = emitter['emitter_name']; count = emitter['instances']
            row = seen.setdefault(name, dict(frames=0, peak_instances=0, attributes=set(), duplicate_id_frames=0))
            row['frames'] += 1; row['peak_instances'] = max(row['peak_instances'], count)
            for attribute in emitter.get('attributes', []):
                row['attributes'].add(attribute['name'])
                try:
                    data = decode_attribute(attribute, count, layout)
                    if attribute['name'].split('.')[-1] in ('ID', 'UniqueID') and attribute['int_components']:
                        width = attribute['int_components']; values = data['int']
                        ids = [tuple(values[i:i+width]) for i in range(0, len(values), width)]
                        if len(set(ids)) != len(ids): row['duplicate_id_frames'] += 1
                except (ValueError, KeyError, TypeError) as error:
                    if len(issues) < 64: issues.append(name+':'+attribute['name']+':'+str(error))
    layers = []
    for name, meta in expected.items():
        actual = seen.get(name)
        layers.append(dict(emitter=name, sim_target=meta.get('sim_target', 'UNAVAILABLE'),
            renderer_classes=[r.get('class') for r in meta.get('renderers', [])],
            state='EMITTER_NOT_CAPTURED' if actual is None else 'PARTICLES_OBSERVED' if actual['peak_instances'] else 'NO_PARTICLES_OBSERVED',
            peak_instances=actual['peak_instances'] if actual else 0,
            duplicate_id_frames=actual['duplicate_id_frames'] if actual else 0,
            attributes=sorted(actual['attributes']) if actual else []))
    return dict(schema='SOLUM_UE_CAPTURE_LAYER_AUDIT_V1', frames=frame_count, rejected_frames=rejected,
        layouts=sorted(layouts), expected_emitters=len(expected), layers=layers,
        unexpected_emitters=sorted(set(seen)-set(expected)), typed_issues=issues,
        inventory_status='EXPECTED_LAYERS_UNAVAILABLE' if not expected else 'INVENTORY_RECORDED_NOT_PARITY',
        visual_completeness='NOT_PROVEN', renderer_material_bindings='NOT_YET_COMPARED',
        temporal_identity='NOT_CERTIFIED_BY_UNIQUE_IDS_ALONE',
        context='ISOLATED_FIXTURE_NOT_AUTHOR_WORLD_OR_EVENT_CHOREOGRAPHY')
