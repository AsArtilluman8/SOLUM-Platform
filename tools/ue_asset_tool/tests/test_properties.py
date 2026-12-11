import struct
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from ueassettool.binary import BinaryReader
from ueassettool.model import FNameRef
from ueassettool.properties import GUID_EDITOR, GUID_NIAGARA, PropertyParser, TypeNode


class _Package:
    names = ("None", "InputPin", "Keys", "StructProperty", "RichCurveKey", "VariableName")

    def __init__(self, *, ue5: int = 1013, custom_versions: dict[str, int] | None = None):
        self.summary = SimpleNamespace(file_version_ue4=522, file_version_ue5=ue5)
        self.custom_versions = custom_versions or {}

    def fname(self, raw: tuple[int, int]) -> FNameRef:
        index, number = raw
        return FNameRef(index, number, self.names[index])

    @staticmethod
    def object_path(index: int) -> str:
        return "None" if index == 0 else f"Object[{index}]"

    def custom_version(self, guid: str, default: int = -1) -> int:
        return self.custom_versions.get(guid, default)

    @staticmethod
    def soft_object_path(index: int) -> dict[str, object]:
        if index not in (0, 1):
            raise AssertionError(index)
        return {
            "table_index": index,
            "package": None if index == 0 else "/Game/Textures/T_Test",
            "asset": None if index == 0 else "T_Test",
            "sub_path": "",
        }


class ContainerPropertyTests(unittest.TestCase):
    def test_edgraph_pin_type_version_branches_preserve_saved_and_editor_loaded(self):
        from ueassettool.properties import GUID_FRAMEWORK,GUID_RELEASE,GUID_UE5_RELEASE
        from ueassettool.errors import FormatError,UnsupportedError
        def payload(category=1,container=0,release=44,ue5_release=33):
            raw=struct.pack('<5iB',category,0,0,0,0,container)
            if container==3:
                raw+=struct.pack('<7i',category,0,0,0,0,1,0)
                if release>=32:raw+=struct.pack('<i',1)
            raw+=struct.pack('<3i',1,0,0)+struct.pack('<2i',0,0)+bytes(16)+struct.pack('<i',0)
            if release>=32:raw+=struct.pack('<i',1)
            if ue5_release>=36:raw+=struct.pack('<i',1)
            return raw
        with TemporaryDirectory() as directory:
            path=Path(directory)/'pin.bin'
            for release,ue5_release,container in ((22,-1,0),(44,33,0),(44,36,0),(44,33,3)):
                package=_Package(custom_versions={GUID_FRAMEWORK:37,GUID_RELEASE:release,GUID_UE5_RELEASE:ue5_release})
                package.names=('None','float')
                raw=payload(release=release,ue5_release=ue5_release,container=container)
                path.write_bytes(raw)
                with BinaryReader(path) as reader:
                    result=PropertyParser(package)._decode_struct(reader,TypeNode('StructProperty',[TypeNode('EdGraphPinType')]),len(raw))
                self.assertEqual(result['serialized']['category'],'float')
                self.assertEqual(result['ue_editor_loaded']['category'],'real' if ue5_release<29 else 'float')
                self.assertFalse(result['ue_editor_loaded']['is_uobject_wrapper'])
                self.assertEqual(result['serialized']['is_uobject_wrapper'],release>=32)
                self.assertIsNone(result['serialized']['subcategory_object']['object'])
                self.assertTrue(result['serialized']['serialize_float_as_single_precision'])
                if container==3:
                    self.assertEqual(result['serialized']['value_terminal']['category'],'float')
            package=_Package(custom_versions={GUID_FRAMEWORK:37,GUID_RELEASE:44,GUID_UE5_RELEASE:33})
            package.names=('None','float')
            for raw,error in ((payload(container=4),FormatError),(payload()+bytes(4),UnsupportedError)):
                path.write_bytes(raw)
                with BinaryReader(path) as reader:
                    with self.assertRaises(error):
                        PropertyParser(package)._decode_struct(reader,TypeNode('StructProperty',[TypeNode('EdGraphPinType')]),len(raw))
            package.custom_versions[GUID_FRAMEWORK]=30
            path.write_bytes(payload())
            with BinaryReader(path) as reader:
                with self.assertRaises(UnsupportedError):
                    PropertyParser(package)._decode_struct(reader,TypeNode('StructProperty',[TypeNode('EdGraphPinType')]),len(payload()))
                self.assertEqual(reader.position,0)

    def test_per_platform_float_uses_native_map_not_tagged_map_replacement(self):
        from ueassettool.errors import BoundsError,UnsupportedError
        with TemporaryDirectory() as directory:
            path = Path(directory)/"platform.bin"
            for raw, cooked, overrides in (
                    (struct.pack('<if',1,0.5),True,[]),
                    (struct.pack('<ifi',0,0.25,0),False,[]),
                    (struct.pack('<ifiiif',0,0.25,1,1,0,0.75),False,[dict(platform='InputPin',value=0.75)])):
                path.write_bytes(raw)
                with BinaryReader(path) as reader:
                    got = PropertyParser(_Package())._decode_struct(reader,TypeNode('StructProperty',[TypeNode('PerPlatformFloat')]),len(raw))
                self.assertEqual(got['cooked'],cooked)
                self.assertEqual(got['overrides'],overrides)
            for raw,error in ((struct.pack('<ifi',0,0.25,99),BoundsError),
                               (struct.pack('<ifi',1,0.25,0),UnsupportedError)):
                path.write_bytes(raw)
                with BinaryReader(path) as reader:
                    with self.assertRaises(error):
                        PropertyParser(_Package())._decode_struct(reader,TypeNode('StructProperty',[TypeNode('PerPlatformFloat')]),len(raw))

    def test_user_redirect_schema_is_bound_to_exact_nested_struct_not_system_or_name(self):
        package = _Package(ue5=1000)
        package.names = ("StructProperty",)
        raw = struct.pack("<4i",0,0,0,0)
        with TemporaryDirectory() as directory:
            path = Path(directory)/"map_tag.bin"
            path.write_bytes(raw)
            for owner, name, expected in (
                    ("NiagaraUserRedirectionParameterStore","UserParameterRedirects","NiagaraVariable"),
                    ("NiagaraSystem","UserParameterRedirects",None),
                    ("Unrelated","UserParameterRedirects",None),
                    ("NiagaraUserRedirectionParameterStore","Unrelated",None)):
                parser = PropertyParser(package)
                parser._struct_context = owner
                with BinaryReader(path) as reader:
                    node,_ = parser._legacy_type(reader,"MapProperty",name)
                self.assertEqual([p.parameters[0].name if p.parameters else None for p in node.parameters],[expected,expected])
            parser._struct_context = "outer"
            from unittest.mock import patch
            with patch.object(parser,"_decode_struct_payload",side_effect=ValueError("probe")):
                with BinaryReader(path) as reader:
                    with self.assertRaises(ValueError):
                        parser._decode_struct(reader,TypeNode("StructProperty",[TypeNode("Inner")]),len(raw))
            self.assertEqual(parser._struct_context,"outer")

    def test_native_enum_retains_authored_values_and_subclass_suffix(self):
        import hashlib
        from ueassettool.properties import GUID_CORE
        from ueassettool.errors import UnsupportedError
        with TemporaryDirectory() as directory:
            path = Path(directory) / "enum.bin"
            # Deliberately sparse/negative values: order is not the value.
            raw = struct.pack("<iiiqiiqB",2,1,0,-5,2,0,37,2) + b"extra"
            path.write_bytes(raw)
            package = _Package(custom_versions={GUID_CORE:4})
            package.path = path
            package.exports = [SimpleNamespace(payload_source=str(path))]
            decoded = dict(export_index=1, **{'class':'UserDefinedEnum'},
                           property_terminator_found=True,object_guid_marker={'has_guid':False},
                           trailing_native=dict(physical_offset=0,size=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
            parser = PropertyParser(package)
            result = parser.parse_enum_native(decoded)
            self.assertEqual(result['names'],[dict(name='InputPin',value=-5),dict(name='Keys',value=37)])
            self.assertEqual(result['cpp_form'],2)
            self.assertEqual(result['native_subclass_suffix']['size'],5)
            package.summary.file_version_ue4 = 517
            self.assertEqual(parser.parse_enum_native(decoded)['names'],result['names'])
            package.custom_versions[GUID_CORE] = 1
            with self.assertRaisesRegex(UnsupportedError,'legacy schema'):
                parser.parse_enum_native(decoded)

    def test_native_enum_rejects_bad_hash_count_and_cpp_form(self):
        import hashlib
        from ueassettool.properties import GUID_CORE
        from ueassettool.errors import BoundsError,FormatError,UnsupportedError
        with TemporaryDirectory() as directory:
            path = Path(directory) / "enum.bin"
            package = _Package(custom_versions={GUID_CORE:4})
            package.path = path
            package.exports = [SimpleNamespace(payload_source=str(path))]
            for raw,error in ((struct.pack('<iB',100,2),BoundsError),
                               (struct.pack('<iB',0,255),UnsupportedError)):
                path.write_bytes(raw)
                decoded = dict(export_index=1, **{'class':'UserDefinedEnum'},property_terminator_found=True,
                    object_guid_marker={'has_guid':False},trailing_native=dict(physical_offset=0,size=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
                with self.assertRaises(error):PropertyParser(package).parse_enum_native(decoded)
                decoded['trailing_native']['sha256'] = '0'*64
                with self.assertRaisesRegex(FormatError,'hash mismatch'):
                    PropertyParser(package).parse_enum_native(decoded)

    def test_box_native_order_width_and_raw_validity_are_preserved(self):
        from ueassettool.errors import UnsupportedError
        with TemporaryDirectory() as directory:
            path = Path(directory) / "box.bin"
            for ue5, name, fmt in ((1008,"Box","d"),(1001,"Box","f"),
                                    (1008,"Box3f","f"),(1008,"Box3d","d")):
                raw = struct.pack("<6"+fmt+"B", -3., -2., -1., 4., 5., 6., 255)
                path.write_bytes(raw)
                with BinaryReader(path) as reader:
                    got = PropertyParser(_Package(ue5=ue5))._decode_struct(
                        reader,TypeNode("StructProperty",[TypeNode(name)]),len(raw))
                    self.assertEqual(reader.position,len(raw))
                    self.assertEqual(got['min'],dict(x=-3.,y=-2.,z=-1.))
                    self.assertEqual(got['max'],dict(x=4.,y=5.,z=6.))
                    self.assertEqual(got['is_valid'],255)  # uint8, not a guessed boolean32
                with BinaryReader(path) as reader:
                    with self.assertRaises(UnsupportedError):
                        PropertyParser(_Package(ue5=ue5))._decode_struct(
                            reader,TypeNode("StructProperty",[TypeNode(name)]),len(raw)-1)
                    self.assertEqual(reader.position,0)

    def test_pre_lwc_vector2_and_vector4_decode_only_legacy_short_width(self):
        from ueassettool.errors import UnsupportedError
        with TemporaryDirectory() as directory:
            path = Path(directory) / "vectors.bin"
            for name, count in (("Vector2D",2),("Vector4",4)):
                raw = struct.pack("<"+str(count)+"f", *range(count))
                path.write_bytes(raw)
                with BinaryReader(path) as reader:
                    got = PropertyParser(_Package(ue5=1001))._decode_struct(
                        reader,TypeNode("StructProperty",[TypeNode(name)]),len(raw))
                    self.assertEqual(list(got.values()),list(range(count)))
                    self.assertEqual(reader.position,len(raw))
                with BinaryReader(path) as reader:
                    with self.assertRaisesRegex(UnsupportedError,"modern LWC"):
                        PropertyParser(_Package(ue5=1008))._decode_struct(
                            reader,TypeNode("StructProperty",[TypeNode(name)]),len(raw))
                    self.assertEqual(reader.position,0)

    def test_real_niagara_map_get_default_guids_are_decoded_not_inferred(self):
        from ueassettool.contracts import export_niagara_contract
        from ueassettool.module_graph import compile_graph_contract
        root = Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS")
        for version in ("ue50", "ue51"):
            path = root / (version + "_builtin_selected/Modules/Spawn/Initialization/"
                           "V2/InitializeParticle.uasset")
            if not path.is_file():
                self.skipTest("pinned Initialize V2 source unavailable")
            contract = export_niagara_contract(path)
            graph = compile_graph_contract(contract,
                "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle",
                "80093910-437b53c3-f4abfba3-c3df178b")
            self.assertEqual(sum(len(n.get("default_pin_bindings", {}))
                                 for n in graph["nodes"]), 45)
            for node in graph["nodes"]:
                pins = {p["id"]: p for p in node["pins"]}
                for output, default in node.get("default_pin_bindings", {}).items():
                    self.assertEqual(pins[output]["direction"], "output")
                    self.assertEqual(pins[default]["direction"], "input")
                    self.assertEqual(pins[output]["type"], pins[default]["type"])

    def test_reflected_guid_map_does_not_apply_to_unrelated_classes(self):
        package = _Package(ue5=1000)
        package.names = ("StructProperty",)
        raw = struct.pack("<4i", 0, 0, 0, 0)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "legacy_types.bin"
            path.write_bytes(raw)
            for owner, name, expected in (
                    ("NiagaraNodeParameterMapGet", "PinOutputToPinDefaultPersistentId", "Guid"),
                    ("Unrelated", "PinOutputToPinDefaultPersistentId", None),
                    ("NiagaraNodeParameterMapGet", "Unrelated", None)):
                parser = PropertyParser(package)
                parser._export_class = owner
                with BinaryReader(path) as reader:
                    node, metadata = parser._legacy_type(reader, "MapProperty", name)
                self.assertEqual([p.parameters[0].name if p.parameters else None
                                  for p in node.parameters], [expected, expected])

    def test_transform3f_and_transform3d_consume_exact_serialized_widths(self) -> None:
        transform3f = struct.pack("<10f", *(float(value) for value in range(10)))
        transform3d = struct.pack("<10d", *(float(value) for value in range(10)))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "transforms.bin"
            path.write_bytes(transform3f + transform3d)
            with BinaryReader(path) as reader:
                single = PropertyParser(_Package())._decode_struct(
                    reader, TypeNode("StructProperty", [TypeNode("FTransform3f")]), len(transform3f)
                )
                double = PropertyParser(_Package())._decode_struct(
                    reader, TypeNode("StructProperty", [TypeNode("FTransform3d")]),
                    len(transform3f) + len(transform3d),
                )
                self.assertEqual(reader.position, len(transform3f) + len(transform3d))
        self.assertEqual(single["serialization_variant"], "FTransform3f")
        self.assertEqual(single["rotation"]["w"], 3.0)
        self.assertEqual(double["serialization_variant"], "FTransform3d")
        self.assertEqual(double["scale"]["z"], 9.0)

    def test_map_replacement_entries_consume_exactly(self) -> None:
        raw = struct.pack("<iiifif", -1, 2, 7, 1.5, 9, -2.0)
        node = TypeNode("MapProperty", [TypeNode("IntProperty"), TypeNode("FloatProperty")])
        with TemporaryDirectory() as directory:
            path = Path(directory) / "map.bin"
            path.write_bytes(raw)
            with BinaryReader(path) as reader:
                value = PropertyParser(_Package())._decode_value(reader, node, len(raw), {})
                self.assertEqual(reader.position, len(raw))
        self.assertTrue(value["replace"])
        self.assertEqual(value["count"], 2)
        self.assertEqual(value["entries"][0], {"key": 7, "value": 1.5})
        self.assertEqual(value["entries"][1], {"key": 9, "value": -2.0})

    def test_map_bool_value_is_one_serialized_byte(self) -> None:
        raw = struct.pack("<iii", -1, 1, 2) + b"A\0" + b"\1"
        node = TypeNode("MapProperty", [TypeNode("StrProperty"), TypeNode("BoolProperty")])
        with TemporaryDirectory() as directory:
            path = Path(directory) / "map_bool.bin"
            path.write_bytes(raw)
            with BinaryReader(path) as reader:
                value = PropertyParser(_Package())._decode_value(reader, node, len(raw), {})
                self.assertEqual(reader.position, len(raw))
        self.assertEqual(value["entries"], [{"key": "A", "value": True}])

    def test_exact_expression_and_scalar_material_inputs(self) -> None:
        expression = struct.pack("<ii", 7, 2) + struct.pack("<ii", 1, 0)
        expression += struct.pack("<iiiii", 1, 1, 0, 1, 0)
        scalar = expression + struct.pack("<if", 1, 0.75)
        with TemporaryDirectory() as directory:
            expression_path = Path(directory) / "expression.bin"
            expression_path.write_bytes(expression)
            with BinaryReader(expression_path) as reader:
                value = PropertyParser(_Package())._decode_struct(
                    reader, TypeNode("StructProperty", [TypeNode("ExpressionInput")]), len(expression)
                )
                self.assertEqual(reader.position, 36)
            scalar_path = Path(directory) / "scalar.bin"
            scalar_path.write_bytes(scalar)
            with BinaryReader(scalar_path) as reader:
                material = PropertyParser(_Package())._decode_struct(
                    reader, TypeNode("StructProperty", [TypeNode("ScalarMaterialInput")]), len(scalar)
                )
                self.assertEqual(reader.position, 44)
        self.assertEqual(value["expression"]["package_index"], 7)
        self.assertEqual(value["input_name"], "InputPin")
        self.assertEqual(value["mask"], {"enabled": 1, "r": 1, "g": 0, "b": 1, "a": 0})
        self.assertTrue(material["use_constant"])
        self.assertEqual(material["constant"], 0.75)

    def test_base_text_array_item_consumes_exactly(self) -> None:
        def fstring(value: str) -> bytes:
            encoded = value.encode("utf-8") + b"\0"
            return struct.pack("<i", len(encoded)) + encoded

        item = struct.pack("<Ib", 0, 0)
        item += fstring("") + fstring("0123456789ABCDEF") + fstring("Weather")
        raw = struct.pack("<i", 1) + item
        node = TypeNode("ArrayProperty", [TypeNode("TextProperty")])
        with TemporaryDirectory() as directory:
            path = Path(directory) / "text_array.bin"
            path.write_bytes(raw)
            with BinaryReader(path) as reader:
                value = PropertyParser(_Package())._decode_value(reader, node, len(raw), {})
                self.assertEqual(reader.position, len(raw))
        self.assertEqual(value["count"], 1)
        self.assertEqual(value["items"][0], {
            "flags": 0,
            "history_type": "Base",
            "namespace": "",
            "key": "0123456789ABCDEF",
            "source": "Weather",
        })

    def test_modern_empty_text_reads_culture_invariant_marker(self) -> None:
        raw = struct.pack("<IbI", 0, -1, 0)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "empty_text.bin"
            path.write_bytes(raw)
            with BinaryReader(path) as reader:
                value = PropertyParser(_Package(custom_versions={GUID_EDITOR: 31}))._decode_text(reader)
                self.assertEqual(reader.position, len(raw))
        self.assertEqual(value, {
            "flags": 0, "history_type": "None", "culture_invariant_present": False,
        })

    def test_modern_niagara_variable_native_serializer(self) -> None:
        raw = struct.pack("<ii", 5, 0)  # variable FName
        raw += struct.pack("<ii", 0, 0)  # empty tagged type definition, None terminator
        raw += struct.pack("<i", 4) + struct.pack("<f", 1.25)
        node = TypeNode("StructProperty", [TypeNode("NiagaraVariable")])
        package = _Package(custom_versions={GUID_NIAGARA: 64})
        with TemporaryDirectory() as directory:
            path = Path(directory) / "niagara_variable.bin"
            path.write_bytes(raw)
            with BinaryReader(path) as reader:
                value = PropertyParser(package)._decode_struct(reader, node, len(raw))
                self.assertEqual(reader.position, len(raw))
        self.assertEqual(value["serialization"], "type-definition-registry")
        self.assertEqual(value["name"], "VariableName")
        self.assertEqual(value["data_hex"], struct.pack("<f", 1.25).hex())

    def test_deduplicated_soft_object_path_index(self) -> None:
        raw = struct.pack("<i", 1)
        node = TypeNode("SoftObjectProperty")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "soft_path.bin"
            path.write_bytes(raw)
            with BinaryReader(path) as reader:
                value = PropertyParser(_Package(ue5=1013))._decode_value(reader, node, len(raw), {})
                self.assertEqual(reader.position, len(raw))
        self.assertEqual(value, {
            "table_index": 1,
            "package": "/Game/Textures/T_Test",
            "asset": "T_Test",
            "sub_path": "",
        })

    def test_legacy_struct_array_inner_tag_and_rich_keys(self) -> None:
        key_a = struct.pack("<BBBffffff", 2, 0, 0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0)
        key_b = struct.pack("<BBBffffff", 0, 1, 0, 2.0, 3.0, 0.5, 0.0, 0.5, 0.0)
        inner_tag = struct.pack("<iiii", 2, 0, 3, 0)
        inner_tag += struct.pack("<ii", len(key_a + key_b), 0)
        inner_tag += struct.pack("<ii", 4, 0) + b"\0" * 16 + b"\0"
        raw = struct.pack("<i", 2) + inner_tag + key_a + key_b
        node = TypeNode("ArrayProperty", [TypeNode("StructProperty")])
        with TemporaryDirectory() as directory:
            path = Path(directory) / "legacy_array.bin"
            path.write_bytes(raw)
            with BinaryReader(path) as reader:
                value = PropertyParser(_Package(ue5=0))._decode_value(reader, node, len(raw), {})
                self.assertEqual(reader.position, len(raw))
        self.assertEqual(value["inner_tag"]["struct_name"], "RichCurveKey")
        self.assertEqual(value["inner_tag"]["header_size"], 49)
        self.assertEqual(value["items"][0]["value"], 1.0)
        self.assertEqual(value["items"][1]["time"], 2.0)


if __name__ == "__main__":
    unittest.main()
