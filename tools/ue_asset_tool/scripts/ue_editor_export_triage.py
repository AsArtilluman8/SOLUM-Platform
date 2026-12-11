#!/usr/bin/env python3
"""Bounded read-only diagnosis of native export errors, one streaming archive pass."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile


def main():
    p = argparse.ArgumentParser()
    p.add_argument('directory')
    a = p.parse_args()
    directory = Path(a.directory)
    index = json.loads((directory / 'index.json').read_text(encoding='utf-8'))
    receipt = json.loads((directory / 'execution_receipt.json').read_text(encoding='utf-8'))
    archive_path = directory / 'ue_editor_all50_export.tar.gz'
    h = hashlib.sha256()
    with archive_path.open('rb') as f:
        for b in iter(lambda: f.read(4*1024*1024), b''): h.update(b)
    assert h.hexdigest() == receipt['output_files'][archive_path.name]['sha256'], 'ARCHIVE_HASH_MISMATCH'
    missing = [e['owner'] for e in index['errors'] if e['reason'] == 'LOAD_PACKAGE_FAILED']
    bad_graphs = [e['owner'] for e in index['errors'] if e['reason'] == 'LATEST_SOURCE_GRAPH_MISSING_OR_UNSUPPORTED']
    bad_paths = [x.rsplit('@', 1)[0] for x in bad_graphs]
    referencers = {m: [x for x, deps in index['dependency_edges'].items() if m in deps] for m in missing}
    wanted = {x for refs in referencers.values() for x in refs}
    wanted.update(x.split('.')[0] for x in bad_paths)
    log = (directory / 'UnrealEditor-Cmd.log').read_text(encoding='utf-8', errors='replace')
    warnings = sorted(set(re.findall(r'Content/(.+?)\.uasset: VerifyImport:.*', log)))
    wanted.update('/Game/' + x for x in warnings)
    wanted.update('/Game/Barbar/Blueprints/CameraEffects/' + n for n in
                  re.findall(r'with outer (BP_CameraShake_\w+)_C', log))
    wanted_files = {row['file']: name for name, row in index['packages'].items()
                    if name in wanted and row.get('file')}
    system_files = {r['file']: r['asset_path'] for r in index['roots']}
    result = dict(archive_sha256=h.hexdigest(), missing_package_referencers=referencers,
                  warning_packages=warnings, missing_graph_selected_stages=[], missing_graph_function_calls=[],
                  packages={}, systems={}, property_references=[])
    with tarfile.open(archive_path, 'r|gz') as tar:
        for member in tar:
            name = member.name.removeprefix('export/')
            if not member.isfile(): continue
            if name in system_files:
                d = json.load(tar.extractfile(member))
                stages = [dict(script=s, owner='SYSTEM') for s in d['system_scripts']]
                for e in d['emitters']:
                    stages.extend(dict(script=s, owner=e['instance'], enabled=e['enabled']) for s in e.get('scripts', []))
                hits = [s for s in stages if s['script']['path'] in bad_paths]
                result['missing_graph_selected_stages'].extend(hits)
                if system_files[name].split('.')[0] in wanted:
                    result['systems'][system_files[name]] = [dict(name=e['name'], instance=e['instance'],
                        version=e['selected_version'], enabled=e['enabled'],
                        scripts=[s['path'] for s in e.get('scripts', [])]) for e in d['emitters']]
            elif name in wanted_files:
                d = json.load(tar.extractfile(member))
                result['packages'][wanted_files[name]] = dict(file=name,
                    objects=[dict(path=o['path'], type=o['class']) for o in d.get('objects', [])
                             if any(x in o['path'] for x in ('CameraShake','Ring01'))],
                    scripts=[s['path'] for s in d.get('scripts', []) if s['path'] in bad_paths])
                for o in d.get('objects', []):
                    for prop in o.get('properties', []):
                        value = prop.get('value_ue_text', '')
                        for needle in missing:
                            match = re.search(re.escape(needle) + r'(?=[.\"\x27\s),]|$)', value)
                            if match:
                                pos = match.start()
                                result['property_references'].append(dict(package=wanted_files[name],
                                    object=o['path'], property=prop['name'], property_type=prop['type'],
                                    target=needle, total_chars=len(value), snippet=value[max(0,pos-220):pos+len(needle)+220]))
            elif name.startswith('graphs/') and name.endswith('.json'):
                raw = tar.extractfile(member).read()
                if any(x.encode() in raw for x in bad_paths):
                    d = json.loads(raw)
                    for dep in d.get('function_dependencies', []):
                        if dep.get('script_path') in bad_paths:
                            result['missing_graph_function_calls'].append(dict(graph_file=name, dependency=dep))
    output = directory / 'extraction_triage.json'
    with output.open('w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(output=str(output), missing_graph_selected_stages=len(result['missing_graph_selected_stages']),
        missing_graph_function_calls=len(result['missing_graph_function_calls']), properties=result['property_references']), ensure_ascii=False))


if __name__ == '__main__':
    main()
