"""One bounded private UE Editor supplement using cached inputs and native source."""

EDITOR_SCRIPT = r'''
import gzip
import hashlib
import json
import os
from pathlib import Path
import unreal

out = Path(os.environ['SOLUM_STAGE2_OUTPUT'])
out.mkdir(parents=True, exist_ok=True)
manifest = json.loads(Path(os.environ['SOLUM_UE_INPUT_MANIFEST']).read_text())
prior = json.loads(Path(os.environ['SOLUM_UE_PRIOR_INDEX']).read_text())
lib = unreal.SolumNiagaraTruthLibrary

if len(manifest['roots']) != 50 or len(prior['roots']) != 50:
    raise RuntimeError('STAGE2_INPUT_ROOT_COUNT_NOT_50')
if manifest['archive_sha256'] != prior['input_archive_sha256']:
    raise RuntimeError('STAGE2_PRIOR_INPUT_IDENTITY_MISMATCH')
if prior['engine_version'] != unreal.SystemLibrary.get_engine_version():
    raise RuntimeError('STAGE2_ENGINE_IDENTITY_MISMATCH')

errors = []
counts = dict(roots=0, graphs=0, blueprint_packages=0,
              scripts_before=0, scripts_after=0, source_sync_after=0,
              code_cpu_after=0, code_gpu_after=0, pin_records=0,
              enum_pin_records=0)

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()[:32]

def save_json(relative, value):
    target = out / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + '.partial')
    temp.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    temp.replace(target)

for row in manifest['roots']:
    path = row['asset_path']
    try:
        system = unreal.load_object(None, path)
        result = json.loads(lib.export_stage2_system(system))
        if result.get('status') != 'OBSERVED':
            errors.append(dict(owner=path, reason='SYSTEM_COMPILATION_NOT_OBSERVED', actual=result.get('status')))
        else:
            counts['roots'] += 1
            counts['scripts_before'] += len(result['before'])
            counts['scripts_after'] += len(result['after'])
            for script in result['after']:
                counts['source_sync_after'] += bool(script.get('source_synchronized'))
                vm = script.get('vm_fields', {})
                counts['code_cpu_after'] += bool(vm.get('LastHlslTranslation'))
                counts['code_gpu_after'] += bool(vm.get('LastHlslTranslationGPU'))
        save_json('systems/' + digest(path) + '.json', result)
    except Exception as exc:
        errors.append(dict(owner=path, reason='SYSTEM_SUPPLEMENT_EXCEPTION', type=type(exc).__name__, detail=str(exc)[:240]))
    print('SOLUM_STAGE2_SYSTEM ' + str(counts['roots']) + '/50 ' + path, flush=True)

# Revisit only the selected dependency graph keys; the native function still
# reads the graph but this output retains only identity/default/enum evidence.
with gzip.open(out / 'selected_graph_pins.jsonl.gz', 'wt', encoding='utf-8') as stream:
    for key, row in sorted(prior['graphs'].items()):
        if row.get('status') != 'EXPORTED':
            continue
        path, version = key.rsplit('@', 1)
        try:
            script = unreal.load_object(None, path)
            graph = json.loads(lib.export_script_graph(script, version))
            if graph.get('status') != 'OK':
                errors.append(dict(owner=key, reason='GRAPH_PIN_EXPORT_NOT_OK', actual=graph.get('reason', graph.get('status'))))
                continue
            nodes = []
            for node in graph['nodes']:
                pins = []
                for index, pin in enumerate(node.get('pins', [])):
                    item = {name: pin.get(name) for name in (
                        'key', 'guid', 'persistent_guid', 'name', 'direction',
                        'default_value', 'default_object_path', 'linked_pin_keys',
                        'enum_path', 'enum_entries') if name in pin}
                    item['index'] = index
                    pins.append(item)
                    counts['pin_records'] += 1
                    counts['enum_pin_records'] += bool(pin.get('enum_entries'))
                item = dict(index=node['index'], guid=node['guid'],
                            class_name=node['class'], pins=pins)
                if node['class'] in ('NiagaraNodeParameterMapGet', 'NiagaraNodeStaticSwitch',
                                     'NiagaraNodeUsageSelector'):
                    item['selected_native_properties'] = node.get('native_properties')
                nodes.append(item)
            record = dict(graph_key=key, graph_change_id=graph.get('graph_change_id'),
                          resolved_version=graph.get('resolved_version'), nodes=nodes)
            stream.write(json.dumps(record, ensure_ascii=False, separators=(',', ':')) + '\n')
            counts['graphs'] += 1
        except Exception as exc:
            errors.append(dict(owner=key, reason='GRAPH_PIN_EXCEPTION', type=type(exc).__name__, detail=str(exc)[:240]))
        if counts['graphs'] and counts['graphs'] % 300 == 0:
            print('SOLUM_STAGE2_GRAPH_PINS ' + str(counts['graphs']), flush=True)

# Blueprint packages only: old raw export has nodes, but pin links and exact
# control/default identity need their current native PersistentGuid receipt.
for package, row in sorted(prior['packages'].items()):
    if row.get('status') != 'EXPORTED':
        continue
    if not ('/Blueprint' in package or package.endswith('OverView_DemoScene') or package.endswith('OverView_DemoScene_Portal')):
        continue
    try:
        result = json.loads(lib.export_package(package))
        if result.get('status') != 'EXPORTED':
            errors.append(dict(owner=package, reason='BLUEPRINT_PACKAGE_NOT_EXPORTED', actual=result.get('status')))
            continue
        nodes = []
        for obj in result.get('objects', []):
            if obj.get('pins'):
                nodes.append(dict(path=obj.get('path'), class_name=obj.get('class'),
                                  pins=[{k: p.get(k) for k in (
                                      'guid', 'persistent_guid', 'name', 'direction',
                                      'default_value', 'default_object_path',
                                      'linked_owner_pin_guids', 'enum_path', 'enum_entries') if k in p}
                                        for p in obj['pins']]))
        save_json('blueprint_pins/' + digest(package) + '.json',
                  dict(package=package, nodes=nodes, native_object_count=len(result.get('objects', []))))
        counts['blueprint_packages'] += 1
    except Exception as exc:
        errors.append(dict(owner=package, reason='BLUEPRINT_PIN_EXCEPTION', type=type(exc).__name__, detail=str(exc)[:240]))

save_json('stage2_index.json', dict(
    schema='SOLUM_UE51_STAGE2_SUPPLEMENT_V1',
    engine_version=unreal.SystemLibrary.get_engine_version(),
    input_archive_sha256=manifest['archive_sha256'],
    prior_root_count=len(prior['roots']),
    prior_graph_count=len(prior['graphs']),
    original_assets_resaved=False,
    counts=counts, errors=errors,
    source_behavior_parity='NOT_TESTED_EDITOR_EVIDENCE_ONLY'))
print('SOLUM_STAGE2_COMPLETE ' + json.dumps(dict(counts=counts, errors=len(errors))), flush=True)
'''


def stage2_main():
    import tarfile
    import shutil
    import tempfile
    import hashlib
    import json
    import os
    from pathlib import Path

    input_manifest = json.loads((ASSET_ROOT / 'manifest.json').read_text())
    if len(input_manifest['roots']) != 50:
        raise RuntimeError('STAGE2_EXPECTED_50_INPUT_ROOTS')
    prior_candidates = list(Path('/kaggle/input').rglob('exporter_identity.json'))
    if len(prior_candidates) != 1:
        raise RuntimeError('STAGE2_EXPECTED_ONE_PRIOR_EXPORT')
    prior_root = prior_candidates[0].parent
    prior = json.loads((prior_root / 'index.json').read_text())
    if len(prior['roots']) != 50 or prior['input_archive_sha256'] != input_manifest['archive_sha256']:
        raise RuntimeError('STAGE2_PRIOR_ROOT_OR_INPUT_MISMATCH')
    cache_manifest = DATASET_ROOT / 'manifest.json'
    if not cache_manifest.is_file():
        raise RuntimeError('STAGE2_EDITOR_CACHE_MISSING')
    root = Path(tempfile.mkdtemp(prefix='solum-ue-stage2-root-', dir='/tmp'))
    manifest = extract_editor_chunks(DATASET_ROOT, root)
    (PUBLISHED / 'editor_cache_manifest.json').write_text(json.dumps(manifest, indent=2))
    os.chmod(root, 0o755)
    engine = root / 'UnrealEngine'
    editor = engine / 'Engine/Binaries/Linux/UnrealEditor-Cmd'
    uat = engine / 'Engine/Build/BatchFiles/RunUAT.sh'
    if not editor.is_file() or not uat.is_file():
        raise RuntimeError('STAGE2_EDITOR_BINARY_MISSING')
    home = Path(tempfile.mkdtemp(prefix='solum-ue-stage2-user-', dir='/tmp'))
    os.chown(home, 1000, 1000)
    os.chmod(home, 0o700)
    env = {**os.environ, 'HOME': str(home), 'TMPDIR': str(home),
           'XDG_CACHE_HOME': str(home / '.cache'), 'PYTHONIOENCODING': 'utf-8'}
    plugin = write_plugin(home)
    package = home / 'plugin_package'
    root_home = home / 'build_root_home'
    root_home.mkdir()
    build_env = {**env, 'HOME': str(root_home), 'TMPDIR': str(root_home)}
    build = run_process([str(uat), 'BuildPlugin', '-Plugin=' + str(plugin / 'SolumNiagaraTruth.uplugin'),
                         '-Package=' + str(package), '-TargetPlatforms=Linux', '-Unattended'],
                        engine, build_env, 1200, drop_to_user=False)
    if build.returncode != 0:
        raise RuntimeError('STAGE2_PLUGIN_BUILD_FAILED')
    module_id = json.loads((package / 'Binaries/Linux/UnrealEditor.modules').read_text())['BuildId']
    engine_id = json.loads((engine / 'Engine/Binaries/Linux/UnrealEditor.modules').read_text())['BuildId']
    if module_id != engine_id:
        raise RuntimeError('STAGE2_PLUGIN_ENGINE_BUILD_ID_MISMATCH')
    emit(stage='stage2_plugin_built', build_id=module_id)

    project_dir = home / 'project'
    (project_dir / 'Plugins').mkdir(parents=True)
    shutil.copytree(package, project_dir / 'Plugins/SolumNiagaraTruth')
    expected = {'Content/' + row['path']: row for row in input_manifest['files']}
    with tarfile.open(ASSET_ROOT / 'assets.bin', 'r:gz') as archive:
        seen = set()
        for member in archive:
            if not member.isfile() or member.name not in expected or member.name in seen:
                raise RuntimeError('STAGE2_UNSAFE_OR_UNDECLARED_INPUT')
            seen.add(member.name)
            destination = project_dir / member.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, destination.open('wb') as target:
                shutil.copyfileobj(source, target)
            if hashlib.sha256(destination.read_bytes()).hexdigest() != expected[member.name]['sha256']:
                raise RuntimeError('STAGE2_INPUT_HASH_MISMATCH')
            destination.chmod(0o444)
        if seen != set(expected):
            raise RuntimeError('STAGE2_INPUT_MEMBER_SET_MISMATCH')
    supplement = json.loads((SUPPLEMENT_ROOT / 'manifest.json').read_text())
    extra = {'Content/' + row['path']: row for row in supplement['files']}
    if set(extra) & set(expected):
        raise RuntimeError('STAGE2_SUPPLEMENT_COLLISION')
    with tarfile.open(SUPPLEMENT_ROOT / 'assets.bin', 'r:gz') as archive:
        seen = set()
        for member in archive:
            if not member.isfile() or member.name not in extra or member.name in seen:
                raise RuntimeError('STAGE2_UNSAFE_SUPPLEMENT_INPUT')
            seen.add(member.name)
            destination = project_dir / member.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, destination.open('wb') as target:
                shutil.copyfileobj(source, target)
            if hashlib.sha256(destination.read_bytes()).hexdigest() != extra[member.name]['sha256']:
                raise RuntimeError('STAGE2_SUPPLEMENT_HASH_MISMATCH')
            destination.chmod(0o444)
        if seen != set(extra):
            raise RuntimeError('STAGE2_SUPPLEMENT_MEMBER_SET_MISMATCH')
    expected.update(extra)
    project = project_dir / 'SolumStage2.uproject'
    project.write_text(json.dumps({
        'FileVersion': 3, 'EngineAssociation': '5.1', 'Category': 'Solum Stage2 truth',
        'DisableEnginePluginsByDefault': True,
        'Plugins': [{'Name': name, 'Enabled': True} for name in
                    ('Niagara', 'GameplayCameras', 'Interchange', 'PythonScriptPlugin', 'SolumNiagaraTruth')]
                   + [{'Name': name, 'Enabled': False} for name in ('ObjectMixer', 'LightMixer')]}))
    editor_script = home / 'stage2_editor.py'
    editor_script.write_text(EDITOR_SCRIPT)
    for path in (project_dir, project, editor_script, *project_dir.rglob('*')):
        os.chown(path, 1000, 1000)
    output = home / 'stage2_output'
    output.mkdir()
    os.chown(output, 1000, 1000)
    env.update(SOLUM_STAGE2_OUTPUT=str(output),
               SOLUM_UE_INPUT_MANIFEST=str(ASSET_ROOT / 'manifest.json'),
               SOLUM_UE_PRIOR_INDEX=str(prior_root / 'index.json'))
    result = run_process([str(editor), str(project), '-run=pythonscript',
                          '-script=' + str(editor_script), '-unattended', '-nullrhi',
                          '-nosplash', '-nop4', '-DisablePlugins=ObjectMixer,LightMixer', '-log'],
                         engine, env, 3600)
    if result.returncode != 0 or not (output / 'stage2_index.json').is_file():
        raise RuntimeError('STAGE2_EDITOR_FAILED_OR_INDEX_MISSING')
    index = json.loads((output / 'stage2_index.json').read_text())
    if index['counts']['roots'] != 50:
        raise RuntimeError('STAGE2_ROOT_COUNT_NOT_50')
    unchanged = all(hashlib.sha256((project_dir / name).read_bytes()).hexdigest() == row['sha256']
                    for name, row in expected.items())
    if not unchanged:
        raise RuntimeError('STAGE2_INPUT_MUTATED')
    with tarfile.open(PUBLISHED / 'stage2_supplement.tar.gz', 'w:gz', compresslevel=3) as archive:
        archive.add(output, arcname='stage2')
    shutil.copy2(output / 'stage2_index.json', PUBLISHED / 'stage2_index.json')
    identity = {name: hashlib.sha256(body.encode()).hexdigest() for name, body in SOLUM_PLUGIN_FILES.items()}
    receipt = dict(schema='SOLUM_STAGE2_EXECUTION_RECEIPT_V1', editor_exit=result.returncode,
                   input_files_unchanged=unchanged, original_assets_resaved=False,
                   editor_version=index['engine_version'], input_archive_sha256=index['input_archive_sha256'],
                   plugin_build_id=module_id, plugin_source_sha256=identity,
                   prior_export_sha256=hashlib.sha256((prior_root / 'ue_editor_all50_export.tar.gz').read_bytes()).hexdigest(),
                   output_files={p.name: dict(bytes=p.stat().st_size,
                       sha256=hashlib.sha256(p.read_bytes()).hexdigest())
                       for p in PUBLISHED.iterdir() if p.is_file()})
    (PUBLISHED / 'stage2_execution_receipt.json').write_text(json.dumps(receipt, indent=2))
    emit(stage='stage2_supplement_complete', counts=index['counts'], errors=len(index['errors']),
         input_unchanged=unchanged)


if __name__ == '__main__':
    try:
        stage2_main()
    except Exception as error:
        emit(stage='stage2_failed', reason=str(error) if isinstance(error, RuntimeError) else type(error).__name__)
        raise SystemExit(2)
