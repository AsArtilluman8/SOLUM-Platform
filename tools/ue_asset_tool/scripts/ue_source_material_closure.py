#!/usr/bin/env python3
"""Follow saved UE5.1 EditorOnlyData material functions without compiling them.

This is a source-requirement inventory, not a shader/per-pixel behavior verdict.
Preserves existing Stage2 selection/compile annotations in the SAME ledger.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

from ue_source_behavior_cache import read_cached, props
from ue_source_resource_inventory import references


def owner_objects(index: dict, cache: Path) -> dict:
    objects = {}
    for filename in sorted({r['file'] for r in index['packages'].values() if r.get('file')}):
        for row in read_cached(cache / filename).get('objects', []):
            if any(term in row.get('class', '') for term in ('Material', 'Texture', 'CurveLinearColorAtlas')):
                objects[row['path']] = {'class': row['class'], 'properties': props(row), 'file': filename}
    return objects


def function_graph(path: str, objects: dict) -> dict:
    owner = objects.get(path)
    if not owner or not owner['class'].endswith('.MaterialFunction'):
        return {'path': path, 'status': 'FUNCTION_OBJECT_NOT_EXPORTED'}
    prefix = path + ':'
    local = {k: v for k, v in objects.items() if k.startswith(prefix)}
    outputs = {k: v for k, v in local.items() if v['class'].endswith('.MaterialExpressionFunctionOutput')}
    inputs = {k: v for k, v in local.items() if v['class'].endswith('.MaterialExpressionFunctionInput')}
    reachable, missing, nested, textures = set(), set(), set(), set()
    pending = list(outputs)
    while pending:
        target = pending.pop()
        if target in reachable:
            continue
        if target not in objects:
            missing.add(target)
            continue
        reachable.add(target)
        row = objects[target]
        for name, value in row['properties'].items():
            if name in ('Material', 'Function', 'SubgraphExpression', 'Desc', 'Outputs'):
                continue
            for ref in references(value):
                child = objects.get(ref)
                if name == 'MaterialFunction' and ref != path:
                    nested.add(ref)
                elif child and child['class'].startswith('/Script/Engine.MaterialExpression'):
                    pending.append(ref)
                elif child and ('Texture' in child['class'] or 'CurveLinearColorAtlas' in child['class']):
                    textures.add(ref)
                elif child is None and (ref.startswith(prefix) or name in ('MaterialFunction', 'Texture')):
                    missing.add(ref)
    classes = Counter(objects[k]['class'] for k in reachable)
    return {'path': path, 'status': 'AUTHORED_FUNCTION_GRAPH_NOT_COMPILED_SELECTION',
            'source_file': owner['file'], 'inputs': [
                {'path': k, 'name': v['properties'].get('InputName'),
                 'id': v['properties'].get('Id'),
                 'type': v['properties'].get('InputType'),
                 'use_preview_as_default': v['properties'].get('bUsePreviewValueAsDefault')}
                for k, v in sorted(inputs.items())],
            'outputs': [{'path': k, 'name': v['properties'].get('OutputName'),
                         'id': v['properties'].get('Id')}
                        for k, v in sorted(outputs.items())],
            'reachable_expressions': len(reachable), 'expression_classes': dict(sorted(classes.items())),
            'nested_functions': sorted(nested), 'textures': sorted(textures),
            'missing_objects': sorted(missing),
            'limit': 'Function-call pin bindings, static-switch/compiler selection and shader execution remain separate'}


def run(index: dict, cache: Path, requirements: dict) -> dict:
    objects = owner_objects(index, cache)
    material_rows = requirements['stage2_independent_resources']['materials']
    initial = {ref for material in material_rows.values() for ref in material['function_references']}
    results = {}
    pending = list(initial)
    while pending:
        path = pending.pop()
        if path in results:
            continue
        row = function_graph(path, objects)
        results[path] = row
        pending.extend(row.get('nested_functions', ()))
    calls = {}
    for material_path, material in material_rows.items():
        for expression in material['expression_objects']:
            obj = objects.get(expression)
            if not obj or not obj['class'].endswith('.MaterialExpressionMaterialFunctionCall'):
                continue
            p = obj['properties']
            calls[expression] = {'owner_material': material_path,
                'source_file': obj['file'], 'function': references(p.get('MaterialFunction', '')),
                'input_bindings_ue_text': p.get('FunctionInputs', ''),
                'output_bindings_ue_text': p.get('FunctionOutputs', ''),
                'status': 'STORED_FUNCTION_CALL_PIN_BINDINGS_NOT_COMPILED_SELECTION'}
    for function_path in results:
        prefix = function_path + ':'
        for expression, obj in objects.items():
            if not expression.startswith(prefix) or not obj['class'].endswith('.MaterialExpressionMaterialFunctionCall'):
                continue
            p = obj['properties']
            calls[expression] = {'owner_function': function_path,
                'source_file': obj['file'], 'function': references(p.get('MaterialFunction', '')),
                'input_bindings_ue_text': p.get('FunctionInputs', ''),
                'output_bindings_ue_text': p.get('FunctionOutputs', ''),
                'status': 'STORED_FUNCTION_CALL_PIN_BINDINGS_NOT_COMPILED_SELECTION'}
    overrides = {}
    affected = Counter()
    for effect in requirements['effects']:
        for renderer in effect.get('renderer_resource_requirements', []):
            for chain in renderer.get('material_parent_chains', []):
                for link in chain:
                    if 'MaterialInstance' not in link.get('class', ''):
                        continue
                    path = link['path']
                    p = link.get('parameters', {})
                    fields = {k: p[k] for k in ('Parent', 'ScalarParameterValues', 'VectorParameterValues',
                                                'TextureParameterValues', 'FontParameterValues',
                                                'RuntimeVirtualTextureParameterValues', 'StaticParameters',
                                                'BasePropertyOverrides') if k in p}
                    old = overrides.get(path)
                    if old and old['fields'] != fields:
                        raise ValueError('INSTANCE_OVERRIDE_SOURCE_CONTRADICTION:' + path)
                    overrides[path] = {'path': path, 'source_file': link.get('file'), 'fields': fields,
                        'status': 'STORED_INSTANCE_OVERRIDES_NOT_FINAL_SHADER_SELECTION'}
                    affected[path] += 1
    resource = requirements['stage2_independent_resources']
    resource['material_function_closure'] = {
        'initial_functions': len(initial), 'recursive_functions': len(results),
        'objects': results, 'call_sites': calls, 'call_site_count': len(calls),
        'missing_function_objects': sorted(k for k, v in results.items()
                                                            if v['status'] == 'FUNCTION_OBJECT_NOT_EXPORTED'),
        'missing_expression_references': sum(len(v.get('missing_objects', ())) for v in results.values()),
        'meaning': 'Native Editor-authored function graph reachability; does not establish compiled branches or material visual parity'}
    resource['material_instance_override_inventory'] = {
        'instances': overrides, 'count': len(overrides),
        'renderer_chain_mentions': sum(affected.values()),
        'meaning': 'Stored renderer-chain overrides; actual selected material constants still require compiler/current bindings'}
    return requirements


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--export-dir', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--requirements', type=Path, required=True)
    args = parser.parse_args()
    index = json.loads((args.export_dir / 'index.json').read_text())
    requirements = json.loads(args.requirements.read_text())
    if requirements['authority']['editor_export_archive_sha256'] != 'ba47fc0bdb66b92a4f6e9d61f4996bec7334c392278c8bebca7d916d6861f613':
        raise ValueError('MATERIAL_CLOSURE_SOURCE_IDENTITY_MISMATCH')
    result = run(index, args.cache, requirements)
    temporary = args.requirements.with_suffix('.json.material_pending')
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(args.requirements)
    closure = result['stage2_independent_resources']['material_function_closure']
    instances = result['stage2_independent_resources']['material_instance_override_inventory']
    print(json.dumps({'functions_initial': closure['initial_functions'],
                      'functions_recursive': closure['recursive_functions'],
                      'function_calls': closure['call_site_count'],
                      'missing_function_objects': len(closure['missing_function_objects']),
                      'missing_expression_references': closure['missing_expression_references'],
                      'renderer_instances': instances['count']}))


if __name__ == '__main__':
    main()
