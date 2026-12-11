#!/usr/bin/env python3
"""Host integration evidence for the actual existing asset owners, not a mock importer."""
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / '_work/ui_qt_probe/asset_bridge'
JAR = Path('/data/data/com.termux/files/home/android-sdk/platforms/android-36/android.jar')

def main():
    checks = []
    def check(name, passed):
        checks.append({'name': name, 'pass': bool(passed)})
        print(('PASS ' if passed else 'FAIL ') + name, flush=True)
    with tempfile.TemporaryDirectory(prefix='bridge-proof-', dir=OUTPUT) as raw:
        work = Path(raw)
        sources = work / 'source'
        sources.mkdir()
        sample = sources / 'sample.png'
        sample.write_bytes(b'\x89PNG\r\n\x1a\nasset import ownership fixture')
        def call(operation, *args, project='demo'):
            result = subprocess.run(['java', '-cp', str(OUTPUT)+':'+str(JAR),
                'HostAssetBridge', str(work/'projects'), project, str(sources), operation, *args],
                capture_output=True, text=True, timeout=20)
            data = json.loads(result.stdout)
            return result.returncode, data
        code, initial = call('query')
        check('owner_empty_registry', code == 0 and initial['items'] == [] and initial['generation'] == 0)
        check('owner_category_metadata', len(initial['folders']) == 8 and initial['folders'][0] == {'type':'MODEL','folder':'/Model'})
        code, imported = call('import', 'sample.png')
        asset_id = imported['assetId']
        check('owner_real_import', code == 0 and imported['accepted'] and imported['changed'] and len(imported['items']) == 1 and bool(asset_id))
        code, reopened = call('query')
        check('owner_reopen_stable_id', code == 0 and reopened['items'][0]['assetId'] == asset_id and reopened['items'][0]['validation'] == 'VALID')
        code, renamed = call('rename', asset_id, 'Искры "тест"')
        check('owner_rename_unicode', code == 0 and renamed['accepted'] and renamed['items'][0]['name'] == 'Искры "тест"' and renamed['items'][0]['assetId'] == asset_id)
        code, repeated = call('import', 'sample.png')
        check('owner_reimport_no_duplicate', code == 0 and repeated['accepted'] and repeated['assetId'] == asset_id and len(repeated['items']) == 1)
        def query(search='', folder='/All', kind='', validation='', collection='', members='', hashes=False):
            return call('query', '--query', search, folder, kind, validation, 'TYPE_THEN_NAME', collection, members, str(hashes).lower())
        code, searched = query(search='SaMPLe')
        check('owner_canonical_search', code == 0 and len(searched['items']) == 1)
        code, filtered = query(kind='MODEL')
        check('owner_type_filter_not_deletion', code == 0 and filtered['items'] == [] and filtered['total'] == 1)
        code, folder_filtered = query(folder='/Texture', kind='TEXTURE')
        check('owner_virtual_folder_query', code == 0 and len(folder_filtered['items']) == 1)
        code, empty_collection = query(collection='ui-proof')
        check('owner_empty_collection_not_all', code == 0 and empty_collection['items'] == [] and empty_collection['total'] == 1)
        code, grouped = query(collection='ui-proof', members=asset_id)
        check('owner_collection_before_limit', code == 0 and len(grouped['items']) == 1 and grouped['items'][0]['assetId'] == asset_id)
        check('owner_details_not_guessed', grouped['items'][0]['bytes'] == len(sample.read_bytes()) and grouped['items'][0]['license'] == 'UNAVAILABLE' and grouped['items'][0]['usageKnowledge'] == 'UNAVAILABLE_PROJECT_METADATA')
        code, rejected = call('import', '../outside.png')
        check('owner_source_escape_rejected', code != 0 and not rejected['accepted'])
        code, bad_project = call('query', project='../escape')
        check('owner_project_escape_rejected', code != 0 and not bad_project['accepted'])
        # Only disposable fixture payload: deliberately break it to prove owner validation.
        payloads = list((work/'projects/demo/assets/by-id').rglob('*.png'))
        check('owner_payload_matches_source', len(payloads) == 1 and payloads[0].read_bytes() == sample.read_bytes())
        if payloads:
            original = payloads[0].read_bytes()
            payloads[0].write_bytes(bytes([original[0] ^ 1])+original[1:])
            code, fast = query()
            check('owner_size_only_not_full_integrity', code == 0 and fast['items'][0]['validation'] == 'VALID' and not fast['hashesVerified'])
            code, full = query(validation='DERIVED_HASH_MISMATCH', hashes=True)
            check('owner_full_hash_detects_equal_size_change', code == 0 and full['hashesVerified'] and full['items'][0]['validation'] == 'DERIVED_HASH_MISMATCH')
            payloads[0].unlink()
        code, broken = call('query')
        check('owner_missing_payload_visible', code == 0 and broken['items'][0]['validation'] == 'DERIVED_MISSING')
        check('owner_not_claiming_full_hash_scan', broken.get('hashesVerified') is False)
    failed = sum(not entry['pass'] for entry in checks)
    (OUTPUT/'test_receipt.json').write_text(json.dumps({
        'owner': 'UI_HOST_ASSET_BRIDGE_PROOF', 'production_connected': False,
        'backend': 'actual_SolumAssetRegistryV1_and_SolumContentBrowserV1_on_host_JVM',
        'checks': checks, 'failed': failed}, ensure_ascii=False, indent=2)+'\n')
    return int(bool(failed))

if __name__ == '__main__':
    raise SystemExit(main())
