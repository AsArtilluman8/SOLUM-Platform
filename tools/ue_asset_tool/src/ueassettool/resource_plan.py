"""Prepare exact UE texture dependencies once, without asset-specific lookup rules.

This stage proves resource identity and bytes only. It does not grant a VFX runtime
binding or make a blocked material executable.
"""
from collections import Counter
from pathlib import Path, PurePosixPath
import hashlib
import tempfile

from .media import export_media
from .errors import FormatError, BoundsError
from .texture_precision import (convert_png16_rgba_unorm_to_half, convert_png16_g16_unorm_to_float32,
                                validate_source_rgba16f_transport)
from .material_plan import source_matches_mount_reference


_TEXTURE_SUFFIX_FORMAT = {".png": "PNG", ".npy": "NPY", ".hdr": "HDR"}

def normal_source_encoding(snapshot):
    """Raw TextureSource RGBA is not cooked DXT5's alpha/green payload.

    Caller must independently bind the same raw/precision-preserving transport.
    Source build transforms, other versions and unknown metadata stay rejected.
    """
    if (not isinstance(snapshot, dict)
            or not str(snapshot.get('engine', '')).startswith('5.1.')
            or snapshot.get('class') != 'Texture2D'
            or snapshot.get('source_format') not in ('TSF_RGBA8', 'TSF_BGRA8', 'TSF_RGBA16')
            or snapshot.get('compression') != 'TC_Normalmap'
            or snapshot.get('srgb') is not False or snapshot.get('flip_green') is not False
            or snapshot.get('pixel_transport') != 'RAW_TEXTURE_SOURCE_RGBA'):
        return None
    return 'RG'


def prepare_normal_sampling_inputs(document, plans, mount_roots=None, *, include_all_textures=False):
    """Read bounded original texture properties, not re-export images/graphs.

    This is a source sampling producer for compile_material_stages. It proves
    encoding requirements only, never texture upload or final pixel parity.
    """
    from .package import UnrealPackage
    from .properties import PropertyParser
    content = source_content_root(document)
    from .media import _texture_sampling_contract
    selected, normal_selected = set(), set()
    for plan in plans:
        overrides = {r['name']: r['value'] for r in plan.get('parameter_overrides', [])
                     if r.get('kind') == 'texture'}
        for node in plan.get('nodes', []):
            attrs = node.get('attributes') or {}
            is_normal = attrs.get('SamplerType') == 'SAMPLERTYPE_Normal'
            if not is_normal and not include_all_textures:
                continue
            reference = overrides.get(attrs.get('ParameterName'), attrs.get('Texture'))
            identity = reference.get('object') if isinstance(reference, dict) else None
            if identity:
                selected.add(identity)
                if is_normal:
                    normal_selected.add(identity)
    if len(selected) > 32:
        raise FormatError('NORMAL_SAMPLING_SOURCE_BUDGET')
    encodings, rows, address_modes = {}, [], {}
    for identity in sorted(selected):
        row = {'object': identity, 'encoding': None, 'physical_upload_verified': False}
        parts, mounted = _game_parts(identity), _mounted_parts(identity, mount_roots)
        root = content if parts else Path(mount_roots[mounted[0]]) if mounted else None
        relative = parts if parts else mounted[1] if mounted else None
        source = root.joinpath(*relative).with_suffix('.uasset') if root and relative else None
        try:
            if source is None or not source.is_file():
                raise FormatError('NORMAL_SAMPLING_SOURCE_UNAVAILABLE')
            with UnrealPackage(source, hash_export_payloads=False) as package:
                candidates = [i for i, export in enumerate(package.exports, 1)
                              if export.class_name == 'Texture2D' and package.object_path(i) == identity]
                if len(candidates) != 1:
                    raise FormatError('NORMAL_SAMPLING_SOURCE_IDENTITY_UNVERIFIED')
                parsed = PropertyParser(package).parse_export(candidates[0])
                if parsed.get('parse_status') != 'decoded_properties':
                    raise FormatError('NORMAL_SAMPLING_SOURCE_PROPERTIES_UNVERIFIED')
                values = {p['name']: p['value'] for p in parsed.get('properties', [])
                          if p.get('decode_status') == 'decoded'}
                texture_source = {p['name']: p['value'] for p in
                                  (values.get('Source') or {}).get('properties', [])
                                  if p.get('decode_status') == 'decoded'}
                version = package.summary.saved_by_engine_version
                ue51 = version is not None and (version.major, version.minor) == (5, 1)
                snapshot = {'engine': version.display if version else None,
                    'class': 'Texture2D', 'source_format': texture_source.get('Format'),
                    'compression': values.get('CompressionSettings'), 'srgb': values.get('SRGB'),
                    # Native Texture2D CDO: zero-initialized UTexture bitfield,
                    # not set by UTexture's constructor (Texture.cpp:102-161).
                    'flip_green': values.get('bFlipGreenChannel', False if ue51 else None),
                    'flip_green_basis': 'TAGGED_PROPERTY' if 'bFlipGreenChannel' in values
                                        else 'UE5.1_NATIVE_CDO_ZERO_INIT' if ue51 else 'UNVERIFIED',
                    'pixel_transport': 'RAW_TEXTURE_SOURCE_RGBA'}
                encoding = normal_source_encoding(snapshot)
                sampling = _texture_sampling_contract(values,
                    version.major if version else None, version.minor if version else None, 'Texture2D')
                modes = [sampling['address_u'], sampling['address_v']]
                if all(mode in ('REPEAT', 'MIRROR', 'CLAMP') for mode in modes):
                    address_modes[identity] = modes
                row.update(source_path=str(source), source_sha256=_sha256(source),
                           snapshot=snapshot, encoding=encoding, sampling=sampling,
                           reason_code=None if encoding or identity not in normal_selected
                                       else 'NORMAL_SOURCE_BUILD_OR_ENCODING_UNSUPPORTED')
                if encoding and identity in normal_selected:
                    encodings[identity] = encoding
        except Exception as exc:
            row.update(reason_code='NORMAL_SAMPLING_SOURCE_REJECTED',
                       error_type=type(exc).__name__, error_message=str(exc)[:300])
        rows.append(row)
    return {'schema': 'solum.normal-sampling-source-inputs/v1',
            'encodings': encodings, 'address_modes': address_modes,
            'rows': rows, 'physical_upload_verified': False}


def _export_with_verified_suffix(source, temporary):
    """Let the strict decoder select a different lossless output type when required.

    Most donor textures are PNG. A float CurveAtlas must remain NPY; silently
    converting it to PNG would destroy material inputs. Only the decoder's exact
    suffix mismatch may trigger one retry. All other failures remain blockers.
    """
    suffix = ".png"
    candidate = temporary / ("resource" + suffix)
    try:
        return export_media(source, candidate, kind="texture"), candidate
    except FormatError as error:
        prefix = "requested suffix .png does not match TextureSource "
        if not str(error).startswith(prefix):
            raise
        suffix = str(error)[len(prefix):]
        if suffix not in (".npy", ".hdr"):
            raise
        candidate = temporary / ("resource" + suffix)
        return export_media(source, candidate, kind="texture"), candidate


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def source_g16_sample_channels(row):
    """UE5.1 default desktop build: G16 source is not necessarily a red GPU texture.

    Texture.cpp GetDefaultTextureFormatName picks AutoDXT for ordinary TC_Default;
    TextureFormatDXT copies to BGRA8 via ImageCore (G,G,G,1). Uncompressed G16
    instead has Vulkan ComponentMappingR001. Never infer either from .npy alone.
    Pinned source: bd14f12b6ec2153ef168a4ae958be8f68d3cd68b.
    """
    from .package import UnrealPackage
    from .properties import PropertyParser
    if row.get('source_format')!='TSF_G16':return 'IDENTITY'
    source=Path(row['source_path'])
    if _sha256(source)!=row.get('source_sha256'):raise FormatError('G16_SOURCE_CHANNEL_HASH_CHANGED')
    with UnrealPackage(source,hash_export_payloads=False) as package:
        version=package.summary.saved_by_engine_version
        if version is None or (version.major,version.minor)!=(5,1):
            raise FormatError('G16_SOURCE_CHANNEL_VERSION_UNASSESSED')
        matches=[i for i,e in enumerate(package.exports,1)
                 if e.class_name=='Texture2D' and package.object_path(i)==row['object']]
        if len(matches)!=1:raise FormatError('G16_SOURCE_CHANNEL_IDENTITY_UNASSESSED')
        parsed=PropertyParser(package).parse_export(matches[0])
        if parsed.get('parse_status')!='decoded_properties':raise FormatError('G16_SOURCE_CHANNEL_PROPERTIES_UNASSESSED')
        values={p['name']:p['value'] for p in parsed['properties'] if p.get('decode_status')=='decoded'}
        compression=values.get('CompressionSettings','TC_Default')
        # Source overrides requiring target-profile resolution stay explicit.
        if any(k in values for k in ('MaxTextureSize','LODBias','DeferCompression','PowerOfTwoMode','LODGroup')):
            raise FormatError('G16_SOURCE_CHANNEL_BUILD_OVERRIDE_UNASSESSED')
        if values.get('CompressionNone',False) or compression in ('TC_Grayscale','TC_Displacementmap','TC_SingleFloat','TC_HalfFloat'):
            return 'IDENTITY' # Vulkan red format; sampler-type replication is a separate shader operation.
        if compression not in ('TC_Default','TC_Masks'):
            raise FormatError('G16_SOURCE_CHANNEL_COMPRESSION_UNASSESSED')
        if any(type(row.get(k)) is not int or row[k]<4 or row[k]%4 for k in ('width','height')):
            return 'IDENTITY' # Texture.cpp forces the uncompressed G16 format.
        return 'GRAY_RGB_ONE'


def _upload_state(source_format):
    if source_format in ("TSF_RGBA16", "TSF_G16"):
        return "PRECISION_PRESERVING_PATH_REQUIRED"
    if source_format in ("TSF_RGBA16F", "TSF_R16F", "TSF_R32F"):
        return "FLOAT_ARRAY_RUNTIME_BINDING_NOT_PROVEN"
    return "NOT_PHYSICALLY_VERIFIED"


def _game_parts(identity):
    if not isinstance(identity, str) or not identity.startswith("/Game/"):
        return None
    package, separator, object_name = identity[6:].partition(".")
    parts = PurePosixPath(package).parts
    if not separator or not parts or object_name != parts[-1] or any(
            part in ("", ".", "..") or "\\" in part for part in parts):
        return None
    return parts


def _mounted_parts(identity, mount_roots):
    """Canonical object path within an explicitly supplied non-Game mount."""
    if not isinstance(identity, str) or not identity.startswith("/"):
        return None
    package, dot, asset = identity.rpartition(".")
    components = package.strip("/").split("/")
    # UE FName object/package comparisons are case-insensitive while the source
    # filename keeps its actual spelling (DefaultRIbbonMaterial is one example).
    if (not dot or len(components) < 2 or asset.casefold() != components[-1].casefold()
            or any(part in ("", ".", "..") or "\\" in part for part in components)):
        return None
    mount = components[0]
    return (mount, components[1:]) if mount != "Game" and mount in (mount_roots or {}) else None


def source_content_root(document):
    """Use source package provenance; never search arbitrary similarly named files."""
    source = document.get("source") or {}
    parts = _game_parts(source.get("package", "") + "." +
                        str(source.get("package", "")).rsplit("/", 1)[-1])
    path = Path(source.get("path", ""))
    if not path.is_file() or path.suffix != ".uasset":
        return None
    if parts:
        expected = Path(*parts).with_suffix(".uasset")
        if path.parts[-len(expected.parts):] == expected.parts:
            content = path.parents[len(expected.parts) - 1]
            if content.name == "Content":
                return content
    # Some UE5.0 donor packages serialize source.package="None". Infer a
    # mount only when at least two distinct /Game references independently
    # resolve under one unique ancestor of the *actual* source package.
    dependencies = {_game_parts(item.get("object"))
                    for item in document.get("game_dependencies", [])
                    if isinstance(item, dict)}
    dependencies.discard(None)
    if len(dependencies) < 2:
        return None
    candidates = []
    for candidate in list(path.parents)[:8]:
        matched = sum(candidate.joinpath(*parts).with_suffix(".uasset").is_file()
                      for parts in dependencies)
        if matched >= 2:
            candidates.append((matched, candidate))
    if not candidates:
        return None
    best = max(score for score, _path in candidates)
    winners = [candidate for score, candidate in candidates if score == best]
    return winners[0] if len(winners) == 1 else None


def _cached(previous, identity, source, source_hash, target):
    row = previous.get(identity, {})
    if (row.get("state") != "VERIFIED_EXPORTED" or row.get("source_path") != str(source)
            or row.get("source_sha256") != source_hash or row.get("output_path") != str(target)
            or not isinstance(row.get("sampling"), dict)
            or not target.is_file() or _sha256(target) != row.get("output_sha256")):
        return None
    # A byte-valid old BGRA8 cache can contain UE's INTERNAL, R/B-swapped PNG.
    # Re-export affected resources only; no new source hash is needed for this bug.
    if row.get('source_format')=='TSF_BGRA8' and row.get('pixel_contract_revision')!=2:
        return None
    return {**row, "cache_hit": True}


def _prepare_half_transport(row, target):
    if row.get('source_format')=='TSF_RGBA16F' and row.get('state')=='VERIFIED_EXPORTED':
        try:
            if target.stat().st_size>32*1024*1024+4106:
                raise ValueError('SOURCE_HALF_TRANSPORT_INPUT_BUDGET')
            receipt=validate_source_rgba16f_transport(target.read_bytes(),row.get('width'),row.get('height'))
            if receipt['transport_sha256']!=row.get('output_sha256'):
                raise ValueError('SOURCE_HALF_TRANSPORT_HASH_MISMATCH')
            row.update(runtime_half_path=str(target),runtime_half_sha256=receipt['transport_sha256'],
                runtime_half_source_sha256=receipt['transport_sha256'],runtime_half_max_component_absolute_error=0.0,
                runtime_upload_state='HALF_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED',runtime_upload_reason_code=None)
        except (OSError,ValueError,FormatError,BoundsError) as error:
            row.update(runtime_half_path=None,runtime_half_sha256=None,
                runtime_half_source_sha256=None,runtime_half_max_component_absolute_error=None,
                runtime_upload_state='PRECISION_PRESERVING_PATH_REQUIRED',runtime_upload_reason_code=str(error))
        return row
    """Preserve RGBA16 precision via the existing half-float VFX transport.

    This certifies file conversion only. Actual Android binding remains a
    separate physical gate; a failed conversion never promotes an 8-bit path.
    """
    if row.get("source_format") == "TSF_G16" and row.get("state") == "VERIFIED_EXPORTED":
        return _prepare_red_float_transport(row,target)
    if row.get("source_format") != "TSF_RGBA16" or row.get("state") != "VERIFIED_EXPORTED":
        return row
    half = target.with_suffix(".npy")
    if (row.get("runtime_half_path") == str(half) and half.is_file()
            and row.get("runtime_half_sha256") == _sha256(half)
            and row.get("runtime_half_source_sha256") == row.get("output_sha256")):
        row["runtime_upload_state"] = "HALF_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED"
        return row
    try:
        encoded, receipt = convert_png16_rgba_unorm_to_half(target.read_bytes())
        if receipt["source_png_sha256"] != row["output_sha256"]:
            raise ValueError("PNG16_SOURCE_HASH_MISMATCH")
        with tempfile.TemporaryDirectory(prefix=".half-pending-", dir=target.parent) as temporary:
            candidate = Path(temporary) / "resource.npy"
            candidate.write_bytes(encoded)
            if _sha256(candidate) != receipt["transport_sha256"]:
                raise ValueError("PNG16_HALF_HASH_MISMATCH")
            candidate.replace(half)
        row.update(runtime_half_path=str(half),
                   runtime_half_sha256=receipt["transport_sha256"],
                   runtime_half_source_sha256=receipt["source_png_sha256"],
                   runtime_half_max_component_absolute_error=receipt["max_component_absolute_error"],
                   runtime_upload_state="HALF_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED",
                   runtime_upload_reason_code=None)
    except Exception as exc:
        row.update(runtime_half_path=None, runtime_half_sha256=None,
                   runtime_half_source_sha256=None,
                   runtime_upload_state="PRECISION_PRESERVING_PATH_REQUIRED",
                   runtime_upload_reason_code="PNG16_TO_HALF_CONVERSION_FAILED",
                   runtime_upload_error_type=type(exc).__name__)
    return row


def _prepare_red_float_transport(row,target):
    transport=target.with_suffix('.npy')
    state='FLOAT32_RED_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED'
    if (row.get('runtime_float_path')==str(transport) and transport.is_file()
            and row.get('runtime_float_sha256')==_sha256(transport)
            and row.get('runtime_float_source_sha256')==row.get('output_sha256')):
        row['runtime_upload_state']=state
        return row
    try:
        encoded,receipt=convert_png16_g16_unorm_to_float32(target.read_bytes())
        if receipt['source_png_sha256']!=row['output_sha256']:
            raise ValueError('G16_SOURCE_HASH_MISMATCH')
        with tempfile.TemporaryDirectory(prefix='.float-pending-',dir=target.parent) as temporary:
            candidate=Path(temporary)/'resource.npy';candidate.write_bytes(encoded)
            if _sha256(candidate)!=receipt['transport_sha256']:
                raise ValueError('G16_FLOAT_HASH_MISMATCH')
            candidate.replace(transport)
        row.update(runtime_float_path=str(transport),runtime_float_sha256=receipt['transport_sha256'],
            runtime_float_source_sha256=receipt['source_png_sha256'],
            runtime_float_max_component_absolute_error=receipt['max_component_absolute_error'],
            runtime_upload_state=state,runtime_upload_reason_code=None)
    except Exception as exc:
        row.update(runtime_float_path=None,runtime_float_sha256=None,runtime_float_source_sha256=None,
            runtime_upload_state='PRECISION_PRESERVING_PATH_REQUIRED',
            runtime_upload_reason_code='G16_TO_FLOAT32_CONVERSION_FAILED',
            runtime_upload_error_type=type(exc).__name__)
    return row


def _prepare_curve_atlas_contract(row):
    """Refresh small authoritative atlas metadata without exporting pixels again.

    Cached texture bytes do not imply the correct class-specific sampling or
    GradientCurves order. Keep this at import time; never parse assets per frame.
    """
    if row.get('kind')!='CurveLinearColorAtlas' or row.get('state')!='VERIFIED_EXPORTED':
        return row
    from .package import UnrealPackage
    from .properties import PropertyParser
    from .media import _texture_sampling_contract
    row.pop('curve_atlas_source',None)
    try:
        source=Path(row['source_path'])
        if _sha256(source)!=row.get('source_sha256'):
            raise FormatError('CURVE_ATLAS_SOURCE_HASH_MISMATCH')
        with UnrealPackage(source,hash_export_payloads=False) as package:
            version=package.summary.saved_by_engine_version
            if version is None or (version.major,version.minor)!=(5,1):
                raise FormatError('CURVE_ATLAS_VERSION_UNVERIFIED')
            matches=[i for i,e in enumerate(package.exports,1)
                     if e.class_name=='CurveLinearColorAtlas' and package.object_path(i)==row['object']]
            if len(matches)!=1:
                raise FormatError('CURVE_ATLAS_SOURCE_IDENTITY_MISMATCH')
            parsed=PropertyParser(package).parse_export(matches[0])
            if parsed.get('parse_status')!='decoded_properties':
                raise FormatError('CURVE_ATLAS_PROPERTIES_UNVERIFIED')
            values={p['name']:p['value'] for p in parsed.get('properties',[])
                    if p.get('decode_status')=='decoded'}
            curves=values.get('GradientCurves')
            if (not isinstance(curves,dict) or not isinstance(curves.get('items'),list)
                    or curves.get('count')!=len(curves['items']) or len(curves['items'])>4096):
                raise FormatError('CURVE_ATLAS_GRADIENT_ORDER_UNVERIFIED')
            height=row.get('height')
            if type(height) is not int or height<1 or len(curves['items'])>height:
                raise FormatError('CURVE_ATLAS_TEXTURE_HEIGHT_UNVERIFIED')
            identities=[c.get('object') if isinstance(c,dict) else None for c in curves['items']]
            row['sampling']=_texture_sampling_contract(values,version.major,version.minor,'CurveLinearColorAtlas')
            row['curve_atlas_source']={'schema':'solum.source-curve-atlas-rows/v1',
                'source_sha256':row['source_sha256'],'source_engine':version.display,
                'texture_height':height,'gradient_curves':identities,
                'source_order_verified':True,'physical_uniform_publication':False}
            row['curve_atlas_reason_code']=None
    except Exception as error:
        row['curve_atlas_reason_code']='CURVE_ATLAS_SOURCE_METADATA_UNVERIFIED'
        row['curve_atlas_error_type']=type(error).__name__
    return row


def prepare_resources(document, kernels, output, previous=None, mount_roots=None):
    """Return exact texture receipts; unsupported/missing resources stay blockers.

    Only kernel-required texture resources are extracted. The output directory is
    importer-owned and callers must serialize its writer before invoking this stage.
    """
    output = Path(output)
    identities = sorted({resource.get("object") for item in kernels
                         for resource in item.get("kernel", {}).get("resources", [])
                         if resource.get("object")})
    old = {row.get("object"): row for row in (previous or {}).get("textures", [])}
    content = source_content_root(document)
    rows = []
    for identity in identities:
        parts = _game_parts(identity)
        mounted = _mounted_parts(identity, mount_roots)
        row = {"object": identity, "kind": "Texture2D", "state": "BLOCKED",
               "cache_hit": False, "source_path": None, "source_sha256": None,
               "output_path": None, "output_sha256": None}
        if not parts and not mounted:
            row["reason_code"] = ("RESOURCE_SOURCE_MOUNT_REQUIRED"
                                  if isinstance(identity, str)
                                  and identity.startswith(("/Niagara/", "/Engine/"))
                                  else "RESOURCE_IDENTITY_UNSUPPORTED")
        elif parts and content is None:
            row["reason_code"] = "SOURCE_CONTENT_ROOT_UNAVAILABLE"
        else:
            mount, relative = ("Game", parts) if parts else mounted
            source_root = content if parts else Path(mount_roots[mount]).resolve()
            source = source_root.joinpath(*relative).with_suffix(".uasset")
            target_parts = relative if mount == "Game" else [mount, *relative]
            target_base = output.joinpath("resources", *target_parts)
            old_suffix = Path(old.get(identity, {}).get("output_path") or "").suffix.lower()
            target = target_base.with_suffix(
                old_suffix if old_suffix in _TEXTURE_SUFFIX_FORMAT else ".png")
            row["source_path"] = str(source)
            row["output_path"] = str(target)
            if not source.is_file():
                row["reason_code"] = "SOURCE_TEXTURE_PACKAGE_MISSING"
            else:
                source_hash = _sha256(source)
                row["source_sha256"] = source_hash
                cached = _cached(old, identity, source, source_hash, target)
                if cached:
                    # Cache validates bytes, not the current runtime transport policy.
                    # Recompute policy when importer code learns a new source format.
                    cached["runtime_upload_state"] = _upload_state(cached.get("source_format"))
                    rows.append(_prepare_curve_atlas_contract(_prepare_half_transport(cached, target)))
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with tempfile.TemporaryDirectory(prefix=".texture-pending-",
                                                     dir=target.parent) as temporary:
                        receipt, candidate = _export_with_verified_suffix(source, Path(temporary))
                        target = target_base.with_suffix(candidate.suffix)
                        row["output_path"] = str(target)
                        texture = receipt.get("texture") or {}
                        produced = receipt.get("output") or {}
                        validation = receipt.get("validation") or {}
                        exact_mounted_identity = ((mounted is not None or parts is not None)
                            and source_matches_mount_reference(receipt, identity, mount_roots)
                            and texture.get("class") == "Texture2D"
                            and str(texture.get("object", "")).casefold() ==
                                ("None." + identity.rpartition(".")[2]).casefold())
                        if (receipt.get("status") != "VERIFIED"
                                or ((mounted is not None or exact_mounted_identity)
                                    and receipt.get("source", {}).get("sha256") != source_hash)
                                or (texture.get("object") != identity and not exact_mounted_identity)
                                or validation.get("format") != _TEXTURE_SUFFIX_FORMAT[candidate.suffix]
                                or not candidate.is_file()
                                or produced.get("sha256") != _sha256(candidate)):
                            row["reason_code"] = "SOURCE_TEXTURE_IDENTITY_OR_BYTES_MISMATCH"
                        else:
                            candidate.replace(target)
                            row.update(state="VERIFIED_EXPORTED", output_sha256=produced["sha256"],
                                       kind=texture.get("class", row["kind"]),
                                       width=texture.get("width", validation.get("width")),
                                       height=texture.get("height", validation.get("height")),
                                       source_format=texture.get("source_format"), reason_code=None,
                                       pixel_contract_revision=texture.get('pixel_contract_revision'),
                                       sampling=texture.get("sampling"),
                                       runtime_upload_state=_upload_state(texture.get("source_format")))
                            _prepare_half_transport(row, target)
                            _prepare_curve_atlas_contract(row)
                except Exception as exc:
                    # A decoder failure must not promote a partial resource. Keep the
                    # bounded reason and type, not an unbounded traceback or secret path.
                    row.update(reason_code="SOURCE_TEXTURE_EXTRACTION_FAILED",
                               error_type=type(exc).__name__,error_message=str(exc)[:600])
        if row["state"] == "BLOCKED":
            row.update(owner="ueassettool.resource_plan", input_state=identity,
                       expected="exact package identity and verified texture bytes",
                       actual=row["reason_code"], action_taken="BLOCK_RESOURCE_PUBLICATION")
        rows.append(row)
    counts = Counter(row["reason_code"] for row in rows if row["state"] == "BLOCKED")
    upload_obligations = Counter(
        ("FLOAT32_RED_RUNTIME_BINDING_NOT_PROVEN" if row.get('source_format')=='TSF_G16'
         else "HALF_TRANSPORT_RUNTIME_BINDING_NOT_PROVEN"
         if row.get("runtime_upload_state") == "HALF_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED"
         else "FLOAT_ARRAY_RUNTIME_BINDING_NOT_PROVEN"
         if row.get("runtime_upload_state") == "FLOAT_ARRAY_RUNTIME_BINDING_NOT_PROVEN"
         else "PNG16_BITMAP_UPLOAD_PRECISION_LOSS") for row in rows
        if row.get("source_format") in ("TSF_G16","TSF_RGBA16", "TSF_RGBA16F", "TSF_R16F", "TSF_R32F"))
    return {"schema": "solum.vfx-resource-plan/v1", "status": "BLOCKED" if counts else "VERIFIED_EXPORTED",
            "source_content_root": str(content) if content else None,
            "texture_count": len(rows),
            "texture_verified_count": sum(row["state"] == "VERIFIED_EXPORTED" for row in rows),
            "textures": rows, "blocker_counts": dict(sorted(counts.items())),
            "runtime_upload_obligations": dict(sorted(upload_obligations.items())),
            "runtime_bound": False, "ready_for_capture": False}


def resources_cache_fresh(document, receipt, mount_roots=None):
    if receipt.get("schema") != "solum.vfx-resource-plan/v1":
        return False
    content = source_content_root(document)
    if receipt.get("source_content_root") != (str(content) if content else None):
        return False
    for row in receipt.get("textures", []):
        source = Path(row["source_path"]) if row.get("source_path") else None
        mounted = _mounted_parts(row.get("object"), mount_roots)
        if (row.get("state") == "VERIFIED_EXPORTED"
                and str(row.get("object", "")).startswith("/")
                and not str(row.get("object", "")).startswith("/Game/")
                and (mounted is None or source != Path(mount_roots[mounted[0]]).resolve().joinpath(
                    *mounted[1]).with_suffix(".uasset"))):
            return False
        if row.get("state") == "VERIFIED_EXPORTED":
            if not isinstance(row.get("sampling"), dict):
                return False
            if row.get('source_format')=='TSF_BGRA8' and row.get('pixel_contract_revision')!=2:
                return False
            target = Path(row["output_path"])
            if not source or not source.is_file() or not target.is_file():
                return False
            if _sha256(source) != row.get("source_sha256") or _sha256(target) != row.get("output_sha256"):
                return False
            if row.get("source_format") == "TSF_RGBA16":
                half = Path(row["runtime_half_path"]) if row.get("runtime_half_path") else None
                if (not half or not half.is_file()
                        or _sha256(half) != row.get("runtime_half_sha256")
                        or row.get("runtime_half_source_sha256") != row.get("output_sha256")):
                    return False
        elif source and (source.is_file() != bool(row.get("source_sha256"))
                         or source.is_file()):
            return False
    return True
