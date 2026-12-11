"""Bounded dependency preflight over decoded contracts, never execution certification."""
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from .errors import UEAssetError
from .lowering_coverage import audit_contracts
from .material_plan import plan_material, source_matches_mount_reference
from .material_functions import expand_functions


def _read(path):
    if path.stat().st_size > 16 * 1024 * 1024:
        raise UEAssetError("PREFLIGHT_CONTRACT_TOO_LARGE:" + str(path))
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        return None
    schema = str(data.get("schema", ""))
    return data if schema.startswith("ueassettool.") or schema == "solum.niagara-translation-summary/v2" else None


def _references(value, pointer=""):
    if isinstance(value, dict):
        for key, child in value.items():
            location = pointer + "/" + key.replace("~", "~0").replace("/", "~1")
            if key == "mesh_material_slots" and isinstance(child, list):
                for index, slot in enumerate(child):
                    if not isinstance(slot, dict):
                        continue
                    if slot.get("status") == "VERIFIED_SINGLE_SLOT":
                        material = slot.get("material")
                        if isinstance(material, str) and material.startswith("/"):
                            yield material, location + "/" + str(index) + "/material"
                continue
            if key in ("object", "object_path", "function_script") and isinstance(child, str) and child.startswith("/"):
                yield child, location
            else:
                yield from _references(child, location)
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from _references(child, pointer + "/" + str(i))


def _definitions(data):
    """Only declarations establish local identities; references cannot declare themselves."""
    items = [data.get("asset") or {}]
    for key in ("roots", "exports", "systems", "scripts", "renderers", "curves"):
        items.extend(data.get(key) or [])
    items.extend(data.get("graph", {}).get("nodes", []))
    for system in data.get("systems", []):
        items.extend(e.get("emitter", {}) for e in system.get("emitters", []))
    return {i["object"] for i in items if isinstance(i, dict) and isinstance(i.get("object"), str)}


def resolve_instance_chain(path, documents, candidates_for):
    """Fold verified saved UE5.1 MI inheritance for the existing material planner.

    Reuses Stage2 material_instance_chain: MaterialInstance.cpp 855, 909 and
    UpdateOverridableBaseProperties; pinned source SHA f736113e...30662.
    Nearest VALID global override wins; disabled flags never erase a parent.
    This is immutable source preparation, not a runtime MID replacement.
    """
    chain=[];seen=set();current=path
    while True:
        if current in seen:raise UEAssetError('MATERIAL_INSTANCE_PARENT_CYCLE')
        if len(chain)>=32:raise UEAssetError('MATERIAL_INSTANCE_PARENT_BUDGET')
        seen.add(current);document=documents[current]
        if not document.get('material_instances'):
            if len([r for r in document.get('roots',[]) if r.get('class')=='Material'])!=1:
                raise UEAssetError('MATERIAL_INSTANCE_BASE_REQUIRED')
            break
        records=document['material_instances']
        if document.get('status')!='VERIFIED' or len(records)!=1:
            raise UEAssetError('MATERIAL_INSTANCE_CHAIN_NOT_VERIFIED')
        if not document.get('source',{}).get('engine','').startswith('5.1.'):
            raise UEAssetError('MATERIAL_INSTANCE_CHAIN_VERSION_UNPROVEN')
        chain.append((current,document,records[0]))
        target=records[0].get('parent',{}).get('object');parents=candidates_for(target)
        if len(parents)!=1:raise UEAssetError('MATERIAL_INSTANCE_PARENT_UNRESOLVED')
        current=next(iter(parents))
    if not document.get('source',{}).get('engine','').startswith('5.1.'):
        raise UEAssetError('MATERIAL_INSTANCE_CHAIN_BASE_VERSION_UNPROVEN')
    dynamic={};static={};flags={};fields={};field_owners={}
    base_container=None
    # Parent first, then child overwrites only valid enabled source overrides.
    for owner,source,record in reversed(chain):
        local=set()
        for parameter in record.get('dynamic_parameters',[]):
            key=(parameter.get('kind'),parameter.get('name'))
            if key in local:raise UEAssetError('MATERIAL_INSTANCE_CHAIN_DUPLICATE_PARAMETER')
            local.add(key)
            if parameter.get('status')!='VERIFIED' or parameter.get('association')!='GlobalParameter':
                raise UEAssetError('MATERIAL_INSTANCE_CHAIN_PARAMETER_UNVERIFIED')
            if parameter.get('kind') in ('texture','runtime_virtual_texture'):
                value=parameter.get('value')
                if value is None or (isinstance(value,dict) and value.get('object') in (None,'None')):
                    continue # UE null texture is invalid: retain parent override.
            dynamic[key]=deepcopy(parameter)
        local=set()
        for parameter in record.get('static_parameters',[]):
            if not parameter.get('override'):continue
            key=(parameter.get('kind'),parameter.get('name'))
            if key in local:raise UEAssetError('MATERIAL_INSTANCE_CHAIN_DUPLICATE_STATIC')
            local.add(key);static[key]=deepcopy(parameter)
        base=record.get('base_property_overrides')
        if base is not None:
            container=base.get('provenance',{}).get('container',{})
            if container.get('decode_status')!='decoded' or not isinstance(base.get('override_flags'),dict):
                raise UEAssetError('MATERIAL_INSTANCE_CHAIN_BASE_OVERRIDES_UNVERIFIED')
            base_container=deepcopy(container)
            for flag,enabled in base['override_flags'].items():
                if enabled is not True:continue
                name=flag.removeprefix('bOverride_')
                if name not in base.get('serialized_fields',{}):
                    raise UEAssetError('MATERIAL_INSTANCE_CHAIN_BASE_VALUE_MISSING')
                flags[flag]=True;fields[name]=deepcopy(base['serialized_fields'][name]);field_owners[name]=str(owner)
    effective=deepcopy(chain[0][1]);record=effective['material_instances'][0]
    record['parent']=dict(object=next(r['object'] for r in document['roots'] if r.get('class')=='Material'))
    record['dynamic_parameters']=list(dynamic.values());record['static_parameters']=list(static.values())
    record['base_property_overrides']=None if base_container is None else dict(
        override_flags=flags,serialized_fields=fields,provenance=dict(container=base_container,source_field_owners=field_owners))
    receipt=dict(source_engine='5.1',source_commit='bd14f12b6ec2153ef168a4ae958be8f68d3cd68b',
        material_instance_cpp_sha256='f736113ea08c3c1c293377869d4ca2628d80a95b2d09a4d59e6b68883ac30662',
        chain=[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),source=d.get('source'),
                    object=r['object']) for p,d,r in chain],base=str(current),
        semantics='NEAREST_VALID_GLOBAL_OVERRIDE_PARENT_FIRST_ENABLED_BASE_FLAGS',runtime_execution=False)
    return document,effective,receipt


def preflight(root, directory, *, exclude_dirs=(), include_dirs=(), mount_roots=None):
    root, directory = Path(root).resolve(), Path(directory).resolve()
    excluded = tuple(Path(p).resolve() for p in exclude_dirs)
    files = sorted({p for base in (directory, *(Path(d).resolve() for d in include_dirs))
                    for p in base.rglob("*.json")
                    if not any(e == p.resolve() or e in p.resolve().parents for e in excluded)})
    if len(files) > 1024:
        raise UEAssetError("PREFLIGHT_FILE_BUDGET_EXCEEDED")
    documents, index = {}, defaultdict(set)
    for path in sorted(set(files + [root])):
        data = _read(path)
        if data is None:
            continue
        documents[path] = data
        for target in _definitions(data):
            index[target].add(path)
    if root not in documents:
        raise UEAssetError("PREFLIGHT_ROOT_NOT_SOURCE_CONTRACT")
    inferred_references = {}

    def candidates_for(target):
        direct = index.get(target, set())
        if direct:
            return direct
        if target not in inferred_references:
            inferred_references[target] = {
                path for path, document in documents.items()
                if source_matches_mount_reference(document, target, mount_roots)
            }
        return inferred_references[target]

    pending, visited, edges = [root], set(), []
    while pending:
        path = pending.pop()
        if path in visited:
            continue
        visited.add(path)
        if len(visited) > 128:
            raise UEAssetError("PREFLIGHT_CLOSURE_BUDGET_EXCEEDED")
        for target, pointer in _references(documents[path]):
            candidates = candidates_for(target)
            state = "RESOLVED" if len(candidates) == 1 else "AMBIGUOUS" if candidates else "MISSING_CONTRACT"
            if not candidates and target.startswith("/Script/"):
                state = "ENGINE_TYPE_REFERENCE"
            elif not candidates and "." not in target.rsplit("/", 1)[-1]:
                state = "PACKAGE_REFERENCE"
            elif not candidates and target.startswith(("/Engine/", "/Niagara/")):
                state = "ENGINE_CONTRACT_REQUIRED"
            edges.append({"source": str(path), "pointer": pointer, "target": target,
                          "state": state, "candidates": sorted(map(str, candidates))})
            if len(edges) > 100000:
                raise UEAssetError("PREFLIGHT_EDGE_BUDGET_EXCEEDED")
            if len(candidates) == 1:
                pending.extend(candidates - visited)
    coverage = audit_contracts(sorted(visited))
    groups = defaultdict(list)
    for row in coverage["rows"]:
        groups[(row["kind"], str(row["capability"]), row["reason"])].append(row["id"])
    blockers = [{"kind": key[0], "capability": key[1], "reason": key[2],
                 "occurrences": len(ids), "coverage_rows": ids}
                for key, ids in sorted(groups.items())]
    material_plans = []
    # A renderer may use a base Material directly, without a MaterialInstance.
    # Only plan identities referenced by the root effect itself: planning every
    # transitive parent would compile branches not used by this effect.
    direct_targets = {target for target, _pointer in _references(documents[root])}
    for renderer in documents[root].get("renderers", []):
        direct_targets.update(ref for ref in renderer.get("references", [])
                              if isinstance(ref, str) and ref.startswith("/"))
        material = renderer.get("material")
        if isinstance(material, dict) and isinstance(material.get("object"), str):
            direct_targets.add(material["object"])
    direct_targets.update(row["material"] for row in
                          documents[root].get("mesh_material_slots", [])
                          if row.get("status") == "VERIFIED_SINGLE_SLOT")
    for path in sorted(visited):
        data = documents[path]
        if (data.get("graph", {}).get("material_outputs")
                and not data.get("material_instances")
                and any(candidates_for(target) == {path} for target in direct_targets)):
            try:
                expanded, function_receipts = expand_functions(data, contracts=documents.values(),
                                                               mount_roots=mount_roots)
                plan = plan_material(expanded, mount_roots=mount_roots)
                plan["function_expansion"] = function_receipts
                material_plans.append({"source_kind": "DIRECT_MATERIAL",
                                       "material": str(path), "plan": plan})
            except UEAssetError as exc:
                material_plans.append({"source_kind": "DIRECT_MATERIAL",
                                       "material": str(path), "status": "BLOCKED",
                                       "reason": str(exc)})
        for instance in data.get("material_instances", []):
            if not any(candidates_for(target)=={path} for target in direct_targets):
                continue # Transitive parent MI is a dependency, not another selected shader.
            parent = instance.get("parent", {}).get("object")
            candidates = candidates_for(parent)
            if len(candidates) != 1:
                material_plans.append({"instance": str(path), "status": "BLOCKED",
                                       "reason": "MATERIAL_PARENT_UNRESOLVED", "parent": parent})
                continue
            parent_path = next(iter(candidates))
            try:
                parent_document=documents[parent_path];effective=data;chain_receipt=None
                if parent_document.get('material_instances'):
                    parent_document,effective,chain_receipt=resolve_instance_chain(path,documents,candidates_for)
                expanded, function_receipts = expand_functions(
                    parent_document, effective, contracts=documents.values(), mount_roots=mount_roots)
                plan = plan_material(expanded, effective, mount_roots=mount_roots)
                plan["function_expansion"] = function_receipts
                if chain_receipt:plan['instance_chain']=chain_receipt
                material_plans.append({"instance": str(path), "parent": str(parent_path), "plan": plan})
            except UEAssetError as exc:
                material_plans.append({"instance": str(path), "parent": str(parent_path),
                                       "status": "BLOCKED", "reason": str(exc)})
    return {"schema": "solum.ue-vfx-import-preflight/v1", "status": "BLOCKED",
            "owner": "ueassettool.import_preflight", "reason": "LOWERING_AND_BINDING_NOT_VERIFIED",
            "expected": "resolved dependencies and executable material/motion contracts",
            "actual": "decoded-contract inventory", "action": "BLOCK_PACKAGE_AND_CAPTURE",
            "root": str(root), "scope": "CONSERVATIVE_SERIALIZED_REFERENCES_NOT_ACTIVE_GRAPH_REACHABILITY",
            "ready_for_capture": False,
            "contracts": [{"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(visited)],
            "dependency_counts": dict(Counter(e["state"] for e in edges)),
            "dependencies": edges, "capability_blockers": blockers, "coverage": coverage,
            "material_plans": material_plans,
            "limitations": ["Raw package acquisition is importer-owned, not this decoded-contract preflight",
                            "Package imports and engine symbols remain explicit",
                            "Serialized inactive branches may be included", "No runtime executor certification"]}
