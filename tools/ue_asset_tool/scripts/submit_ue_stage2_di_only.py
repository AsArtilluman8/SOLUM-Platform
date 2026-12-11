#!/usr/bin/env python3
"""Isolate all50 compiled DI defaults after the independent material probe crashed.

Reuses the accepted Editor/input/cache path; never compiles material shader maps.
"""
import hashlib
import json
import urllib.error
import urllib.request

import submit_ue_stage2_final_acquisition_v2 as prior


TITLE = 'SOLUM VFX50 Stage2 DI owner v1'
SLUG = 'illuman8/solum-vfx50-stage2-di-owner-v1'
TARGETS = {'materials': [], 'vector_fields': []}


def bundle():
    start = prior.EDITOR.index("for path in TARGETS['materials']:")
    end = prior.EDITOR.index("for item in manifest['roots']:", start)
    editor = prior.EDITOR[:start] + prior.EDITOR[end:]
    before = 'counts=dict(targets=179,systems=0,materials=0,inherited=0,cooked=0,shader_maps=0)'
    assert editor.count(before) == 1
    editor = editor.replace(before, before.replace('targets=179', 'targets=50'))
    editor = editor.replace('SOLUM_UE51_STAGE2_FINAL_ACQUISITION_V2', 'SOLUM_UE51_STAGE2_DI_ONLY_V1')
    editor = editor.replace('SM5 cook resource IDs and compiled default DI objects; not full material HLSL, final host overrides, or runtime parity',
                            'Compiled default DI objects only; no material shader compilation, host overrides, or runtime parity')
    old_editor, old_targets = prior.EDITOR, prior.previous.selected_targets
    try:
        prior.EDITOR = editor
        prior.previous.selected_targets = lambda: TARGETS
        source, receipt = prior.bundle()
    finally:
        prior.EDITOR = old_editor
        prior.previous.selected_targets = old_targets
    check = "if index['counts']['targets'] != 179:"
    assert source.count(check) == 1
    source = source.replace(check, "if index['counts']['targets'] != 50:")
    compile(source, 'ue_stage2_di_only_v1', 'exec')
    receipt['schema'] = 'SOLUM_STAGE2_DI_ONLY_V1_SUBMISSION'
    receipt['source_sha256'] = hashlib.sha256(source.encode()).hexdigest()
    receipt['target_sha256'] = hashlib.sha256(json.dumps(TARGETS, sort_keys=True).encode()).hexdigest()
    receipt['scope'] = {'systems': 50, 'materials': 0, 'graphs_reexported': 0}
    receipt['approval'] = 'USER_20260928_STAGE2_CONTINUATION_DI_ISOLATION_AFTER_MATERIAL_CRASH'
    return source, receipt


def main():
    source, receipt = bundle()
    if receipt['original_export_sha256'] != 'ba47fc0bdb66b92a4f6e9d61f4996bec7334c392278c8bebca7d916d6861f613':
        raise ValueError('ORIGINAL_EXPORT_IDENTITY_CHANGED')
    body = dict(slug=SLUG, newTitle=TITLE, text=source, language='python', kernelType='script',
                isPrivate=True, enableInternet=False, enableGpu=False,
                datasetDataSources=['illuman8/solum-ue511-editor-chunks-private',
                                    'illuman8/solum-vfx50-native-inputs-20260927',
                                    'illuman8/solum-vfx50-map-supplement-20260927'],
                kernelDataSources=['illuman8/solum-vfx50-native-export-repair/1'])
    request = urllib.request.Request('https://www.kaggle.com/api/v1/kernels/push',
                                     data=json.dumps(body).encode(), method='POST',
                                     headers={'Authorization': 'Bearer ' + prior.TOKEN.read_text().strip(),
                                              'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        print(json.dumps({'submission_http_status': error.code,
                          'submission_error': error.read(512).decode('utf-8', 'replace')}))
        raise SystemExit(2) from None
    safe = {key: result.get(key) for key in ('versionNumber', 'error', 'errorMessage', 'ref') if key in result}
    receipt['remote'] = safe
    (prior.RUNTIME / 'ue_stage2_di_only_v1_submission_receipt.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps({'response': safe, 'scope': receipt['scope']}))
    if not result.get('versionNumber') or result.get('error'):
        raise SystemExit(2)


if __name__ == '__main__':
    main()
