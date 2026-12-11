#!/usr/bin/env python3
"""Join UE5.1.1 compiled event writes to the 50-effect native handler ledger.

This proves declared producer payload shape, not observed runtime event values.
"""
import hashlib
import json
from pathlib import Path
import re
import tarfile

LEDGER = Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json')
ARCHIVE = Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/editor_native_export_v1/stage2_supplement_v1/stage2_supplement.tar.gz')
WRITE_ID = re.compile(r'ID=\(Name="([^"]+)"\),Variables=\(')
VARIABLE = re.compile(r'Name="([^"]+)",TypeDefHandle=\(RegisteredTypeIndex=(\d+)\)')
SCRIPT_REF = re.compile(r"'\"([^\"]+)\"'")
READ_ID = re.compile(r'Name="([^"]+)"')


def balanced(raw, opening):
    if opening >= len(raw) or raw[opening] != '(':
        raise ValueError('EVENT_VARIABLES_NOT_PARENTHESIZED')
    depth = 0
    quoted = False
    for index in range(opening, len(raw)):
        ch = raw[index]
        if ch == '"' and (index == 0 or raw[index-1] != '\\'):
            quoted = not quoted
        if quoted:
            continue
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth == 0:
                return raw[opening+1:index]
    raise ValueError('EVENT_VARIABLES_UNBALANCED')


def writes(raw):
    rows = []
    for match in WRITE_ID.finditer(raw):
        payload = balanced(raw, match.end()-1)
        variables = [{'name': name, 'registered_type_index': int(index)}
                     for name, index in VARIABLE.findall(payload)]
        if payload and not variables:
            raise ValueError('EVENT_VARIABLES_NOT_PARSED:' + match.group(1))
        rows.append({'event': match.group(1), 'variables': variables})
    return rows


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4*1024*1024), b''):
            value.update(block)
    return value.hexdigest()


def build(ledger):
    if digest(ARCHIVE) != ledger['stage2_editor_supplement']['archive_sha256']:
        raise ValueError('STAGE2_EVENT_ARCHIVE_IDENTITY_MISMATCH')
    compiled = {}
    with tarfile.open(ARCHIVE, 'r|gz') as archive:
        for member in archive:
            if not member.isfile() or '/systems/' not in member.name:
                continue
            system = json.load(archive.extractfile(member))
            rows = []
            for stage in system['after']:
                vm = stage.get('vm_fields') or {}
                event_writes = writes(vm.get('WriteDataSets', ''))
                event_reads = READ_ID.findall(vm.get('ReadDataSets', ''))
                if event_writes or event_reads:
                    rows.append({'script': stage['path'], 'usage': stage['usage'],
                                 'version': stage['version'], 'source_synchronized': stage['source_synchronized'],
                                 'writes': event_writes, 'reads': event_reads})
            compiled[system['system_path']] = rows
    if len(compiled) != 50:
        raise ValueError('STAGE2_EVENT_ROOT_COUNT_MISMATCH')
    result = {}
    counters = {'handlers': 0, 'producer_schema_joined': 0, 'consumer_read_joined': 0,
                'consumer_read_missing': 0, 'producer_missing': 0, 'producer_schema_conflict': 0}
    for effect in ledger['effects']:
        root = effect['asset_path']
        stages = compiled[root]
        handlers = []
        for handler in effect['event_source_requirements']:
            counters['handlers'] += 1
            producer = handler.get('source')
            wanted = (handler.get('parameters') or {}).get('SourceEventName', '').strip('"')
            candidates = [(stage, row) for stage in stages if stage['script'].startswith(producer+'.')
                          for row in stage['writes'] if row['event'] == wanted]
            distinct = {json.dumps(row['variables'], sort_keys=True) for _, row in candidates}
            refs = SCRIPT_REF.findall((handler.get('parameters') or {}).get('Script', ''))
            consumer = [stage for stage in stages if stage['script'] in refs]
            if not candidates:
                status = 'PRODUCER_COMPILED_WRITE_NOT_FOUND'
                counters['producer_missing'] += 1
            elif len(distinct) != 1:
                status = 'PRODUCER_COMPILED_SCHEMA_CONFLICT'
                counters['producer_schema_conflict'] += 1
            else:
                status = 'PRODUCER_COMPILED_SCHEMA_JOINED'
                counters['producer_schema_joined'] += 1
            receiver = (handler.get('parameters') or {}).get('EventReceivers', '')
            read_ok = bool(consumer and any(name in receiver for stage in consumer for name in stage['reads']))
            counters['consumer_read_joined' if read_ok else 'consumer_read_missing'] += 1
            handlers.append({'producer': producer, 'consumer': handler.get('consumer'),
                             'source_event': wanted, 'status': status,
                             'producer_compiled_stages': sorted({stage['script'] for stage, _ in candidates}),
                             'producer_variables': candidates[0][1]['variables'] if len(distinct) == 1 else [],
                             'consumer_compiled_read_joined': read_ok,
                             'consumer_compiled_stages': [stage['script'] for stage in consumer],
                             'limit': 'Schema and source handler rules only; actual rows/values/timing need producer execution and external inputs'})
        result[root] = handlers
    if counters['handlers'] != 31:
        raise ValueError('STAGE2_EVENT_HANDLER_COUNT_CHANGED')
    return {'status': 'COMPILED_EVENT_PAYLOAD_JOIN_ANALYSIS', 'archive_sha256': digest(ARCHIVE),
            'ue_source_commit': 'bd14f12b6ec2153ef168a4ae958be8f68d3cd68b',
            'counts': counters, 'per_effect': result,
            'source_rule': 'NiagaraEmitterInstance.cpp:482-483,1338-1358,1926-1957,2149-2177',
            'limit': 'Compiled dataset schema is not runtime event history or full effect parity'}


def main():
    data = json.loads(LEDGER.read_text())
    result = build(data)
    data['stage2_event_payload_closure'] = result
    temp = LEDGER.with_suffix('.json.partial')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    temp.replace(LEDGER)
    print(json.dumps(result['counts'], sort_keys=True))


if __name__ == '__main__':
    main()
