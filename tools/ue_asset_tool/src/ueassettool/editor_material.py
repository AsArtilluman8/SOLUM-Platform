"""Hash-bound, loaded Editor material graphs; never rewrite saved package versions.

ExportText is data, not executable Python. Unsupported syntax/types reject the
contract instead of supplying invented defaults. This is an offline bridge into
the existing material planner/kernel, not another renderer or runtime.
"""
import hashlib
import json
import math
import re
from pathlib import Path

from .errors import UEAssetError


def parse_export_text(text, _depth=0):
    if not isinstance(text, str) or len(text) > 262144 or _depth > 32:
        raise UEAssetError('EDITOR_TEXT_BUDGET')
    text = text.strip()
    if text.startswith('('):
        if not text.endswith(')'):
            raise UEAssetError('EDITOR_TEXT_UNBALANCED')
        inner = text[1:-1]
        parts, start, depth, quote, escape = [], 0, 0, None, False
        for i, char in enumerate(inner):
            if escape:
                escape = False
            elif char == '\\':
                escape = True
            elif quote:
                if char == quote:
                    quote = None
            elif char in ('"', "'"):
                quote = char
            elif char == '(':
                depth += 1
            elif char == ')':
                depth -= 1
                if depth < 0:
                    raise UEAssetError('EDITOR_TEXT_UNBALANCED')
            elif char == ',' and depth == 0:
                parts.append(inner[start:i]); start = i + 1
        if depth or quote or escape:
            raise UEAssetError('EDITOR_TEXT_UNBALANCED')
        if inner:
            parts.append(inner[start:])
        if not parts:
            return {}
        if all(re.match(r'^\s*[A-Za-z_][A-Za-z_0-9]*=', p) for p in parts):
            result = {}
            for part in parts:
                key, value = part.strip().split('=', 1)
                if key in result:
                    raise UEAssetError('EDITOR_TEXT_DUPLICATE_FIELD:' + key)
                result[key] = parse_export_text(value, _depth + 1)
            return result
        if any(re.match(r'^\s*[A-Za-z_][A-Za-z_0-9]*=', p) for p in parts):
            raise UEAssetError('EDITOR_TEXT_MIXED_CONTAINER')
        return [parse_export_text(p, _depth + 1) for p in parts]
    if text in ('True', 'False'):
        return text == 'True'
    if re.fullmatch(r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?', text):
        value = float(text) if any(c in text for c in '.eE') else int(text)
        if not math.isfinite(value):
            raise UEAssetError('EDITOR_TEXT_NONFINITE')
        return value
    if text.startswith('"'):
        try:
            return json.loads(text)
        except ValueError as exc:
            raise UEAssetError('EDITOR_TEXT_STRING_INVALID') from exc
    # ExportText escapes apostrophes/quotes around expression object paths.
    reference = re.fullmatch(r"/Script/[A-Za-z_0-9.]+\\?'\\?\"?([^\"']+)\\?\"?\\?'", text)
    if reference:
        return {'object': reference.group(1).rstrip('\\')}
    if re.fullmatch(r'[A-Za-z_0-9.:/ -]*', text):
        return text
    raise UEAssetError('EDITOR_TEXT_SYNTAX_UNSUPPORTED:' + text[:80])


def _input(slot, value):
    if not isinstance(value, dict):
        raise UEAssetError('EDITOR_EXPRESSION_INPUT_INVALID:' + slot)
    expression = value.get('Expression', {'object': None})
    if not isinstance(expression, dict) or 'object' not in expression:
        raise UEAssetError('EDITOR_EXPRESSION_REFERENCE_INVALID:' + slot)
    return dict(slot=slot, connected=bool(expression['object']), expression=expression,
                output_index=value.get('OutputIndex', 0),
                mask=dict(enabled=value.get('Mask', 0),
                          **{c.lower(): value.get('Mask'+c, 0) for c in 'RGBA'}),
                validation='VERIFIED', constant=value.get('Constant'),
                use_constant=value.get('UseConstant', False))


def _attribute(value):
    if isinstance(value, list):
        return {'items': [_attribute(v) for v in value]}
    if isinstance(value, dict):
        if set(value) == {'object'}:
            return value
        if set(value) in (set('RGBA'), set('XYZW'), set('XYZ')):
            return {k.lower(): v for k, v in value.items()}
        return {'fields': {k: _attribute(v) for k, v in value.items()}}
    return value


def reflected_material_contract(editor_path, collection_path):
    editor_path, collection_path = Path(editor_path), Path(collection_path)
    collection = json.loads(collection_path.read_text())
    partial = collection.get('schema') == 'solum.partial-shared-editor-resource-collection/v1'
    if not partial and collection.get('schema') != 'solum.recorded-capture-resource-collection/v1':
        raise UEAssetError('EDITOR_MATERIAL_COLLECTION_SCHEMA')
    if (not partial and collection.get('particles_recaptured') is not True
            or collection.get('old_capture_context_certified') is not False):
        raise UEAssetError('EDITOR_MATERIAL_FRESH_CONTEXT_REQUIRED')
    try:
        member = editor_path.resolve().relative_to(collection_path.parent.resolve()).as_posix()
    except ValueError as exc:
        raise UEAssetError('EDITOR_MATERIAL_NOT_COLLECTED') from exc
    identity = collection.get('files', {}).get(member)
    if not identity or editor_path.stat().st_size > 8388608:
        raise UEAssetError('EDITOR_MATERIAL_NOT_COLLECTED_OR_BUDGET')
    payload = editor_path.read_bytes()
    sha = hashlib.sha256(payload).hexdigest()
    if sha != identity.get('sha256') or len(payload) != identity.get('bytes'):
        raise UEAssetError('EDITOR_MATERIAL_HASH_MISMATCH')
    if partial:
        receipt_path = Path(collection['source_index'])
        receipt_hash = collection['source_index_sha256']
    else:
        receipt_path = Path(collection['execution_receipt'])
        receipt_hash = collection['execution_receipt_sha256']
    receipt_bytes = receipt_path.read_bytes()
    if hashlib.sha256(receipt_bytes).hexdigest() != receipt_hash:
        raise UEAssetError('EDITOR_EXECUTION_RECEIPT_HASH_MISMATCH')
    receipt = json.loads(receipt_bytes)
    engine = receipt.get('engine_version' if partial else 'editor_version', '')
    if partial:
        # A failed later capture does not invalidate independently exported,
        # unchanged packages. Admit their graphs for offline preparation only;
        # never manufacture a successful whole-job execution/archive receipt.
        matches = [r for r in receipt.get('rows', [])
                   if r.get('file') == editor_path.name and r.get('sha256') == sha
                   and r.get('bytes') == len(payload) and r.get('status') == 'EXPORTED']
        if (receipt.get('schema') != 'SOLUM_SHARED_RESOURCE_CLOSURE_V1'
                or receipt.get('complete') is not True
                or receipt.get('original_assets_resaved') is not False
                or not engine.startswith('5.1.1-') or engine != collection.get('engine_version')
                or not re.fullmatch('[0-9a-f]{64}', str(receipt.get('input_archive_sha256', '')))
                or receipt.get('input_archive_sha256') != collection.get('input_archive_sha256')
                or collection.get('full_job_success') is not False or len(matches) != 1
                or editor_path.parent.resolve() != receipt_path.parent.resolve()):
            raise UEAssetError('EDITOR_PARTIAL_RESOURCE_CONTEXT_NOT_CERTIFIED')
    elif (receipt.get('schema') != 'SOLUM_STAGE2_EXECUTION_RECEIPT_V1'
            or not engine.startswith('5.1.1-') or engine != collection.get('engine_version')
            or receipt.get('editor_exit') != 0 or receipt.get('input_files_unchanged') is not True
            or receipt.get('original_assets_resaved') is not False):
        raise UEAssetError('EDITOR_EXECUTION_CONTEXT_NOT_CERTIFIED')
    archive = receipt.get('output_files', {}).get('runtime_capture_all50.tar.gz')
    if not partial and (not archive or collection.get('archive') != archive):
        raise UEAssetError('EDITOR_MATERIAL_EXECUTION_ARCHIVE_MISMATCH')
    document = json.loads(payload)
    if (document.get('schema') != 'SOLUM_UE_EDITOR_PACKAGE_V1'
            or document.get('status') != 'EXPORTED'
            or document.get('package_saved') is not False
            or document.get('package_dirty_after_load') is not False):
        raise UEAssetError('EDITOR_MATERIAL_LOADED_STATE_NOT_CERTIFIED')
    objects = document.get('objects', [])
    if not objects or len(objects) > 1024:
        raise UEAssetError('EDITOR_MATERIAL_OBJECT_BUDGET')
    roots, nodes, outputs = [], [], []
    seen = set()
    for obj in objects:
        kind = obj['class'].rsplit('.', 1)[-1]
        is_node = kind.startswith('MaterialExpression') and kind != 'MaterialExpressionComment'
        is_root = kind in ('Material', 'MaterialFunction')
        is_outputs = kind == 'MaterialEditorOnlyData'
        if not (is_node or is_root or is_outputs):
            continue
        if obj['path'] in seen:
            raise UEAssetError('EDITOR_MATERIAL_DUPLICATE_OBJECT')
        seen.add(obj['path'])
        attrs, inputs, properties_seen = {}, [], set()
        for prop in obj.get('properties', []):
            name = prop['name']
            key = (name, prop.get('array_index', 0))
            if key in properties_seen:
                raise UEAssetError('EDITOR_MATERIAL_DUPLICATE_PROPERTY:' + name)
            properties_seen.add(key)
            # Base-class editor layout/preview fields are not executable inputs.
            if prop['owner_type'].endswith('.MaterialExpression'):
                continue
            typ = prop['type']
            input_type = typ == 'FExpressionInput' or typ.endswith('MaterialInput')
            if is_outputs and not input_type:
                continue
            if input_type:
                value = parse_export_text(prop['value_ue_text'])
                target = _input(name, value)
                if target['connected']:
                    (outputs if is_outputs else inputs).append(target)
                continue
            # Graph/root execution attributes only; other reflected settings
            # retain their raw typed provenance but do not invent lowerings.
            try:
                # ExportText represents an empty reflected TArray with an
                # empty string. This is a present typed empty array, not a
                # missing property/default or an unknown scalar value.
                value = ([] if (typ == 'TArray' or typ.startswith('TArray<')) and prop['value_ue_text'] == ''
                         else prop['value_ue_text'] if typ == 'FString'
                         else parse_export_text(prop['value_ue_text']))
            except UEAssetError:
                attrs[name] = {'status':'RAW_VERIFIED', 'type':typ,
                               'value_ue_text':prop['value_ue_text']}
                continue
            attrs[name] = _attribute(value)
            if name in ('FunctionInputs', 'Inputs'):
                for index, item in enumerate(value if isinstance(value, list) else []):
                    inp = _input(f'{name}[{index}].Input', item.get('Input', {}))
                    if inp['connected']:
                        inputs.append(inp)
        if is_root:
            roots.append(dict(object=obj['path'], **{'class':kind}, attributes=attrs))
        elif is_node:
            nodes.append(dict(object=obj['path'], **{'class':kind},
                              parse_status='decoded_properties', attributes=attrs, inputs=inputs))
    if len(roots) != 1 or not nodes:
        raise UEAssetError('EDITOR_MATERIAL_ROOT_NOT_UNIQUE')
    package = document.get('package', '')
    if partial and matches[0].get('package') != package:
        raise UEAssetError('EDITOR_PARTIAL_RESOURCE_PACKAGE_MISMATCH')
    if (not re.fullmatch(r'/[A-Za-z_0-9]+(?:/[A-Za-z_0-9-]+)+',package)
            or roots[0]['object'] != package+'.'+package.rsplit('/',1)[-1]):
        raise UEAssetError('EDITOR_MATERIAL_PACKAGE_ROOT_MISMATCH')
    node_ids = {n['object'] for n in nodes}
    if any(i['expression']['object'] not in node_ids for n in nodes for i in n['inputs']):
        raise UEAssetError('EDITOR_MATERIAL_EXTERNAL_EXPRESSION_EDGE')
    if any(i['expression']['object'] not in node_ids for i in outputs):
        raise UEAssetError('EDITOR_MATERIAL_EXTERNAL_OUTPUT_EDGE')
    return dict(status='VERIFIED', source=dict(path=str(editor_path), sha256=sha,
        size=len(payload), engine=engine, package=document['package'],
        authority='LOADED_EDITOR_GRAPH_NOT_ORIGINAL_PACKAGE_BYTES',
        execution_receipt=str(receipt_path), execution_receipt_sha256=receipt_hash,
        execution_scope='PARTIAL_JOB_RESOURCE_ONLY' if partial else 'COMPLETED_JOB_RESOURCE',
        collection=str(collection_path), collection_sha256=hashlib.sha256(collection_path.read_bytes()).hexdigest()),
        roots=roots, graph=dict(nodes=nodes, material_outputs=outputs))
