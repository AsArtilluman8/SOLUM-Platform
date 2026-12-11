#!/usr/bin/env python3
"""Source-only material dependency closure; never grants shader/runtime parity.

Retains non-Engine expression classes and the actual EditorOnlyData owner. Static
switch branches remain conditional until the material-instance selection is joined.
The generated inventory is not a PROVEN rule and does not modify the ledger.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

from ue_source_behavior_cache import UE_COMMIT, props, read_cached, write_json

OUTPUTS = ('BaseColor', 'Metallic', 'Specular', 'Roughness', 'Anisotropy',
           'Normal', 'Tangent', 'EmissiveColor', 'Opacity', 'OpacityMask',
           'WorldPositionOffset', 'SubsurfaceColor', 'ClearCoat',
           'ClearCoatRoughness', 'AmbientOcclusion', 'Refraction',
           'CustomizedUVs', 'MaterialAttributes', 'PixelDepthOffset',
           'ShadingModelFromMaterialExpression', 'FrontMaterial')
SOURCE_SHA = {
    'Engine/Shaders/Private/MaterialTemplate.ush':
        'ddf89b1e488f8dad261e539716a04aa9fb2fb6d8aea97a9718040c693e00c557',
    'Engine/Source/Runtime/Engine/Private/Materials/HLSLMaterialDerivativeAutogen.cpp':
        'a6ca1d1e11a19666031353bb1eccf4faf99d83b176af2dd9b1bc70e0267322b5',
    'Engine/Source/Runtime/Engine/Private/Materials/HLSLMaterialDerivativeAutogen.h':
        '82c65dfb4a853ac0b70534e4d1d72ce55d3455b7393f7e96fb5f12f1ea464e09',
}


def references(value):
    # ExportText can escape quotes twice; paths cannot contain quotes or commas.
    return re.findall(r'(/(?:Game|Engine|Niagara)/[^\s\'"\\,()]+)', str(value))


def material_graph(document, material_path, function=False):
    objects = {}
    for obj in document.get('objects', []):
        path = obj['path']
        if path in objects:
            raise ValueError('MATERIAL_DUPLICATE_OBJECT_PATH:' + path)
        objects[path] = obj
    owner = objects.get(material_path)
    owner_class = '/Script/Engine.MaterialFunction' if function else '/Script/Engine.Material'
    if not owner or owner.get('class') != owner_class:
        raise ValueError('MATERIAL_OWNER_MISSING:' + material_path)
    material = props(owner)
    selected = references(material.get('EditorOnlyData', ''))
    if len(selected) != 1:
        raise ValueError('MATERIAL_SELECTED_EDITOR_OWNER_AMBIGUOUS')
    editor_obj = objects.get(selected[0])
    editor_class = '/Script/Engine.MaterialFunctionEditorOnlyData' if function else '/Script/Engine.MaterialEditorOnlyData'
    if not editor_obj or editor_obj.get('class') != editor_class:
        raise ValueError('MATERIAL_SELECTED_EDITOR_OWNER_MISSING')
    editor = props(editor_obj)
    nodes = {path: {'class': obj['class'], 'properties': props(obj)}
             for path, obj in objects.items()
             if '.MaterialExpression' in obj.get('class', '')}
    roots = {output: editor[output] for output in OUTPUTS if output in editor}
    if function:
        members = set(references(editor.get('ExpressionCollection', '')))
        roots = {p: node['properties'].get('A', '()') for p, node in nodes.items()
                 if p in members and node['class'].endswith('MaterialExpressionFunctionOutput')}
        if not roots:
            raise ValueError('MATERIAL_FUNCTION_SELECTED_OUTPUT_MISSING:' + material_path)
    reachable, visiting, edges = set(), set(), []

    def visit(path):
        if path in visiting:
            raise ValueError('MATERIAL_EXPRESSION_CYCLE:' + path)
        if path in reachable:
            return
        if path not in nodes:
            raise ValueError('MATERIAL_EXPRESSION_REFERENCE_MISSING:' + path)
        visiting.add(path)
        for name, value in nodes[path]['properties'].items():
            if 'Expression=' not in str(value):
                continue
            linked = references(value)
            array_input = name in ('FunctionInputs', 'FunctionOutputs') or (
                name == 'Inputs' and nodes[path]['class'].endswith('MaterialExpressionCustom'))
            if not linked or (len(linked) != 1 and not array_input):
                raise ValueError('MATERIAL_EXPRESSION_INPUT_AMBIGUOUS:' + path + ':' + name)
            for ordinal, producer in enumerate(linked):
                edges.append({'consumer': path, 'input': name, 'producer': producer,
                              'reference_ordinal': ordinal, 'contract': value,
                              'typed_array_binding': 'UNASSESSED' if array_input else 'SCALAR_INPUT',
                              'selection': 'CONDITIONAL' if nodes[path]['class'].endswith(
                                  ('MaterialExpressionStaticSwitch',
                                   'MaterialExpressionStaticSwitchParameter')) else 'CONNECTED'})
                visit(producer)
        visiting.remove(path)
        reachable.add(path)

    for output, value in roots.items():
        if 'Expression=' not in str(value):
            continue
        linked = references(value)
        if len(linked) != 1:
            raise ValueError('MATERIAL_OUTPUT_REFERENCE_AMBIGUOUS:' + output)
        visit(linked[0])
    return {'material': material, 'editor_owner': selected[0], 'outputs': roots,
            'nodes': {p: nodes[p] for p in sorted(reachable)},
            'edges': sorted(edges, key=lambda e: (e['consumer'], e['input'])),
            'authored_only': sorted(set(nodes) - reachable),
            'function_inputs': {p: n['properties'] for p, n in nodes.items()
                                if function and p in members and n['class'].endswith('MaterialExpressionFunctionInput')},
            'function_outputs': {p: n['properties'] for p, n in nodes.items()
                                 if function and p in members and n['class'].endswith('MaterialExpressionFunctionOutput')},
            'function_calls': {p: node['properties'].get('MaterialFunction', 'None')
                               for p, node in nodes.items() if p in reachable and
                               node['class'].endswith('MaterialExpressionMaterialFunctionCall')},
            'classes': sorted({nodes[p]['class'] for p in reachable}),
            'branch_selection': 'REQUIRES_MATERIAL_INSTANCE_STATIC_PARAMETER_JOIN',
            'proof_credit': 0, 'shader_runtime_parity': 'NOT_CERTIFIED'}


def function_bindings(graphs, functions):
    """Join saved function interface GUIDs, not names or guessed argument order."""
    from ue_stage2_material_instance_chain import array_entries, struct_fields
    receipts, gaps = [], []
    for owner, graph in graphs.items():
        for node_path, target in graph['function_calls'].items():
            paths = references(target)
            callee = functions.get(paths[0]) if len(paths) == 1 else None
            if callee is None:
                gaps.append({'owner': owner, 'node': node_path,
                             'reason': 'FUNCTION_SOURCE_INTERFACE_UNASSESSED', 'target': target})
                continue
            p = graph['nodes'][node_path]['properties']
            receipt = {'owner': owner, 'node': node_path, 'callee': paths[0], 'inputs': [], 'outputs': []}
            for field, id_field, interface_name in (
                    ('FunctionInputs', 'ExpressionInputId', 'function_inputs'),
                    ('FunctionOutputs', 'ExpressionOutputId', 'function_outputs')):
                interface = {value['Id']: (path, value)
                             for path, value in callee[interface_name].items()}
                if len(interface) != len(callee[interface_name]):
                    raise ValueError('MATERIAL_FUNCTION_DUPLICATE_INTERFACE_ID:' + paths[0])
                seen = set()
                for ordinal, value in enumerate(array_entries(p.get(field, ''))):
                    fields = struct_fields(value)
                    guid = fields.get(id_field)
                    if guid is None or guid in seen or guid not in interface:
                        gaps.append({'owner': owner, 'node': node_path, 'field': field,
                                     'reason': 'FUNCTION_INTERFACE_GUID_JOIN_UNASSESSED', 'guid': guid})
                        continue
                    seen.add(guid)
                    path, declaration = interface[guid]
                    receipt['inputs' if field == 'FunctionInputs' else 'outputs'].append({
                        'caller_ordinal': ordinal, 'id': guid, 'callee_node': path,
                        'caller_contract': fields, 'callee_contract': declaration,
                        'scope': 'SAVED_INTERFACE_BINDING_NOT_FUNCTION_EVALUATION'})
            receipts.append(receipt)
    return {'receipts': receipts, 'unassessed': gaps, 'proof_credit': 0}


def inspect(index, cache, audit, source_root, ledger, archive):
    if audit.get('ue_commit') != UE_COMMIT:
        raise ValueError('MATERIAL_SOURCE_VERSION_MISMATCH')
    for path, expected in SOURCE_SHA.items():
        if hashlib.sha256((source_root / UE_COMMIT / path).read_bytes()).hexdigest() != expected:
            raise ValueError('MATERIAL_NATIVE_SOURCE_SHA_MISMATCH:' + path)
    result, gaps = {}, {}
    required = {row['base'] for row in audit['instances'].values()}
    for bundle in ledger['stage2_status_ready_v1']['batch_coverage_plan']['bundles']:
        for row in bundle['consumer_checklist']:
            key = row['item_key']
            if key.startswith('MATERIAL_CHAIN_OBJECT::') and any(
                    effect.startswith('/Game/Barbar/') for effect in row['effect_refs']):
                path = key.split('::', 1)[1]
                if path.split('.')[0] in index['packages']:
                    # Direct materials need no instance chain. Their package authority
                    # is still validated below; MaterialInstance objects are not graphs.
                    required.add(path)
    packages = {path.split('.')[0] for path in required}
    non_base_objects = set()
    for package, row in index['packages'].items():
        if package not in packages:
            continue
        filename = row.get('file')
        if not filename:
            continue
        saved = audit['package_inputs'].get(filename)
        original = audit['original_package_verification'].get(filename)
        if not saved or not original:
            raise ValueError('MATERIAL_ORIGINAL_AUTHORITY_MISSING:' + filename)
        if hashlib.sha256((cache / filename).read_bytes()).hexdigest() != saved['cache_sha256']:
            raise ValueError('MATERIAL_CACHE_SHA_MISMATCH:' + filename)
        doc = read_cached(cache / filename)
        for obj in doc.get('objects', []):
            if obj.get('class') == '/Script/Engine.MaterialInstanceConstant':
                non_base_objects.add(obj['path'])
            if obj.get('class') == '/Script/Engine.Material':
                try:
                    result[obj['path']] = material_graph(doc, obj['path'])
                except ValueError as error:
                    gaps[obj['path']] = {'status': 'UNASSESSED',
                        'reason': str(error), 'action': 'PRESERVE_SOURCE_CONTINUE_INDEPENDENT_BASES'}
    missing = required - result.keys() - gaps.keys() - non_base_objects
    if missing:
        raise ValueError('MATERIAL_REQUIRED_BASE_MISSING:' + str(sorted(missing)))
    # Discover all independent nested dependencies before verifying one bounded
    # archive packet. Raw cached function data is only inventory until that check.
    functions, function_gaps, function_files = {}, {}, set()
    pending = [ref for graph in result.values() for call in graph['function_calls'].values()
               for ref in references(call)]
    while pending:
        path = pending.pop()
        if path in functions or path in function_gaps:
            continue
        package = index['packages'].get(path.split('.')[0])
        if not package or not package.get('file'):
            function_gaps[path] = 'MATERIAL_FUNCTION_PACKAGE_NOT_IN_SAVED_EXPORT'
            continue
        filename = package['file']
        function_files.add(filename)
        try:
            value = material_graph(read_cached(cache / filename), path, function=True)
            functions[path] = value
            pending.extend(ref for call in value['function_calls'].values() for ref in references(call))
        except ValueError as error:
            function_gaps[path] = str(error)
    if function_files:
        from ue_stage2_owner_activation_completion_contract import original_packages
        original_packages(archive, cache, function_files)
    bindings = function_bindings(result | functions, functions)
    return {'status': 'SOURCE_DEPENDENCY_INVENTORY_NOT_SEMANTIC_CLOSURE',
            'ue_commit': UE_COMMIT, 'source_hashes': SOURCE_SHA,
            'archive_sha256': audit['archive_sha256'], 'proof_credit': 0,
            'scope': 'BASES_OF_EXISTING_HASH_BOUND_MATERIAL_INSTANCE_CHAIN_AUDIT',
            'materials': result, 'unassessed': gaps, 'functions': functions,
            'function_unassessed': function_gaps,
            'function_bindings': bindings,
            'verified_function_packages': sorted(function_files)}


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--audit', type=Path, required=True)
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--ledger', type=Path, required=True)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = inspect(json.loads(args.index.read_text()), args.cache,
                     json.loads(args.audit.read_text()), args.source_root,
                     json.loads(args.ledger.read_text()), args.archive)
    write_json(args.output, report)
    print(json.dumps({'materials': len(report['materials']), 'proof_credit': 0,
                      'functions': len(report['functions']),
                      'unassessed_functions': len(report['function_unassessed']),
                      'status': report['status']}))


if __name__ == '__main__':
    main()
