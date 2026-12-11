#!/usr/bin/env python3
"""Index fresh Editor PersistentGuid pins by graph without unpacking the archive.

This is source-evidence plumbing only. It does not select Niagara branches or
change SOLUM execution. The GUID-agnostic graph shape must match the saved
Editor graph before any pin can be joined to it.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import tarfile


ZERO_GUID = '0' * 32


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for part in iter(lambda: source.read(4 * 1024 * 1024), b''):
            digest.update(part)
    return digest.hexdigest()


def shape_digest(graph: dict) -> str:
    nodes = []
    for node in sorted(graph['nodes'], key=lambda item: item['index']):
        pins = [(pin['key'], pin.get('name'), pin.get('direction'), pin.get('default_value'),
                 tuple(pin.get('linked_pin_keys') or ())) for pin in node['pins']]
        nodes.append((node['index'], node.get('class', node.get('class_name')), pins))
    payload = json.dumps(nodes, ensure_ascii=False, separators=(',', ':')).encode()
    return hashlib.sha256(payload).hexdigest()


def build_map(archive: Path, analysis: dict, out: Path) -> dict:
    expected = analysis['counters']['graphs.seen']
    if analysis['counters']['graphs.guid_agnostic_shape_match'] != expected:
        raise ValueError('CURRENT_GRAPH_SHAPE_NOT_ALL_MATCHED')
    records = out / 'current_pin_map.jsonl'
    index_file = out / 'current_pin_map_index.json'
    pending = out / 'current_pin_map.jsonl.pending'
    index = {}
    nonzero = 0
    with pending.open('wb') as sink, tarfile.open(archive, 'r|gz') as source:
        for member in source:
            if not member.name.endswith('/selected_graph_pins.jsonl.gz'):
                continue
            with gzip.GzipFile(fileobj=source.extractfile(member)) as inner:
                for line in inner:
                    graph = json.loads(line)
                    key = graph['graph_key']
                    if key in index:
                        raise ValueError('DUPLICATE_GRAPH_KEY:' + key)
                    pins = {pin['key']: pin['persistent_guid'] for node in graph['nodes']
                            for pin in node['pins'] if pin.get('persistent_guid') not in (None, '', ZERO_GUID)}
                    nonzero += len(pins)
                    record = {'graph_key': key, 'shape_sha256': shape_digest(graph), 'pins': pins}
                    encoded = json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode() + b'\n'
                    offset = sink.tell()
                    sink.write(encoded)
                    index[key] = [offset, len(encoded)]
            break
    if len(index) != expected:
        raise ValueError('CURRENT_PIN_MAP_GRAPH_COUNT_MISMATCH')
    digest = hash_file(pending)
    marker = {'schema': 1, 'source_archive_sha256': hash_file(archive),
              'map_sha256': digest, 'graphs': index, 'persistent_nonzero': nonzero,
              'shape_contract': 'index/class/key/name/direction/default/linked_pin_keys; no GUID inference'}
    marker_pending = index_file.with_suffix('.json.pending')
    marker_pending.write_text(json.dumps(marker, ensure_ascii=False, separators=(',', ':')) + '\n')
    pending.replace(records)
    marker_pending.replace(index_file)
    return {'graphs': len(index), 'persistent_nonzero': nonzero, 'map_bytes': records.stat().st_size,
            'map_sha256': digest}


def load_graph_pin_map(index: dict, source, key: str, graph: dict) -> dict:
    offset, length = index['graphs'][key]
    source.seek(offset)
    record = json.loads(source.read(length))
    if record['graph_key'] != key or record['shape_sha256'] != shape_digest(graph):
        raise ValueError('CURRENT_PIN_MAP_SHAPE_OR_IDENTITY_MISMATCH:' + key)
    return record['pins']


def main() -> None:
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--supplement-dir', required=True, type=Path)
    args = parser.parse_args()
    archive = args.supplement_dir / 'stage2_supplement.tar.gz'
    analysis = json.loads((args.supplement_dir / 'analysis.json').read_text())
    receipt = json.loads((args.supplement_dir / 'stage2_execution_receipt.json').read_text())
    if hash_file(archive) != receipt['output_files'][archive.name]['sha256']:
        raise ValueError('CURRENT_PIN_MAP_SOURCE_HASH_MISMATCH')
    print(json.dumps(build_map(archive, analysis, args.supplement_dir), sort_keys=True))


if __name__ == '__main__':
    main()
