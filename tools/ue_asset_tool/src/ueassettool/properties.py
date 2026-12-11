from __future__ import annotations

import hashlib
import math
from contextlib import nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .binary import BinaryReader
from .errors import BoundsError, FormatError, UnsupportedError
from .model import FNameRef
from . import versions as ver


TAG_HAS_ARRAY_INDEX = 0x01
TAG_HAS_PROPERTY_GUID = 0x02
TAG_HAS_EXTENSIONS = 0x04
TAG_BINARY_OR_NATIVE = 0x08
TAG_BOOL_TRUE = 0x10
TAG_SKIPPED = 0x20
TAG_KNOWN_MASK = 0x3F
EXT_OVERRIDABLE_INFORMATION = 0x02
GUID_NIAGARA = "fcf57afa-50764283-b9a9e658-ffa02d32"
GUID_EDITOR = "e4b068ed-f49442e9-a231da0b-2e46bb41"
NIAGARA_VARIABLES_USE_TYPEDEF_REGISTRY = 64
EDITOR_CULTURE_INVARIANT_TEXT_KEY_STABILITY = 31
GUID_CORE = "375ec13c-06e448fb-b50084f0-262a717e"
CORE_ENUM_PROPERTIES = 2
GUID_FRAMEWORK = "cffc743f-43b04480-939114df-171d2073"
GUID_RELEASE = "9c54d522-a8264fbe-94210746-61b482d0"
GUID_UE5_RELEASE = "d89b5e42-24bd4d46-8412aca8-df641779"


@dataclass
class TypeNode:
    name: str
    parameters: list["TypeNode"] = field(default_factory=list)

    @property
    def display(self) -> str:
        if not self.parameters:
            return self.name
        return f"{self.name}<{', '.join(x.display for x in self.parameters)}>"

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "parameters": [x.to_dict() for x in self.parameters], "display": self.display}


def _safe_float(value: float) -> float | dict[str, str]:
    if math.isfinite(value):
        return value
    return {"non_finite": repr(value)}


class PropertyParser:
    """Tagged FProperty reader with byte-level provenance.

    A value is marked ``decoded`` only when the type decoder consumes exactly
    the declared property size. Unknown native structures remain raw and carry
    offset, length, SHA-256 and a short preview.
    """

    def __init__(self, package: Any):
        self.package = package
        self.summary = package.summary
        self._export_class: str | None = None
        self._struct_context: str | None = None

    def _fname(self, r: BinaryReader) -> FNameRef:
        return self.package.fname(r.fname_raw())

    def _read_type_node(self, r: BinaryReader, *, depth: int = 0) -> TypeNode:
        if depth > 32:
            raise FormatError("property type tree exceeds 32 levels")
        name = self._fname(r).display
        count = r.i32()
        if not 0 <= count <= 64:
            raise FormatError(f"invalid inner type count {count} for {name} at 0x{r.position - 4:x}")
        return TypeNode(name, [self._read_type_node(r, depth=depth + 1) for _ in range(count)])

    def _legacy_type(self, r: BinaryReader, type_name: str,
                     property_name: str | None = None) -> tuple[TypeNode, dict[str, Any]]:
        meta: dict[str, Any] = {}
        params: list[TypeNode] = []
        if type_name == "StructProperty":
            struct_name = self._fname(r).display
            params.append(TypeNode(struct_name))
            meta["struct_name"] = struct_name
            if self.summary.file_version_ue4 >= ver.UE4_STRUCT_GUID_IN_PROPERTY_TAG:
                meta["struct_guid"] = r.guid()
        elif type_name == "BoolProperty":
            meta["bool"] = r.flag8()
        elif type_name in ("ByteProperty", "EnumProperty"):
            enum_name = self._fname(r).display
            params.append(TypeNode(enum_name))
            meta["enum_name"] = enum_name
        elif type_name == "ArrayProperty" and self.summary.file_version_ue4 >= ver.UE4_ARRAY_PROPERTY_INNER_TAGS:
            inner = self._fname(r).display
            params.append(TypeNode(inner))
            meta["inner_type"] = inner
        elif type_name in ("SetProperty", "OptionalProperty") and self.summary.file_version_ue4 >= ver.UE4_PROPERTY_TAG_SET_MAP_SUPPORT:
            inner = self._fname(r).display
            params.append(TypeNode(inner))
            meta["inner_type"] = inner
        elif type_name == "MapProperty" and self.summary.file_version_ue4 >= ver.UE4_PROPERTY_TAG_SET_MAP_SUPPORT:
            key = self._fname(r).display
            value = self._fname(r).display
            params.extend((TypeNode(key), TypeNode(value)))
            meta.update(inner_type=key, value_type=value)
            # UE5.1.1 NiagaraNodeParameterMapGet.h declares this reflected
            # property as TMap<FGuid, FGuid>. Legacy tags erase both struct
            # names. Resolve ONLY this class/property pair, never infer an
            # arbitrary StructProperty map from byte count or pin order.
            if (self._export_class == "NiagaraNodeParameterMapGet"
                    and property_name == "PinOutputToPinDefaultPersistentId"
                    and key == value == "StructProperty"):
                params = [TypeNode("StructProperty", [TypeNode("Guid")])
                          for _ in range(2)]
                meta["reflected_type_source"] = (
                    "UE5.1.1/NiagaraNodeParameterMapGet.h:TMap<FGuid,FGuid>")
            elif (self._struct_context == "NiagaraUserRedirectionParameterStore"
                    and property_name == "UserParameterRedirects"
                    and key == value == "StructProperty"):
                # Exact reflected owner, not the enclosing System/Emitter
                # or an arbitrary map with a similar byte count.
                params = [TypeNode("StructProperty", [TypeNode("NiagaraVariable")])
                          for _ in range(2)]
                meta["reflected_type_source"] = (
                    "UE5.1.1/NiagaraUserRedirectionParameterStore.h:102:TMap<FNiagaraVariable,FNiagaraVariable>")
        return TypeNode(type_name, params), meta

    def _raw_info(self, r: BinaryReader, start: int, end: int) -> dict[str, Any]:
        old = r.position
        r.seek(start)
        raw = r.read(end - start)
        r.seek(old)
        return {
            "physical_offset": start,
            "size": end - start,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "preview_hex": raw[:48].hex(" "),
        }

    def _read_property_tag(self, r: BinaryReader, object_end: int) -> dict[str, Any] | None:
        header_start = r.position
        name = self._fname(r)
        if name.text == "None":
            if name.number != 0:
                raise FormatError(f"None terminator has nonzero FName number at 0x{header_start:x}")
            return None

        meta: dict[str, Any] = {}
        modern = self.summary.file_version_ue5 >= ver.UE5_PROPERTY_TAG_COMPLETE_TYPE_NAME
        if modern:
            type_node = self._read_type_node(r)
            size = r.i32()
            flags = r.u8()
            if flags & ~TAG_KNOWN_MASK:
                raise UnsupportedError(f"unknown FPropertyTag flags 0x{flags:02x}")
            array_index = r.i32() if flags & TAG_HAS_ARRAY_INDEX else 0
            property_guid = r.guid() if flags & TAG_HAS_PROPERTY_GUID else None
            if flags & TAG_HAS_EXTENSIONS:
                extensions = r.u8()
                meta["extensions"] = extensions
                if extensions & EXT_OVERRIDABLE_INFORMATION:
                    meta["override_operation"] = r.u8()
                    meta["experimental_overridable_logic"] = r.boolean32()
                if extensions & ~0x03:
                    meta["unknown_extension_bits"] = extensions & ~0x03
            if type_node.name == "BoolProperty":
                meta["bool"] = bool(flags & TAG_BOOL_TRUE)
        else:
            type_name = self._fname(r).display
            size = r.i32()
            array_index = r.i32()
            flags = 0
            type_node, type_meta = self._legacy_type(r, type_name, name.display)
            meta.update(type_meta)
            property_guid = None
            if self.summary.file_version_ue4 >= ver.UE4_PROPERTY_GUID_IN_PROPERTY_TAG:
                has_guid = r.flag8()
                property_guid = r.guid() if has_guid else None
            if self.summary.file_version_ue5 >= ver.UE5_PROPERTY_TAG_EXTENSION:
                extensions = r.u8()
                meta["extensions"] = extensions
                if extensions & EXT_OVERRIDABLE_INFORMATION:
                    meta["override_operation"] = r.u8()
                    meta["experimental_overridable_logic"] = r.boolean32()

        if size < 0:
            raise FormatError(f"negative property size {size} for {name.display}")
        value_start = r.position
        value_end = value_start + size
        if value_end > object_end:
            raise BoundsError(
                f"property {name.display} declares 0x{size:x} bytes at 0x{value_start:x}, "
                f"past object end 0x{object_end:x}"
            )
        raw = self._raw_info(r, value_start, value_end)
        status = "raw"
        value: Any = None
        error: str | None = None
        if flags & TAG_SKIPPED:
            status, error = "skipped", "serialization was explicitly skipped by UE"
        else:
            try:
                value = self._decode_value(r, type_node, value_end, meta)
                if r.position != value_end:
                    raise UnsupportedError(
                        f"decoder consumed {r.position - value_start} of {size} declared bytes"
                    )
                status = "decoded_native" if flags & TAG_BINARY_OR_NATIVE else "decoded"
            except (BoundsError, FormatError, UnsupportedError, UnicodeError) as exc:
                error = str(exc)
                if flags & TAG_BINARY_OR_NATIVE:
                    error = f"binary/native property not in verified decoder set: {error}"
                r.seek(value_end)
        r.seek(value_end)
        result: dict[str, Any] = {
            "name": name.display,
            "type": type_node.to_dict(),
            "array_index": array_index,
            "size": size,
            "flags": flags,
            "property_guid": property_guid,
            "header_physical_offset": header_start,
            "value": value,
            "decode_status": status,
            "raw": raw,
        }
        if meta:
            result["tag_meta"] = meta
        if error:
            result["decode_note"] = error
        return result

    def _read_nested_properties(self, r: BinaryReader, end: int) -> dict[str, Any]:
        nested = self._read_property_list(r, end)
        if not nested["terminated"]:
            raise UnsupportedError("struct fallback did not contain a None terminator")
        if r.position != end:
            raise UnsupportedError(f"struct fallback has {end - r.position} trailing bytes")
        return nested

    def _struct_name(self, node: TypeNode) -> str | None:
        return node.parameters[0].name if node.parameters else None

    def _decode_expression_input(self, r: BinaryReader) -> dict[str, Any]:
        """Decode the native FExpressionInput layout from MaterialShared.cpp.

        UE serializes the referenced expression, output index, input FName and
        five int32 component-mask fields.  The resulting 36-byte structure is
        the authoritative edge record for editor material graphs.
        """
        expression_index = r.i32()
        return {
            "kind": "expression_input",
            "expression": {
                "package_index": expression_index,
                "object": self.package.object_path(expression_index),
            },
            "output_index": r.i32(),
            "input_name": self._fname(r).display,
            "mask": {
                "enabled": r.i32(),
                "r": r.i32(),
                "g": r.i32(),
                "b": r.i32(),
                "a": r.i32(),
            },
        }

    def _decode_material_input(self, r: BinaryReader, name: str) -> dict[str, Any]:
        """Decode FMaterialInput descendants using their native serializers."""
        result = self._decode_expression_input(r)
        result["kind"] = "material_input"
        if name == "MaterialAttributesInput":
            return result

        result["use_constant"] = r.boolean32()
        if name == "ColorMaterialInput":
            b, g, red, a = r.u8(), r.u8(), r.u8(), r.u8()
            result["constant"] = {"r": red, "g": g, "b": b, "a": a}
        elif name == "ScalarMaterialInput":
            result["constant"] = _safe_float(r.f32())
        elif name == "VectorMaterialInput":
            result["constant"] = {k: _safe_float(r.f32()) for k in ("x", "y", "z")}
        elif name == "Vector2MaterialInput":
            result["constant"] = {k: _safe_float(r.f32()) for k in ("x", "y")}
        elif name in ("ShadingModelMaterialInput", "SubstrateMaterialInput"):
            result["constant"] = r.u32()
        else:  # pragma: no cover - guarded by the caller's exact name set
            raise UnsupportedError(f"material input struct {name} is not verified")
        return result

    def _decode_text(self, r: BinaryReader) -> dict[str, Any]:
        """Decode the self-delimiting serialized ``FText`` histories we prove.

        ``FText::SerializeText`` writes a uint32 flags value followed by an
        int8 ``ETextHistoryType``.  The base history then contains namespace,
        key and source ``FString`` values.  Other histories have materially
        different layouts and deliberately remain unsupported until their
        individual serializers are implemented.
        """
        flags = r.u32()
        history_type = r.i8()
        if history_type == -1:
            result: dict[str, Any] = {"flags": flags, "history_type": "None"}
            if self.package.custom_version(GUID_EDITOR) >= EDITOR_CULTURE_INVARIANT_TEXT_KEY_STABILITY:
                present = r.boolean32()
                result["culture_invariant_present"] = present
                if present:
                    result["source"] = r.fstring()
            return result
        if history_type == 0:
            return {
                "flags": flags,
                "history_type": "Base",
                "namespace": r.fstring(),
                "key": r.fstring(),
                "source": r.fstring(),
            }
        raise UnsupportedError(f"FText history type {history_type} has no verified decoder")

    def _read_legacy_array_struct_tag(self, r: BinaryReader, end: int) -> tuple[TypeNode, dict[str, Any]]:
        """Read the inner FPropertyTag written for pre-complete-type arrays.

        FArrayProperty::SerializeItem writes this tag after the element count
        for arrays of structs from VER_UE4_INNER_ARRAY_TAG_INFO until UE5's
        complete property type names.  Its declared size covers all elements.
        """
        start = r.position
        property_name = self._fname(r).display
        type_name = self._fname(r).display
        size = r.i32()
        array_index = r.i32()
        if type_name != "StructProperty":
            raise UnsupportedError(f"legacy array inner tag is {type_name}, expected StructProperty")
        struct_name = self._fname(r).display
        struct_guid = (
            r.guid() if self.summary.file_version_ue4 >= ver.UE4_STRUCT_GUID_IN_PROPERTY_TAG else None
        )
        property_guid = None
        if self.summary.file_version_ue4 >= ver.UE4_PROPERTY_GUID_IN_PROPERTY_TAG:
            has_guid = r.flag8()
            property_guid = r.guid() if has_guid else None
        extensions: dict[str, Any] | None = None
        if self.summary.file_version_ue5 >= ver.UE5_PROPERTY_TAG_EXTENSION:
            extension_flags = r.u8()
            if extension_flags & ~0x03:
                raise UnsupportedError(f"unknown legacy inner-tag extensions 0x{extension_flags:02x}")
            extensions = {"flags": extension_flags}
            if extension_flags & EXT_OVERRIDABLE_INFORMATION:
                extensions["override_operation"] = r.u8()
                extensions["experimental_overridable_logic"] = r.boolean32()
        if size < 0 or r.position + size > end:
            raise BoundsError(
                f"legacy array inner tag declares {size} bytes at 0x{r.position:x}, boundary 0x{end:x}"
            )
        metadata: dict[str, Any] = {
            "physical_offset": start,
            "header_size": r.position - start,
            "property_name": property_name,
            "type": type_name,
            "struct_name": struct_name,
            "struct_guid": struct_guid,
            "array_index": array_index,
            "declared_elements_size": size,
            "property_guid": property_guid,
        }
        if extensions is not None:
            metadata["extensions"] = extensions
        return TypeNode("StructProperty", [TypeNode(struct_name)]), metadata

    def _decode_niagara_variable(self, r: BinaryReader, struct_name: str, end: int) -> dict[str, Any]:
        """Decode the exact FNiagaraVariable serializers from NiagaraModule.cpp.

        Modern Niagara writes FName, FNiagaraTypeDefinitionHandle and then
        VarData/Offset. Older packages return false from the native serializer
        and therefore use the self-delimiting tagged struct fallback.
        """
        if self.package.custom_version(GUID_NIAGARA) < NIAGARA_VARIABLES_USE_TYPEDEF_REGISTRY:
            tagged = self._read_property_list(r, end)
            if not tagged["terminated"]:
                raise UnsupportedError(f"legacy {struct_name} lacks a None terminator")
            return {"serialization": "legacy-tagged", **tagged}
        variable_name = self._fname(r).display
        type_definition = self._read_property_list(r, end)
        if not type_definition["terminated"]:
            raise UnsupportedError(f"{struct_name} type definition lacks a None terminator")
        result: dict[str, Any] = {
            "serialization": "type-definition-registry",
            "name": variable_name,
            "type_definition": type_definition,
        }
        if struct_name == "NiagaraVariable":
            count = r.count("Niagara variable data", maximum=1 << 30)
            data = r.read(count)
            result.update(
                data_size=count,
                data_hex=data.hex(),
                data_sha256=hashlib.sha256(data).hexdigest(),
            )
        elif struct_name == "NiagaraVariableWithOffset":
            result["offset"] = r.i32()
        return result

    def _decode_struct(self, r: BinaryReader, node: TypeNode, end: int) -> Any:
        previous = self._struct_context
        self._struct_context = self._struct_name(node)
        try:
            return self._decode_struct_payload(r, node, end)
        finally:
            self._struct_context = previous

    def _decode_struct_payload(self, r: BinaryReader, node: TypeNode, end: int) -> Any:
        name = self._struct_name(node)
        size = end - r.position
        if name == "EdGraphPinType":
            return self._decode_edgraph_pin_type(r, end)
        if name == "SoftObjectPath":
            return self._decode_soft_object_path(r, end, "SoftObjectPath")
        if name in ("NiagaraVariable", "NiagaraVariableBase", "NiagaraVariableWithOffset"):
            return self._decode_niagara_variable(r, name, end)
        if name == "ExpressionInput" and size == 36:
            return self._decode_expression_input(r)
        material_input_sizes = {
            "MaterialAttributesInput": 36,
            "ColorMaterialInput": 44,
            "ScalarMaterialInput": 44,
            "VectorMaterialInput": 52,
            "Vector2MaterialInput": 48,
            "ShadingModelMaterialInput": 44,
            "SubstrateMaterialInput": 44,
        }
        if name in material_input_sizes and size == material_input_sizes[name]:
            return self._decode_material_input(r, name)
        if name in ("Guid", "FGuid") and size == 16:
            return r.guid()
        if name in ("LinearColor", "Float16Color") and size == 16:
            return {k: _safe_float(r.f32()) for k in ("r", "g", "b", "a")}
        if name == "Color" and size == 4:
            b, g, red, a = r.u8(), r.u8(), r.u8(), r.u8()
            return {"r": red, "g": g, "b": b, "a": a}
        if name in ("Vector2f", "FloatPoint") and size == 8:
            return {"x": _safe_float(r.f32()), "y": _safe_float(r.f32())}
        if name in ("Vector2D", "Vector2d") and size == 16:
            return {"x": _safe_float(r.f64()), "y": _safe_float(r.f64())}
        # Pinned UE5.1 Core Math serializers load pre-LWC double vectors
        # from float components. Do not reinterpret a modern short payload.
        if (name in ("Vector2D", "Vector2d") and size == 8
                and self.summary.file_version_ue5 < ver.UE5_LARGE_WORLD_COORDINATES):
            return {"x": _safe_float(r.f32()), "y": _safe_float(r.f32())}
        if name in ("Vector2D", "Vector2d") and size == 8:
            raise UnsupportedError("modern LWC Vector2 requires double components")
        if name in ("Vector3f", "Vector", "Rotator", "Rotator3f") and size == 12:
            labels = ("pitch", "yaw", "roll") if name in ("Rotator", "Rotator3f") else ("x", "y", "z")
            return {k: _safe_float(r.f32()) for k in labels}
        if name in ("Vector", "Vector3d", "Rotator", "Rotator3d") and size == 24:
            labels = ("pitch", "yaw", "roll") if name in ("Rotator", "Rotator3d") else ("x", "y", "z")
            return {k: _safe_float(r.f64()) for k in labels}
        if name in ("Vector4f", "Quat4f", "Quat") and size == 16:
            return {k: _safe_float(r.f32()) for k in ("x", "y", "z", "w")}
        if name in ("Vector4", "Vector4d", "Quat", "Quat4d") and size == 32:
            return {k: _safe_float(r.f64()) for k in ("x", "y", "z", "w")}
        if (name in ("Vector4", "Vector4d") and size == 16
                and self.summary.file_version_ue5 < ver.UE5_LARGE_WORLD_COORDINATES):
            return {k: _safe_float(r.f32()) for k in ("x", "y", "z", "w")}
        if name in ("Vector4", "Vector4d") and size == 16:
            raise UnsupportedError("modern LWC Vector4 requires double components")
        if name in ("Box", "Box3f", "Box3d"):
            # Box.h: TBox serializes Min, Max, then uint8 IsValid; never
            # infer a box from an unrelated struct's payload length.
            width = (4 if name == "Box3f" or
                     self.summary.file_version_ue5 < ver.UE5_LARGE_WORLD_COORDINATES else 8)
            if size != 6 * width + 1:
                raise UnsupportedError(f"{name} serialized width {size}, expected {6 * width + 1}")
            component = r.f32 if width == 4 else r.f64
            return {
                "min": {k: _safe_float(component()) for k in ("x", "y", "z")},
                "max": {k: _safe_float(component()) for k in ("x", "y", "z")},
                "is_valid": r.u8(),
                "serialization_variant": "float32" if width == 4 else "float64",
            }
        if name == "PerPlatformFloat":
            # PerPlatformProperties.cpp: cooked marker, Default/Value,
            # then the native TMap<FName,float> only for uncooked data.
            # This is not FMapProperty's removed/replace encoding.
            cooked = r.boolean32()
            default = _safe_float(r.f32())
            overrides = []
            if not cooked:
                count = r.count("PerPlatformFloat overrides", maximum=100_000)
                if count * 12 > end - r.position:
                    raise BoundsError("PerPlatformFloat override count crosses payload boundary")
                for _ in range(count):
                    platform = self._fname(r).display
                    overrides.append({"platform": platform, "value": _safe_float(r.f32())})
            if r.position != end:
                raise UnsupportedError("PerPlatformFloat has unsupported native suffix")
            return {"cooked": cooked, "default": default, "overrides": overrides}
        if name in ("Transform3f", "FTransform3f") and size == 40:
            return {
                "serialization_variant": "FTransform3f",
                "rotation": {k: _safe_float(r.f32()) for k in ("x", "y", "z", "w")},
                "translation": {k: _safe_float(r.f32()) for k in ("x", "y", "z")},
                "scale": {k: _safe_float(r.f32()) for k in ("x", "y", "z")},
            }
        if name in ("Transform", "FTransform", "Transform3d", "FTransform3d") and size == 80:
            return {
                "serialization_variant": "FTransform3d",
                "rotation": {k: _safe_float(r.f64()) for k in ("x", "y", "z", "w")},
                "translation": {k: _safe_float(r.f64()) for k in ("x", "y", "z")},
                "scale": {k: _safe_float(r.f64()) for k in ("x", "y", "z")},
            }
        if name in ("IntPoint", "IntVector2") and size == 8:
            return {"x": r.i32(), "y": r.i32()}
        if name in ("IntVector", "IntVector3") and size == 12:
            return {"x": r.i32(), "y": r.i32(), "z": r.i32()}
        if name == "RichCurveKey" and size == 27:
            return {
                "interp_mode": r.u8(),
                "tangent_mode": r.u8(),
                "tangent_weight_mode": r.u8(),
                "time": _safe_float(r.f32()),
                "value": _safe_float(r.f32()),
                "arrive_tangent": _safe_float(r.f32()),
                "arrive_tangent_weight": _safe_float(r.f32()),
                "leave_tangent": _safe_float(r.f32()),
                "leave_tangent_weight": _safe_float(r.f32()),
            }
        if name == "SoftObjectPath":
            if self.summary.file_version_ue5 >= ver.UE5_ADD_SOFTOBJECTPATH_LIST:
                if size != 4:
                    raise UnsupportedError(f"deduplicated SoftObjectPath size {size}, expected 4")
                return self.package.soft_object_path(r.i32())
            asset_path = self._fname(r).display
            return {"asset_path": None if asset_path == "None" else asset_path, "sub_path": r.fstring()}
        if name in ("RichCurve", "RuntimeFloatCurve"):
            return self._read_nested_properties(r, end)

        # Many UE structs use tagged fallback serialization. Only accept it if
        # the complete nested stream, including None, consumes the declaration.
        start = r.position
        try:
            return self._read_nested_properties(r, end)
        except (BoundsError, FormatError, UnsupportedError):
            r.seek(start)
            raise UnsupportedError(f"native/unknown struct {name or '<unspecified>'} ({size} bytes)")

    def _decode_edgraph_pin_type(self, r: BinaryReader, end: int) -> dict[str, Any]:
        # EdGraphPin.cpp / EdGraphNode.cpp, pinned UE5.1 source. Modern
        # persistent editor packages only; older FString/container layouts
        # need independent source branches, never a byte-size guess.
        framework = self.package.custom_version(GUID_FRAMEWORK)
        release = self.package.custom_version(GUID_RELEASE)
        ue5_release = self.package.custom_version(GUID_UE5_RELEASE)
        if (not 503 <= self.summary.file_version_ue4 <= ver.UE4_AUTOMATIC_VERSION
                or framework < 31):
            raise UnsupportedError("EdGraphPinType requires modern persistent FName schema")

        def object_ref() -> dict[str, Any]:
            index = r.i32()
            return {"package_index": index,
                    "object": self.package.object_path(index) if index else None}

        def categories() -> dict[str, Any]:
            category = self._fname(r).display
            subcategory = self._fname(r).display
            return {"category": category, "subcategory": subcategory,
                    "subcategory_object": object_ref()}

        def real_fixup(value: dict[str, Any]) -> dict[str, Any]:
            result = dict(value)
            if ue5_release < 29 and value['category'] in ('float', 'double'):
                result.update(category='real', subcategory='double')
            return result

        saved = categories()
        container = r.u8()
        if container > 3:
            raise FormatError("EdGraphPinType has invalid EPinContainerType")
        saved['container_type'] = ('None', 'Array', 'Set', 'Map')[container]
        if container == 3:
            terminal = categories()
            terminal.update(is_const=r.boolean32(), is_weak_pointer=r.boolean32())
            terminal['is_uobject_wrapper'] = r.boolean32() if release >= 32 else False
            saved['value_terminal'] = terminal
        saved.update(is_reference=r.boolean32(), is_weak_pointer=r.boolean32())
        saved['member_reference'] = {"parent": object_ref(),
                                     "name": self._fname(r).display, "guid": r.guid()}
        saved['is_const'] = r.boolean32()
        saved['is_uobject_wrapper'] = r.boolean32() if release >= 32 else False
        saved['serialize_float_as_single_precision'] = (r.boolean32() if ue5_release >= 36
                                                       else saved['category'] == 'float')
        if r.position != end:
            raise UnsupportedError("EdGraphPinType has unsupported persistent editor suffix")
        loaded = real_fixup(saved)
        if 'value_terminal' in saved:
            loaded['value_terminal'] = real_fixup(saved['value_terminal'])
        if loaded['is_uobject_wrapper'] and saved['category'] not in (
                'class', 'object', 'interface', 'softclass', 'softobject'):
            loaded['is_uobject_wrapper'] = False
        return {"serialized": saved, "ue_editor_loaded": loaded,
                "format_scope": "modern_persistent_editor_package",
                "versions": {"framework": framework, "release": release,
                             "ue5_release": ue5_release}}

    def _decode_fixed_item(self, r: BinaryReader, node: TypeNode, end: int, remaining_items: int) -> Any:
        name = node.name
        if name == "BoolProperty":
            return r.flag8()
        if name in ("Int8Property",):
            return r.i8()
        if name in ("ByteProperty", "UInt8Property"):
            return r.u8()
        if name == "Int16Property":
            return r.i16()
        if name == "UInt16Property":
            return r.u16()
        if name == "IntProperty":
            return r.i32()
        if name == "UInt32Property":
            return r.u32()
        if name == "Int64Property":
            return r.i64()
        if name == "UInt64Property":
            return r.u64()
        if name == "FloatProperty":
            return _safe_float(r.f32())
        if name == "DoubleProperty":
            return _safe_float(r.f64())
        if name == "NameProperty":
            return self._fname(r).display
        if name in (
            "ObjectProperty", "ObjectPtrProperty", "ClassProperty", "ClassPtrProperty", "InterfaceProperty",
            "WeakObjectProperty", "LazyObjectProperty",
        ):
            index = r.i32()
            return {"package_index": index, "object": self.package.object_path(index)}
        if name in ("StrProperty", "StringProperty"):
            return r.fstring()
        if name == "TextProperty":
            return self._decode_text(r)
        if name == "StructProperty":
            struct_name = self._struct_name(node)
            fixed = {"Guid": 16, "FGuid": 16, "LinearColor": 16, "Color": 4, "Vector2f": 8,
                     "Vector2D": 16, "Vector2d": 16, "Vector3f": 12, "Vector3d": 24,
                     "Rotator3f": 12, "Rotator3d": 24, "Transform3f": 40,
                     "FTransform3f": 40, "Transform": 80, "FTransform": 80,
                     "Transform3d": 80, "FTransform3d": 80,
                     "RichCurveKey": 27, "IntPoint": 8, "IntVector": 12,
                     "ExpressionInput": 36, "MaterialAttributesInput": 36,
                     "ColorMaterialInput": 44, "ScalarMaterialInput": 44,
                     "VectorMaterialInput": 52, "Vector2MaterialInput": 48,
                     "ShadingModelMaterialInput": 44, "SubstrateMaterialInput": 44}
            if struct_name not in fixed:
                raise UnsupportedError(f"array element struct {struct_name} has no verified boundary")
            item_end = r.position + fixed[struct_name]
            if item_end > end:
                raise BoundsError(f"array struct {struct_name} leaves property boundary")
            return self._decode_struct(r, node, item_end)
        raise UnsupportedError(f"array item type {node.display} is not verified")

    def _decode_soft_object_path(self, r: BinaryReader, end: int, label: str) -> dict[str, Any]:
        size = end - r.position
        soft_paths = getattr(self.package, "soft_object_paths", [])
        table_accessor = getattr(self.package, "soft_object_path", None)
        uses_header_index = bool(soft_paths) or (
            self.summary.file_version_ue5 >= ver.UE5_ADD_SOFTOBJECTPATH_LIST
            and size == 4
            and callable(table_accessor)
        )
        if uses_header_index:
            if size != 4:
                raise UnsupportedError(
                    f"{label} uses a header soft-path table but value size is {size}, expected 4"
                )
            index = r.i32()
            if not soft_paths and callable(table_accessor):
                return table_accessor(index)
            if not 0 <= index < len(soft_paths):
                raise FormatError(
                    f"{label} index {index} outside header soft-path table 0..{len(soft_paths) - 1}"
                )
            path = soft_paths[index]
            return {
                "soft_object_path_index": index,
                "package": path["package"],
                "asset": path["asset"],
                "sub_path": path["sub_path"],
                "object_path": path["object_path"],
                "header_provenance": path["provenance"],
            }
        if self.summary.file_version_ue5 >= ver.UE5_FSOFTOBJECTPATH_REMOVE_ASSET_PATH_FNAMES:
            package_name = self._fname(r).display
            asset_name = self._fname(r).display
            sub_path = r.fstring()
            return {
                "package": package_name,
                "asset": asset_name,
                "sub_path": sub_path,
                "object_path": f"{package_name}.{asset_name}{':' + sub_path if sub_path else ''}",
            }
        asset_path = self._fname(r).display
        sub_path = r.fstring()
        return {
            "asset_path": asset_path,
            "sub_path": sub_path,
            "object_path": f"{asset_path}{':' + sub_path if sub_path else ''}",
        }

    def _decode_container_item(self, r: BinaryReader, node: TypeNode, end: int, label: str) -> Any:
        if node.name == "StructProperty":
            struct_name = self._struct_name(node)
            if struct_name in ("NiagaraVariable", "NiagaraVariableBase", "NiagaraVariableWithOffset"):
                return self._decode_niagara_variable(r, struct_name, end)
            if struct_name in {
                "Guid", "FGuid", "LinearColor", "Color", "Vector2f", "Vector2D", "Vector2d",
                "Vector3f", "Vector3d", "Rotator3f", "Rotator3d", "Transform3f",
                "FTransform3f", "Transform", "FTransform", "Transform3d", "FTransform3d",
                "RichCurveKey", "IntPoint", "IntVector",
                "ExpressionInput", "MaterialAttributesInput", "ColorMaterialInput",
                "ScalarMaterialInput", "VectorMaterialInput", "Vector2MaterialInput",
                "ShadingModelMaterialInput", "SubstrateMaterialInput",
            }:
                return self._decode_fixed_item(r, node, end, 1)
            item = self._read_property_list(r, end)
            if not item["terminated"]:
                raise UnsupportedError(f"{label} struct value lacks a None terminator")
            return item
        return self._decode_fixed_item(r, node, end, 1)

    def _decode_value(self, r: BinaryReader, node: TypeNode, end: int, meta: dict[str, Any]) -> Any:
        name = node.name
        size = end - r.position
        if name == "BoolProperty":
            if size != 0:
                raise UnsupportedError(f"BoolProperty unexpectedly has {size} value bytes")
            return bool(meta.get("bool", False))
        scalar_sizes = {
            "Int8Property": (1, r.i8), "ByteProperty": (1, r.u8), "UInt8Property": (1, r.u8),
            "Int16Property": (2, r.i16), "UInt16Property": (2, r.u16),
            "IntProperty": (4, r.i32), "UInt32Property": (4, r.u32),
            "Int64Property": (8, r.i64), "UInt64Property": (8, r.u64),
        }
        if name in scalar_sizes:
            expected, fn = scalar_sizes[name]
            if size == 8 and name == "ByteProperty" and node.parameters:
                return self._fname(r).display
            if size != expected:
                raise UnsupportedError(f"{name} size {size}, expected {expected}")
            return fn()
        if name == "FloatProperty":
            if size != 4:
                raise UnsupportedError(f"FloatProperty size {size}, expected 4")
            return _safe_float(r.f32())
        if name == "DoubleProperty":
            if size != 8:
                raise UnsupportedError(f"DoubleProperty size {size}, expected 8")
            return _safe_float(r.f64())
        if name == "NameProperty":
            if size != 8:
                raise UnsupportedError(f"NameProperty size {size}, expected 8")
            return self._fname(r).display
        if name in ("StrProperty", "StringProperty"):
            return r.fstring()
        if name == "TextProperty":
            return self._decode_text(r)
        if name in (
            "ObjectProperty", "ObjectPtrProperty", "ClassProperty", "ClassPtrProperty", "InterfaceProperty",
            "WeakObjectProperty", "LazyObjectProperty",
        ):
            if size != 4:
                raise UnsupportedError(f"{name} size {size}, expected FPackageIndex (4)")
            index = r.i32()
            return {"package_index": index, "object": self.package.object_path(index)}
        if name in ("SoftObjectProperty", "SoftClassProperty"):
            return self._decode_soft_object_path(r, end, name)
        if name == "StructProperty":
            return self._decode_struct(r, node, end)
        if name == "ArrayProperty":
            count = r.i32()
            if not 0 <= count <= 10_000_000:
                raise FormatError(f"invalid array count {count}")
            if not node.parameters:
                raise UnsupportedError("ArrayProperty lacks its inner type")
            inner = node.parameters[0]
            inner_tag: dict[str, Any] | None = None
            if (
                inner.name == "StructProperty"
                and self._struct_name(inner) is None
                and self.summary.file_version_ue5 < ver.UE5_PROPERTY_TAG_COMPLETE_TYPE_NAME
                and self.summary.file_version_ue4 >= ver.UE4_ARRAY_PROPERTY_INNER_TAGS
            ):
                inner, inner_tag = self._read_legacy_array_struct_tag(r, end)
            values = []
            # Enum-backed TArray<TEnumAsByte<...>> values are serialized as
            # FName even though the legacy tag only records ByteProperty.
            if inner.name == "ByteProperty" and end - r.position == count * 8:
                result = {"count": count, "items": [self._fname(r).display for _ in range(count)]}
                if inner_tag is not None:
                    result["inner_tag"] = inner_tag
                return result
            for i in range(count):
                if inner.name == "StructProperty":
                    values.append(self._decode_container_item(r, inner, end, f"array struct element {i}"))
                else:
                    values.append(self._decode_fixed_item(r, inner, end, count - i))
            result = {"count": count, "items": values}
            if inner_tag is not None:
                consumed = r.position - (inner_tag["physical_offset"] + inner_tag["header_size"])
                if consumed != inner_tag["declared_elements_size"]:
                    raise UnsupportedError(
                        f"legacy array elements consumed {consumed} of "
                        f"{inner_tag['declared_elements_size']} declared bytes"
                    )
                result["inner_tag"] = inner_tag
            return result
        if name == "SetProperty":
            if not node.parameters:
                raise UnsupportedError("SetProperty lacks its element type")
            element = node.parameters[0]
            removed_count = r.i32()
            if not 0 <= removed_count <= 10_000_000:
                raise FormatError(f"invalid SetProperty removed count {removed_count}")
            removed = [
                self._decode_container_item(r, element, end, f"set removed element {i}")
                for i in range(removed_count)
            ]
            count = r.i32()
            if not 0 <= count <= 10_000_000:
                raise FormatError(f"invalid SetProperty element count {count}")
            items = [
                self._decode_container_item(r, element, end, f"set element {i}")
                for i in range(count)
            ]
            return {"removed_count": removed_count, "removed": removed, "count": count, "items": items}
        if name == "MapProperty":
            if len(node.parameters) != 2:
                raise UnsupportedError("MapProperty lacks key/value types")
            key_node, value_node = node.parameters
            removed_count = r.i32()
            replace = removed_count == -1
            if not replace and not 0 <= removed_count <= 10_000_000:
                raise FormatError(f"invalid MapProperty removed count {removed_count}")
            removed = [] if replace else [
                self._decode_container_item(r, key_node, end, f"map removed key {i}")
                for i in range(removed_count)
            ]
            count = r.i32()
            if not 0 <= count <= 10_000_000:
                raise FormatError(f"invalid MapProperty entry count {count}")
            entries = []
            for i in range(count):
                entries.append({
                    "key": self._decode_container_item(r, key_node, end, f"map key {i}"),
                    "value": self._decode_container_item(r, value_node, end, f"map value {i}"),
                })
            return {
                "replace": replace, "removed_count": 0 if replace else removed_count,
                "removed": removed, "count": count, "entries": entries,
            }
        if name in ("EnumProperty",):
            if size == 1:
                return r.u8()
            if size == 2:
                return r.u16()
            if size == 4:
                return r.u32()
            if size == 8:
                return self._fname(r).display
            raise UnsupportedError(f"EnumProperty size {size} is not verified")
        if name == "DelegateProperty" and size == 12:
            index = r.i32()
            return {"object": self.package.object_path(index), "function": self._fname(r).display}
        if name == "MulticastDelegateProperty":
            count = r.i32()
            if count < 0 or 4 + count * 12 != size:
                raise UnsupportedError("multicast delegate layout/size mismatch")
            return {
                "count": count,
                "bindings": [
                    {"object": self.package.object_path(r.i32()), "function": self._fname(r).display}
                    for _ in range(count)
                ],
            }
        raise UnsupportedError(f"property type {node.display} has no verified decoder")

    def _read_property_list(self, r: BinaryReader, end: int) -> dict[str, Any]:
        properties: list[dict[str, Any]] = []
        terminated = False
        while r.position < end:
            before = r.position
            tag = self._read_property_tag(r, end)
            if tag is None:
                terminated = True
                break
            properties.append(tag)
            if r.position <= before:
                raise FormatError("property parser made no forward progress")
        return {"properties": properties, "terminated": terminated}

    def parse_enum_native(self, decoded: dict[str, Any]) -> dict[str, Any]:
        """UE5.1 UEnum::Serialize Names + CppForm, never array-index values.

        Scope is package versions 503..522 and CoreObjectVersion >=
        EnumProperties. Older uint8/sequential forms are rejected explicitly.
        Native subclass suffixes are retained, not silently consumed.
        """
        if decoded.get("class") not in ("Enum", "UserDefinedEnum"):
            raise UnsupportedError("native enum decoder requires exact UEnum class")
        # ObjectVersion.h orders ENUM_CLASS_SUPPORT/TIGHTLY_PACKED_ENUMS
        # before PROPERTY_GUID_IN_PROPERTY_TAG (503). This conservative
        # bound includes the retained 517..522 packages without guessing
        # either older native layout.
        if (not ver.UE4_PROPERTY_GUID_IN_PROPERTY_TAG <= self.summary.file_version_ue4 <= ver.UE4_AUTOMATIC_VERSION
                or self.package.custom_version(GUID_CORE) < CORE_ENUM_PROPERTIES):
            raise UnsupportedError("native enum legacy schema requires separate source-version proof")
        if not decoded.get("property_terminator_found") or decoded.get("object_guid_marker") is None:
            raise UnsupportedError("native enum UObject prefix is not proven")
        tail = decoded.get("trailing_native") or {}
        if not tail or tail.get("size", 0) < 5:
            raise UnsupportedError("native enum Names/CppForm payload unavailable")
        export = self.package.exports[decoded["export_index"] - 1]
        source = Path(export.payload_source or self.package.path)
        with BinaryReader(source) as reader:
            start, size = tail["physical_offset"], tail["size"]
            reader.seek(start)
            with reader.bounded(start + size):
                payload = reader.read(size)
                if hashlib.sha256(payload).hexdigest() != tail["sha256"]:
                    raise FormatError("native enum serialized payload hash mismatch")
                reader.seek(start)
                count = reader.count("native enum names", maximum=100_000)
                if count * 16 + 1 > reader.limit - reader.position:
                    raise BoundsError("native enum Names count crosses payload boundary")
                names = []
                for _ in range(count):
                    name = self._fname(reader)
                    value = reader.i64()
                    names.append({"name": name.display, "value": value})
                cpp_form = reader.u8()
                if cpp_form > 2:
                    raise UnsupportedError(f"native enum CppForm {cpp_form} is unknown")
                remaining = self._raw_info(reader, reader.position, reader.limit) if reader.position < reader.limit else None
        return {"status": "EXACT_NATIVE_ENUM_NAMES_NOT_VISIBILITY_OR_EXECUTION", "names": names,
                "cpp_form": cpp_form, "native_subclass_suffix": remaining,
                "physical_offset": start, "sha256": tail["sha256"],
                "source_rule": "UE5.1 UEnum::Serialize/CoreObjectVersion::EnumProperties=2"}

    def parse_export(self, export_index: int) -> dict[str, Any]:
        if not 1 <= export_index <= len(self.package.exports):
            raise FormatError(f"export index {export_index} outside 1..{len(self.package.exports)}")
        export = self.package.exports[export_index - 1]
        self._export_class = export.class_name
        base = {
            "export_index": export_index,
            "object": self.package.object_path(export_index),
            "class": export.class_name,
            "logical_offset": export.serial_offset,
            "size": export.serial_size,
            "availability": export.payload_availability,
        }
        if export.payload_availability not in ("available", "empty"):
            return {**base, "parse_status": "unavailable", "properties": []}
        if export.serial_size == 0:
            return {**base, "parse_status": "decoded", "properties": [], "trailing_native": None}

        source = Path(export.payload_source or self.package.path)
        physical = int(export.payload_physical_offset or 0)
        # Niagara packages may have thousands of exports. Reopening the same
        # .uasset per export dominates I/O on Android shared storage. This
        # package reader is already owned by the caller; bounded() restores
        # its limit after each export.
        reader_context = (nullcontext(self.package.reader) if source == self.package.path
                          else BinaryReader(source))
        with reader_context as r:
            r.seek(physical)
            end = physical + export.serial_size
            with r.bounded(end):
                object_prefix: dict[str, Any] | None = None
                if self.summary.file_version_ue5 >= ver.UE5_PROPERTY_TAG_EXTENSION:
                    prefix_offset = r.position
                    operation = r.u8()
                    if operation > 7:
                        return {
                            **base,
                            "parse_status": "native_or_unknown",
                            "properties": [],
                            "raw": self._raw_info(r, physical, end),
                            "decode_note": f"invalid UObject overridable prefix {operation}",
                        }
                    object_prefix = {"physical_offset": prefix_offset, "override_operation": operation}
                try:
                    parsed = self._read_property_list(r, end)
                except (BoundsError, FormatError, UnsupportedError) as exc:
                    return {
                        **base,
                        "parse_status": "native_or_unknown",
                        "object_prefix": object_prefix,
                        "properties": [],
                        "raw": self._raw_info(r, physical, end),
                        "decode_note": str(exc),
                    }
                object_guid = None
                object_guid_marker = None
                # UObject::Serialize writes a 32-bit has-guid marker after
                # tagged properties for every non-CDO UE4/UE5 object.
                if parsed["terminated"] and not (export.object_flags & 0x10) and r.position + 4 <= end:
                    marker_at = r.position
                    try:
                        has_guid = r.boolean32()
                        object_guid_marker = {"physical_offset": marker_at, "has_guid": has_guid}
                        if has_guid:
                            if r.position + 16 > end:
                                raise BoundsError("UObject GUID crosses export boundary")
                            object_guid = r.guid()
                    except (BoundsError, FormatError):
                        r.seek(marker_at)
                        object_guid_marker = None
                trailing = self._raw_info(r, r.position, end) if r.position < end else None
                status = "decoded_properties" if parsed["terminated"] else "unterminated_or_native"
                return {
                    **base,
                    "parse_status": status,
                    "object_prefix": object_prefix,
                    "properties": parsed["properties"],
                    "property_terminator_found": parsed["terminated"],
                    "object_guid_marker": object_guid_marker,
                    "object_guid": object_guid,
                    "trailing_native": trailing,
                }
