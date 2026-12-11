"""Select exact stock Niagara package bodies for version-matched VFX graphs."""

import hashlib
import json
import uuid
from pathlib import Path

from .niagara51_acquire import UE50_SOURCE_VERSION
from .niagara51_inventory import CONTENT_PREFIX, read_selected_dependency_metadata
from .package import UnrealPackage


def select_script_data_record(versions, *, versioning_enabled, exposed_guid,
                              requested_guid, entrypoint, postload_reset_selection=None):
    """Exact UE5.1 GetScriptData, optionally after FunctionCall version fixup.

    Source owner must already establish ordered VersionData, versioning state,
    and the PostLoad custom-version reset. This function does not invent native
    defaults, reconstruct absent VersionData, or certify the selected graph.
    """
    if type(versioning_enabled) is not bool:
        raise ValueError('SCRIPT_VERSIONING_STATE_NOT_PROVEN')
    if entrypoint not in ('GET_SCRIPT_DATA','FUNCTION_CALL_FIXUP_THEN_GET_SCRIPT_DATA'):
        raise ValueError('SCRIPT_VERSION_ENTRYPOINT_NOT_PROVEN')
    fixup = entrypoint == 'FUNCTION_CALL_FIXUP_THEN_GET_SCRIPT_DATA'
    if fixup and type(postload_reset_selection) is not bool:
        raise ValueError('SCRIPT_POSTLOAD_VERSION_RESET_NOT_PROVEN')

    def guid_key(value):
        if value is None:return 0
        try:return uuid.UUID(str(value)).int
        except (ValueError,AttributeError) as error:
            raise ValueError('SCRIPT_GUID_ENCODING_INVALID') from error

    keys = [guid_key(row['version'].get('guid')) for row in versions]
    requested = guid_key(requested_guid)
    exposed = guid_key(exposed_guid)
    invalid_reference = None
    if not versions:
        if fixup:
            # CheckVersionDataAvailable may migrate old fields before fixup.
            raise ValueError('SCRIPT_VERSION_DATA_POSTLOAD_MIGRATION_REQUIRED')
        selected_index = None
        reason = 'GET_SCRIPT_DATA_EMPTY_RETURNS_NULL'
    elif not versioning_enabled:
        selected_index = 0
        reason = 'VERSIONING_DISABLED_FIRST_RECORD'
    else:
        if fixup:
            if postload_reset_selection:requested = 0
            if not requested:
                requested = keys[0]
                reason = 'FUNCTION_CALL_INVALID_GUID_FIRST_AVAILABLE'
            elif requested not in keys:
                invalid_reference = requested_guid
                requested = exposed
                reason = 'FUNCTION_CALL_DELETED_GUID_EXPOSED_FALLBACK_WITH_WARNING'
            else:
                reason = 'FUNCTION_CALL_RETAINS_VALID_GUID'
        else:
            reason = 'GET_SCRIPT_DATA_INVALID_GUID_EXPOSED' if not requested else 'GET_SCRIPT_DATA_EXACT_GUID'
        selected = requested or exposed
        selected_index = next((i for i,key in enumerate(keys) if key == selected),None)
    return dict(record_index=selected_index,
                selected_guid=versions[selected_index]['version'].get('guid') if selected_index is not None else None,
                source=versions[selected_index].get('source') if selected_index is not None else None,
                reason_code=reason,invalid_script_version_reference=invalid_reference,
                source_owner=entrypoint,graph_execution_proven=False)


def _content_path(identity):
    package_name, dot, object_name = identity.rpartition(".")
    if (not dot or object_name != package_name.rsplit("/", 1)[-1]
            or any(part in ("", ".", "..") for part in package_name[1:].split("/"))):
        raise ValueError("NIAGARA_SELECTION_FUNCTION_IDENTITY_INVALID:" + identity)
    return CONTENT_PREFIX + package_name[len("/Niagara/"):] + ".uasset"


def select_builtin_paths(effect_sources_and_motions, expected_engine="5.0.0-",
                         graph_indexes=()):
    paths = set()
    for source_path, motion_path in effect_sources_and_motions:
        with UnrealPackage(source_path) as package:
            engine = (package.summary.saved_by_engine_version.display
                      if package.summary.saved_by_engine_version else "")
        if not engine.startswith(expected_engine):
            raise ValueError("NIAGARA_SELECTION_SOURCE_ENGINE_MISMATCH:" + engine)
        motion = json.loads(Path(motion_path).read_text())
        if motion.get("schema") != "solum.niagara-motion-bindings/v2":
            raise ValueError("NIAGARA_SELECTION_MOTION_SCHEMA_INVALID")
        for stage in motion.get("stages", []):
            for call in stage.get("function_calls", []):
                identity = call.get("function_script")
                if not isinstance(identity, str) or not identity.startswith("/Niagara/"):
                    continue
                paths.add(_content_path(identity))
    for index_path in graph_indexes:
        progress = json.loads(Path(index_path).read_text())
        if progress.get("schema") != "solum.niagara-module-graph-progress/v1":
            raise ValueError("NIAGARA_SELECTION_GRAPH_INDEX_SCHEMA_INVALID")
        for row in progress["functions"]:
            if row["state"] != "STRUCTURAL_IR_READY":
                continue
            artifact = json.loads(Path(row["artifact"]).read_text())
            if (artifact.get("state") != "STRUCTURAL_IR_READY"
                    or artifact.get("source_sha256") != row["source_sha256"]
                    or artifact.get("identity") != row["identity"]
                    or artifact.get("selected_script_version") != row["selected_script_version"]):
                raise ValueError("NIAGARA_SELECTION_GRAPH_RECEIPT_MISMATCH")
            for node in artifact["graph"]["nodes"]:
                identity = node.get("function_script") if node["kind"] == "NiagaraNodeFunctionCall" else None
                if isinstance(identity, str) and identity.startswith("/Niagara/"):
                    paths.add(_content_path(identity))
    if not paths:
        raise ValueError("NIAGARA_SELECTION_NO_BUILTINS")
    return sorted(paths)


def make_ue50_selections(manifest_path, effect_sources_and_motions, graph_indexes=()):
    manifest_path = Path(manifest_path)
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    if digest != UE50_SOURCE_VERSION["gitdeps_release_sha256"]:
        raise ValueError("NIAGARA_SELECTION_MANIFEST_SHA256_MISMATCH")
    paths = select_builtin_paths(effect_sources_and_motions, graph_indexes=graph_indexes)
    selections = []
    for offset in range(0, len(paths), 32):
        with manifest_path.open("rb") as stream:
            selections.append(read_selected_dependency_metadata(
                stream, paths[offset:offset + 32], source_version=UE50_SOURCE_VERSION))
    return selections
