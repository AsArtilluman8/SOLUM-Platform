import json
import struct
import tempfile
import unittest
from pathlib import Path

from ueassettool.errors import BoundsError, FormatError
from ueassettool.mesh import mesh_description_to_glb, parse_mesh_description, validate_glb, source_mesh_build_settings
from ueassettool.trailer import FOOTER_TAG, HEADER_TAG, PACKAGE_TAG, read_package_trailer


def fstring(value: str) -> bytes:
    raw = value.encode() + b"\0"
    return struct.pack("<i", len(raw)) + raw


def bit_array(values: list[bool]) -> bytes:
    words = bytearray(((len(values) + 31) // 32) * 4)
    for index, value in enumerate(values):
        if value:
            words[index >> 3] |= 1 << (index & 7)
    return struct.pack("<ii", 1, len(values)) + words + struct.pack("<i", values.count(False))


SIZES = {0: 16, 1: 12, 2: 8, 3: 4, 4: 4}
FORMATS = {0: "4f", 1: "3f", 2: "2f", 3: "f", 4: "i"}


def attribute(name: str, type_index: int, extent: int, values: list, default, *, flags: int = 0) -> bytes:
    count = len(values) // extent
    data = fstring(name) + struct.pack("<IIiiI", type_index, extent, count, 1, extent)
    flattened = []
    for value in values:
        flattened.append(value if isinstance(value, tuple) else (value,))
    raw = b"".join(struct.pack("<" + FORMATS[type_index], *value) for value in flattened)
    data += struct.pack("<ii", SIZES[type_index], len(values)) + raw
    data += struct.pack("<" + FORMATS[type_index], *(default if isinstance(default, tuple) else (default,)))
    return data + struct.pack("<I", flags)


def name_attribute(name: str, values: list[str], default: str = "") -> bytes:
    data = fstring(name) + struct.pack("<IIiiI", 6, 1, len(values), 1, 1)
    data += struct.pack("<i", len(values)) + b"".join(fstring(value) for value in values)
    return data + fstring(default) + struct.pack("<I", 0)


def container(name: str, valid: list[bool], attributes: list[bytes]) -> bytes:
    return fstring(name) + bit_array(valid) + struct.pack("<ii", len(valid), len(attributes)) + b"".join(attributes)


def multichannel_container(name: str, channels: list[tuple[list[bool], list[bytes]]]) -> bytes:
    return fstring(name) + struct.pack("<i", len(channels)) + b"".join(
        bit_array(valid)[4:] + struct.pack("<ii", len(valid), len(attributes)) + b"".join(attributes)
        for valid, attributes in channels
    )


def triangle_mesh_description(*, reverse_winding: bool = False) -> bytes:
    vertices = container("Vertices", [True] * 3, [attribute(
        "Position", 1, 1, [(0.0, 0.0, 0.0), (100.0, 0.0, 0.0), (0.0, 100.0, 0.0)], (0.0, 0.0, 0.0)
    )])
    instances = container("VertexInstances", [True] * 3, [
        attribute("VertexIndex", 4, 1, [0, 1, 2], -1),
        attribute("TextureCoordinate", 2, 1, [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0)], (0.0, 0.0)),
        attribute("Normal", 1, 1, [(0.0, 0.0, 1.0)] * 3, (0.0, 0.0, 0.0)),
        attribute("Tangent", 1, 1, [(1.0, 0.0, 0.0)] * 3, (0.0, 0.0, 0.0)),
        attribute("BinormalSign", 3, 1, [1.0] * 3, 0.0),
        attribute("Color", 0, 1, [(1.0, 1.0, 1.0, 1.0)] * 3, (1.0, 1.0, 1.0, 1.0)),
    ])
    triangles = container("Triangles", [True], [
        # UE left-handed winding that agrees with the serialized +Z normal.
        attribute("VertexInstanceIndex", 4, 3,
                  [0, 1, 2] if reverse_winding else [0, 2, 1], -1, flags=16),
        attribute("PolygonGroupIndex", 4, 1, [0], -1, flags=16),
    ])
    groups = container("PolygonGroups", [True], [name_attribute("ImportedMaterialSlotName", ["TestMaterial"])])
    pieces = [vertices, instances, container("UVs", [], []), container("Edges", [], []), triangles, container("Polygons", [True], []), groups]
    return struct.pack("<i", len(pieces)) + b"".join(pieces)


class MeshTests(unittest.TestCase):
    def test_source_build_settings_never_certify_raw_mesh_as_render_data(self):
        self.assertEqual(source_mesh_build_settings({})['status'], 'SOURCE_MODELS_UNAVAILABLE')
        model = {'terminated': True, 'properties': [
            {'name': 'StaticMeshDescriptionBulkData', 'value': {'package_index': 8}},
            {'name': 'BuildSettings', 'decode_status': 'decoded', 'raw': {'sha256': 'a'*64},
             'value': {'terminated': True, 'properties': [
                 {'name': 'bRecomputeTangents', 'decode_status': 'decoded', 'value': True},
                 {'name': 'bUseMikkTSpace', 'decode_status': 'decoded', 'value': False},
                 {'name': 'UnknownInput', 'decode_status': 'raw', 'value': None}]}}]}
        source = {'properties': [{'name': 'SourceModels', 'decode_status': 'decoded',
                  'raw': {'sha256': 'b'*64}, 'value': {'count': 1, 'items': [model]}}]}
        result = source_mesh_build_settings(source)
        self.assertFalse(result['render_data_certified'])
        self.assertIs(result['lods'][0]['fields']['bRecomputeTangents'], True)
        self.assertIs(result['lods'][0]['fields']['bUseMikkTSpace'], False)
        self.assertEqual(result['lods'][0]['unavailable_fields'], ['UnknownInput'])
        self.assertEqual(result['lods'][0]['bulk_reference'], {'package_index': 8})
        model['terminated'] = False
        self.assertEqual(source_mesh_build_settings(source)['lods'][0]['fields'], {})

    def test_multiple_mesh_element_channels_are_parsed_not_mistaken_for_marker(self) -> None:
        original = triangle_mesh_description()
        single = container("UVs", [], [])
        multiple = multichannel_container("UVs", [([], []), ([True, False], [])])
        mesh = parse_mesh_description(original.replace(single, multiple, 1))
        self.assertEqual(mesh.summary()["containers"]["UVs"]["element_channels"], 2)
        self.assertEqual(mesh.extra_channels["UVs"][0].valid, [True, False])

    def test_explicit_vfx_override_preserves_authored_winding_despite_inverted_normals(self) -> None:
        mesh = parse_mesh_description(triangle_mesh_description(reverse_winding=True))
        source = {"object_name": "UnlitVfxCard", "status": "VERIFIED"}
        with self.assertRaisesRegex(FormatError, "winding disagrees"):
            mesh_description_to_glb(mesh, source=source)
        try:
            glb, report = mesh_description_to_glb(
                mesh, source=source, allow_inverted_face_normals=True)
        except (TypeError, FormatError) as exc:
            self.fail("explicit authored-winding preservation was rejected: " + str(exc))
        self.assertEqual(report["inverted_face_normal_triangles"], 1)
        self.assertLess(report["face_normal_alignment_min"], 0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "authored-winding.glb"
            path.write_bytes(glb)
            self.assertEqual(validate_glb(path)["status"], "VERIFIED")

    def test_mesh_description_to_valid_glb(self) -> None:
        mesh = parse_mesh_description(triangle_mesh_description())
        glb, report = mesh_description_to_glb(mesh, source={"object_name": "Triangle", "status": "VERIFIED"})
        self.assertEqual(report["triangle_count"], 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "triangle.glb"
            path.write_bytes(glb)
            self.assertEqual(validate_glb(path)["status"], "VERIFIED")

    def test_glb_validator_rejects_out_of_range_index(self) -> None:
        mesh = parse_mesh_description(triangle_mesh_description())
        glb, _ = mesh_description_to_glb(
            mesh, source={"object_name": "Triangle", "status": "VERIFIED"},
        )
        corrupted = bytearray(glb)
        json_size = struct.unpack_from("<I", corrupted, 12)[0]
        document = json.loads(corrupted[20:20 + json_size].decode("utf-8"))
        binary_header = 20 + json_size
        self.assertEqual(corrupted[binary_header + 4:binary_header + 8], b"BIN\0")
        binary_start = binary_header + 8
        accessor = document["accessors"][document["meshes"][0]["primitives"][0]["indices"]]
        view = document["bufferViews"][accessor["bufferView"]]
        index_offset = binary_start + view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        formats = {5121: "B", 5123: "H", 5125: "I"}
        struct.pack_into("<" + formats[accessor["componentType"]], corrupted, index_offset, 99)
        accessor["min"] = [1]
        accessor["max"] = [99]
        json_payload = json.dumps(document, separators=(",", ":")).encode("utf-8")
        json_payload += b" " * ((-len(json_payload)) % 4)
        binary_chunk = bytes(corrupted[binary_header:])
        rebuilt = struct.pack(
            "<III", 0x46546C67, 2, 12 + 8 + len(json_payload) + len(binary_chunk),
        )
        rebuilt += struct.pack("<I4s", len(json_payload), b"JSON") + json_payload + binary_chunk
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad-index.glb"
            path.write_bytes(rebuilt)
            with self.assertRaisesRegex(BoundsError, "invalid indices"):
                validate_glb(path)

    def test_package_trailer_bounds(self) -> None:
        identifier = bytes(range(20))
        payload = b"x" * 64
        header = struct.pack("<QIIQi", HEADER_TAG, 2, 77, len(payload), 1)
        entry = identifier + struct.pack("<qQQHHB", 0, len(payload), 128, 0, 0, 0)
        trailer_length = len(header) + len(entry) + len(payload) + 20
        footer = struct.pack("<QQI", FOOTER_TAG, trailer_length, PACKAGE_TAG)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trailer.uasset"
            path.write_bytes(header + entry + payload + footer)
            result = read_package_trailer(path, offset=0)
            self.assertEqual(result.entries[0].absolute_offset, 77)
            self.assertEqual(result.entries[0].identifier, identifier.hex())


if __name__ == "__main__":
    unittest.main()
