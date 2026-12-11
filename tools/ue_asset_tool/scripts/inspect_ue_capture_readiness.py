"""Retained original readiness failures: bounded logs, no Editor rerun."""
import concurrent.futures
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request

import submit_ue_stage2_material_field as prior
from collect_ue_runtime_capture import list_outputs

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--index',type=Path,default=prior.RUNTIME/'ue_runtime_capture_v3_result/runtime_capture_index.json')
    parser.add_argument('--destination',type=Path,default=prior.RUNTIME/'ue_runtime_readiness_v3')
    args=parser.parse_args()
    source=args.index
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() not in ('f4e172c4ec329207ed1330ef4eab6c1aa88ba23b75512a9f1822d21e6ea08862','4acb9c4eb736593ea37dbeafe53213fe64a3e8414c5e49699de849ff4d93c163'):
        raise ValueError('NOT_VERIFIED_ORIGINAL_CAPTURE_INDEX')
    roots = [row for row in json.loads(raw)['roots']
             if row['status'] in ('CAPTURE_INITIALIZATION_FAILED','FAILED')]
    headers = {'Authorization': 'Bearer ' + prior.TOKEN.read_text().strip()}
    files = {item['fileName']: item for item in
             list_outputs('solum-vfx50-original-runtime-capture', headers)['files']}
    output=args.destination
    output.mkdir(exist_ok=True)
    def inspect(row):
        name = 'runtime_capture/' + row['folder'] + '/editor.log'
        result = dict(asset=row['asset_path'], folder=row['folder'], original=row.get('initialization'),
                      classification='UNKNOWN_EXACT_SCRIPT_REJECT')
        if name not in files:
            return dict(result, reason='ORIGINAL_EDITOR_LOG_UNAVAILABLE')
        with urllib.request.urlopen(files[name]['url'], timeout=60) as response:
            data = response.read(8 * 1024**2 + 1)
        if len(data) > 8 * 1024**2:
            return dict(result, reason='BOUNDED_LOG_LIMIT')
        result['log_sha256'] = hashlib.sha256(data).hexdigest()
        result['log_bytes'] = len(data)
        terms = ('isreadytorun', 'compil', 'shader', 'niagara', 'error:', 'warning:', 'failed')
        lines = [line[:1200] for line in data.decode(errors='replace').splitlines()
                 if any(term in line.lower() for term in terms) and 'http' not in line.lower()]
        result['relevant_lines'] = lines[-100:]
        result['causal_lines']=[line[:1500] for line in data.decode(errors='replace').splitlines()
             if any(term in line.lower() for term in ('assertion failed','fatal error','logcore: error','loglinux: error','unrealeditor-solumniagara','unrealeditor-niagara','signal 11','sigsegv'))
             and not any(term in line.lower() for term in ('http','userid','loginid'))][-80:]
        (output / (row['folder'] + '.json')).write_text(json.dumps(result, indent=2))
        print(json.dumps(dict(folder=row['folder'], bytes=len(data), relevant=len(lines))), flush=True)
        return result
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(inspect, roots))
    (output / 'readiness_diagnostics.json').write_text(json.dumps(dict(roots=len(rows),
           source_index_sha256=hashlib.sha256(raw).hexdigest(), results=rows), indent=2))
