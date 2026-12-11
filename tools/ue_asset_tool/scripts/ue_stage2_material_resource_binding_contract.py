"""Selected authored Niagara material-object binding, not shading/execution parity."""
import hashlib
import json
from pathlib import Path

import ue_stage2_mesh_resource_contract as mesh
import ue_stage2_material_instance_chain as mi
from ue_stage2_curve_default_store import array_entries
from ue_stage2_renderer_policy_contract import struct_fields
from ue_stage2_status_ready import digest, publish_version_proof, version_rule_proven

VERSION = mesh.VERSION

def native_materials(data, cache):
    # Reuse acquisition/source/manifest identity gate; mesh payload is not shading proof.
    mesh.native_meshes(data, cache)
    manifest = json.loads((cache/'manifest.json').read_bytes())
    result = {}
    for entry in manifest['files']:
        name = entry['file']
        if not name.startswith('materials/'):
            continue
        if Path(name).is_absolute() or '..' in Path(name).parts:
            raise ValueError('MATERIAL_BINDING_UNSAFE_PATH')
        raw = (cache/name).read_bytes()
        if len(raw) != entry['bytes'] or hashlib.sha256(raw).hexdigest() != entry['sha256']:
            raise ValueError('MATERIAL_BINDING_NATIVE_HASH_CHANGED')
        row = json.loads(raw)
        if (row['status'] != 'NATIVE_VARIANT_CAPTURED' or row['path'] in result
                or row['proof_credit'] != 0 or not row['base_material'] or not row['static_owner']):
            raise ValueError('MATERIAL_BINDING_NATIVE_IDENTITY_CHANGED')
        result[row['path']] = dict(row=row, sha256=entry['sha256'], member=entry['member'])
    if len(result) != data['stage2_material_variant_acquisition']['material_count']:
        raise ValueError('MATERIAL_BINDING_NATIVE_SCOPE_CHANGED')
    return result

def selected(data, roots):
    items = data['stage2_active_dependency_worklist']['items']
    result = {}
    for effect in data['effects']:
        if effect['saved_engine'] != VERSION:
            continue
        raw = {r['path']: (em, r) for em in roots[effect['asset_path']]['emitters'] for r in em['renderers']}
        for emitter in effect['emitters']:
            for renderer in emitter['renderers']:
                p = renderer['source_properties']
                if not emitter['enabled'] or p.get('bIsEnabled') != 'True':
                    continue
                cls = renderer['class']
                if cls.removeprefix('/Script/Niagara.') not in mesh.owner.CLASSES:
                    continue  # Ribbon/default and Component own separate contracts.
                if renderer['path'] not in raw:
                    raise ValueError('MATERIAL_BINDING_RAW_OWNER_MISSING')
                mesh.owner.verify_raw_consumer(effect, emitter, renderer, *raw[renderer['path']])
                keys = []
                if cls.endswith('NiagaraSpriteRendererProperties'):
                    binding = struct_fields(p['MaterialUserParamBinding'])
                    if struct_fields(binding['Parameter']).get('Name', 'None') != 'None':
                        raise ValueError('MATERIAL_BINDING_LIVE_USER_PARAMETER_UNASSESSED')
                    if p['Material'] == 'None':
                        continue  # No authored object; class fallback contract, not resource proof.
                    keys.append(mi.reference(p['Material']))
                    required = ('Material', 'MaterialUserParamBinding')
                    route = 'SPRITE_USER_THEN_AUTHORED'
                else:
                    if p['bOverrideMaterials'] != 'True':
                        # Current material inherited from mesh sections needs native-slot join.
                        # Do not manufacture a direct resource proof from the declaration list.
                        continue
                    entries = array_entries(p['OverrideMaterials'])
                    if not entries:
                        raise ValueError('MATERIAL_BINDING_EMPTY_OVERRIDE')
                    for entry in entries:
                        fields = struct_fields(entry)
                        binding = struct_fields(fields.get('UserParamBinding', '()'))
                        if struct_fields(binding.get('Parameter', '()')).get('Name', 'None') != 'None':
                            raise ValueError('MATERIAL_BINDING_LIVE_USER_PARAMETER_UNASSESSED')
                        keys.append(mi.reference(fields.get('ExplicitMat')))
                    required = ('bOverrideMaterials', 'OverrideMaterials', 'Meshes')
                    route = 'MESH_INDEXED_EXPLICIT_OVERRIDE'
                for prop in required:
                    key = 'RENDERER_PROPERTY::'+cls+'::'+prop
                    if not version_rule_proven(items[key]['control']['version_proofs'][VERSION]):
                        raise ValueError('MATERIAL_BINDING_PROPERTY_PREREQUISITE_MISSING:'+key)
                declarations = [r for r in effect['renderer_resource_requirements']
                                if r['renderer'] == renderer['path'] and r['emitter'] == emitter['instance']]
                if len(declarations) != 1 or not set(keys) <= set(declarations[0]['resources']):
                    raise ValueError('MATERIAL_BINDING_DECLARED_RESOURCE_JOIN_CHANGED')
                for slot, path in enumerate(keys):
                    result.setdefault(path, []).append(dict(effect=effect['asset_path'],
                        renderer=renderer['path'], emitter=emitter['instance'], slot=slot,
                        route=route, source_properties_sha256=digest(p)))
    if not result:
        raise ValueError('MATERIAL_BINDING_EMPTY_SELECTED_SCOPE')
    return result

def build(data, source_root, native_cache, roots, raw_refs, audit):
    mesh.owner.verify_sources(source_root)
    authority = data['stage2_material_instance_chain_audit']
    if digest(audit) != digest(json.loads(Path(authority['audit_path']).read_bytes())):
        raise ValueError('MATERIAL_BINDING_AUDIT_CHANGED')
    if hashlib.sha256(Path(authority['audit_path']).read_bytes()).hexdigest() != authority['audit_sha256']:
        raise ValueError('MATERIAL_BINDING_AUDIT_AUTHORITY_CHANGED')
    cpp = (source_root/mesh.owner.SOURCE_DIR/'NiagaraRenderer.cpp').read_text()
    sprite = (source_root/mesh.owner.SOURCE_DIR/'NiagaraSpriteRendererProperties.cpp').read_text()
    for text in ('InProps->GetUsedMaterials(Emitter, BaseMaterials_GT);',
                 'if (!IsMaterialValid(Mat))', 'Mat = UMaterial::GetDefaultMaterial(MD_Surface);',
                 'InController.GetMaterialOverride(InProps, Index)'):
        if text not in cpp:
            raise ValueError('MATERIAL_BINDING_RENDERER_SOURCE_CHANGED')
    if 'OutMaterials.Add(MaterialInterface ? MaterialInterface : ToRawPtr(Material));' not in sprite:
        raise ValueError('MATERIAL_BINDING_SPRITE_SOURCE_CHANGED')
    native = native_materials(data, native_cache)
    consumers = selected(data, roots)
    items = data['stage2_active_dependency_worklist']['items']
    scope = {e['asset_path'] for e in data['effects'] if e['saved_engine'] == VERSION}
    closed, missing = [], []
    for path, rows in sorted(consumers.items()):
        key = 'RENDERER_RESOURCE::'+path
        if key not in items:
            raise ValueError('MATERIAL_BINDING_RESOURCE_REQUIREMENT_MISSING')
        if {r['effect'] for r in rows} != set(items[key]['effect_refs']) & scope:
            missing.append(dict(key=key, reason='OTHER_CONSUMER_BINDING_UNASSESSED'))
            continue
        if path not in native:
            missing.append(dict(key=key, reason='NATIVE_OBJECT_IDENTITY_MISSING'))
            continue
        receipt = native[path]
        chain = 'MATERIAL_CHAIN_OBJECT::'+path
        chain_row = items[chain]['control']['version_proofs'][VERSION]
        is_base = receipt['row']['base_material'] == path and receipt['row']['static_owner'] == path
        # Direct base-object identity is independent of its authored expression graph.
        # MI parent/static-owner binding still requires the separately proved chain.
        if not is_base and not version_rule_proven(chain_row):
            missing.append(dict(key=key, reason='MATERIAL_CHAIN_SOURCE_CONTRACT_UNPROVEN'))
            continue
        instance = audit['instances'].get(chain)
        if receipt['row']['base_material'] != path and instance is None:
            raise ValueError('MATERIAL_BINDING_SOURCE_INSTANCE_AUDIT_MISSING')
        if instance and (instance['base'], instance['static_owner']) != (
                receipt['row']['base_material'], receipt['row']['static_owner']):
            raise ValueError('MATERIAL_BINDING_NATIVE_BASE_OWNER_MISMATCH')
        rule = dict(
            inputs='Exact raw enabled source renderer/emitter owner and saved material UObject reference, current emitter binding store/controller; native material object identity',
            defaults_overrides='Unnamed user material binding uses authored explicit object. Sprite user binding first then Material; mesh OverrideMaterials indexed over existing slots, user binding first then ExplicitMat then original. No missing object guessed',
            branch='GetUsedMaterials resolves UObject; renderer IsMaterialValid gate may replace invalid resource with DefaultSurface. NeedsMIDs and nonMID permit controller override. Source-path validity is conditional on actual runtime resource/usage, not a guaranteed visual draw',
            ordering='Renderer current properties -> selected material slot -> parent/static owner resolution -> IsMaterialValid/default -> controller material override -> relevance and render proxy. Base graph/texture/shader execution independently required',
            time='Renderer initialization/recreation and actual emitter/controller current binding; runtime changed parameters/material overrides are typed external inputs, not absent by assumption',
            units='Integer material-slot indexes; scalar/vector/texture values retain independent material-chain typed units',
            space='Material-object binding does not transform particles, geometry, camera or UVs',
            rng='No random material-object selection in this source route',
            state='Renderer owns base material references/relevance; native Editor variant snapshot is evidence of object/base/static identity only, not selected runtime VF/permutation parity',
            outputs='Exact source authored material-object binding for listed consumers; full shader evaluation/compiled selected shader/cooked target/actual pixels NOT_CERTIFIED',
            side_effects='Source validity fallback/controller replacement and renderer material relevance. No authored material mutation or world simulation',
            resource_binding=dict(path=path, consumers=rows, base=receipt['row']['base_material'], static_owner=receipt['row']['static_owner'], native_snapshot_sha256=receipt['sha256']),
            typed_external_inputs='Actual initialized material/emitter/controller, usage validity, optional live user/controller overrides, featurelevel/platform, parent shader inputs and render proxy; no mock values substituted',
            limits='BINDING_NOT_SHADER_PARITY; default-Lit requirements remain open')
        refs = list(raw_refs)+['UE_COMMIT:'+mesh.COMMIT, 'MI_AUDIT_SHA256:'+authority['audit_sha256'],
                'NATIVE_MATERIAL_IDENTITY:'+receipt['member']+':sha256='+receipt['sha256'],
                'INDEPENDENT_SHADER_REQUIREMENT:'+chain]
        refs += [str(mesh.owner.SOURCE_DIR/name)+':sha256='+sha for name,sha in mesh.owner.FILES.items()]
        publish_version_proof(data, key, VERSION, rule, refs,
            ['test_ue_stage2_material_resource_binding_contract.py'], 'ue_stage2_material_resource_binding_v1')
        closed.append(key)
    return dict(keys=closed, missing=missing,
                links=sum(len(set(items[k]['effect_refs']) & scope) for k in closed),
                status='SOURCE_OBJECT_BINDING_NOT_SHADER_EXECUTION')
