#!/usr/bin/env python3
"""Convert a bounded GLB primitive, preserving authored color and UV provenance (V3)."""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import struct
import hashlib


MAGIC = b"SVXMESH3"
VERSION = 3
COMPONENTS = 8  # xyz, uv, normal xyz
GLB_JSON = 0x4E4F534A
GLB_BIN = 0x004E4942


def read_glb(path: pathlib.Path) -> tuple[dict, bytes]:
    payload = path.read_bytes()
    if len(payload) < 20 or struct.unpack_from("<4sII", payload, 0)[:2] != (b"glTF", 2):
        raise ValueError("vfx_mesh_glb_header_invalid")
    total = struct.unpack_from("<I", payload, 8)[0]
    if total != len(payload):
        raise ValueError("vfx_mesh_glb_length_mismatch")
    offset = 12
    document = None
    binary = None
    while offset < total:
        if offset + 8 > total:
            raise ValueError("vfx_mesh_glb_chunk_header_truncated")
        length, kind = struct.unpack_from("<II", payload, offset)
        offset += 8
        if offset + length > total:
            raise ValueError("vfx_mesh_glb_chunk_truncated")
        chunk = payload[offset:offset + length]
        offset += length
        if kind == GLB_JSON and document is None:
            document = json.loads(chunk.rstrip(b"\0 ").decode("utf-8"))
        elif kind == GLB_BIN and binary is None:
            binary = chunk
    if document is None or binary is None:
        raise ValueError("vfx_mesh_glb_chunks_missing")
    return document, binary


def accessor(document: dict, binary: bytes, index: int, expected_type: str,
             expected_component: int) -> list[tuple[float, ...] | int]:
    item = document["accessors"][index]
    if item.get("type") != expected_type or item.get("componentType") != expected_component:
        raise ValueError("vfx_mesh_accessor_contract_unsupported")
    normalized = item.get("normalized", False)
    if item.get("sparse") is not None or (normalized and expected_component not in (5121, 5123)):
        raise ValueError("vfx_mesh_accessor_encoding_unsupported")
    view = document["bufferViews"][item["bufferView"]]
    if view.get("buffer", 0) != 0:
        raise ValueError("vfx_mesh_external_buffer_unsupported")
    widths = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
    width = widths[expected_type]
    formats = {5121: "B", 5123: "H", 5125: "I", 5126: "f"}
    scalar_bytes = struct.calcsize("<" + formats[expected_component])
    packed_bytes = width * scalar_bytes
    stride = view.get("byteStride", packed_bytes)
    if stride < packed_bytes:
        raise ValueError("vfx_mesh_accessor_stride_invalid")
    base = view.get("byteOffset", 0) + item.get("byteOffset", 0)
    count = item["count"]
    end = base + (count - 1) * stride + packed_bytes
    if (count <= 0 or count > 65535 or base < view.get("byteOffset", 0)
            or end > len(binary) or end > view.get("byteOffset", 0) + view["byteLength"]):
        raise ValueError("vfx_mesh_accessor_bounds_invalid")
    fmt = "<" + formats[expected_component] * width
    result: list[tuple[float, ...] | int] = []
    for element in range(count):
        values = struct.unpack_from(fmt, binary, base + element * stride)
        if normalized:
            divisor = 255.0 if expected_component == 5121 else 65535.0
            values = tuple(v / divisor for v in values)
        result.append(values[0] if width == 1 else values)
    return result


def convert(source: pathlib.Path, destination: pathlib.Path, *, require_color=False) -> None:
    document, binary = read_glb(source)
    meshes = document.get("meshes", [])
    if len(meshes) != 1 or len(meshes[0].get("primitives", [])) != 1:
        raise ValueError("vfx_mesh_requires_one_primitive")
    primitive = meshes[0]["primitives"][0]
    if primitive.get("mode", 4) != 4 or "indices" not in primitive:
        raise ValueError("vfx_mesh_requires_indexed_triangles")
    attributes = primitive.get("attributes", {})
    if not all(name in attributes for name in ("POSITION", "NORMAL", "TEXCOORD_0")):
        raise ValueError("vfx_mesh_required_attributes_missing")
    positions = accessor(document, binary, attributes["POSITION"], "VEC3", 5126)
    normals = accessor(document, binary, attributes["NORMAL"], "VEC3", 5126)
    uvs = accessor(document, binary, attributes["TEXCOORD_0"], "VEC2", 5126)
    tangents = None
    if "TANGENT" in attributes:
        tangents = accessor(document, binary, attributes["TANGENT"], "VEC4", 5126)
        if len(tangents) != len(positions):
            raise ValueError("vfx_mesh_tangent_count_mismatch")
        for tangent, normal in zip(tangents, normals):
            if (any(not math.isfinite(v) for v in tangent)
                    or abs(sum(v*v for v in tangent[:3])-1) > .01
                    or abs(sum(t*n for t,n in zip(tangent[:3], normal))) > .001
                    or abs(abs(tangent[3])-1) > .00001):
                raise ValueError("vfx_mesh_authored_tangent_invalid")
    index_type = document["accessors"][primitive["indices"]]["componentType"]
    if index_type not in (5123, 5125):
        raise ValueError("vfx_mesh_index_encoding_unsupported")
    indices = accessor(document, binary, primitive["indices"], "SCALAR", index_type)
    colors = None
    if "COLOR_0" in attributes:
        color_meta = document["accessors"][attributes["COLOR_0"]]
        kind, component = color_meta["type"], color_meta["componentType"]
        if kind not in ("VEC3", "VEC4") or component not in (5121, 5123, 5126):
            raise ValueError("vfx_mesh_color_encoding_unsupported")
        if component != 5126 and not color_meta.get("normalized"):
            raise ValueError("vfx_mesh_integer_color_not_normalized")
        colors = accessor(document, binary, attributes["COLOR_0"], kind, component)
        colors = [(*c, 1.0) if len(c) == 3 else c for c in colors]
        if len(colors) != len(positions) or any(
                not math.isfinite(v) or not 0 <= v <= 1 for c in colors for v in c):
            raise ValueError("vfx_mesh_color_contract_invalid")
    elif require_color:
        raise ValueError("vfx_mesh_required_color_missing")
    if len(positions) != len(normals) or len(positions) != len(uvs):
        raise ValueError("vfx_mesh_attribute_count_mismatch")
    if len(indices) % 3 != 0 or any(index >= len(positions) for index in indices):
        raise ValueError("vfx_mesh_index_contract_invalid")
    # 1: glTF UV as stored. 2: proven UE exporter UV=(u,1-v), still stored unchanged.
    # Conversion back to UE material coordinates belongs to material lowering, exactly once.
    convention = document.get("extras", {}).get("uvConvention")
    if convention is None and document.get("asset", {}).get("generator") == "SOLUM UE Asset Truth Reader":
        convention = "UE_TO_GLTF_FLIP_V"
    if convention not in (None, "GLTF", "UE_TO_GLTF_FLIP_V"):
        raise ValueError("vfx_mesh_uv_convention_unsupported")
    uv_code = 2 if convention == "UE_TO_GLTF_FLIP_V" else 1
    version = 4 if tangents is not None else VERSION
    magic = b"SVXMESH4" if tangents is not None else MAGIC
    components = COMPONENTS + (4 if colors is not None else 0) + (4 if tangents is not None else 0)
    output = bytearray(struct.pack(
        "<8sIIIII", magic, version, len(positions), len(indices), components, uv_code))
    for i, (position, uv, normal) in enumerate(zip(positions, uvs, normals)):
        values = (*position, *uv, *normal, *(colors[i] if colors is not None else ()),
                  *(tangents[i] if tangents is not None else ()))
        if any(not math.isfinite(v) or abs(v) > 65536 for v in values):
            raise ValueError("vfx_mesh_nonfinite_or_unbounded")
        output.extend(struct.pack("<%df" % components, *values))
    output.extend(struct.pack("<%dH" % len(indices), *indices))
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_bytes(output)
    temporary.replace(destination)
    print(
        f"SOLUM_VFX_INDEXED_MESH=PASS vertices={len(positions)} "
        f"indices={len(indices)} color={colors is not None} uvConvention={uv_code} "
        f"bytes={len(output)} output={destination}"
    )


def mounted_source_identity(asset, object_path, manifest_path):
    """Bind an explicitly relocated input package by its original bytes."""
    manifest_path=pathlib.Path(manifest_path)
    if manifest_path.stat().st_size>8*1024*1024:
        raise ValueError('vfx_built_mesh_input_manifest_budget')
    document=json.loads(manifest_path.read_text())
    if document.get('schema')!='SOLUM_UE_EDITOR_BATCH_INPUT_V1' or not object_path.startswith('/Game/'):
        raise ValueError('vfx_built_mesh_input_manifest_required')
    package,name=object_path.rsplit('.',1)
    path=package.removeprefix('/Game/')+'.uasset'
    parts=path.split('/')
    if any(part in ('','..','.') for part in parts) or '\\' in path or name!=pathlib.Path(path).stem:
        raise ValueError('vfx_built_mesh_mounted_object_invalid')
    rows=[row for row in document['files'] if row['path']==path]
    sha=hashlib.sha256(asset.read_bytes()).hexdigest()
    if len(rows)!=1 or rows[0]['sha256']!=sha or rows[0]['bytes']!=asset.stat().st_size:
        raise ValueError('vfx_built_mesh_mounted_source_bytes_mismatch')
    return dict(manifest=str(manifest_path),manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
                input_path=path,input_sha256=sha,mounted_package=package,saved_engine=rows[0]['saved_engine'])


def convert_built_lod(source: pathlib.Path,destination: pathlib.Path,asset: pathlib.Path,
                      collection: pathlib.Path, *, input_manifest=None) -> dict:
    """Actual pinned UE built LOD, not the pre-build MeshDescription.
    V5 preserves signed-byte quantized tangent frames WITHOUT repair. Strict
    V4 authored-float admission remains unchanged. Source winding/normal
    disagreements are measured and retained, not silently flipped or unlit.
    """
    raw=source.read_bytes();d=json.loads(raw);receipt=json.loads(collection.read_text())
    captured_resource=receipt.get('schema')=='solum.recorded-capture-resource-collection/v1'
    if captured_resource:
        authority_path=pathlib.Path(receipt['execution_receipt'])
        if hashlib.sha256(authority_path.read_bytes()).hexdigest()!=receipt['execution_receipt_sha256']:
            raise ValueError('vfx_built_mesh_capture_execution_receipt_stale')
        authority=json.loads(authority_path.read_text())
        if (authority.get('input_files_unchanged') is not True or authority.get('original_assets_resaved') is not False
                or authority.get('editor_exit')!=0 or receipt.get('particles_recaptured') is not True
                or receipt.get('old_capture_context_certified') is not False
                or not receipt.get('engine_version','').startswith('5.1.')
                or receipt['engine_version']!=authority.get('editor_version')):
            raise ValueError('vfx_built_mesh_fresh_capture_authority_required')
        try:relative=source.resolve().relative_to(collection.parent.resolve()).as_posix()
        except ValueError:raise ValueError('vfx_built_mesh_capture_source_path_mismatch') from None
        expected=receipt['files'].get(relative)
    elif receipt.get('schema')=='solum.recorded-catalog-resource-collection/v1':
        if (not receipt.get('submitted_source_sha256') or not receipt.get('authority_sha256')
                or receipt.get('particles_recaptured') is not False
                or receipt.get('old_capture_context_certified') is not False):
            raise ValueError('vfx_built_mesh_catalog_source_authority_required')
        try:relative=source.resolve().relative_to(collection.parent.resolve()).as_posix()
        except ValueError:raise ValueError('vfx_built_mesh_catalog_source_path_mismatch') from None
        expected=receipt['files'].get(relative)
    else:expected=receipt['resource_files'].get('built_mesh.json')
    if not expected or hashlib.sha256(raw).hexdigest()!=expected['sha256']:
        raise ValueError('vfx_built_mesh_source_receipt_required')
    if d.get('schema')!='SOLUM_UE51_BUILT_LOD0_V1' or d.get('status')!='BUILT_RENDER_DATA_EXPORTED_NOT_SOLUM_EXECUTED' or d.get('lod')!=0:
        raise ValueError('vfx_built_mesh_source_lod_required')
    vertices=d['vertices_ue_cm_normal_uv_tangent_sign_color'];indices=d['indices'];sections=d['sections']
    if not 3<=len(vertices)<=65535 or not 3<=len(indices)<=393216 or len(indices)%3:
        raise ValueError('vfx_built_mesh_geometry_budget')
    slot=sections[0].get('material_index') if len(sections)==1 else None
    slots=d.get('source_static_material_slots')
    if (len(sections)!=1 or type(slot) is not int or slot<0
            or sections[0]!=dict(material_index=slot,first_index=0,triangles=len(indices)//3)
            or (slot!=0 and (not isinstance(slots,list) or slot>=len(slots)))):
        raise ValueError('vfx_built_mesh_single_material_section_required')
    if any(type(i)!=int or not 0<=i<len(vertices) for i in indices):raise ValueError('vfx_built_mesh_index_invalid')
    capture_only=asset is None
    if capture_only and (not captured_resource or not d['object'].startswith('/Engine/') or d.get('original_saved') is not False):
        raise ValueError('vfx_built_mesh_capture_only_engine_resource_required')
    mapping=mounted_source_identity(asset,d['object'],input_manifest) if input_manifest and not capture_only else None
    if not capture_only and asset.suffix!='.uasset':raise ValueError('vfx_built_mesh_asset_identity_required')
    if mapping is None and not capture_only:
        source_parts=asset.parts;positions=[i for i,v in enumerate(source_parts) if v=='Content']
        if len(positions)!=1:raise ValueError('vfx_built_mesh_asset_identity_required')
        package='/Game/'+pathlib.PurePath(*source_parts[positions[0]+1:]).with_suffix('').as_posix()
        if d['object']!=package+'.'+asset.stem:raise ValueError('vfx_built_mesh_source_identity_mismatch')
    output=bytearray(struct.pack('<8sIIIII',b'SVXMESH5',5,len(vertices),len(indices),16,2));mapped=[]
    quantization_error=(3**.5)/127+3/(4*127**2)
    for v in vertices:
        if len(v)!=16 or any(not math.isfinite(x) or abs(x)>65536 for x in v):raise ValueError('vfx_built_mesh_vertex_invalid')
        n,t=v[3:6],v[8:11]
        if any(abs(x*127-round(x*127))>1e-4 for x in (*n,*t)):
            raise ValueError('vfx_built_mesh_signed_byte_tangent_grid_required')
        if abs(sum(x*x for x in n)-1)>quantization_error or abs(sum(x*x for x in t)-1)>quantization_error or abs(sum(x*y for x,y in zip(n,t)))>quantization_error:
            raise ValueError('vfx_built_mesh_quantized_frame_error_exceeded')
        if abs(abs(v[11])-1)>1e-5 or any(not 0<=x<=1 for x in v[12:16]):raise ValueError('vfx_built_mesh_color_or_sign_invalid')
        row=(v[1]*.01,v[2]*.01,-v[0]*.01,v[6],1-v[7],n[1],n[2],-n[0],*v[12:16],t[1],t[2],-t[0],-v[11])
        mapped.append(row);output.extend(struct.pack('<16f',*row))
    output.extend(struct.pack('<%dH'%len(indices),*indices))
    bounds_min=[min(v[a] for v in mapped) for a in range(3)];bounds_max=[max(v[a] for v in mapped) for a in range(3)]
    source_info=dict(path=str(source if capture_only else asset),
        object_name=d['object'].rsplit('.',1)[1] if mapping or capture_only else asset.stem,
        sha256=expected['sha256'] if capture_only else hashlib.sha256(asset.read_bytes()).hexdigest(),
        built_capture=str(source),built_capture_sha256=expected['sha256'],collection=str(collection),collection_sha256=hashlib.sha256(collection.read_bytes()).hexdigest(),
        authority='ACTUAL_UE51_FStaticMeshLODResources_LOD0_SOURCE_INPUT_UNCHANGED')
    if mapping:source_info['input_mapping']=mapping
    if capture_only:
        # Built bytes + loaded object identity are source truth for this fresh
        # fixture. Do not label a local stock .uasset hash as remote bytes.
        source_info['captured_resource_identity']=dict(object=d['object'],engine_version=receipt['engine_version'],
            runtime_package_bytes_sha256=None,old_capture_context_certified=False,
            execution_receipt=receipt['execution_receipt'],execution_receipt_sha256=receipt['execution_receipt_sha256'])
    if 'source_static_material_slots' in d:
        source_info['source_static_material_slots']=d['source_static_material_slots']
    metadata=dict(source=source_info,geometry=dict(vertex_count=len(vertices),triangle_count=len(indices)//3,
        bounds_min=bounds_min,bounds_max=bounds_max,primitive_count=1,source_sections=sections,
        source_frame_contract='SIGNED_BYTE127_QUANTIZATION_PRESERVED_V5',
        source_winding_preserved=True,source_normals_repaired=False,source_tangents_repaired=False,
        normal_tangent_dot_max=max(abs(sum(x*y for x,y in zip(v[3:6],v[8:11]))) for v in vertices)))
    destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(output)
    destination.with_suffix('.mesh.json').write_text(json.dumps(metadata,indent=2)+'\n')
    return metadata


def convert_catalog_built_lods(collection, destination, input_manifest, package_index):
    """One shared conversion batch; do not abort after a bad mesh sibling."""
    collection,destination,input_manifest,package_index=map(pathlib.Path,(collection,destination,input_manifest,package_index))
    receipt=json.loads(collection.read_text());root=collection.parent
    if receipt.get('schema')!='solum.recorded-catalog-resource-collection/v1':
        raise ValueError('vfx_built_mesh_catalog_collection_required')
    index_path=root/'catalog_resource_index.json'
    if receipt['files']['catalog_resource_index.json']['sha256']!=hashlib.sha256(index_path.read_bytes()).hexdigest():
        raise ValueError('vfx_built_mesh_catalog_index_hash_mismatch')
    index=json.loads(index_path.read_text());manifest=json.loads(input_manifest.read_text())
    packages=json.loads(package_index.read_text())['packages']
    rows=[];errors=[];destination.mkdir(parents=True,exist_ok=True)
    result=dict(schema='solum.recorded-catalog-built-mesh-preparation/v1',rows=rows,errors=errors,
                collection=str(collection),source_collection_sha256=hashlib.sha256(collection.read_bytes()).hexdigest(),
                status='CONVERTING_NOT_DRAWN')
    def save():
        target=destination/'mesh_preparation.json';temporary=target.with_suffix('.tmp')
        temporary.write_text(json.dumps(result,indent=2)+'\n');temporary.replace(target)
    for row in index['meshes']:
        identity=row['object']
        try:
            relative=identity.rsplit('.',1)[0].removeprefix('/Game/')+'.uasset'
            inputs=[r for r in manifest['files'] if r['path']==relative]
            if len(inputs)!=1:raise ValueError('vfx_built_mesh_mounted_input_unavailable')
            original=[r for r in packages if r['sha256']==inputs[0]['sha256']]
            if len(original)!=1:raise ValueError('vfx_built_mesh_original_package_ambiguous')
            source=root/row['file'];payload=destination/(hashlib.sha256(identity.encode()).hexdigest()[:32]+'.svxm3')
            metadata=convert_built_lod(source,payload,pathlib.Path(original[0]['absolute_path']),collection,input_manifest=input_manifest)
            rows.append(dict(object=identity,payload=str(payload),metadata=str(payload.with_suffix('.mesh.json')),
                             sha256=hashlib.sha256(payload.read_bytes()).hexdigest(),
                             metadata_sha256=hashlib.sha256(payload.with_suffix('.mesh.json').read_bytes()).hexdigest(),geometry=metadata['geometry']))
        except (OSError,ValueError,KeyError,TypeError) as error:
            reason=str(error) if isinstance(error,ValueError) and str(error).startswith('vfx_built_mesh_') else type(error).__name__
            errors.append(dict(OWNER='RecordedCatalogBuiltMesh',REASON_CODE=reason,INPUT_STATE=identity,
                EXPECTED='Receipt-bound built LOD and original source bytes',ACTUAL='Mesh quarantined',
                ACTION_TAKEN='Keep independent conversions; no geometry repair or material substitution'))
        save()
    result['status']='PARTIAL_MESH_REJECTS' if errors else 'BUILT_MESHES_CONVERTED_NOT_DRAWN';save()
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("destination", type=pathlib.Path)
    parser.add_argument("--require-color", action="store_true")
    parser.add_argument('--ue-built-lod',action='store_true')
    parser.add_argument('--source-asset',type=pathlib.Path)
    parser.add_argument('--capture-only-engine-resource',action='store_true')
    parser.add_argument('--collection-receipt',type=pathlib.Path)
    parser.add_argument('--input-manifest',type=pathlib.Path)
    parser.add_argument('--catalog-built-lods',action='store_true')
    parser.add_argument('--package-index',type=pathlib.Path)
    arguments = parser.parse_args()
    if arguments.catalog_built_lods:
        if not arguments.input_manifest or not arguments.package_index:parser.error('catalogue requires --input-manifest/--package-index')
        result=convert_catalog_built_lods(arguments.source,arguments.destination,arguments.input_manifest,arguments.package_index)
        print(json.dumps(dict(status=result['status'],converted=len(result['rows']),errors=result['errors'])))
    elif arguments.ue_built_lod:
        if (not arguments.source_asset and not arguments.capture_only_engine_resource) or not arguments.collection_receipt:
            parser.error('built LOD requires source asset or explicit capture-only Engine resource, and collection receipt')
        metadata=convert_built_lod(arguments.source,arguments.destination,arguments.source_asset,arguments.collection_receipt,input_manifest=arguments.input_manifest)
        print(json.dumps(dict(status='UE_BUILT_LOD_PRESERVED_NOT_DRAWN',geometry=metadata['geometry'])))
    else:convert(arguments.source, arguments.destination, require_color=arguments.require_color)


if __name__ == "__main__":
    main()
