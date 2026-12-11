#!/usr/bin/env python3
"""Prove small shared UE5.1.1 Niagara graph rules from pinned source.

This certifies source behavior only, not SOLUM execution or visual parity.
"""

import argparse
import hashlib
import json
import math
import os
import re
import struct
import tempfile
from pathlib import Path
import tarfile

from ue_stage2_status_ready import derive, print_status, publish_version_proof, write_atomic
from ue_stage2_current_pin_map import load_graph_pin_map


VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
DIRECTION_14 = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/"
                "DirectionAndLengthSafe.DirectionAndLengthSafe@25933E6F43129927B4A40B91DF6E2B1E")
DIRECTION_13 = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/"
                "DirectionAndLengthSafe.DirectionAndLengthSafe@94D1EE524DD07299D154F587EE2C91BB")
VECTOR = ("GRAPH_FUNCTION_VERSION::/Niagara/DynamicInputs/TypeConversions/"
          "VectorFromFloat.VectorFromFloat@00000000000000000000000000000000")
CAMERA = ("GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Camera/"
          "CameraOffset.CameraOffset@00000000000000000000000000000000")
POLAR = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/"
         "PolarToCartesianCoordinates.PolarToCartesianCoordinates@00000000000000000000000000000000")
ROTATE = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/"
          "RotateVector2D.RotateVector2D@00000000000000000000000000000000")
SELECT_V4 = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/ChannelMasks/"
             "SelectV4Channel.SelectV4Channel@00000000000000000000000000000000")
QUAT_VECTOR = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/"
               "MultiplyVectorWithQuaternion.MultiplyVectorWithQuaternion@00000000000000000000000000000000")
SPHERICAL = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/"
             "SphericalToCartesianCoordinates.SphericalToCartesianCoordinates@00000000000000000000000000000000")
ANGLE = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/"
         "FindAngleBetweenVectors.FindAngleBetweenVectors@00000000000000000000000000000000")
MUL_VECTOR = ("GRAPH_FUNCTION_VERSION::/Niagara/DynamicInputs/Multiply/"
              "Multiply_Vector.Multiply_Vector@00000000000000000000000000000000")
MAKE_VEC2 = ("GRAPH_FUNCTION_VERSION::/Niagara/DynamicInputs/TypeConversions/"
             "MakeVector2D.MakeVector2D@00000000000000000000000000000000")
COLOR_VEC3 = ("GRAPH_FUNCTION_VERSION::/Niagara/DynamicInputs/TypeConversions/"
              "MakeVectorFromLinearColorRGB.MakeVectorFromLinearColorRGB@00000000000000000000000000000000")
BROADCAST_VEC2 = ("GRAPH_FUNCTION_VERSION::/Niagara/DynamicInputs/TypeConversions/"
                  "Vector2DFromFloat.Vector2DFromFloat@00000000000000000000000000000000")
LONGEST = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/"
           "IsolateLongestVectorComponent.IsolateLongestVectorComponent@00000000000000000000000000000000")
ANGLE_UNITS = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/"
               "AngleUnitConverter.AngleUnitConverter@DDC61F92426424B784A77997633268C9")
ANGLE_ENUM = "/Niagara/Enums/Angles/ENiagara_AngleInput.ENiagara_AngleInput"
NORMALIZED_EXEC = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/"
                   "NormalizedExecutionIndex.NormalizedExecutionIndex@BEFABE4947FE3C7A200F37859488418C")
XYZ_QUAT = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/"
            "XYZRotationToQuaternion.XYZRotationToQuaternion@AD28D47F44AD2612D8E6F9A08C359A77")
XYZ_INLINE = ("INLINE_CUSTOM_HLSL::" + XYZ_QUAT.split("::", 1)[1] + ":E4749C3F466E2F628A8C8D8EC6986A01")
XYZ_CODE_SHA = "8746344633d76bd01815c41e2c7b7f8bec68a9bf48d5e3abb4d8dd4392777c2b"
MATRIX_QUAT = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/"
               "MatrixToQuaternion.MatrixToQuaternion@00000000000000000000000000000000")
MATRIX_SIGNATURE = ("REACHABLE_SCRIPTLESS_SIGNATURE::" + MATRIX_QUAT.split("::", 1)[1] +
                    ":1A5A097F4D5340EE74E707A5C7909381:FastMatrixToQuaternion")
BASIS_QUAT = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/"
              "MakeQuaternionFrom3BasisVectors.MakeQuaternionFrom3BasisVectors@00000000000000000000000000000000")
FIND_QUAT = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/"
             "FindQuatBetween.FindQuatBetween@30384A234D656231CD88D3BC86BDFD05")
FIND_INLINE = "INLINE_CUSTOM_HLSL::" + FIND_QUAT.split("::", 1)[1] + ":5A25A2A4455E3C692D3322A954DF887F"
FIND_CODE_SHA = "c9e9355afd9656f9e88c300b338a6d978475b500cd1b9fc313448f60af223bc6"
APPLY_ROTATION = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Modules/Solvers/"
                  "ApplyRotationVector.ApplyRotationVector@00000000000000000000000000000000")
AXIS_QUAT = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/"
             "AxisAngleToQuaternion.AxisAngleToQuaternion@00000000000000000000000000000000")
MUL_QUAT = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Rotation/"
            "MultiplyQuaternion.MultiplyQuaternion@00000000000000000000000000000000")
RANDOM_INFO = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/"
               "GetRandomInfo.GetRandomInfo@00000000000000000000000000000000")
RANDOM_ENUM = "/Niagara/Enums/ENiagaraRandomnessMode.ENiagaraRandomnessMode"
RANDOM_RANGE = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/"
                "RandomRangeFloat.RandomRangeFloat@00000000000000000000000000000000")
DRAG_VELOCITY = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Drag/"
                 "DragVelocity.DragVelocity@00000000000000000000000000000000")
REMAP_RANGE = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/V2/"
               "RemapRange.RemapRange@00000000000000000000000000000000")
SATURATE = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Math/"
            "SaturateFloat.SaturateFloat@00000000000000000000000000000000")
SATURATE_INLINE = "INLINE_CUSTOM_HLSL::" + SATURATE.split("::", 1)[1] + ":04C64086480DA644FCC88485B815E918"
SATURATE_CODE_SHA = "6c2755a41dfe45ae0e5c717821b013439628bb127a17151936b6e69eb0cb485e"
DISTANCE_OLD = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/"
                "NormalizeDistanceRange.NormalizeDistanceRange@12512CE44F87DA1B105BF6A023F01206")
DISTANCE_CURRENT = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/"
                    "NormalizeDistanceRange.NormalizeDistanceRange@DAA0A5A44CF95D110E12E8A82839D259")
FALLOFF_CURRENT = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/V2/"
                   "DistanceBasedFalloff.DistanceBasedFalloff@AF7FC3C04967D7C1A15C0ABF4E57997F")
V2_RANDOM_FLOAT = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/V2/"
                   "CalculateRandomRangeFloat.CalculateRandomRangeFloat@00000000000000000000000000000000")
V2_RANDOM_GENERIC = V2_RANDOM_FLOAT.replace("CalculateRandomRangeFloat", "CalculateRandomRange")
V2_RANDOM_INTEGER = V2_RANDOM_FLOAT.replace("CalculateRandomRangeFloat", "CalculateRandomRangeInteger")
V2_RANDOM_BOOL = V2_RANDOM_FLOAT.replace("CalculateRandomRangeFloat", "CalculateRandomBool")
V2_RANDOM_KEYS = (V2_RANDOM_FLOAT, V2_RANDOM_GENERIC, V2_RANDOM_INTEGER, V2_RANDOM_BOOL)
SCALE_SPRITE = ("GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/Size/"
                "ScaleSpriteSize.ScaleSpriteSize@DABCE3884CFD4506508DF9B50E34C4B9")
BOOL_TIMER = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Helpers/"
              "SetBoolByTimer.SetBoolByTimer@00000000000000000000000000000000")
TRANSFORM_BASE = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Localspace/"
                  "TransformBase.TransformBase@00000000000000000000000000000000")
TRANSFORM_VECTOR_OLD = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Localspace/"
                        "TransformVector.TransformVector@619C0DB24584BC92F4A1AA8AE28E6DAC")
TRANSFORM_VECTOR = TRANSFORM_VECTOR_OLD.replace("619C0DB24584BC92F4A1AA8AE28E6DAC", "E2FA8534416015E3F1F21E9E9155CE60")
TRANSFORM_KEYS = (TRANSFORM_BASE, TRANSFORM_VECTOR_OLD, TRANSFORM_VECTOR)
SIM_POSITION = ("GRAPH_FUNCTION_VERSION::/Niagara/Functions/Localspace/"
                "SimulationPosition.SimulationPosition@6F64B2404E2D519CEE4752A1363118FB")
SIM_POSITION_INPUT = ("GRAPH_FUNCTION_VERSION::/Niagara/DynamicInputs/Helpers/"
                      "SimulationPosition.SimulationPosition@00000000000000000000000000000000")
SIM_POSITION_OLD = ("NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Localspace/"
                    "SimulationPosition.SimulationPosition@5E5C52F54019F23C552181AA77342473")
SYSTEM_LOCATION = ("GRAPH_FUNCTION_VERSION::/Niagara/Modules/Spawn/Location/"
                   "SystemLocation.SystemLocation@00000000000000000000000000000000")
LOCATION_KEYS = (SIM_POSITION_OLD, SIM_POSITION_INPUT, SIM_POSITION, SYSTEM_LOCATION)
INITIAL_FORCES = ("GRAPH_FUNCTION_VERSION::/Niagara/Modules/Solvers/"
                  "ApplyInitialForces.ApplyInitialForces@32CC6F424D49EE81B50451A5967467E9")
MATRIX_DEFAULT_SOURCE = {
    "NiagaraMatrixTypeEditorUtilities.h": ("Source/NiagaraEditor/Private/TypeEditorUtilities/NiagaraMatrixTypeEditorUtilities.h",
        "76d045faead55d455055bb086c58d9f98de073cbf40b0d211f5bab04a70648a6"),
    "NiagaraMatrixTypeEditorUtilities.cpp": ("Source/NiagaraEditor/Private/TypeEditorUtilities/NiagaraMatrixTypeEditorUtilities.cpp",
        "90da54ced75e69c23cfa1d43cb9a04b30207f3a48c6dc13fd88f8f46ec5135c2"),
}
GRAPHS = {
    INITIAL_FORCES: ("9ceef3f18fa37db6aec9e548234cd0d5b6744cd8f9db39f03b37d93e1f90e40d", 33),
    TRANSFORM_BASE: ("2c3ba6d7ceb4ac24929ead4592310a6d14850c4d23b23f46559ddbcf19f02e9b", 41),
    TRANSFORM_VECTOR_OLD: ("40c528709565797eaf995012d9de463a8e84443fe692c88e92e6aedb216da461", 14),
    TRANSFORM_VECTOR: ("9eca36e12ee30e978171e2fac88ca6b11dfffa24ab2127aca3742c51b3e73934", 11),
    SIM_POSITION_OLD: ("82bd4d883f7450dc1425076bdbf0ab0d383a56bc51e99119e9225215031ad5de", 3),
    SIM_POSITION_INPUT: ("dcb1bd48828eac70c1a395be6d7a5e85e3db2159400552f33931d6e14f88c19c", 4),
    SIM_POSITION: ("3220c816d16c13f35ef1089bba407a422b93b6e03df18f39761a831f79695124", 5),
    SYSTEM_LOCATION: ("19ce5a5c3dc7060a414a8adcb49d129198eeaa55ea996917f5c6b67cc21a1ebf", 16),
    SCALE_SPRITE: ("0e13a2e53461a923e914280abb7af0418f1fef7356512475daec3ce403c9f727", 8),
    BOOL_TIMER: ("ea931ece8904de37ff2d8c279a24779901ecd259139de156e37cc2db0d4bce44", 14),
    V2_RANDOM_FLOAT: ("db8a49776cd5d4975ad7ea1e0fdfeb991fa84b6413243cc4c6b8404103040da3", 38),
    V2_RANDOM_GENERIC: ("88ac1faf70201426549b3752e1aec8ce62012666d995eb8ca4678c91001e4986", 38),
    V2_RANDOM_INTEGER: ("e0646ea1c8f2b5e54372d74cba763ec9cf3061d5ab227452d60dc1a9c00cedce", 41),
    V2_RANDOM_BOOL: ("cc8699f4f891e96ef246f08c5f5c3e19c6ef78a26f02df443307dc4ea321e13f", 4),
    RANDOM_INFO: ("439f99e0c6a76ef68e6981bd62e9d7429c58f4bfecc50a564fcebde5ffac6d3e", 23),
    RANDOM_RANGE: ("fe9cd46ab35f27781f7c78f75f0de4a71c5a910b28229ba35ca70a38154b434d", 17),
    DRAG_VELOCITY: ("ed42aa23fa230269124b0b24204bc2f21c1831aeaeed7d22dfafb6bc7136fa51", 15),
    REMAP_RANGE: ("c75942314eac4824bab0cfc98669ce75a1253a0ab7df90077134cc41db3d221c", 12),
    SATURATE: ("68c082b2038f20f99970d5cfe9732ed9ad4cc715111db9896def17284cdf4269", 6),
    DISTANCE_OLD: ("ba7dff586822a3fbdcbc05a6fb88878094a170c5185892721b8fd3f00d978f03", 13),
    DISTANCE_CURRENT: ("312a77b43a5807a9d425d93948a4f5595f8224fd3d9a442960567bf23c2a5bea", 14),
    FALLOFF_CURRENT: ("f5f4626622fd742d15eb97dc532e311b904d659b9230de241b6394711288df45", 16),
    APPLY_ROTATION: ("cca146b08ccc871c2a54716643153a9adc6eb7a1d9b6170debbbfadb417e6e6b", 17),
    FIND_QUAT: ("2a2714d76fb7819ceaa963f09bc358030934753224d87e3830425f5b41d2ba7a", 7),
    NORMALIZED_EXEC: ("ec82f86e23937995b4013976cc6965881dcef79c2f28e33478b1e88102ea68e5", 9),
    XYZ_QUAT: ("9a11dc7df4f6d1411cbe5b7bb405b4b20b2dbf84dbf5e768e00406985ecd03dd", 5),
    MATRIX_QUAT: ("0698ba59942c037d4d09240976666dfb21928e75f2c94c8b269c0259b910ff0e", 3),
    BASIS_QUAT: ("65f5e7985f28959c097c6e0ffca9666598869da1fdcb9c56693bcb8c4ff00291", 9),
    DIRECTION_14: ("d1eafb1eefecee283c6790fcb00842bc82ecfd7f08b839bfbb66267b1ed7b7f9", 14),
    DIRECTION_13: ("ac623611ae842b159a96dc622a95d07d31d63fb3cd094ab975f63c169e759928", 13),
    VECTOR: ("14ca326e7ebfb6e3a663b707bc4193008ee5318e2316463561f4b8cac907284d", 4),
    CAMERA: ("dc6f5d7d9af7fae2cf7032c098b85a3134df86572d000359aaf68c0f7ce5cd88", 4),
    POLAR: ("b9133a1ad5546c56daee2ab954939a1d40080a9719a25397b4c7c7c9c4a98666", 13),
    ROTATE: ("df80e6055538c52343730e019b69a0cde19186cf2351dd494e5c390e7e2600d9", 13),
    SELECT_V4: ("2afcfeb25b23a00f6b3087c0d572f7fa595cb8ecd74ff9bb04cb238564496de5", 5),
    QUAT_VECTOR: ("db55e60b502843874d6532a3c2b54e05a0e29122d64869bc3d17be4190026e01", 22),
    SPHERICAL: ("74802b633215eabc33c6cabd17857f3f762cfc022ec0ca230d0dae8d84365398", 23),
    ANGLE: ("bb59df694aa3ed179d666dec390c09033f8da367724c6459a03c50f716d137cc", 6),
    MUL_VECTOR: ("7e70fc9b98de8a0ef64bdcd7a8c60994c78ae4b7e2fd2a1465c79050bb54b833", 4),
    MAKE_VEC2: ("cefd3a9f555a1507055b08c53929cc449fca515da11860badb11aab483f3d2c6", 4),
    COLOR_VEC3: ("4aac8ceea57c653d28933e394b2094e9548c37163633f7875f2835127c2b0ae5", 4),
    BROADCAST_VEC2: ("206e743dd634199efedf0fa3e57fe589b5dfa64f70e9af3dddcb5f1a726979f3", 4),
    LONGEST: ("5333f1e477faec950ebdc3f463a54fc6b37246176ff9b3f2b20371d658285188", 19),
    ANGLE_UNITS: ("3c9020fdd70e8961871ea80c6f365a5bf3df3ec34a4dd6f53f78b4e080d7e903", 15),
}
SOURCE = {
    "NiagaraNodeUsageSelector.cpp": ("Source/NiagaraEditor/Private/NiagaraNodeUsageSelector.cpp", "6377c34fdd5a6c13a7c30b8da65c395094ed0ef655ea1a5af4b5d2fe1cba5e86"),
    "NiagaraScript.cpp": ("Source/Niagara/Private/NiagaraScript.cpp", "18e9753076104ac818bec8ec87a5188863109ffd7a391fcba9c0bbc1b1fbd9dd"),
    "EdGraphSchema_Niagara.cpp": ("Source/NiagaraEditor/Private/EdGraphSchema_Niagara.cpp", "636fe75486dbe61d4d515d91cb3ee0960f378f35634f0af5e73dca53f04501a0"),
    "NiagaraEditorUtilities.cpp": ("Source/NiagaraEditor/Private/NiagaraEditorUtilities.cpp", "2ddd1b363f9e1795bb7dc2e4cccb1d0b35237c1af829d1bd81161218b46b6c0f"),
    "INiagaraEditorTypeUtilities.h": ("Source/NiagaraEditor/Public/INiagaraEditorTypeUtilities.h", "f216fc5f7e3d8cf856eb8903055e0f0766f1588d00c8740a1a35a048828e11e1"),
    "NiagaraIntegerTypeEditorUtilities.h": ("Source/NiagaraEditor/Private/TypeEditorUtilities/NiagaraIntegerTypeEditorUtilities.h", "652c12ee0b92703c00f132a6fdddb6b5c3cb5c7d92d27d1f5e3dd20445ddbbda"),
    "NiagaraEditorModule.cpp": ("Source/NiagaraEditor/Private/NiagaraEditorModule.cpp", "f02c7f449505be895ddd2bb39953052108ff6b90e88751fffea5dc1ac47efae5"),
    "NiagaraTypes.h": ("Source/Niagara/Public/NiagaraTypes.h", "ff3239b62bb61118d4f5efa3a1f1f7de94c7bf2265fc56ac29b9a7deee834373"),
    "NiagaraFunctionLibrary.cpp": ("Source/Niagara/Private/NiagaraFunctionLibrary.cpp",
                                   "23f73951b592a72b7ff59c4be3f5e911bc0418b3cee53b52e6b78bfea082bd7d"),
    "NiagaraEditorCommon.cpp": ("Source/NiagaraEditor/Private/NiagaraEditorCommon.cpp",
                                "eaabfe94ad32ff777205d065521c4a3ad3b9a505a6d2e703ffecff4d1d5ea974"),
    "NiagaraHlslTranslator.cpp": ("Source/NiagaraEditor/Private/NiagaraHlslTranslator.cpp",
                                   "2f2a51c7d0489e22a0f2882df2b0520ae8b77a90059ab25582056209320727da"),
    "NiagaraNodeParameterMapGet.cpp": ("Source/NiagaraEditor/Private/NiagaraNodeParameterMapGet.cpp",
                                       "57e8931ca932caaffcddee8721ea28cf6db88fa94174f420b514a72163661cd9"),
    "NiagaraNodeStaticSwitch.cpp": ("Source/NiagaraEditor/Private/NiagaraNodeStaticSwitch.cpp",
                                   "cb8bd6a53b040e4db0a619714044a63db83f4f423c37aaf14af89115110601eb"),
    "NiagaraNodeIf.cpp": ("Source/NiagaraEditor/Private/NiagaraNodeIf.cpp",
                         "2fdd4e2d77f1e40ce439f1af80f69d7e04d42d73cb3ba2a1a42f6df8baa219bb"),
}


def sha_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_graphs(data, archive_path, graph_specs=None):
    """Read exact SHA-bound source graphs; optional specs reuse the same cache.

    External bundles give (sha256, nodes, dependencies, has_custom_hlsl).
    Legacy callers retain their existing fixed structural expectations.
    """
    specs = GRAPHS if graph_specs is None else graph_specs
    worklist = data["stage2_active_dependency_worklist"]
    targets = {}
    for item, spec in specs.items():
        expected_hash, node_count = spec[:2]
        dependencies = spec[2] if graph_specs is not None else (3 if item in {FIND_QUAT, APPLY_ROTATION} else 2 if item in {DISTANCE_CURRENT, FALLOFF_CURRENT, SYSTEM_LOCATION} else 1 if item in {XYZ_QUAT, MATRIX_QUAT, BASIS_QUAT, RANDOM_RANGE, SATURATE, DISTANCE_OLD, V2_RANDOM_BOOL, TRANSFORM_VECTOR_OLD, TRANSFORM_VECTOR, SIM_POSITION} else 0)
        has_custom = spec[3] if graph_specs is not None else item in {XYZ_QUAT, FIND_QUAT, SATURATE}
        row = worklist["items"][item]
        summary = row["source_graph"]
        if (summary["graph_sha256"] != expected_hash or
                summary["node_count"] != node_count or
                summary["function_dependency_count"] != dependencies or
                bool(summary["custom_hlsl_nodes"]) != has_custom):
            raise ValueError("EASY_VECTOR_WORKLIST_CHANGED:" + item)
        targets["export/" + row["source_graph_file"]] = item
    found = {}
    cache_setting = os.environ.get("SOLUM_STAGE2_RAW_GRAPH_CACHE")
    cache_dir = Path(cache_setting) if cache_setting else None

    def admit(item, body):
        if hashlib.sha256(body).hexdigest() != specs[item][0]:
            raise ValueError("EASY_VECTOR_GRAPH_SHA_CHANGED:" + item)
        graph = json.loads(body)
        if graph["script_path"] + "@" + graph["requested_version"] != worklist["items"][item]["key"]:
            raise ValueError("EASY_VECTOR_GRAPH_VERSION_CHANGED:" + item)
        found[item] = graph

    if cache_dir:
        for item in targets.values():
            cached = cache_dir / (specs[item][0] + ".json")
            if cached.is_file():
                # Exact original bytes, not a lossy projection or unverified cache marker.
                admit(item, cached.read_bytes())
        if set(found) == set(specs):
            return found
    if sha_file(archive_path) != worklist["source_archive_sha256"]:
        raise ValueError("EASY_VECTOR_ARCHIVE_CHANGED")
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            item = targets.get(member.name)
            if item is None or item in found:
                continue
            body = archive.extractfile(member).read()
            admit(item, body)
            if cache_dir:
                cache_dir.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile("wb", dir=cache_dir, delete=False) as stream:
                    temporary = Path(stream.name)
                    try:
                        stream.write(body)
                        stream.close()
                        os.replace(temporary, cache_dir / (specs[item][0] + ".json"))
                    finally:
                        temporary.unlink(missing_ok=True)
            if set(found) == set(specs):
                break
    if set(found) != set(specs):
        raise ValueError("EASY_VECTOR_GRAPH_MISSING")
    return found


def properties(node):
    return {entry["name"]: entry["value_ue_text"]
            for entry in node["native_properties"]["properties"]}


def pin(nodes, index, name, links, default=None):
    value = next((entry for entry in nodes[index]["pins"] if entry["name"] == name), None)
    if (value is None or sorted(value["linked_pin_keys"]) != sorted(links) or
            (default is not None and value["default_value"] != default)):
        raise ValueError("EASY_VECTOR_PIN_CHANGED:" + str(index) + ":" + name)
    return value


def verify_direction(graph, has_unused_input):
    nodes = graph["nodes"]
    if len(nodes) != (14 if has_unused_input else 13):
        raise ValueError("EASY_VECTOR_DIRECTION_SIZE_CHANGED")
    shift = 0 if has_unused_input else -1
    expected_ops = {2: "Numeric::CmpLT", 7+shift: "Numeric::Dot",
                    8+shift: "Numeric::Mul", 9+shift: "Numeric::RSqrt",
                    10+shift: "Numeric::Mul", 11+shift: "Numeric::Rcp",
                    13+shift: "Numeric::Length"}
    for index, op in expected_ops.items():
        if nodes[index]["class"] != "NiagaraNodeOp" or \
                properties(nodes[index]).get("OpName") != op:
            raise ValueError("EASY_VECTOR_DIRECTION_OP_CHANGED:" + str(index))
    for index, variable in ((1, 'Name="V"' if has_unused_input else 'Name="Vector"'),
                            (3, 'Name="Fallback"' if has_unused_input else
                             'Name="Fallback Vector"'),
                            (4, 'Name="Threshold"')):
        if nodes[index]["class"] != "NiagaraNodeInput" or \
                variable not in properties(nodes[index]).get("Input", ""):
            raise ValueError("EASY_VECTOR_DIRECTION_INPUT_CHANGED:" + str(index))
    if has_unused_input:
        if nodes[6]["class"] != "NiagaraNodeInput" or \
                'Name="Fallback Length"' not in properties(nodes[6]).get("Input", "") or \
                any(entry["linked_pin_keys"] for entry in nodes[6]["pins"]):
            raise ValueError("EASY_VECTOR_UNUSED_INPUT_CHANGED")
    dot, square, rsqrt, multiply, reciprocal, select, fallback_length = \
        (7+shift, 8+shift, 9+shift, 10+shift, 11+shift, 12+shift, 13+shift)
    for index, name, links in (
            (dot, "A", ["1:0"]), (dot, "B", ["1:0"]),
            (square, "A", ["4:0"]), (square, "B", ["4:0"]),
            (2, "A", [f"{dot}:2"]), (2, "B", [f"{square}:2"]),
            (rsqrt, "A", [f"{dot}:2"]),
            (multiply, "A", ["1:0"]), (multiply, "B", [f"{rsqrt}:1"]),
            (reciprocal, "A", [f"{rsqrt}:1"]),
            (fallback_length, "A", ["3:0"]),
            (select, "Direction if True", ["3:0"]),
            (select, "Length if True", [f"{fallback_length}:1"]),
            (select, "Direction if False", [f"{multiply}:2"]),
            (select, "Length if False", [f"{reciprocal}:1"]),
            (5, "InputPin", ["2:2"]),
            (select, "Selector", ["5:1"]),
            (0, "Direction", [f"{select}:5"]),
            (0, "Length", [f"{select}:6"]),
            (0, "Below Threshold", ["5:1"])):
        pin(nodes, index, name, links)
    if nodes[select]["class"] != "NiagaraNodeSelect":
        raise ValueError("EASY_VECTOR_DIRECTION_SELECT_CHANGED")


def verify_polar(graph):
    nodes = graph["nodes"]
    if len(nodes) != 13:
        raise ValueError("EASY_VECTOR_POLAR_SIZE_CHANGED")
    for index, op in ((2, "Numeric::Mul"), (3, "Numeric::Mul"),
                      (6, "Numeric::Cosine"), (7, "Numeric::Sine"),
                      (12, "Numeric::Mul")):
        if nodes[index]["class"] != "NiagaraNodeOp" or \
                properties(nodes[index]).get("OpName") != op:
            raise ValueError("EASY_VECTOR_POLAR_OP_CHANGED:" + str(index))
    for index, variable in ((1, 'Name="Theta"'), (4, 'Name="Radius"'),
                            (8, 'Name="Period"')):
        if variable not in properties(nodes[index]).get("Input", ""):
            raise ValueError("EASY_VECTOR_POLAR_INPUT_CHANGED:" + str(index))
    if nodes[5]["class"] != "NiagaraNodeConvert" or \
            nodes[9]["class"] != "NiagaraNodeConvert":
        raise ValueError("EASY_VECTOR_POLAR_CONVERT_CHANGED")
    for index, name, links, default in (
            (6, "Angle", ["1:0"], None), (6, "Period", ["8:0"], None),
            (7, "Angle", ["1:0"], None), (7, "Period", ["8:0"], None),
            (2, "A", ["4:0"], None), (2, "B", ["6:2"], None),
            (3, "A", ["4:0"], None), (3, "B", ["7:2"], None),
            (12, "A", ["7:2"], None), (12, "B", [], "-1.000000"),
            (5, "X", ["2:2"], None), (5, "Y", ["3:2"], None),
            (9, " - Sin(theta)", ["12:2"], None),
            (9, "Cos(theta)", ["6:2"], None),
            (0, "XY", ["5:1"], None), (0, "dXdY", ["9:1"], None),
            (0, "dX", ["12:2"], None), (0, "dY", ["6:2"], None)):
        pin(nodes, index, name, links, default)


def verify_rotate(graph):
    nodes = graph["nodes"]
    if len(nodes) != 13:
        raise ValueError("EASY_VECTOR_ROTATE_SIZE_CHANGED")
    for index, op in ((1, "Numeric::Sine"), (2, "Numeric::Cosine"),
                      (3, "Numeric::Mul"), (4, "Numeric::Subtract"),
                      (5, "Numeric::Mul"), (6, "Numeric::Mul"),
                      (7, "Numeric::Mul"), (8, "Numeric::Add")):
        if nodes[index]["class"] != "NiagaraNodeOp" or \
                properties(nodes[index]).get("OpName") != op:
            raise ValueError("EASY_VECTOR_ROTATE_OP_CHANGED:" + str(index))
    if ('Name="Vector2D"' not in properties(nodes[9]).get("Input", "") or
            'Name="NormalizedAngle"' not in properties(nodes[10]).get("Input", "") or
            nodes[11]["class"] != "NiagaraNodeConvert" or
            nodes[12]["class"] != "NiagaraNodeConvert"):
        raise ValueError("EASY_VECTOR_ROTATE_INPUT_OR_CONVERT_CHANGED")
    for index, name, links, default in (
            (1, "Angle", ["10:0"], None), (1, "Period", [], "1.0"),
            (2, "Angle", ["10:0"], None), (2, "Period", [], "1.0"),
            (11, "Input 1", ["9:0"], None),
            (11, "X", ["3:0", "6:0"], None),
            (11, "Y", ["5:0", "7:0"], None),
            (3, "B", ["2:2"], None), (5, "B", ["1:2"], None),
            (4, "A", ["3:2"], None), (4, "B", ["5:2"], None),
            (6, "B", ["1:2"], None), (7, "B", ["2:2"], None),
            (8, "A", ["6:2"], None), (8, "B", ["7:2"], None),
            (12, "X", ["4:2"], None), (12, "Y", ["8:2"], None),
            (0, "NewOutput", ["12:1"], None)):
        pin(nodes, index, name, links, default)


def verify_select_v4(graph):
    nodes = graph["nodes"]
    if [node["class"] for node in nodes] != [
            "NiagaraNodeOutput", "NiagaraNodeInput", "NiagaraNodeInput",
            "NiagaraNodeConvert", "NiagaraNodeSelect"]:
        raise ValueError("EASY_VECTOR_SELECT_V4_TOPOLOGY_CHANGED")
    if ('Name="Float4"' not in properties(nodes[1]).get("Input", "") or
            'Name="Target Channel"' not in properties(nodes[2]).get("Input", "")):
        raise ValueError("EASY_VECTOR_SELECT_V4_INPUT_CHANGED")
    for index, name, links in (
            (3, "Input 1", ["1:0"]),
            (3, "X", ["4:0"]), (3, "Y", ["4:1"]),
            (3, "Z", ["4:2"]), (3, "W", ["4:3"]),
            (4, "NiagaraFloat if X", ["3:1"]),
            (4, "NiagaraFloat if Y", ["3:3"]),
            (4, "NiagaraFloat if Z", ["3:4"]),
            (4, "NiagaraFloat if W", ["3:5"]),
            (4, "Selector", ["2:0"]),
            (0, "NewOutput", ["4:5"])):
        pin(nodes, index, name, links)
    mapping = properties(nodes[3]).get("Connections", "")
    if any('SourcePath=("' + channel + '")' not in mapping
           for channel in "XYZW") or mapping.count('DestinationPath=("Value")') != 4:
        raise ValueError("EASY_VECTOR_SELECT_V4_CONVERT_CHANGED")


def verify_quat_vector(graph):
    nodes = graph["nodes"]
    if len(nodes) != 22 or nodes[21]["class"] != "EdGraphNode_Comment":
        raise ValueError("EASY_VECTOR_QUAT_SIZE_CHANGED")
    expected_ops = {3: "Numeric::Dot", 4: "Numeric::Mul", 5: "Numeric::Mul",
                    6: "Numeric::Mul", 7: "Numeric::Dot", 8: "Numeric::Subtract",
                    9: "Numeric::Mul", 10: "Numeric::Add", 11: "Numeric::Add",
                    12: "Numeric::Mul", 13: "Vector3::Cross"}
    for index, name in expected_ops.items():
        if nodes[index]["class"] != "NiagaraNodeOp" or \
                properties(nodes[index]).get("OpName") != name:
            raise ValueError("EASY_VECTOR_QUAT_OP_CHANGED:" + str(index))
    if ('Name="Vector"' not in properties(nodes[1]).get("Input", "") or
            'Name="Quaternion"' not in properties(nodes[15]).get("Input", "") or
            nodes[2]["class"] != "NiagaraNodeConvert"):
        raise ValueError("EASY_VECTOR_QUAT_INPUT_CHANGED")
    for index, name, links, default in (
            (2, "Input1", ["15:0"], None),
            (3, "A", ["2:1"], None), (3, "B", ["1:0"], None),
            (4, "A", ["3:2"], None), (4, "B", [], "2"),
            (5, "A", ["2:1"], None), (5, "B", ["4:2"], None),
            (6, "A", ["2:2"], None), (6, "B", ["2:2"], None),
            (7, "A", ["2:1"], None), (7, "B", ["2:1"], None),
            (8, "A", ["6:2"], None), (8, "B", ["7:2"], None),
            (9, "A", ["8:2"], None), (9, "B", ["1:0"], None),
            (10, "A", ["5:2"], None), (10, "B", ["9:2"], None),
            (12, "A", ["2:2"], None), (12, "B", [], "2"),
            (13, "A", ["2:1"], None), (13, "B", ["1:0"], None),
            (14, "A", ["13:2"], None), (14, "B", ["12:2"], None),
            (11, "A", ["10:2"], None), (11, "B", ["14:2"], None),
            (0, "Vector", ["11:2"], None)):
        pin(nodes, index, name, links, default)
    mapping = properties(nodes[2]).get("Connections", "")
    if any('SourcePath=("' + channel + '")' not in mapping for channel in "XYZW") or \
            'DestinationPath=("Value")' not in mapping:
        raise ValueError("EASY_VECTOR_QUAT_CONVERT_CHANGED")


def verify_spherical(graph):
    nodes = graph["nodes"]
    if len(nodes) != 23:
        raise ValueError("EASY_VECTOR_SPHERICAL_SIZE_CHANGED")
    for index, op in ((4, "Numeric::Mul"), (5, "Numeric::Mul"),
                      (6, "Numeric::Cosine"), (7, "Numeric::Cosine"),
                      (8, "Numeric::Sine"), (9, "Numeric::Sine"),
                      (11, "Numeric::Cosine(Radians)"), (12, "Numeric::Cosine(Radians)"),
                      (13, "Numeric::Sine(Radians)"), (14, "Numeric::Sine(Radians)"),
                      (20, "Numeric::Mul"), (21, "Numeric::Mul")):
        if nodes[index]["class"] != "NiagaraNodeOp" or properties(nodes[index]).get("OpName") != op:
            raise ValueError("EASY_VECTOR_SPHERICAL_OP_CHANGED:" + str(index))
    for index, variable in ((1, 'Name="Azimuthal Angle"'), (2, 'Name="Polar Angle"')):
        if variable not in properties(nodes[index]).get("Input", ""):
            raise ValueError("EASY_VECTOR_SPHERICAL_INPUT_CHANGED")
    for index, true_source, false_source in ((10, "11:1", "7:2"), (15, "14:1", "8:2"),
                                              (16, "12:1", "6:2"), (17, "13:1", "9:2")):
        if nodes[index]["class"] != "NiagaraNodeStaticSwitch" or \
                properties(nodes[index]).get("InputParameterName") != "Use Radians As Input":
            raise ValueError("EASY_VECTOR_SPHERICAL_SWITCH_CHANGED")
        pin(nodes, index, "NiagaraFloat if true", [true_source])
        pin(nodes, index, "NiagaraFloat if false", [false_source])
    if nodes[18]["class"] != "NiagaraNodeStaticSwitch" or \
            properties(nodes[18]).get("InputParameterName") != "Use Polar Coodinate Form":
        raise ValueError("EASY_VECTOR_SPHERICAL_FORM_CHANGED")
    for index, name, links, default in (
            (6, "Angle", ["2:0"], None), (7, "Angle", ["1:0"], None),
            (8, "Angle", ["1:0"], None), (9, "Angle", ["2:0"], None),
            (6, "Period", [], "1.0"), (7, "Period", [], "1.0"),
            (8, "Period", [], "1.0"), (9, "Period", [], "1.0"),
            (11, "A", ["1:0"], None), (12, "A", ["2:0"], None),
            (13, "A", ["2:0"], None), (14, "A", ["1:0"], None),
            (4, "A", ["16:2"], None), (4, "B", ["10:2"], None),
            (5, "A", ["16:2"], None), (5, "B", ["15:2"], None),
            (20, "A", ["16:2"], None), (20, "B", ["15:2"], None),
            (21, "A", ["17:2"], None), (21, "B", ["15:2"], None),
            (3, "X", ["4:2"], None), (3, "Y", ["5:2"], None),
            (3, "Z", ["17:2"], None), (19, "X", ["20:2"], None),
            (19, "Y", ["21:2"], None), (19, "Z", ["10:2"], None),
            (18, "Vector if true", ["19:1"], None),
            (18, "Vector if false", ["3:1"], None),
            (22, "Input 1", ["18:2"], None), (0, "Vector", ["18:2"], None),
            (0, "X", ["22:1"], None), (0, "Y", ["22:3"], None), (0, "Z", ["22:4"], None)):
        pin(nodes, index, name, links, default)
    for index in (3, 19, 22):
        mapping = properties(nodes[index]).get("Connections", "")
        if nodes[index]["class"] != "NiagaraNodeConvert" or any(
                (('SourcePath=("' + c + '")') if index == 22 else
                 ('DestinationPath=("' + c + '")')) not in mapping for c in "XYZ"):
            raise ValueError("EASY_VECTOR_SPHERICAL_CONVERT_CHANGED")


def verify_angle(graph):
    nodes = graph["nodes"]
    if len(nodes) != 6:
        raise ValueError("EASY_VECTOR_ANGLE_SIZE_CHANGED")
    for index, variable in ((1, 'Name="Normalized Vector A"'), (2, 'Name="Normalized Vector B"')):
        if variable not in properties(nodes[index]).get("Input", ""):
            raise ValueError("EASY_VECTOR_ANGLE_INPUT_CHANGED")
    for index, op in ((3, "Numeric::ArcCosine(Degrees)"),
                      (4, "Numeric::ArcCosine(Radians)"), (5, "Numeric::Dot")):
        if nodes[index]["class"] != "NiagaraNodeOp" or properties(nodes[index]).get("OpName") != op:
            raise ValueError("EASY_VECTOR_ANGLE_OP_CHANGED")
    for index, name, links in ((5, "A", ["1:0"]), (5, "B", ["2:0"]),
                                (3, "A", ["5:2"]), (4, "A", ["5:2"]),
                                (0, "Angle in Degrees", ["3:1"]),
                                (0, "Angle in Radians", ["4:1"])):
        pin(nodes, index, name, links)


def verify_small_conversion(item, graph):
    nodes = graph["nodes"]
    expected_last = "NiagaraNodeOp" if item == MUL_VECTOR else "NiagaraNodeConvert"
    if [n["class"] for n in nodes] != ["NiagaraNodeOutput", "NiagaraNodeInput",
                                        "NiagaraNodeParameterMapGet", expected_last]:
        raise ValueError("EASY_VECTOR_SMALL_TOPOLOGY_CHANGED")
    pin(nodes, 2, "Source", ["1:0"])
    if item == MUL_VECTOR:
        if properties(nodes[3]).get("OpName") != "Numeric::Mul":
            raise ValueError("EASY_VECTOR_SMALL_OP_CHANGED")
        for index, name, links in ((2, "Module.A", ["3:0"]), (2, "Module.B", ["3:1"]),
                                    (3, "A", ["2:1"]), (3, "B", ["2:2"]),
                                    (0, "Result", ["3:2"])):
            pin(nodes, index, name, links)
    else:
        mapping = properties(nodes[3]).get("Connections", "")
        if item == COLOR_VEC3:
            pin(nodes, 2, "Module.Color", ["3:0"])
            pin(nodes, 3, "Color", ["2:1"])
            pin(nodes, 0, "Vector", ["3:1"])
            for source, dest in zip("RGB", "XYZ"):
                if ('SourcePath=("' + source + '")') not in mapping or \
                        ('DestinationPath=("' + dest + '")') not in mapping:
                    raise ValueError("EASY_VECTOR_SMALL_CONVERT_CHANGED")
        else:
            if item == MAKE_VEC2:
                pin(nodes, 2, "Module.X", ["3:0"])
                pin(nodes, 2, "Module.Y", ["3:3"])
                y_source = "2:3"
            else:
                pin(nodes, 2, "Module.Value", ["3:0", "3:3"])
                y_source = "2:1"
            pin(nodes, 3, "X", ["2:1"])
            pin(nodes, 3, "Y", [y_source])
            pin(nodes, 0, "Vec2", ["3:1"])
            if mapping.count('SourcePath=("Value")') != 2 or any(
                    'DestinationPath=("' + c + '")' not in mapping for c in "XY"):
                raise ValueError("EASY_VECTOR_SMALL_CONVERT_CHANGED")


def verify_longest(graph):
    nodes = graph["nodes"]
    if len(nodes) != 19 or 'Name="Vector"' not in properties(nodes[18]).get("Input", ""):
        raise ValueError("EASY_VECTOR_LONGEST_INPUT_CHANGED")
    for index, op in ((2, "Numeric::CmpGT"), (4, "Numeric::CmpGT"),
                      (5, "Boolean::LogicAnd"), (6, "Numeric::Abs"),
                      (7, "Numeric::CmpGT"), (8, "Numeric::CmpGT"),
                      (9, "Boolean::LogicAnd"), (10, "Numeric::CmpGT"),
                      (11, "Numeric::CmpGT"), (12, "Boolean::LogicAnd"),
                      (15, "Numeric::Mul"), (16, "Numeric::Mul"), (17, "Numeric::Mul")):
        if nodes[index]["class"] != "NiagaraNodeOp" or properties(nodes[index]).get("OpName") != op:
            raise ValueError("EASY_VECTOR_LONGEST_OP_CHANGED:" + str(index))
    for index, name, links in (
            (6, "A", ["18:0"]), (1, "Input 1", ["6:1"]),
            (2, "A", ["1:1"]), (2, "B", ["1:3"]),
            (4, "A", ["1:1"]), (4, "B", ["1:4"]),
            (7, "A", ["1:3"]), (7, "B", ["1:1"]),
            (8, "A", ["1:3"]), (8, "B", ["1:4"]),
            (10, "A", ["1:4"]), (10, "B", ["1:1"]),
            (11, "A", ["1:4"]), (11, "B", ["1:3"]),
            (5, "A", ["2:2"]), (5, "B", ["4:2"]),
            (9, "A", ["7:2"]), (9, "B", ["8:2"]),
            (12, "A", ["10:2"]), (12, "B", ["11:2"]),
            (3, "Condition", ["5:2"]), (13, "Condition", ["9:2"]),
            (14, "Condition", ["12:2"]), (15, "A", ["3:3"]),
            (15, "B", ["13:3"]), (16, "A", ["15:2"]),
            (16, "B", ["14:3"]), (17, "A", ["18:0"]),
            (17, "B", ["16:2"]), (0, "Result", ["17:2"])):
        pin(nodes, index, name, links)
    for index, basis in ((3, "1.000000,0,0"), (13, "0.000000,1.000000,0"),
                          (14, "0.000000,0.000000,1.000000")):
        if nodes[index]["class"] != "NiagaraNodeIf":
            raise ValueError("EASY_VECTOR_LONGEST_IF_CHANGED")
        pin(nodes, index, "Vector if True", [], basis)
        pin(nodes, index, "Vector if False", [], "1.000000,1.000000,1.000000")
    mapping = properties(nodes[1]).get("Connections", "")
    if nodes[1]["class"] != "NiagaraNodeConvert" or any(
            'SourcePath=("' + c + '")' not in mapping for c in "XYZ"):
        raise ValueError("EASY_VECTOR_LONGEST_CONVERT_CHANGED")


def verify_angle_units(graph):
    nodes = graph["nodes"]
    if len(nodes) != 15 or 'Name="Angle"' not in properties(nodes[14]).get("Input", ""):
        raise ValueError("EASY_VECTOR_ANGLE_UNITS_INPUT_CHANGED")
    labels = ("Degrees", "Normalized Angle (0-1)", "Radians")
    for index, selector, sources in ((1, "Angle Input", ["2:3", "9:3", "10:3"]),
                                     (2, "Angle Output", ["11:1", "3:2", "4:1"]),
                                     (9, "Angle Output", ["6:2", "12:1", "7:1"]),
                                     (10, "Angle Output", ["5:1", "8:2", "13:1"])):
        props = properties(nodes[index])
        if nodes[index]["class"] != "NiagaraNodeStaticSwitch" or \
                props.get("InputParameterName") != selector or ANGLE_ENUM not in props.get("SwitchTypeData", ""):
            raise ValueError("EASY_VECTOR_ANGLE_UNITS_ENUM_CHANGED")
        for label, source in zip(labels, sources):
            pin(nodes, index, "NiagaraFloat if " + label, [source])
    for index, op in ((3, "Numeric::Div"), (4, "Numeric::DegreesToRadians"),
                      (5, "Numeric::RadiansToDegrees"), (6, "Numeric::Mul"),
                      (7, "Numeric::DegreesToRadians"), (8, "Numeric::Div")):
        if nodes[index]["class"] != "NiagaraNodeOp" or properties(nodes[index]).get("OpName") != op:
            raise ValueError("EASY_VECTOR_ANGLE_UNITS_OP_CHANGED")
    for index, name, links, default in (
            (11, "InputPin", ["14:0"], None), (12, "InputPin", ["14:0"], None),
            (13, "InputPin", ["14:0"], None), (3, "A", ["11:1"], None),
            (3, "B", [], "360.000000"), (4, "A", ["11:1"], None),
            (5, "A", ["13:1"], None), (6, "A", ["12:1"], None),
            (6, "B", [], "360.000000"), (7, "A", ["6:2"], None),
            (8, "A", ["5:1"], None), (8, "B", [], "360.000000"),
            (0, "ConvertedAngle", ["1:3"], None)):
        pin(nodes, index, name, links, default)
    if any(nodes[index]["class"] != "NiagaraNodeReroute" for index in (11, 12, 13)):
        raise ValueError("EASY_VECTOR_ANGLE_UNITS_REROUTE_CHANGED")


def verify_basis_quaternion(graph):
    nodes = graph["nodes"]
    if [n["class"] for n in nodes] != ["NiagaraNodeOutput", "NiagaraNodeInput", "NiagaraNodeInput", "NiagaraNodeInput",
            "NiagaraNodeConvert", "NiagaraNodeConvert", "NiagaraNodeConvert", "NiagaraNodeConvert", "NiagaraNodeFunctionCall"]:
        raise ValueError("BASIS_QUAT_TOPOLOGY_CHANGED")
    pin(nodes, 0, "Quat", ["8:1"])
    pin(nodes, 8, "NewInput", ["4:1"])
    if properties(nodes[8]).get("FunctionScript") != "/Script/Niagara.NiagaraScript'/Niagara/Functions/Rotation/MatrixToQuaternion.MatrixToQuaternion'":
        raise ValueError("BASIS_QUAT_FUNCTION_CHANGED")
    for index, row_pin, linked in ((5, "Row 0", "4:0"), (6, "Row 1", "4:3"), (7, "Row 2", "4:4")):
        pin(nodes, index, "Input 1", [str(index-4) + ":0"])
        pin(nodes, index, "Output 1", [linked])
        pin(nodes, 4, row_pin, [str(index) + ":1"])
        mapping = properties(nodes[index]).get("Connections", "")
        if mapping.count("SourcePinId=") != 4 or any(
                'SourcePath=("' + axis + '")' not in mapping or 'DestinationPath=("' + axis + '")' not in mapping
                for axis in "XYZ"):
            raise ValueError("BASIS_QUAT_COMPONENT_MAPPING_CHANGED")
    mapping = properties(nodes[4]).get("Connections", "")
    if mapping.count("SourcePinId=") != 4 or any('DestinationPath=("Row' + str(i) + '")' not in mapping for i in range(4)):
        raise ValueError("BASIS_QUAT_ROW_MAPPING_CHANGED")


def basis_quaternion_contract():
    return pure_contract(
        "Caller X Vector,Y Vector,Z Vector float3; source converter mappings and exact MatrixToQuaternion version0 dependency",
        "Source input vector defaults are zero, NOT an invented orthonormal basis. Caller supplies actual basis; unlinked homogeneous components/row3 do not participate in the certified child kernel's top3x3 quaternion calculation",
        "No branch in wrapper; child native CPU/GPU branch policies remain distinct as already certified",
        "Construct top3x3 MATRIX ROWS from X,Y,Z vectors respectively, preserving X/Y/Z components. Forward matrix to exact MatrixToQuaternion child. No transpose, normalize, orthogonalize, axis inversion or handedness repair",
        "Dimensionless caller basis vectors and xyzw quaternion; ROWS not columns",
        "Exact child quaternion output; nonorthogonal/zero bases not silently repaired and no claim of a valid unit rotation for them")


def verify_matrix_quaternion(graph):
    nodes = graph["nodes"]
    if [n["class"] for n in nodes] != ["NiagaraNodeOutput", "NiagaraNodeFunctionCall", "NiagaraNodeInput"]:
        raise ValueError("MATRIX_QUAT_TOPOLOGY_CHANGED")
    pin(nodes, 0, "Quat", ["1:1"])
    pin(nodes, 1, "Mat", ["2:0"])
    props = properties(nodes[1])
    signature = props.get("Signature", "")
    if props.get("FunctionScript") != "None" or not all(token in signature for token in
            ('Name="FastMatrixToQuaternion"', 'OwnerName="FastPathLibrary"', 'Name="Mat"', 'Name="Quat"', 'bSupportsCPU=True', 'bSupportsGPU=True')):
        raise ValueError("MATRIX_QUAT_NATIVE_BINDING_CHANGED")
    default_bytes = struct.pack("<16f", *[float(i // 4 == i % 4) for i in range(16)])
    expected = "VarData=(" + ",".join(str(b) for b in default_bytes) + ")"
    if expected not in properties(nodes[2]).get("Input", ""):
        raise ValueError("MATRIX_QUAT_DEFAULT_CHANGED")


def matrix_quaternion_reference(matrix, gpu=False):
    """Pinned native branch/formula reference; not an executed UE trace."""
    tr = sum(matrix[i][i] for i in range(3))
    if tr > 0:
        inv = 1 / math.sqrt(tr + 1)
        s = .5 * inv
        return [(matrix[1][2]-matrix[2][1])*s, (matrix[2][0]-matrix[0][2])*s,
                (matrix[0][1]-matrix[1][0])*s, .5/inv]
    if gpu:
        i = 0 if matrix[0][0] > matrix[1][1] and matrix[0][0] > matrix[2][2] else (1 if matrix[1][1] > matrix[2][2] else 2)
    else:
        i = 0
        if matrix[1][1] > matrix[0][0]:
            i = 1
        if matrix[2][2] > matrix[i][i]:
            i = 2
    j, k = (i+1) % 3, (i+2) % 3
    inv = 1/math.sqrt(matrix[i][i]-matrix[j][j]-matrix[k][k]+1)
    s = .5*inv
    q = [0.] * 4
    q[i], q[j], q[k], q[3] = .5/inv, (matrix[i][j]+matrix[j][i])*s, (matrix[i][k]+matrix[k][i])*s, (matrix[j][k]-matrix[k][j])*s
    return q


def matrix_quaternion_contract():
    contract = pure_contract(
        "Saved native FastPathLibrary.FastMatrixToQuaternion Mat matrix4→Quat quaternion signature; actual matrix coefficients",
        "Source input identity matrix default; caller can override. CPU VM reads16 floats row-major Mat.M[j>>2][j&3] and writes xyzw4 floats",
        "trace>0 common branch; else CPU selects first largest diagonal using strict comparisons from index0. GPU selects0 only if m00>m11 AND m00>m22, otherwise1 if m11>m22, else2. Equal-diagonal tie branch differs; do not merge CPU/GPU policy",
        "trace>0: inv=rsqrt(trace+1),s=.5*inv; qxyz=(m12-m21,m20-m02,m01-m10)*s,qw=.5/inv. Otherwise i selected as above,j=(i+1)%3,k=(i+2)%3,inv=rsqrt(mii-mjj-mkk+1),s=.5*inv; qi=.5/inv,qj=(mij+mji)*s,qk=(mik+mki)*s,qw=(mjk-mkj)*s. No transpose, matrix repair or extra quaternion normalization inserted",
        "Dimensionless matrix rotation coefficients; quaternion xyzw with native row/sign convention; translation and bottom row ignored",
        "Source quaternion result; CPU/GPU may choose antipodal representations at ties. No bitwise equivalence claim or promise for invalid/non-rotation matrices")
    contract.update(
        resource_binding="Native CPU binding name FastMatrixToQuaternion selects FVectorKernelFastMatrixToQuaternion::Exec; HLSL definition requires exact FunctionSignature match. GetVectorVMFastPathOps returns empty when !bIgnoreConsoleVariable and GAllowFastPathFunctionLibrary==0; DefineFunctionHLSL independently initializes the table before exact-key lookup",
        typed_external_inputs="Actual source CPU/GPU invocation, matrix packing and coefficients, compiled signature key/VM register binding, library discovery flags and nonfinite sqrt/division backend behavior. Source equation/registration proof is NOT proof of native execution or actual project flags")
    return contract


def verify_xyz_quaternion(graph):
    nodes = graph["nodes"]
    if [n["class"] for n in nodes] != ["NiagaraNodeOutput", "NiagaraNodeInput", "NiagaraNodeInput", "NiagaraNodeInput", "NiagaraNodeCustomHlsl"]:
        raise ValueError("XYZ_QUAT_TOPOLOGY_CHANGED")
    for index, name, port in ((1, "X", "Roll"), (2, "Y", "Pitch"), (3, "Z", "Yaw")):
        value = properties(nodes[index]).get("Input", "")
        if 'Name="' + name + '"' not in value or 'VarData=(0,0,0,0)' not in value:
            raise ValueError("XYZ_QUAT_INPUT_CHANGED")
        pin(nodes, 4, port, [str(index) + ":0"])
    pin(nodes, 0, "Quaternion", ["4:3"])
    custom = properties(nodes[4])
    if hashlib.sha256(custom.get("CustomHlsl", "").encode()).hexdigest() != XYZ_CODE_SHA:
        raise ValueError("XYZ_QUAT_CODE_CHANGED")
    if any(custom.get(n) != "" for n in ("AbsoluteIncludeFilePaths", "VirtualIncludeFilePaths")):
        raise ValueError("XYZ_QUAT_INCLUDES_UNASSESSED")
    signature = custom.get("Signature", "")
    if not all('Name="' + name + '"' in signature for name in ("Roll", "Pitch", "Yaw", "RotationQuat")):
        raise ValueError("XYZ_QUAT_SIGNATURE_CHANGED")


def xyz_quaternion_contract():
    return pure_contract(
        "Saved X→Roll, Y→Pitch, Z→Yaw float inputs; exact inline Custom Hlsl body, no include files",
        "Serialized X,Y,Z defaults0; caller may override. No generic Euler-angle function substituted",
        "No branch; compute S/C for each input multiplied by saved literal3.1415927",
        "SP=sin(Y*pi_literal),SY=sin(Z*pi_literal),SR=sin(X*pi_literal); CP/CY/CR corresponding cos. q=(CR*SP*SY-SR*CP*CY, -CR*SP*CY-SR*CP*SY, CR*CP*SY-SR*SP*CY, CR*CP*CY+SR*SP*SY). No sign reversal, degree/radian reinterpretation or renormalization inserted",
        "Normalized turns: source multiplies by pi for half-angle; quaternion xyzw with exact source signs/order, not generic XYZ Euler convention",
        "Quaternion output from source body; shader/VM sincos precision and downstream rotation consumers remain separate")


def verify_normalized_execution(graph):
    nodes = graph["nodes"]
    if [n["class"] for n in nodes] != ["NiagaraNodeOutput", "NiagaraNodeOp", "NiagaraNodeOp",
            "NiagaraNodeConvert", "NiagaraNodeConvert", "NiagaraNodeInput", "NiagaraNodeOp",
            "NiagaraNodeInput", "NiagaraNodeIf"]:
        raise ValueError("NORMALIZED_EXEC_TOPOLOGY_CHANGED")
    for index, op in ((1, "Util::ExecIndex"), (2, "Numeric::Div"), (6, "Numeric::Add")):
        if properties(nodes[index]).get("OpName") != op:
            raise ValueError("NORMALIZED_EXEC_OPERATOR_CHANGED")
    for index, name, links, default in (
            (0, "Normalized Exec Index", ["2:2"], None),
            (2, "A", ["4:1"], None), (2, "B", ["3:1"], None),
            (3, "Engine.ExecutionCount", ["8:3"], None),
            (4, "Engine.ExecutionCount", ["1:0"], None),
            (6, "A", ["5:0"], None), (6, "B", [], "-1"),
            (8, "Condition", ["7:0"], None),
            (8, "int32 if True", ["6:2"], None), (8, "int32 if False", ["5:0"], None)):
        pin(nodes, index, name, links, default)
    for index in (3, 4):
        if properties(nodes[index]).get("Connections", "").count('SourcePath=("Value")') != 1 or \
                properties(nodes[index]).get("Connections", "").count('DestinationPath=("Value")') != 1:
            raise ValueError("NORMALIZED_EXEC_CONVERSION_CHANGED")
        types = [{entry["name"]: entry["value_ue_text"] for entry in p["type"]["properties"]}.get("PinSubCategoryObject", "")
                 for p in nodes[index]["pins"][:2]]
        if "NiagaraInt32" not in types[0] or "NiagaraFloat" not in types[1]:
            raise ValueError("NORMALIZED_EXEC_CONVERSION_TYPES_CHANGED")
    for index, name, default in ((5, "Engine Execution Count", "(0,0,0,0)"),
                                 (7, "Normalized Range Includes One", "(255,255,255,255)")):
        value = properties(nodes[index]).get("Input", "")
        if 'Name="' + name + '"' not in value or "VarData=" + default not in value:
            raise ValueError("NORMALIZED_EXEC_INPUT_CHANGED")
        source_type = {p["name"]: p["value_ue_text"] for p in nodes[index]["pins"][0]["type"]["properties"]}.get("PinSubCategoryObject", "")
        if ("NiagaraInt32" if index == 5 else "NiagaraBool") not in source_type:
            raise ValueError("NORMALIZED_EXEC_INPUT_TYPE_CHANGED")


def verify_graph(item, graph):
    nodes = graph["nodes"]
    if item == TRANSFORM_BASE:
        verify_transform_base(graph)
    elif item in (TRANSFORM_VECTOR_OLD, TRANSFORM_VECTOR):
        verify_transform_vector(item, graph)
    elif item in LOCATION_KEYS:
        verify_location_graph(item, graph)
    elif item == INITIAL_FORCES:
        verify_initial_forces_graph(graph)
    elif item == SCALE_SPRITE:
        verify_sprite_scale_graph(graph)
    elif item == BOOL_TIMER:
        verify_bool_timer_graph(graph)
    elif item == V2_RANDOM_FLOAT:
        verify_v2_random_float(graph)
    elif item in (V2_RANDOM_GENERIC, V2_RANDOM_INTEGER):
        verify_v2_range_graph(item, graph)
    elif item == V2_RANDOM_BOOL:
        verify_v2_bool_graph(graph)
    elif item in (DISTANCE_OLD, DISTANCE_CURRENT, FALLOFF_CURRENT):
        verify_distance_graph(item, graph)
    elif item == SATURATE:
        verify_saturate_graph(graph)
    elif item in (DRAG_VELOCITY, REMAP_RANGE):
        verify_arithmetic_graph(item, graph)
    elif item == RANDOM_RANGE:
        verify_random_range(graph)
    elif item == RANDOM_INFO:
        verify_random_info(graph)
    elif item == APPLY_ROTATION:
        verify_apply_rotation(graph)
    elif item == FIND_QUAT:
        verify_find_quaternion(graph)
    elif item == BASIS_QUAT:
        verify_basis_quaternion(graph)
    elif item == MATRIX_QUAT:
        verify_matrix_quaternion(graph)
    elif item == XYZ_QUAT:
        verify_xyz_quaternion(graph)
    elif item == NORMALIZED_EXEC:
        verify_normalized_execution(graph)
    elif item in (DIRECTION_14, DIRECTION_13):
        verify_direction(graph, item == DIRECTION_14)
    elif item == VECTOR:
        if [node["class"] for node in nodes] != [
                "NiagaraNodeOutput", "NiagaraNodeInput",
                "NiagaraNodeParameterMapGet", "NiagaraNodeConvert"]:
            raise ValueError("EASY_VECTOR_VECTOR_TOPOLOGY_CHANGED")
        pin(nodes, 2, "Source", ["1:0"])
        for name in ("X", "Y", "Z"):
            pin(nodes, 3, name, ["2:1"])
        pin(nodes, 2, "Module.Value", ["3:0", "3:3", "3:4"])
        pin(nodes, 2, "None", [], "1")
        pin(nodes, 0, "Vec3", ["3:1"])
        mapping = properties(nodes[3]).get("Connections", "")
        if mapping.count('SourcePath=("Value")') != 3 or any(
                'DestinationPath=("' + channel + '")' not in mapping
                for channel in "XYZ"):
            raise ValueError("EASY_VECTOR_CONVERT_MAPPING_CHANGED")
    elif item == CAMERA:
        if [node["class"] for node in nodes] != [
                "NiagaraNodeOutput", "NiagaraNodeInput",
                "NiagaraNodeParameterMapGet", "NiagaraNodeParameterMapSet"]:
            raise ValueError("EASY_VECTOR_CAMERA_TOPOLOGY_CHANGED")
        pin(nodes, 2, "Source", ["1:0"])
        pin(nodes, 3, "Source", ["1:0"])
        pin(nodes, 3, "Dest", ["0:0"])
        pin(nodes, 2, "Module.Camera Offset Amount", ["3:2"])
        pin(nodes, 2, "None", [], "0.000000")
        pin(nodes, 3, "Particles.CameraOffset", ["2:1"])
        pin(nodes, 0, "OutputMap", ["3:1"])
    elif item == POLAR:
        verify_polar(graph)
    elif item == ROTATE:
        verify_rotate(graph)
    elif item == SELECT_V4:
        verify_select_v4(graph)
    elif item == QUAT_VECTOR:
        verify_quat_vector(graph)
    elif item == SPHERICAL:
        verify_spherical(graph)
    elif item == ANGLE:
        verify_angle(graph)
    elif item in (MUL_VECTOR, MAKE_VEC2, COLOR_VEC3, BROADCAST_VEC2):
        verify_small_conversion(item, graph)
    elif item == LONGEST:
        verify_longest(graph)
    elif item == ANGLE_UNITS:
        verify_angle_units(graph)
    else:
        raise ValueError("EASY_VECTOR_UNKNOWN_GRAPH:" + item)


def transform_base_reference(source_space, destination_space, local_space):
    """Exact graph rule for the three defined ENiagaraCoordinateSpace values."""
    spaces = {"Simulation", "World", "Local"}
    if source_space not in spaces or destination_space not in spaces:
        raise ValueError("TRANSFORM_UNSUPPORTED_COORDINATE_SPACE")
    source = ("Local" if local_space else "World") if source_space == "Simulation" else source_space
    destination = ("Local" if local_space else "World") if destination_space == "Simulation" else destination_space
    use_original = source == destination
    # The unused matrix/direction outputs are still observable source outputs.
    local_to_world = ((local_space and source_space == "Simulation" and destination_space == "World") or
                      (source_space == "Local" and destination_space == "World") or
                      (not local_space and source_space == "Local" and destination_space == "Simulation"))
    return use_original, "LocalToWorldTransform" if local_to_world else "WorldToLocalTransform", local_to_world


def evaluate_transform_base(graph, source_space, destination_space, local_space):
    """Bounded source-graph evaluator for exhaustive branch checks, not a runtime."""
    nodes = graph["nodes"]
    supplied = {1: source_space, 2: destination_space, 32: "LocalToWorldTransform",
                33: "WorldToLocalTransform", 34: bool(local_space)}
    visiting = set()
    memo = {}

    def value(key):
        if key in memo:
            return memo[key]
        if key in visiting:
            raise ValueError("TRANSFORM_GRAPH_CYCLE")
        visiting.add(key)
        index, position = map(int, key.split(":"))
        node = nodes[index]
        output = node["pins"][position]
        if output["key"] != key or output["direction"] != "OUTPUT":
            raise ValueError("TRANSFORM_INVALID_OUTPUT")

        def input_value(name):
            p = next(p for p in node["pins"] if p["name"] == name and p["direction"] == "INPUT")
            links = p["linked_pin_keys"]
            if len(links) == 1:
                return value(links[0])
            if links:
                raise ValueError("TRANSFORM_AMBIGUOUS_INPUT")
            defaults = {"false": False, "true": True, "Simulation": "Simulation", "World": "World", "Local": "Local"}
            if p["default_value"] not in defaults:
                raise ValueError("TRANSFORM_UNKNOWN_DEFAULT")
            return defaults[p["default_value"]]

        kind = node["class"]
        if kind == "NiagaraNodeInput" and index in supplied:
            result = supplied[index]
        elif kind == "NiagaraNodeReroute":
            result = input_value("InputPin")
        elif kind == "NiagaraNodeIf":
            result = input_value("Matrix if True" if input_value("Condition") else "Matrix if False")
        elif kind == "NiagaraNodeOp":
            op = properties(node).get("OpName")
            a = input_value("A")
            if op == "Boolean::LogicNot":
                result = not a
            else:
                b = input_value("B")
                if op == "Numeric::CmpEQ":
                    result = a == b
                elif op == "Boolean::LogicAnd":
                    result = bool(a and b)
                elif op == "Boolean::LogicOr":
                    result = bool(a or b)
                else:
                    raise ValueError("TRANSFORM_UNKNOWN_OPERATOR")
        else:
            raise ValueError("TRANSFORM_UNKNOWN_NODE")
        visiting.remove(key)
        memo[key] = result
        return result

    return tuple(value(p["linked_pin_keys"][0]) for p in nodes[0]["pins"])


def verify_transform_base(graph):
    nodes = graph["nodes"]
    if len(nodes) != 41 or [p["name"] for p in nodes[0]["pins"]] != ["bUseOriginal", "OutTransform", "LocalToWorld"]:
        raise ValueError("TRANSFORM_BASE_TOPOLOGY_CHANGED")
    for index, name, raw in ((1,"Source Space",bytes((1,0,0,0))),
                            (2,"Destination Space",bytes(4)), (34,"bLocalSpace",bytes(4)),
                            (32,"LocalToWorldTransform",struct.pack("<16f", *([0,0,0,1]*4))),
                            (33,"WorldToLocalTransform",struct.pack("<16f", *([0,0,0,1]*4)))):
        stored = properties(nodes[index]).get("Input", "")
        expected = "VarData=(" + ",".join(map(str,raw)) + ")"
        if nodes[index]["class"] != "NiagaraNodeInput" or 'Name="' + name + '"' not in stored or expected not in stored:
            raise ValueError("TRANSFORM_BASE_INPUT_CHANGED:" + name)
    for index, label in ((3,"Simulation"),(4,"World"),(5,"Local"),(6,"Simulation"),(7,"World"),(8,"Local")):
        p = pin(nodes,index,"B",[],label)
        types = {x["name"]:x["value_ue_text"] for x in p["type"]["properties"]}
        if types.get("PinSubCategoryObject") != "/Script/CoreUObject.Enum'/Script/Niagara.ENiagaraCoordinateSpace'":
            raise ValueError("TRANSFORM_COORDINATE_ENUM_CHANGED")
    for source in ("Simulation","World","Local"):
        for destination in ("Simulation","World","Local"):
            for local in (False,True):
                if evaluate_transform_base(graph,source,destination,local) != transform_base_reference(source,destination,local):
                    raise ValueError("TRANSFORM_BASE_TRUTH_TABLE_CHANGED")


def verify_transform_vector(item, graph):
    nodes = graph["nodes"]
    old = item == TRANSFORM_VECTOR_OLD
    if len(nodes) != (14 if old else 11):
        raise ValueError("TRANSFORM_VECTOR_TOPOLOGY_CHANGED")
    child, operation = (4,5) if old else (5,7)
    selected = properties(nodes[child])
    if (selected.get("FunctionScript") != "/Script/Niagara.NiagaraScript'/Niagara/Functions/Localspace/TransformBase.TransformBase'" or
            selected.get("SelectedScriptVersion") != "00000000000000000000000000000000" or
            properties(nodes[operation]).get("OpName") != "Matrix::TransformVector"):
        raise ValueError("TRANSFORM_VECTOR_CHILD_OR_OPERATOR_CHANGED")
    joins = ([(0,"OutVector",["13:3"]),(4,"Source Space",["2:0"]),(4,"Destination Space",["3:0"]),
        (4,"LocalToWorldTransform",["12:5"]),(4,"WorldToLocalTransform",["12:6"]),(4,"bLocalSpace",["11:0"]),
        (5,"M",["4:6"]),(5,"V",["1:0"]),(12,"Selector",["6:0"]),
        (12,"LocalToWorld if True",["7:0"]),(12,"WorldToLocal if True",["8:0"]),
        (12,"LocalToWorld if False",["9:0"]),(12,"WorldToLocal if False",["10:0"]),
        (13,"Vector if True",["1:0"]),(13,"Vector if False",["5:2"]),(13,"Selector",["4:5"])] if old else
        [(0,"OutVector",["6:3"]),(5,"Source Space",["3:0"]),(5,"Destination Space",["4:0"]),
        (5,"LocalToWorldTransform",["10:5"]),(5,"WorldToLocalTransform",["10:6"]),(5,"bLocalSpace",["8:8"]),
        (6,"Condition",["5:5"]),(6,"Vector if True",["2:0"]),(6,"Vector if False",["7:2"]),
        (7,"M",["5:6"]),(7,"V",["2:0"]),(8,"Source",["1:0"]),(10,"Condition",["9:0"]),
        (10,"Matrix if True",["8:1"]),(10,"Matrix001 if True",["8:2"]),
        (10,"Matrix if False",["8:4"]),(10,"Matrix001 if False",["8:6"])])
    for index,name,links in joins:
        pin(nodes,index,name,links)
    inputs = ([(1,"InVector",bytes(12)),(2,"Source Space",bytes((1,0,0,0))),
               (3,"Destination Space",bytes(4)),(6,"Apply Scale",bytes(4)),(11,"Emitter.Localspace",bytes(4))]
              if old else [(1,"InputMap",bytes(1)),(2,"InVector",bytes(12)),(3,"Source Space",bytes((1,0,0,0))),
                           (4,"Destination Space",bytes(4)),(9,"Apply Scale",bytes(4))])
    if old:
        inputs += [(i,name,struct.pack("<16f", *[1.0 if j in (0,5,10,15) else 0.0 for j in range(16)]))
                   for i,name in ((7,"Engine.Owner.SystemLocalToWorld"),(8,"Engine.Owner.SystemWorldToLocal"),
                                  (9,"Engine.Owner.SystemLocalToWorldNoScale"),(10,"Engine.Owner.SystemWorldToLocalNoScale"))]
    for index,name,raw in inputs:
        saved = properties(nodes[index]).get("Input", "")
        if 'Name="' + name + '"' not in saved or "VarData=(" + ",".join(map(str,raw)) + ")" not in saved:
            raise ValueError("TRANSFORM_VECTOR_INPUT_CHANGED:" + name)
    expected_classes = ([(12,"NiagaraNodeSelect"),(13,"NiagaraNodeSelect")] if old else
                        [(6,"NiagaraNodeIf"),(8,"NiagaraNodeParameterMapGet"),(10,"NiagaraNodeIf")])
    if any(nodes[i]["class"] != kind for i,kind in expected_classes):
        raise ValueError("TRANSFORM_VECTOR_BRANCH_KIND_CHANGED")


def transform_contract(item, data, graph, source_dir):
    verify_arithmetic_source(source_dir)
    ops = (source_dir / SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    types = (source_dir / SOURCE["NiagaraTypes.h"][0]).read_text()
    if ('TEXT("mul(float4({1},0.0),{0}).xyz")' not in ops or
            not re.search(r'enum class ENiagaraCoordinateSpace\s*:\s*uint32\s*\{\s*/\*.*?\*/\s*Simulation,\s*/\*.*?\*/\s*World,\s*/\*.*?\*/\s*Local,',types,re.S)):
        raise ValueError("TRANSFORM_SOURCE_RULE_CHANGED")
    if item == TRANSFORM_BASE:
        rule = pure_contract(
            "Source Space and Destination Space ENiagaraCoordinateSpace; bLocalSpace bool; caller LocalToWorldTransform/WorldToLocalTransform matrices",
            "Native enum Simulation0/World1/Local2; saved SourceWorld/DestinationSimulation/localfalse. Saved matrix defaults are [0,0,0,1] repeated four rows, NOT identity; callers must provide actual matrices",
            "All18 source/destination/local combinations checked against exact graph. Simulation aliases Local when bLocalSpace, otherwise World; same effective space bypasses",
            "bUseOriginal=(effectiveSource==effectiveDestination); LocalToWorld=(local && srcSimulation && dstWorld)||(srcLocal && dstWorld)||(!local && srcLocal && dstSimulation); OutTransform=LocalToWorld?callerL2W:callerW2L, including bypassed cases",
            "No coordinate-axis or unit conversion; matrix selection only",
            "bUseOriginal, OutTransform and LocalToWorld. Unconnected World→Local comparison is serialized but not an output contributor")
        rule["space"] = "Exact Simulation/World/Local alias and direction rules; no hidden offset, translation or LWC tile conversion"
    else:
        old = item == TRANSFORM_VECTOR_OLD
        defaults = "Stored InVector0, SourceWorld, DestinationSimulation, ApplyScalefalse; caller overrides preserved"
        resource = "Caller explicit owner full/no-scale matrices default identity and Emitter.Localspace false" if old else "InputMap current owner full/no-scale matrix and Emitter.LocalSpace bindings"
        if not old:
            for name,(relative,digest) in MATRIX_DEFAULT_SOURCE.items():
                if sha_file(source_dir / relative) != digest:
                    raise ValueError("TRANSFORM_MATRIX_DEFAULT_SOURCE_CHANGED:" + name)
            header = (source_dir / MATRIX_DEFAULT_SOURCE["NiagaraMatrixTypeEditorUtilities.h"][0]).read_text()
            body = (source_dir / MATRIX_DEFAULT_SOURCE["NiagaraMatrixTypeEditorUtilities.cpp"][0]).read_text()
            module = (source_dir / SOURCE["NiagaraEditorModule.cpp"][0]).read_text()
            if ("CanProvideDefaultValue() const override { return true; }" not in header or
                    "FMatrix44f DefaultMatrix(FMatrix44f::Identity);" not in body or
                    "Variable.SetData((uint8*)&DefaultMatrix);" not in body or
                    "RegisterTypeUtilities(FNiagaraTypeDefinition::GetMatrix4Def(), MakeShareable(new FNiagaraEditorMatrixTypeUtilities()));" not in module):
                raise ValueError("TRANSFORM_MATRIX_DEFAULT_RULE_CHANGED")
            mapped, digest = parameter_map_defaults(data,graph,(8,))
            if mapped != {"Engine.Owner.SystemLocalToWorld":("",[]),"Engine.Owner.SystemWorldToLocal":("",[]),
                          "Engine.Owner.SystemLocalToWorldNoScale":("",[]),"Engine.Owner.SystemWorldToLocalNoScale":("",[]),
                          "Emitter.LocalSpace":("false",[])}:
                raise ValueError("TRANSFORM_VECTOR_MAP_DEFAULT_CHANGED:" + repr(mapped))
            defaults += "; exact PersistentGuid joined current map defaults: blank matrices reset via registered FNiagaraEditorMatrixTypeUtilities to identity; Emitter.LocalSpace false. This fallback is not the unusual explicit TransformBase matrix default"
        rule = pure_contract("InVector float3, Source/Destination ENiagaraCoordinateSpace, ApplyScale bool, " + resource,
            defaults,"ApplyScale picks full or supplied NoScale matrices, then exact TransformBase decides bypass/direction",
            "pair=ApplyScale?fullMatrices:noScaleMatrices; base=TransformBase(src,dst,pair,local); OutVector=base.bUseOriginal?InVector:mul(float4(InVector,0),base.OutTransform).xyz",
            "Direction vector row-vector multiplication; w=0 excludes translation, preserves magnitude/scale as supplied; no normalization",
            "OutVector only; no parameter-map write, no position translation, no automatic matrix reconstruction")
        rule["space"] = "NoScale means use separately supplied owner matrices, not normalize a vector or remove scale ad hoc; Simulation alias derived from emitter local flag"
        rule["typed_external_inputs"] = "Actual host matrices/current map values and emitter local flag must still be bound by caller; this is graph semantics, NOT host matrix generation or SOLUM runtime parity"
        if not old:
            rule["pin_map_sha256"] = digest
    return rule


def verify_location_graph(item, graph):
    nodes = graph["nodes"]
    if item != SYSTEM_LOCATION:
        old = item == SIM_POSITION_OLD
        expected_count = 3 if old else 5 if item == SIM_POSITION else 4
        switch = 1 if old else 3
        if len(nodes) != expected_count or nodes[switch]["class"] != "NiagaraNodeStaticSwitch":
            raise ValueError("SIMULATION_POSITION_TOPOLOGY_CHANGED")
        config = properties(nodes[switch]).get("SwitchTypeData", "")
        if config != '(SwitchConstant="Emitter.LocalSpace",bAutoRefreshEnabled=True)':
            raise ValueError("SIMULATION_POSITION_LOCAL_SWITCH_CHANGED")
        pin(nodes,0,"SimulationPosition" if item != SIM_POSITION else "OutPosition",[f"{switch}:2"])
        pin(nodes,switch,"NiagaraPosition if true",[],"0.000,0.000,0.000")
        pin(nodes,switch,"NiagaraPosition if false",["2:0" if old else "2:1"])
        if old:
            raw = properties(nodes[2]).get("Input", "")
            if 'VarData=(0,0,0,0,0,0,0,0,0,0,0,0),Name="Engine.Owner.Position"' not in raw:
                raise ValueError("SIMULATION_POSITION_OWNER_INPUT_CHANGED")
        else:
            if nodes[2]["class"] != "NiagaraNodeParameterMapGet":
                raise ValueError("SIMULATION_POSITION_OWNER_MAP_CHANGED")
            pin(nodes,2,"Source",["1:0"])
            pin(nodes,2,"Engine.Owner.Position",["3:1"])
            map_name = "NewInput" if item == SIM_POSITION_INPUT else "InputMap"
            if 'Name="' + map_name + '"' not in properties(nodes[1]).get("Input", ""):
                raise ValueError("SIMULATION_POSITION_INPUT_MAP_CHANGED")
        if item == SIM_POSITION:
            unused = nodes[4]
            if (unused["class"] != "NiagaraNodeFunctionCall" or
                    properties(unused).get("SelectedScriptVersion") != "619C0DB24584BC92F4A1AA8AE28E6DAC" or
                    any(p["linked_pin_keys"] for p in unused["pins"])):
                raise ValueError("SIMULATION_POSITION_UNUSED_CALL_CHANGED")
        return
    if len(nodes) != 16 or nodes[2]["class"] != "NiagaraNodeParameterMapSet":
        raise ValueError("SYSTEM_LOCATION_TOPOLOGY_CHANGED")
    if (properties(nodes[4]).get("OpName") != "Numeric::Add" or
            properties(nodes[10]).get("OpName") != "Numeric::CmpEQ" or
            nodes[8]["class"] != "NiagaraNodeStaticSwitch" or
            properties(nodes[8]).get("InputParameterName") != "MaskSpawnGroup" or
            nodes[11]["class"] != "NiagaraNodeIf"):
        raise ValueError("SYSTEM_LOCATION_OPERATOR_OR_MASK_CHANGED")
    for index,child in ((5,TRANSFORM_VECTOR),(6,SIM_POSITION)):
        script,version = child.split("::",1)[1].split("@")
        if (properties(nodes[index]).get("FunctionScript") != "/Script/Niagara.NiagaraScript'" + script + "'" or
                properties(nodes[index]).get("SelectedScriptVersion") != version):
            raise ValueError("SYSTEM_LOCATION_CHILD_VERSION_CHANGED")
    joins = ((0,"OutputMap",["2:1"]),(2,"Source",["7:1"]),(2,"Particles.Position",["8:2"]),
        (3,"Source",["1:0"]),(3,"Module.Offset",["5:1"]),(3,"Module.Offset Coordinate Space",["5:2"]),
        (4,"A",["6:1"]),(4,"B",["5:5"]),(5,"InputMap",["7:1"]),
        (5,"InVector",["3:1"]),(5,"Source Space",["3:2"]),(6,"InputMap",["7:1"]),
        (7,"InputPin",["1:0"]),(8,"Position if true",["11:3"]),(8,"Position if false",["4:2"]),
        (9,"Source",["15:1"]),(9,"Module.Spawn Group Mask",["10:0"]),
        (9,"Particles.SpawnGroup",["10:1"]),(9,"Particles.Position",["11:2"]),
        (10,"A",["9:1"]),(10,"B",["9:3"]),(11,"Condition",["10:2"]),
        (11,"Position if True",["4:2"]),(11,"Position if False",["9:5"]),
        (13,"Source",["14:0"]),(13,"Emitter.SpawnGroup",["9:7"]),(15,"InputPin",["1:0"]))
    for index,name,links in joins:
        pin(nodes,index,name,links)
    pin(nodes,5,"Destination Space",[],"Simulation")
    pin(nodes,5,"Apply Scale",[],"true")
    if 'Name="Begin Defaults"' not in properties(nodes[14]).get("Input", ""):
        raise ValueError("SYSTEM_LOCATION_DEFAULT_MAP_CHANGED")


def location_contract(item, data, graph):
    if item != SYSTEM_LOCATION:
        rule = pure_contract("Emitter.LocalSpace compiler constant and Engine.Owner.Position NiagaraPosition",
            "Local branch explicit NiagaraPosition zero; owner-position saved/default fallback zero; actual owner input overrides fallback",
            "Emitter.LocalSpace true picks zero, false picks current Engine.Owner.Position",
            "OutPosition=Emitter.LocalSpace?NiagaraPosition(0,0,0):Engine.Owner.Position",
            "Position type in caller simulation frame; no absolute-world rebasing or vector translation invented",
            "SimulationPosition/OutPosition; no map write, own clock or state")
        if item == SIM_POSITION_OLD:
            rule["inputs"] += "; direct typed owner input, not current parameter map"
        else:
            mapped,digest = parameter_map_defaults(data,graph,(2,))
            if mapped != {"Engine.Owner.Position":("0.000,0.000,0.000",[])}:
                raise ValueError("SIMULATION_POSITION_DEFAULT_CHANGED")
            rule.update(resource_binding="Current InputMap owner-position fallback verified with saved PersistentGuid map",
                        pin_map_sha256=digest)
        if item == SIM_POSITION:
            rule["outputs"] += "; serialized TransformVector619C call is entirely unconnected, NOT executed for this output"
        rule["space"] = "Emitter-local simulation origin zero versus owner position in nonlocal simulation. Host owner/LWC representation must still be supplied correctly"
        rule["typed_external_inputs"] = "Actual compiled Emitter.LocalSpace and Engine.Owner.Position; no fabricated world/local flag or owner transform"
        return rule
    mapped,digest = parameter_map_defaults(data,graph,(3,9,13))
    if mapped != {"Module.Offset":("0.000,0.000,0.000",[]),"Module.Offset Coordinate Space":("Local",[]),
                  "Module.Spawn Group Mask":("0",[]),"Particles.SpawnGroup":("0",["13:1"]),
                  "Particles.Position":("0.000,0.000,0.000",[]),"Emitter.SpawnGroup":("0",[])}:
        raise ValueError("SYSTEM_LOCATION_DEFAULT_CHANGED:" + repr(mapped))
    rule = pure_contract(
        "Current InputMap Module.Offset float3, Offset Coordinate Space enum, Spawn Group Mask int, Particles.SpawnGroup int/Position; compiled MaskSpawnGroup bool; owner matrices/local flag from child calls",
        "PersistentGuid defaults: Offset zero, OffsetSpaceLocal, Mask0; particle group fallback reads Emitter.SpawnGroup from Begin Defaults (stored0), current position fallback0. MaskSpawnGroup selection remains explicit caller compiler input, not guessed false",
        "MaskSpawnGroup=false always writes candidate; true writes only when Module.SpawnGroupMask==Particles.SpawnGroup, otherwise preserves incoming Particles.Position",
        "candidate=SimulationPosition(InputMap)+TransformVectorE2FA(InputMap,Offset,OffsetSpace,DestinationSimulation,ApplyScale=true); result=(!maskEnabled || mask==group)?candidate:incomingPosition; write Particles.Position once to same InputMap",
        "Position plus direction offset; offset transform uses w=0 and full matrices so owner translation is not added twice",
        "OutputMap with Particles.Position, preserving all other map fields; no new particle, event or extra renderer command")
    rule.update(space="Local offset default respects actual emitter simulation space. Owner origin comes from SimulationPosition, not a second vector transform",
        state="Conditional parameter-map position write; preserve original position on spawn-group mismatch",
        side_effects="One Particles.Position write; no mutation of Begin Defaults/SpawnGroup/owner data",
        resource_binding="Two exact selected child graphs and actual PersistentGuid joined current map defaults",
        typed_external_inputs="Actual MaskSpawnGroup compiled value, owner inputs and particle group binding; no inference from effect names",
        pin_map_sha256=digest)
    return rule


def verify_initial_forces_graph(graph):
    nodes = graph["nodes"]
    if len(nodes) != 33:
        raise ValueError("INITIAL_FORCES_TOPOLOGY_CHANGED")
    for i,kind in ((2,"NiagaraNodeParameterMapGet"),(3,"NiagaraNodeParameterMapSet"),
        (10,"NiagaraNodeReroute"),(11,"NiagaraNodeParameterMapGet"),(12,"NiagaraNodeParameterMapSet"),
        (13,"NiagaraNodeParameterMapGet"),(14,"NiagaraNodeParameterMapSet"),(15,"NiagaraNodeReroute"),
        (17,"NiagaraNodeParameterMapGet"),(18,"NiagaraNodeParameterMapSet"),
        (19,"NiagaraNodeSelect"),(20,"NiagaraNodeSelect"),(21,"NiagaraNodeParameterMapGet"),
        (22,"NiagaraNodeParameterMapSet"),(26,"NiagaraNodeReroute"),(27,"NiagaraNodeSelect"),(28,"NiagaraNodeSelect"),(9,"NiagaraNodeSelect")):
        if nodes[i]["class"] != kind:
            raise ValueError("INITIAL_FORCES_STATE_CHAIN_CHANGED")
    for i,op in ((4,"Numeric::Div"),(5,"Numeric::Add"),(6,"Numeric::Max"),(7,"Numeric::Mul"),
                 (8,"Numeric::Add"),(16,"Boolean::LogicOr"),(23,"Numeric::Div"),(24,"Numeric::Add"),(25,"Numeric::Max")):
        if properties(nodes[i]).get("OpName") != op:
            raise ValueError("INITIAL_FORCES_OPERATOR_CHANGED")
    joins = ((0,"OutputMap",["18:1"]),(11,"Source",["1:0"]),(12,"Source",["1:0"]),
        (12,"Local.Module.PhysicsForce",["11:1"]),(12,"Local.Module.PhysicsRotationalForce",["11:2"]),
        (26,"InputPin",["12:1"]),(21,"Source",["26:1"]),(22,"Source",["26:1"]),
        (23,"A",["21:1"]),(23,"B",["25:2"]),(24,"A",["23:2"]),(24,"B",["21:4"]),(25,"A",["21:2"]),
        (27,"Vector3f if True",["24:2"]),(27,"Vector3f if False",["21:4"]),(27,"Selector",["21:7"]),
        (22,"Particles.Velocity",["27:3"]),(10,"InputPin",["22:1"]),(2,"Source",["10:1"]),(3,"Source",["10:1"]),
        (4,"A",["2:4"]),(4,"B",["6:2"]),(5,"A",["2:2"]),(5,"B",["4:2"]),(6,"A",["2:5"]),
        (28,"Vector3f if True",["5:2"]),(28,"Vector3f if False",["2:2"]),(28,"Selector",["2:7"]),
        (3,"Particles.RotationalVelocity",["28:3"]),(15,"InputPin",["3:1"]),(13,"Source",["15:1"]),(14,"Source",["15:1"]),
        (7,"A",["13:1"]),(7,"B",["13:2"]),(8,"A",["13:4"]),(8,"B",["7:2"]),
        (9,"NiagaraPosition if True",["8:2"]),(9,"NiagaraPosition if False",["13:4"]),(9,"Selector",["13:6"]),
        (14,"Particles.Position",["9:3"]),(17,"Source",["14:1"]),(18,"Source",["14:1"]),
        (16,"A",["17:1"]),(16,"B",["17:2"]),(19,"Selector",["16:2"]),(20,"Selector",["17:4"]),
        (19,"Force if False",["17:7"]),(20,"RotationalForce if False",["17:8"]),
        (18,"Transient.PhysicsForce",["19:3"]),(18,"Transient.PhysicsRotationalForce",["20:3"]),
        (18,"Output.Module.IncomingPhysicsForce",["17:7"]),(18,"Output.Module.IncomingPhysicsRotationalForce",["17:8"]))
    for index,name,links in joins:
        pin(nodes,index,name,links)
    pin(nodes,6,"B",[],"0.000001")
    pin(nodes,25,"B",[],"0.000001")
    pin(nodes,19,"Force if True",[],"0.000,0.000,0.000")
    pin(nodes,20,"RotationalForce if True",[],"0.000,0.000,0.000")
    # These pins must retain their real MapGet names, not just an index-compatible edge.
    for index,name,key in ((11,"Transient.PhysicsForce","11:1"),(11,"Transient.PhysicsRotationalForce","11:2"),
        (21,"Transient.PhysicsForce","21:1"),(21,"Particles.Mass","21:2"),(21,"Particles.Velocity","21:4"),
        (21,"Module.Apply Force to Velocity","21:7"),(2,"Particles.RotationalVelocity","2:2"),
        (2,"Transient.PhysicsRotationalForce","2:4"),(2,"Particles.RotationalInertia","2:5"),
        (2,"Module.Apply Rotational Force to Rotational Velocity","2:7"),(13,"Local.Module.PhysicsForce","13:1"),
        (13,"Module.Positional Force Warmup Time","13:2"),(13,"Particles.Position","13:4"),
        (13,"Module.Apply Force to Position","13:6"),(17,"Module.Apply Force to Velocity","17:1"),
        (17,"Module.Apply Force to Position","17:2"),(17,"Module.Apply Rotational Force to Rotational Velocity","17:4"),
        (17,"Local.Module.PhysicsForce","17:7"),(17,"Local.Module.PhysicsRotationalForce","17:8")):
        if pin(nodes,index,name,nodes[index]["pins"][int(key.split(":")[1])]["linked_pin_keys"])["key"] != key:
            raise ValueError("INITIAL_FORCES_MAP_ATTRIBUTE_CHANGED")
    for i,label,type_path in ((9,"NiagaraPosition if True","/Script/Niagara.NiagaraPosition"),
                              (27,"Vector3f if True","/Script/CoreUObject.Vector3f"),
                              (28,"Vector3f if True","/Script/CoreUObject.Vector3f")):
        typed = pin(nodes,i,label,["8:2"] if i==9 else ["24:2"] if i==27 else ["5:2"])
        metadata = {p["name"]:p["value_ue_text"] for p in typed["type"]["properties"]}
        if (metadata.get("PinSubCategoryObject") != "/Script/CoreUObject.ScriptStruct'" + type_path + "'" or
                "NiagaraBool" not in properties(nodes[i]).get("SelectorPinType", "")):
            raise ValueError("INITIAL_FORCES_TYPED_BRANCH_CHANGED")


def initial_forces_contract(data, graph, source_dir):
    verify_arithmetic_source(source_dir)
    mapped,digest = parameter_map_defaults(data,graph,(2,11,13,17,21))
    zero = ("0.000,0.000,0.000",[])
    expected = {name:zero for name in ("Particles.RotationalVelocity","Transient.PhysicsRotationalForce",
        "Transient.PhysicsForce","Local.Module.PhysicsForce","Particles.Position",
        "Local.Module.PhysicsRotationalForce","Particles.Velocity")}
    expected.update({name:("1.000000",[]) for name in ("Particles.RotationalInertia","Particles.Mass","Module.Positional Force Warmup Time")})
    expected.update({name:("true",[]) for name in ("Module.Apply Rotational Force to Rotational Velocity","Module.Apply Force to Velocity")})
    expected["Module.Apply Force to Position"] = ("false",[])
    if mapped != expected:
        raise ValueError("INITIAL_FORCES_DEFAULT_BINDINGS_CHANGED")
    rule = pure_contract(
        "Current InputMap force F/rotational force R, velocity v/omega, mass m/inertia I, NiagaraPosition p; V/P/A bool controls; warmup W",
        "Exact PersistentGuid joined defaults: all vectors/position zero; mass/inertia/warmup1; V=true,P=false,A=true; current bound values override fallbacks",
        "Velocity V; rotation A; position P; clear linear force on V||P and rotational force on A",
        "Snapshot incoming F/R to Local.Module.*; write velocity→rotational velocity→position→force resets/output. v'=V?v+F/max(m,0.000001):v; omega'=A?omega+R/max(I,0.000001):omega; p'=P?p+F*W:p; F'=V||P?zero:F; R'=A?zero:R",
        "No DeltaTime multiplication. Position warmup uses RAW original F*W, not normalized F/m or newly updated velocity. NiagaraPosition preserved, not erased into Vector3f",
        "Final OutputMap; Output.Module.IncomingPhysicsForce/RotationalForce keep original F/R, even after Transient resets")
    rule.update(time="Instant invocation/source initial-force application; no integration dt, lifecycle clock, orientation integration or repeated spawn inferred",
        state="Original force snapshots precede all particle writes; output uses snapshots, not cleared Transient values",
        side_effects="Same ordered parameter-map chain writes local snapshots, particle velocity/rotation/position and transient reset/output fields exactly once at each owner",
        space="All incoming simulation-space attributes preserved; no new world/local transform",
        resource_binding="Pinned selected33-node graph with current PersistentGuid fallback mapping",
        typed_external_inputs="Actual force/control/particle map values and invocation order supplied by caller; no proof for legacy20-node blank-reset variant or originalUE5.0",
        pin_map_sha256=digest)
    return rule


def verify_sprite_scale_graph(graph):
    nodes = graph["nodes"]
    if len(nodes) != 8 or [nodes[i]["class"] for i in (2,3,4,5)] != [
            "NiagaraNodeParameterMapGet","NiagaraNodeParameterMapSet","NiagaraNodeParameterMapGet","NiagaraNodeInput"]:
        raise ValueError("SPRITE_SCALE_TOPOLOGY_CHANGED")
    for index in (6,7):
        if properties(nodes[index]).get("OpName") != "Numeric::Mul":
            raise ValueError("SPRITE_SCALE_OPERATOR_CHANGED")
    for index,name,links in ((0,"OutputMap",["3:1"]),(2,"Source",["1:0"]),(3,"Source",["1:0"]),
        (4,"Source",["5:0"]),(6,"A",["2:3"]),(6,"B",["2:4"]),
        (7,"A",["2:1"]),(7,"B",["6:2"]),(3,"Particles.SpriteSize",["7:2"]),
        (3,"Transient.SpriteSizeScaleFactor",["6:2"]),
        (2,"Module.Initial Sprite Size",["7:0"]),(2,"Module.Scale Factor",["6:0"]),
        (2,"Transient.SpriteSizeScaleFactor",["6:1"]),(4,"Particles.Initial.SpriteSize",["2:5"])):
        pin(nodes,index,name,links)
    if 'Name="Begin Defaults"' not in properties(nodes[5]).get("Input", ""):
        raise ValueError("SPRITE_SCALE_DEFAULT_MAP_CHANGED")


def verify_bool_timer_graph(graph):
    nodes = graph["nodes"]
    if len(nodes) != 14 or nodes[9]["class"] != "NiagaraNodeIf":
        raise ValueError("BOOL_TIMER_TOPOLOGY_CHANGED")
    for index,op in ((4,"Numeric::Subtract"),(6,"Numeric::Max"),(7,"Numeric::CmpGT"),
                     (8,"Boolean::LogicNot"),(10,"Boolean::LogicAnd")):
        if properties(nodes[index]).get("OpName") != op:
            raise ValueError("BOOL_TIMER_OPERATOR_CHANGED")
    for index,name,links in ((0,"Timer Active",["7:2"]),(0,"Timer Attribute",["9:3"]),
        (4,"A",["2:0"]),(4,"B",["3:0"]),(6,"A",["4:2"]),(7,"A",["6:2"]),
        (8,"A",["7:2"]),(10,"A",["8:1"]),(10,"B",["5:0"]),
        (9,"Condition",["10:2"]),(9,"Delay if True",["1:0"]),(9,"Delay if False",["11:1"]),
        (11,"InputPin",["6:2"])):
        pin(nodes,index,name,links)
    for index,name in ((1,"Timer Amount"),(2,"Timer Attribute"),(3,"Delta Time"),(5,"Timer Trigger")):
        raw = properties(nodes[index]).get("Input", "")
        if 'Name="' + name + '"' not in raw or "VarData=(0,0,0,0)" not in raw:
            raise ValueError("BOOL_TIMER_INPUT_DEFAULT_CHANGED")
    pin(nodes,6,"B",[],"")
    pin(nodes,7,"B",[],"")


def parameter_map_defaults(data, graph, node_indices):
    """Join actual PersistentGuids, never guess adjacent None pins or use PinId."""
    supplement = data["stage2_editor_supplement"]
    directory = Path(supplement["archive_path"]).parent
    index = json.loads((directory / "current_pin_map_index.json").read_bytes())
    records = directory / "current_pin_map.jsonl"
    if index["source_archive_sha256"] != supplement["archive_sha256"] or sha_file(records) != index["map_sha256"]:
        raise ValueError("CURRENT_PIN_MAP_IDENTITY_CHANGED")
    with records.open("rb") as source:
        ids = load_graph_pin_map(index, source, graph["script_path"] + "@" + graph["requested_version"], graph)
    nodes = graph["nodes"]
    defaults = {}
    for node_index in node_indices:
        node = nodes[node_index]
        mapping = dict(re.findall(r"\(([A-F0-9]{32}), ([A-F0-9]{32})\)",
                       properties(node)["PinOutputToPinDefaultPersistentId"]))
        by_id = {ids[p["key"]]:p for p in node["pins"] if p["key"] in ids}
        for output in node["pins"]:
            if output["direction"] != "OUTPUT" or output["name"] == "Add":
                continue
            target = by_id.get(mapping.get(ids.get(output["key"])))
            if target is None or target["direction"] != "INPUT":
                raise ValueError("DEFAULT_ASSOCIATION_MISSING:" + output["name"])
            defaults[output["name"]] = (target["default_value"],target["linked_pin_keys"])
    return defaults, index["map_sha256"]


def sprite_scale_contract(data, graph, source_dir):
    verify_arithmetic_source(source_dir)
    defaults, pin_map_sha = parameter_map_defaults(data, graph, (2,4))
    expected = {"Module.Initial Sprite Size":("X=0.000 Y=0.000",["4:2"]),
        "Module.Scale Factor":("(X=1.000000,Y=1.000000)",[]),
        "Transient.SpriteSizeScaleFactor":("(X=1.000000,Y=1.000000)",[]),
        "Particles.Initial.SpriteSize":("X=0.000 Y=0.000",[])}
    if defaults != expected:
        raise ValueError("SPRITE_SCALE_DEFAULT_BINDINGS_CHANGED:" + repr(defaults))
    contract = pure_contract(
        "Caller InputMap, Module.Initial Sprite Size, Module.Scale Factor, Transient.SpriteSizeScaleFactor; Begin Defaults Particles.Initial.SpriteSize",
        "PersistentGuid-joined defaults: Initial Sprite Size fallback reads Particles.Initial.SpriteSize from Begin Defaults, whose stored fallback is float2zero; Scale Factor and transient factor default float2one",
        "Parameter-map current bindings override their selected fallback; no distance/LOD or guessed lifetime curve",
        "factor=Module.ScaleFactor*incoming Transient.SpriteSizeScaleFactor; SpriteSize=Module.InitialSpriteSize*factor componentwise; write factor back to Transient and SpriteSize to Particles on same InputMap",
        "Caller sprite-size units preserved; componentwise float2, no extra clamp, abs or area-based scaling",
        "OutputMap after both writes. Initial size not current SpriteSize; stacking is through transient factor, not repeatedly multiplying particle's current size")
    contract.update(state="Incoming transient factor composes previous module contributions; initial snapshot/fallback selected from source Begin Defaults. Current map write order retained; producer/reset/lifetime of transient and initial values remain caller requirements",
        resource_binding="Original graph mapping plus exact saved current PersistentGuid index, record-shape SHA and supplement archive identity",
        typed_external_inputs="Actual initial/current parameter-map values and curve/dynamic-input bindings supplied by caller; formula not sprite renderer execution proof",
        pin_map_sha256=pin_map_sha)
    return contract


def bool_timer_contract(source_dir):
    verify_arithmetic_source(source_dir)
    contract = pure_contract(
        "Timer Amount, Timer Attribute, Delta Time float and Timer Trigger bool from caller",
        "Stored Timer Amount/Attribute/DeltaTime float0,Trigger boolfalse; blank Max.B and CmpGT.B reset to typed float0, not catalogue default1",
        "Active=(max(oldTimer-DeltaTime,0)>0); restart only when NOT Active AND Trigger",
        "remaining=max(oldTimer-DeltaTime,0); TimerActive=remaining>0; TimerAttribute=(!TimerActive && Trigger)?TimerAmount:remaining. Active output is computed BEFORE optional restart, not from newly returned TimerAttribute",
        "Caller timer/dt same time units; no fixed frame step, no invented nonnegative amount/dt clamp",
        "Timer Active boolean and returned Timer Attribute. Caller must persist returned attribute; function has no own hidden timer storage")
    contract.update(time="Source subtracts caller DeltaTime once per invocation. Continuous trigger does not refresh while active; reaching zero allows restart, but current Active output remains false on that invocation",
        state="Pure state transition over explicit incoming Timer Attribute; no automatic writeback, spawn or event inferred",
        typed_external_inputs="Actual caller dt/timer history/trigger and invocation frequency, not repeated global DeltaTime0.0001 investigation")
    return contract


def routed_input(nodes, index, name):
    """Follow only identity reroutes, never evaluate or prune a source branch."""
    visited = set()
    while True:
        matches = [p for p in nodes[index]["pins"] if p["name"] == name and p["direction"] == "INPUT"]
        if len(matches) != 1 or len(matches[0]["linked_pin_keys"]) != 1:
            raise ValueError("V2_RANGE_ROUTING_NOT_SINGLE:" + str(index) + ":" + name)
        key = matches[0]["linked_pin_keys"][0]
        if key in visited:
            raise ValueError("V2_RANGE_ROUTING_CYCLE")
        visited.add(key)
        source, port = map(int, key.split(":"))
        output = nodes[source]["pins"][port]
        if output["direction"] != "OUTPUT":
            raise ValueError("V2_RANGE_ROUTING_NOT_OUTPUT")
        if nodes[source]["class"] != "NiagaraNodeReroute":
            return source, output["name"]
        if output["name"] != "OutputPin":
            raise ValueError("V2_RANGE_ROUTING_BAD_REROUTE")
        index, name = source, "InputPin"


def verify_v2_range_graph(item, graph):
    nodes = graph["nodes"]
    integer = item == V2_RANDOM_INTEGER
    if len(nodes) != (41 if integer else 38):
        raise ValueError("V2_RANGE_TOPOLOGY_CHANGED")
    role = dict(unique=1,seed=2,id=3,tick=4)
    if integer:
        role.update(context_seed=5,emitter_seed=6,context=7,determinism=8,mode=9,
            fixed=10,evaluation=12,call_persistent=13,stage=14,override=15,
            evaluation_seed=16,call_evaluation=17,subtract=22,add=24,minimum=27,
            maximum=28,persistent=29,unseeded=30,seeded=31,extent=32,
            instance_seed=37,system_seed=40)
    else:
        role.update(context_seed=6,emitter_seed=7,context=8,determinism=9,mode=10,
            fixed=11,evaluation=13,call_persistent=14,stage=15,override=16,
            evaluation_seed=17,call_evaluation=18,maximum=19,unseeded=20,
            persistent=21,seeded=23,minimum=27,subtract=28,extent=28,add=30,
            instance_seed=36,system_seed=37)
    def connection(target, name, producer, output="Input"):
        if routed_input(nodes, role.get(target, target), name) != (role[producer], output):
            raise ValueError("V2_RANGE_CONNECTION_CHANGED:" + str(target) + ":" + name)
    for target,name,producer,output in (
        (0,"RandomValue","add","Result"),(0,"IsDeterministic","context","IsDeterministic"),
        ("id","Seed if Particle","unique","Input"),("id","Seed if Emitter","seed","Input"),
        ("id","Seed if System","seed","Input"),
        ("context_seed","Seed if Particle","emitter_seed","Input"),
        ("context_seed","Seed if Emitter","emitter_seed","Input"),
        ("context_seed","Seed if System","system_seed","Input"),
        ("override","Seed if true","seed","Input"),("override","Seed if false","context_seed","Seed"),
        ("fixed","Seed1 if true","override","Seed"),("fixed","Seed1 if false","id","Seed"),
        ("fixed","Seed2 if false","evaluation_seed","Seed"),("fixed","Seed3 if false","override","Seed"),
        ("evaluation_seed","Seed if Spawn Only","call_evaluation","Input"),
        ("evaluation_seed","Seed if Every Frame","tick","Input"),
        ("subtract","A","maximum","Input"),("subtract","B","minimum","Input"),
        ("add","A","minimum","Input"),("add","B","context","Result")):
        connection(target,name,producer,output)
    draw_output = "Result" if integer else "Random"
    draw_input = "Max" if integer else "Range"
    for target in ("unseeded","seeded","persistent"):
        connection(target,draw_input,"extent","Result")
    for seed_number in (1,2,3):
        connection("seeded","Seed " + str(seed_number),"fixed","Seed" + str(seed_number))
    for name,producer,output in (("Seed 1","id","Seed"),("Seed 2","call_persistent","Input"),
                                 ("Seed 3","instance_seed","Input")):
        connection("persistent",name,producer,output)
    for target,name,producer,output in (
        ("context","Result if System","seeded",draw_output),
        ("context","Result if Emitter","mode","Result"),("context","Result if Particle","mode","Result"),
        ("context","IsDeterministic if Emitter","mode","IsDeterministic"),
        ("context","IsDeterministic if Particle","mode","IsDeterministic"),
        ("mode","Result if Simulation Defaults","determinism","Result"),
        ("mode","IsDeterministic if Simulation Defaults","determinism","IsDeterministic"),
        ("mode","Result if Determinisitic","seeded",draw_output),
        ("mode","Result if Non-Deterministic","evaluation","Result"),
        ("determinism","Result if true","seeded",draw_output),
        ("determinism","Result if false","evaluation","Result"),
        ("evaluation","Result if Spawn Only","stage","Result"),
        ("evaluation","Result if Every Frame","unseeded",draw_output),
        ("stage","Result if Spawn","unseeded",draw_output)):
        connection(target,name,producer,output)
    for stage in ("Update","Event","Simulation Stage","Default"):
        connection("stage","Result if " + stage,"persistent",draw_output)
    for target,name,value in (("context","IsDeterministic if System","true"),
        ("determinism","IsDeterministic if true","true"),("determinism","IsDeterministic if false",""),
        ("mode","IsDeterministic if Determinisitic","true"),("mode","IsDeterministic if Non-Deterministic",""),
        ("fixed","Seed2 if true",""),("fixed","Seed3 if true","")):
        pin(nodes,role[target],name,[],value)
    for target,name in (("unique","Particles.UniqueID"),("seed","Seed"),("tick","Engine.System.TickCount"),
        ("emitter_seed","Emitter.RandomSeed"),("system_seed","Engine.System.RandomSeed"),
        ("instance_seed","Engine.Emitter.InstanceSeed"),("call_evaluation","Translator.CallID"),
        ("call_persistent","Translator.CallID"),("minimum","Integer Min" if integer else "Range Min"),
        ("maximum","Integer Max" if integer else "Range Max")):
        if 'Name="' + name + '"' not in properties(nodes[role[target]]).get("Input", ""):
            raise ValueError("V2_RANGE_INPUT_CHANGED:" + target)
    for target,name in (("mode","Randomness Mode"),("fixed","Fixed Random Seed"),
        ("evaluation","Evaluation Type"),("evaluation_seed","Evaluation Type"),("override","Override Seed")):
        if properties(nodes[role[target]]).get("InputParameterName") != name:
            raise ValueError("V2_RANGE_SWITCH_BINDING_CHANGED:" + target)
    for target,name in (("context","Script.Context"),("determinism","Emitter.Determinism"),("stage","Script.Usage")):
        if 'SwitchConstant="' + name + '"' not in properties(nodes[role[target]]).get("SwitchTypeData", ""):
            raise ValueError("V2_RANGE_SWITCH_CONSTANT_CHANGED:" + target)
    suffix = " Integer" if integer else ""
    for target,op in (("subtract","Subtract"),("add","Add"),("unseeded","Rand" + suffix),
                      ("seeded","SeededRand" + suffix),("persistent","SeededRand" + suffix)):
        if properties(nodes[role[target]]).get("OpName") != "Numeric::" + op:
            raise ValueError("V2_RANGE_OPERATOR_CHANGED:" + target)
    if integer:
        if properties(nodes[role["extent"]]).get("OpName") != "Numeric::Add":
            raise ValueError("V2_RANGE_INTEGER_EXTENT_OPERATOR_CHANGED")
        connection("extent","A","subtract","Result")
        pin(nodes,role["extent"],"B",[],"1")
        connection(0,"IsFixedRandomSeed","fixed","IsFixedRandomSeed")
        pin(nodes,role["fixed"],"IsFixedRandomSeed if true",[],"true")
        pin(nodes,role["fixed"],"IsFixedRandomSeed if false",[],"false")
    for target,default in (("minimum","VarData=(0,0,0,0)" if integer else "VarData=(0)"),
        ("maximum","VarData=(1,0,0,0)" if integer else "VarData=(0)"),("seed","VarData=(255,255,255,255)")):
        if default not in properties(nodes[role[target]]).get("Input", ""):
            raise ValueError("V2_RANGE_STORED_DEFAULT_CHANGED:" + target)


def verify_v2_bool_graph(graph):
    nodes = graph["nodes"]
    if len(nodes) != 4 or nodes[1]["class"] != "NiagaraNodeConvert":
        raise ValueError("V2_RANDOM_BOOL_TOPOLOGY_CHANGED")
    call = properties(nodes[3])
    if (call.get("SelectedScriptVersion") != "00000000000000000000000000000000" or
            "CalculateRandomRangeInteger.CalculateRandomRangeInteger" not in call.get("FunctionScript", "")):
        raise ValueError("V2_RANDOM_BOOL_CHILD_CHANGED")
    for index,name,edges in ((0,"RandomBool",["1:1"]),(1,"RandomInt",["3:7"]),(3,"Seed",["2:0"])):
        pin(nodes,index,name,edges)
    for name,value in (("Integer Min","0"),("Integer Max","1"),("Evaluation Type","NewEnumerator0"),
        ("Fixed Random Seed","false"),("Override Seed","false"),("Randomness Mode","NewEnumerator0")):
        pin(nodes,3,name,[],value)
    expected = '((SourcePinId=B9860EEE426644A7D5E4C5B40AFF2AF4,SourcePath=("Value"),DestinationPinId=9CBD831F4F4BFE513BDFE3B6DD610E62,DestinationPath=("Value")))'
    if properties(nodes[1]).get("Connections") != expected or properties(nodes[1]).get("AutowireSwizzle") != "":
        raise ValueError("V2_RANDOM_BOOL_CONVERT_MAPPING_CHANGED")
    for port, guid, type_name in ((0,"B9860EEE426644A7D5E4C5B40AFF2AF4","NiagaraInt32"),
                                 (1,"9CBD831F4F4BFE513BDFE3B6DD610E62","NiagaraBool")):
        value = nodes[1]["pins"][port]
        types = {p["name"]:p["value_ue_text"] for p in value["type"]["properties"]}
        if value["guid"] != guid or type_name not in types.get("PinSubCategoryObject", ""):
            raise ValueError("V2_RANDOM_BOOL_CONVERT_TYPE_CHANGED")


def verify_v2_random_float(graph):
    nodes = graph["nodes"]
    if len(nodes) != 38:
        raise ValueError("V2_RANDOM_FLOAT_TOPOLOGY_CHANGED")
    for index, op in ((23,"Numeric::Subtract"),(25,"Numeric::Add"),
                      (33,"Numeric::SeededRand Float"),(34,"Numeric::Rand Float"),
                      (35,"Numeric::SeededRand Float")):
        if properties(nodes[index]).get("OpName") != op:
            raise ValueError("V2_RANDOM_FLOAT_OPERATOR_CHANGED")
    links = [(0,"RandomFloat",["25:2"]),(0,"IsDeterministic",["8:6"]),
        (3,"Seed if Particle",["1:0"]),(3,"Seed if Emitter",["2:0"]),(3,"Seed if System",["2:0"]),
        (6,"Seed if Particle",["7:0"]),(6,"Seed if Emitter",["7:0"]),(6,"Seed if System",["37:0"]),
        (8,"Result if System",["22:1"]),(8,"Result if Emitter",["10:7"]),(8,"Result if Particle",["10:7"]),
        (8,"IsDeterministic if Emitter",["10:6"]),(8,"IsDeterministic if Particle",["10:6"]),
        (9,"Result if true",["20:1"]),(9,"Result if false",["19:1"]),
        (10,"IsDeterministic if Simulation Defaults",["9:4"]),(10,"Result if Simulation Defaults",["9:5"]),
        (10,"Result if Determinisitic",["29:1"]),(10,"Result if Non-Deterministic",["30:1"]),
        (11,"Seed1 if true",["16:2"]),(11,"Seed2 if true",[]),(11,"Seed3 if true",[]),
        (11,"Seed1 if false",["3:3"]),(11,"Seed2 if false",["17:2"]),(11,"Seed3 if false",["16:2"]),
        (13,"Result if Spawn Only",["15:5"]),(13,"Result if Every Frame",["34:1"]),
        (15,"Result if Spawn",["34:1"]),(16,"Seed if true",["2:0"]),(16,"Seed if false",["6:3"]),
        (17,"Seed if Spawn Only",["18:0"]),(17,"Seed if Every Frame",["4:0"]),
        (23,"A",["32:0"]),(23,"B",["31:0"]),(24,"InputPin",["23:2"]),
        (25,"A",["27:1"]),(25,"B",["8:7"]),
        (33,"Max",["24:1"]),(33,"Seed 1",["11:6"]),(33,"Seed 2",["11:7"]),(33,"Seed 3",["11:8"]),
        (34,"Max",["24:1"]),(35,"Max",["24:1"]),(35,"Seed 1",["3:3"]),
        (35,"Seed 2",["14:0"]),(35,"Seed 3",["36:0"])]
    links += [(15,"Result if " + stage,["35:4"]) for stage in ("Update","Event","Simulation Stage","Default")]
    links += [(index,"InputPin",[edge]) for index,edge in ((19,"13:2"),(20,"33:4"),(21,"20:1"),
        (22,"21:1"),(26,"31:0"),(27,"26:1"),(28,"20:1"),(29,"28:1"),(30,"19:1"))]
    for index,name,edges in links:
        pin(nodes,index,name,edges)
    for index,name,value in ((8,"IsDeterministic if System","true"),(9,"IsDeterministic if true","true"),
        (9,"IsDeterministic if false",""),(10,"IsDeterministic if Determinisitic","true"),
        (10,"IsDeterministic if Non-Deterministic",""),(11,"Seed2 if true",""),(11,"Seed3 if true","")):
        pin(nodes,index,name,[],value)
    for index,name in ((1,"Particles.UniqueID"),(2,"Seed"),(4,"Engine.System.TickCount"),
        (7,"Emitter.RandomSeed"),(14,"Translator.CallID"),(18,"Translator.CallID"),
        (31,"Float Min"),(32,"Float Max"),(36,"Engine.Emitter.InstanceSeed"),(37,"Engine.System.RandomSeed")):
        if 'Name="' + name + '"' not in properties(nodes[index]).get("Input", ""):
            raise ValueError("V2_RANDOM_FLOAT_INPUT_CHANGED")
    for index,selector in ((8,"Script.Context"),(9,"Emitter.Determinism"),(15,"Script.Usage")):
        if 'SwitchConstant="' + selector + '"' not in properties(nodes[index]).get("SwitchTypeData", ""):
            raise ValueError("V2_RANDOM_FLOAT_SWITCH_CHANGED")
    for index,name in ((10,"Randomness Mode"),(11,"Fixed Random Seed"),
                       (13,"Evaluation Type"),(16,"Override Seed"),(17,"Evaluation Type")):
        if properties(nodes[index]).get("InputParameterName") != name:
            raise ValueError("V2_RANDOM_FLOAT_SWITCH_BINDING_CHANGED")
    for index,enum in ((10,"ENiagaraRandomnessMode"),(13,"ENiagaraRandomnessEvaluation"),
                       (17,"ENiagaraRandomnessEvaluation")):
        if enum not in properties(nodes[index]).get("SwitchTypeData", ""):
            raise ValueError("V2_RANDOM_FLOAT_ENUM_CHANGED")
    for index,bytes_text in ((2,"VarData=(255,255,255,255)"),
                             (31,"VarData=(0,0,0,0)"),(32,"VarData=(0,0,128,63)")):
        if bytes_text not in properties(nodes[index]).get("Input", ""):
            raise ValueError("V2_RANDOM_FLOAT_STORED_DEFAULT_CHANGED")


def v2_random_float_contract(source_dir):
    verify_rng_source(source_dir)
    saturate_contract(source_dir)  # Reuse exact compiler context/native source checks.
    translator = (source_dir / SOURCE["NiagaraHlslTranslator.cpp"][0]).read_text()
    common = (source_dir / CONTEXT_SOURCE["NiagaraCommon.cpp"][0]).read_text()
    required = [
        (translator,"int32 CallID = GetUniqueCallerID();"),
        (translator,"CallIDValue.SetValue(CallID);"),
        (translator,"GetTypeHash(CompileData->EmitterUniqueName) + (uint8)TranslationStages[ActiveStageIdx].ScriptUsage * 1024"),
        (translator,"return TranslationStages[ActiveStageIdx].CurrentCallID++;"),
        (translator,"FNiagaraUtilities::ConvertScriptUsageToStaticSwitchUsage(Usage)"),
        (common,"return ENiagaraCompileUsageStaticSwitch::SimulationStage;"),
        (common,"return ENiagaraCompileUsageStaticSwitch::Default;")]
    if any(needle not in body for body,needle in required):
        raise ValueError("V2_RANDOM_FLOAT_COMPILER_CONTEXT_CHANGED")
    contract = random_range_contract()
    contract.update(
        inputs="Float Min/Max; caller static Randomness Mode, Evaluation Type, Fixed Random Seed, Override Seed; Seed; compiler Script.Context/Usage/CallID; UniqueID, tick, emitter/system seeds and emitter instance seed",
        defaults_overrides="Float Min stored0,Float Max stored1,Seed stored-1. Fixed seed blank Seed2/3 are typed int0. Static switches are actual caller-resolved inputs, not fabricated runtime bool defaults. System context ignores randomness mode and resolves deterministic",
        branch="System always deterministic. Emitter/Particle choose mode: Simulation Defaults uses Emitter.Determinism; Determinisitic forces seeded; Non-Deterministic selects evaluation route. Every Frame uses unseeded draw. Spawn Only uses unseeded on Spawn, seeded persistent-style route on Update/Event/SimulationStage/Default",
        ordering="extent=Max-Min; output=Min+selected draw(extent). Standard deterministic seeds: fixed=(override?Seed:contextSeed,0,0); otherwise=(contextID,evaluationSeed,override?Seed:contextSeed). contextID=Particle?UniqueID:Seed; contextSeed=System?Engine.System.RandomSeed:Emitter.RandomSeed; evaluationSeed=SpawnOnly?Translator.CallID:TickCount. NonDet SpawnOnly outside Spawn uses (contextID,Translator.CallID,Engine.Emitter.InstanceSeed), independent of fixed/override route. No stored random sample invented",
        resource_binding="Exact V2 graph embeds seed/context switches directly, NOT a GetRandomInfo child. Operation templates resolve pinned rand_float overloads; exact compiler Script.Context/Usage and CallID sources retained; enum display values bind actual caller static selections",
        outputs="RandomFloat plus IsDeterministic. IsDeterministic describes selected mode/context; NonDet SpawnOnly Update still reports false although its selected operation is seeded",
        typed_external_inputs="Actual caller static enum bindings, stage/context, two compiled CallID constants, hash/emitter name and compile traversal order, instance seed and RNG counters/history remain external requirements. CallID is a compiler constant: stage initialized hash(name)+usage*1024, then incremented PER compiler request, not runtime particle ID or frame counter")
    return contract


def v2_range_contract(item, base, source_dir):
    contract = dict(base)
    integer = item == V2_RANDOM_INTEGER
    shader = (source_dir / RNG_SOURCE["NiagaraEmitterInstanceShader.usf"][0]).read_text()
    vm = (source_dir / RNG_SOURCE["VectorVM.cpp"][0]).read_text()
    ops = (source_dir / SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    required = [(shader,"return int(rand3(Seed1, Seed2, Seed3, RandomCounterDeterministic).x * (x+1));"),
        (shader,"return int(rand4(GLinearThreadId, EmitterTickCounter, GLinearThreadId, RandomCounterNonDeterministic).x * (x+1));"),
        (vm,"*Dst = static_cast<int32>(Context.RandStream.GetFraction() * Src0);")]
    if integer:
        required += [(ops,'TEXT("rand_int({0})")'),(ops,'TEXT("rand_int({0}, {1}, {2}, {3})")'),
                     (shader,"return (int) rand_float(x.x);"),(shader,"return rand(x.x-1, Seed1, Seed2, Seed3);")]
    else:
        required += [(ops,'TEXT("rand({0})")'),(ops,'TEXT("rand({0}, {1}, {2}, {3})")')]
    if any(needle not in body for body,needle in required):
        raise ValueError("V2_RANGE_OVERLOAD_SOURCE_CHANGED")
    contract.update(inputs=base["inputs"].replace("Float Min/Max", "Integer Min/Max" if integer else "caller-specialized Range Min/Max"),
        defaults_overrides=("Stored Integer Min0,Max1,Seed-1; fixed blank Seed2/3 typed int0. Actual caller-resolved static controls; no override guessed" if integer else
            "Range Min/Max stored generic VarData=(0), NOT float Min0/Max1. Actual caller numeric specialization required; Seed-1, fixed blank Seed2/3 typed int0. Actual static controls not guessed"),
        ordering=base["ordering"].replace("extent=Max-Min", "extent=Max-Min+1" if integer else "extent=Max-Min"),
        outputs=("RandomValue integer plus IsDeterministic and IsFixedRandomSeed; last boolean forwarded from fixed-seed switch, independent of selected randomness route" if integer else
                 "RandomValue in resolved numeric type plus IsDeterministic; no implicit float/vector specialization"),
        units="Caller numeric units; preserve integer overflow and source backend conversions, reversed/invalid ranges not sorted/clamped or silently repaired",
        resource_binding="Pinned operation templates -> source overloads, not float-only alias. Exact embedded seed/evaluation/context switches reuse proven V2 Float rules; exact caller numeric type and CPU/GPU target stay explicit")
    contract["rng"] = ("rand_int(extent): seeded overload calls rand(extent-1), whose internal integer scale is (x+1); net int(unit*extent). Unseeded calls rand_float(extent) then int truncation. For valid positive extent and non-overflowing arithmetic, source integer min/max are inclusive. Each scalar consumes its matching seeded/GPU or CPU stream draw; no modulo, rounding or added endpoint clamp. " if integer else
        "Generic rand resolves caller type: floats/vectors scale by extent. GPU unseeded generic vector uses ONE rand4 counter, unlike rand_float per-component wrapper; CPU unseeded vector wrapper calls scalar per component. Seeded float vectors share ONE counter. Integer generic rand is inclusive on GPU (unit*(extent+1)); CPU unseeded old EVectorVMOp::randomi is semi-open (fraction*extent truncated). Do NOT declare CPU/GPU generic integer parity. ") + base["state"]
    return contract


def v2_bool_contract(integer_rule, source_dir):
    translator = (source_dir / SOURCE["NiagaraHlslTranslator.cpp"][0]).read_text()
    if ('return DestinationDefinition + " = " + SourceDefinition;' not in translator or
        "FString ConvertDefinition = GenerateAssignment(SrcPinType, ConditionedSourcePath, DestPinType, ConditionedDestinationPath);" not in translator):
        raise ValueError("V2_RANDOM_BOOL_ASSIGNMENT_SOURCE_CHANGED")
    contract = dict(integer_rule)
    contract.update(inputs="Caller Seed and current compiler/emitter inputs required by exact V2 Integer child",
        defaults_overrides="Child Min0,Max1; Seed forwarded(stored-1); EvaluationType=SpawnOnly, Fixed=false, Override=false, RandomnessMode=SimulationDefaults. Explicit enum display bindings checked",
        ordering="Execute exact V2 Integer child with extent2 and its context-selected source random route; convert sole RandomValue Value -> bool Value via typed generated assignment. No forwarding of child's IsDeterministic/IsFixedRandomSeed outputs",
        outputs="RandomBool only. Valid child's integer0 assigns false; integer1 assigns true. Backend boolean mask/storage is not a new random draw or byte-layout equality claim",
        resource_binding="Exact selected Integer graph child, convert GUID Value-to-Value mapping and translator GenerateAssignment, NiagaraInt32 -> NiagaraBool pin types",
        typed_external_inputs="Child context/RNG stream and actual compiled static inputs retained; independent fair distribution or cross-backend sequence parity NOT inferred")
    return contract


def verify_distance_graph(item, graph):
    nodes = graph["nodes"]
    if item == FALLOFF_CURRENT:
        if len(nodes) != 16 or properties(nodes[5]).get("OpName") != "Numeric::Mul":
            raise ValueError("FALLOFF_TOPOLOGY_CHANGED")
        child = properties(nodes[12])
        if child.get("SelectedScriptVersion") != "DAA0A5A44CF95D110E12E8A82839D259" or "NormalizeDistanceRange.NormalizeDistanceRange" not in child.get("FunctionScript", ""):
            raise ValueError("FALLOFF_CHILD_VERSION_CHANGED")
        for index, name, links in ((0,"Falloff",["5:2"]),(1,"Condition",["3:0"]),
            (1,"float if True",["12:5"]),(1,"float if False",["12:4"]),
            (5,"A",["1:3"]),(5,"B",["4:0"]),(12,"Distance",["2:0"]),
            (12,"Start Position",["13:0"]),(12,"End Position",["14:0"]),
            (12,"Fallback Vector",["6:0"]),(15,"Value",[])):
            pin(nodes, index, name, links)
        for index, upstream, output in ((7,"12:7","Position Is Within Range"),
            (8,"12:5","Normalized Distance Inverted"),(9,"12:4","Normalized Distance"),
            (10,"12:6","Normalized Vector Between Positions"),(11,"1:3","Normalized Falloff")):
            pin(nodes,index,"InputPin",[upstream])
            pin(nodes,0,output,[str(index)+":1"])
        if any(p["linked_pin_keys"] for p in nodes[15]["pins"]):
            raise ValueError("FALLOFF_DISCONNECTED_NODE_NOW_CONNECTED")
        return
    current = item == DISTANCE_CURRENT
    if len(nodes) != (14 if current else 13):
        raise ValueError("DISTANCE_TOPOLOGY_CHANGED")
    direction, subtract, div, minimum, maximum, length_select, compare, inverse = (
        (11,2,6,5,7,12,8,3) if current else (6,4,10,9,11,8,12,5))
    for index, op in ((subtract,"Subtract"),(div,"Div"),(minimum,"Min"),
                      (maximum,"Max"),(compare,"CmpLE"),(inverse,"OneMinus")):
        if properties(nodes[index]).get("OpName") != "Numeric::" + op:
            raise ValueError("DISTANCE_OPERATOR_CHANGED")
    child = properties(nodes[direction])
    version = "94D1EE524DD07299D154F587EE2C91BB" if current else "25933E6F43129927B4A40B91DF6E2B1E"
    if child.get("SelectedScriptVersion") != version or "DirectionAndLengthSafe.DirectionAndLengthSafe" not in child.get("FunctionScript", ""):
        raise ValueError("DISTANCE_DIRECTION_VERSION_CHANGED")
    start, end, distance, fallback = (9,10,1,4) if current else (1,2,3,7)
    for index, name, links in ((subtract,"A",[str(start)+":0"]),(subtract,"B",[str(end)+":0"]),
        (direction,"Vector" if current else "V",[str(subtract)+":2"]),
        (direction,"Fallback Vector" if current else "Fallback",[str(fallback)+":0"]),
        (minimum,"A",[str(length_select)+":3"]),(minimum,"B",[str(distance)+":0"]),
        (maximum,"A",[str(distance)+":0"]),(div,"A",[str(minimum)+":2"]),
        (div,"B",[str(maximum)+":2"]),(compare,"A",[str(length_select)+":3"]),
        (compare,"B",[str(distance)+":0"]),(0,"Within Range",[str(compare)+":2"]),
        (0,"Normalized Vector Between Positions",[str(direction)+(":3" if current else ":4")])):
        pin(nodes,index,name,links)
    pin(nodes,direction,"Threshold",[],"0.000010")
    pin(nodes,maximum,"B",[],"0.000100")
    if current:
        pin(nodes,length_select,"Selector",["11:5"])
        pin(nodes,length_select,"NiagaraFloat if True",[],"0.000000")
        pin(nodes,length_select,"NiagaraFloat if False",["11:4"])
        if properties(nodes[13]).get("SelectedScriptVersion") != "00000000000000000000000000000000" or "SaturateFloat.SaturateFloat" not in properties(nodes[13]).get("FunctionScript", ""):
            raise ValueError("DISTANCE_SATURATE_CHILD_CHANGED")
        pin(nodes,13,"Value",["6:2"])
        pin(nodes,0,"Normalized Range",["13:1"])
        pin(nodes,inverse,"A",["13:1"])
    else:
        pin(nodes,length_select,"Condition",["6:6"])
        pin(nodes,length_select,"float if True",[],"")
        pin(nodes,length_select,"float if False",["6:5"])
        pin(nodes,0,"Normalized Range",["10:2"])
        pin(nodes,inverse,"A",["10:2"])
    pin(nodes,0,"Inverse Normalized Range",[str(inverse)+":1"])


def distance_contract(item):
    current = item != DISTANCE_OLD
    if item == FALLOFF_CURRENT:
        return pure_contract(
            "Start/End Position typed caller positions, Distance float, InvertFalloff bool, Falloff Scale float, Fallback Vector float3",
            "Distance100,InvertFalloff=false,Scale1; caller Fallback Vector defaults zero and OVERRIDES child's +Z default",
            "InvertFalloff true picks child's inverse normalized distance; false picks normalized distance. Selected child exact DAA0 version",
            "Falloff=(InvertFalloff?child.InverseNormalizedRange:child.NormalizedRange)*Scale; NormalizedFalloff is selected UNSCALED value; direction,range/inverse and WithinRange forwarded. Serialized extra Saturate call node15 has no links and does not feed an output",
            "Caller common position space; caller length units; scalar scale is not clamped",
            "All six source outputs preserved; not an invented decreasing-with-distance attenuation")
    contract = pure_contract(
        "Start/End Position (DAA0 typed position) or float3 (1251), Distance float, Fallback Vector float3 in matching source space",
        "Distance100,positions zero,Fallback+Z; direction Threshold0.000010, denominator lower bound0.000100. Legacy If below-threshold length blank→typed float0; current Select explicitly0",
        "DirectionAndLengthSafe child is94D1 for DAA0,2593 for1251. BelowThreshold sets effective length0 but preserves child's Direction/fallback. WithinRange uses length<=Distance",
        "V=Start-End; effectiveLength=child.BelowThreshold?0:child.Length; q=min(effectiveLength,Distance)/max(Distance,0.000100); N=" + ("SaturateFloat(q)" if current else "q (NO saturation)") + "; Inverse=1-N; Within=effectiveLength<=Distance; Direction=child.Direction. No absolute Distance, epsilon substitution elsewhere, or opposite End-Start vector",
        "Source caller position/vector space and distance units retained; typed position subtraction is not replaced by invented owner/world conversion",
        "Normalized Range,Inverse Normalized Range,Normalized Vector Between Positions,Within Range; legacy negative Distance may yield negative N, unlike current saturate")
    contract.update(typed_external_inputs="Caller position-space/resource bindings and scalar inputs; exact child version and float/backend intrinsic behavior. Formula proof not world-state trajectory or physical execution")
    return contract


def verify_saturate_graph(graph):
    nodes = graph["nodes"]
    if len(nodes) != 6 or properties(nodes[1]).get("OpName") != "Numeric::Clamp":
        raise ValueError("SATURATE_TOPOLOGY_CHANGED")
    code = properties(nodes[3])
    if hashlib.sha256(code.get("CustomHlsl", "").encode()).hexdigest() != SATURATE_CODE_SHA:
        raise ValueError("SATURATE_INLINE_CODE_CHANGED")
    if code.get("AbsoluteIncludeFilePaths") or code.get("VirtualIncludeFilePaths"):
        raise ValueError("SATURATE_INCLUDE_CHANGED")
    for index, name, links in ((0,"Clamped Value",["5:3"]),(1,"A",["2:0"]),
         (3,"InFloat",["2:0"]),(4,"NiagaraFloat if CPUSim",["1:3"]),
         (4,"NiagaraFloat if GPUCompute Sim",["3:1"]),
         (5,"NiagaraFloat if System",["1:3"]),(5,"NiagaraFloat if Emitter",["4:2"]),
         (5,"NiagaraFloat if Particle",["4:2"])):
        pin(nodes, index, name, links)
    pin(nodes, 1, "Min", [], "")
    pin(nodes, 1, "Max", [], "1.000000")
    for index, token in ((4,'SwitchConstant="Emitter.SimulationTarget"'),
                         (5,'SwitchConstant="Script.Context"')):
        if token not in properties(nodes[index]).get("SwitchTypeData", ""):
            raise ValueError("SATURATE_COMPILER_CONSTANT_CHANGED")


CONTEXT_SOURCE = {
    "NiagaraCommon.cpp": ("Source/Niagara/Private/NiagaraCommon.cpp",
        "b6a5fd51647cb5a90435c2904664c446edfd72a0aef57dd26802e5b7a470b56b"),
    "NiagaraCommon.h": ("Source/Niagara/Public/NiagaraCommon.h",
        "5384292a135ecd15dcac91c83845bdc1c96d53f8abe55437a80d68155c9201f3"),
}


def saturate_contract(source_dir):
    verify_arithmetic_source(source_dir)
    for name, (relative, sha) in CONTEXT_SOURCE.items():
        if sha_file(source_dir / relative) != sha:
            raise ValueError("SATURATE_CONTEXT_SOURCE_CHANGED:" + name)
    translator = (source_dir / SOURCE["NiagaraHlslTranslator.cpp"][0]).read_text()
    if ('CompilationTarget == ENiagaraSimTarget::GPUComputeSim || CompileOptions.AdditionalDefines.Contains(TEXT("GPUComputeSim")) ? 1 : 0' not in translator or
        "FNiagaraUtilities::ConvertScriptUsageToStaticSwitchContext(Usage)" not in translator):
        raise ValueError("SATURATE_CONTEXT_RESOLUTION_CHANGED")
    contract = pure_contract(
        "Caller float Value; compiler Script.Context from current usage; Emitter.SimulationTarget from compilation target/AdditionalDefines",
        "Value default0; Clamp.Min saved blank→typed float0, Max explicit1; no default catalogue Min1",
        "System context always Numeric::Clamp. Emitter/Particle contexts choose CPU Clamp or GPU inline saturate using compiler SimTarget. System/Emitter/Particle enum0/1/2; CPUSim/GPUComputeSim0/1",
        "CPU/System output=clamp(Value,0,1); GPU inline exact OutFloat = saturate (InFloat);. Preserve selected primitive rather than assume bit-identical min/max on all backends",
        "Dimensionless scalar value, no coordinate conversion",
        "Clamped Value only; finite values below0→0, above1→1; NaN/nonfinite and instruction precision remain actual selected intrinsic behavior")
    contract.update(
        resource_binding="Exact graph static compiler constants→pinned HlslTranslator resolver→NiagaraCommon usage/context enum; GPU custom code hash bound independently. No texture/material resource",
        typed_external_inputs="Actual current source usage and compile target/AdditionalDefines. These choose primitive, not emitter scheduling or physical shader execution. Native intrinsic/compiler precision and exceptional values not fabricated")
    return contract


def verify_arithmetic_graph(item, graph):
    nodes = graph["nodes"]
    drag = item == DRAG_VELOCITY
    if len(nodes) != (15 if drag else 12):
        raise ValueError("ARITHMETIC_TOPOLOGY_CHANGED")
    operations = ({2:"Mul",3:"Add",4:"Max",5:"Subtract",6:"Div",7:"Add",10:"Mul"}
                  if drag else {4:"Subtract",5:"Div",6:"Subtract",9:"Clamp",11:"Lerp"})
    for index, op in operations.items():
        if properties(nodes[index]).get("OpName") != "Numeric::" + op:
            raise ValueError("ARITHMETIC_OPERATOR_CHANGED")
    joins = (
        [(0,"Output",["7:2"]),(2,"A",["4:2"]),(2,"B",["12:0"]),
         (3,"A",["2:2"]),(5,"A",["1:0"]),(5,"B",["8:0"]),
         (6,"A",["5:2"]),(6,"B",["3:2"]),(7,"A",["6:2"]),(7,"B",["8:0"]),
         (10,"A",["11:0"]),(10,"B",["9:0"]),(4,"A",["13:3"]),
         (13,"NiagaraFloat if True",["11:0"]),(13,"NiagaraFloat if False",["10:2"]),
         (13,"Selector",["14:0"])] if drag else
        [(0,"NewOutput",["11:3"]),(4,"A",["3:0"]),(4,"B",["1:0"]),
         (5,"A",["4:2"]),(5,"B",["6:2"]),(6,"A",["2:0"]),(6,"B",["1:0"]),
         (9,"A",["5:2"]),(10,"NiagaraNumeric if true",["9:3"]),
         (10,"NiagaraNumeric if false",["5:2"]),(11,"A",["7:0"]),
         (11,"B",["8:0"]),(11,"C",["10:2"])])
    for index, name, links in joins:
        pin(nodes, index, name, links)
    if drag:
        pin(nodes, 4, "B", [], "")
        pin(nodes, 3, "B", [], "1.000000")
        if nodes[13]["class"] != "NiagaraNodeSelect" or "NiagaraBool" not in properties(nodes[13]).get("SelectorPinType", ""):
            raise ValueError("DRAG_SELECT_TYPE_CHANGED")
        inputs = ((1,"Velocity"),(8,"AdvectionVelocity"),(9,"InverseMass"),
                  (11,"Drag"),(12,"DeltaTime"),(14,"IgnoreMass"))
    else:
        pin(nodes, 9, "Min", [], "")
        pin(nodes, 9, "Max", [], "1.000000")
        if nodes[10]["class"] != "NiagaraNodeStaticSwitch" or properties(nodes[10]).get("InputParameterName") != "Clamp Results":
            raise ValueError("REMAP_SWITCH_CHANGED")
        inputs = ((1,"Input Min"),(2,"Input Max"),(3,"Value"),(7,"Output Min"),(8,"Output Max"))
    for index, name in inputs:
        if 'Name="' + name + '"' not in properties(nodes[index]).get("Input", ""):
            raise ValueError("ARITHMETIC_INPUT_CHANGED")


ARITHMETIC_SOURCE = {
    "NiagaraNodeSelect.cpp": ("Source/NiagaraEditor/Private/NiagaraNodeSelect.cpp",
        "c675908d04925339b39da013131ec087f762a6bafe4a8444cf79e6eb70baab37"),
    "NiagaraFloatTypeEditorUtilities.h": ("Source/NiagaraEditor/Private/TypeEditorUtilities/NiagaraFloatTypeEditorUtilities.h",
        "5ffd081bd3dce0fed251aeb83cb32583056e15b74ff48c18ee7883d6a03779d9"),
    "NiagaraNodeOp.cpp": ("Source/NiagaraEditor/Private/NiagaraNodeOp.cpp",
        "bcb4b9308be850b218c7f9e9f4d289976baa8c155ed4f37c96d508fc8b373ce9"),
}


def verify_arithmetic_source(source_dir):
    for name, (relative, expected) in ARITHMETIC_SOURCE.items():
        if sha_file(source_dir / relative) != expected:
            raise ValueError("ARITHMETIC_SOURCE_CHANGED:" + name)
    selected = (source_dir / ARITHMETIC_SOURCE["NiagaraNodeSelect.cpp"][0]).read_text()
    float_util = (source_dir / ARITHMETIC_SOURCE["NiagaraFloatTypeEditorUtilities.h"][0]).read_text()
    translator = (source_dir / SOURCE["NiagaraHlslTranslator.cpp"][0]).read_text()
    ops = (source_dir / SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    types = (source_dir / SOURCE["NiagaraTypes.h"][0]).read_text()
    if ("SelectorValues = { 1, 0 };" not in selected or
        "OptionValues[SelectorValues[SelectorValueIndex]].Add(CodeChunkIndex);" not in selected or
        "class FNiagaraEditorFloatTypeUtilities : public FNiagaraEditorTypeUtilities" not in float_util or
        "CanProvideDefaultValue" in float_util or "float Value = 0;" not in types or
        "Schema->PinToNiagaraVariable(Pin, true, ENiagaraStructConversion::Simulation)" not in translator or
        any(x not in ops for x in ('TEXT("clamp({0},{1},{2})")', 'TEXT("lerp({0},{1},{2})")', 'TEXT("max({0},{1})")'))):
        raise ValueError("ARITHMETIC_SOURCE_RULE_CHANGED")


def arithmetic_contract(item):
    if item == DRAG_VELOCITY:
        contract = pure_contract(
            "Velocity and AdvectionVelocity float3; Drag, InverseMass, DeltaTime float; IgnoreMass bool",
            "Velocity/advection zero, Drag=0, InverseMass=1, DeltaTime=0, IgnoreMass=false. Max.B serialized blank resets to FNiagaraFloat.Value=0 via registered float utility/schema, NOT operation catalogue default",
            "Runtime bool Select IgnoreMass true→Drag, false→Drag*InverseMass; source Select option values1/0 and translator nonzero/zero predicates, not UI ordinal guessing",
            "d=max(IgnoreMass?Drag:Drag*InverseMass,0); output=(Velocity-AdvectionVelocity)/(1+d*DeltaTime)+AdvectionVelocity. No exp decay, linear 1-d*dt approximation, velocity clamp or invented mass inversion",
            "Caller matching time units; Drag attenuation coefficient, caller supplied inverse mass; velocity/advection remain in SAME caller space",
            "New velocity only; no particle force write or lifecycle step implied")
    else:
        contract = pure_contract(
            "Caller Value, Input Min/Max, Output Min/Max resolved numeric type; static Clamp Results bool",
            "Generic numeric stored VarData=(0) is not float/vector layout proof. Clamp Min blank uses typed schema reset default (float specialization=0), Max explicit1; caller bound inputs preserved",
            "Static Clamp Results true→clamp quotient using typed lower default and1; false→unclamped quotient. Caller static-switch value not invented",
            "q=(Value-InputMin)/(InputMax-InputMin); alpha=ClampResults?clamp(q,typed_zero,1):q; output=lerp(OutputMin,OutputMax,alpha). No epsilon denominator, sorting reversed endpoints or unconditional clamp",
            "Caller numeric specialization/component units preserved; quotient dimensionless",
            "NewOutput only; zero denominator and NaN behavior remain actual backend arithmetic, not silently mapped to zero")
    contract.update(
        typed_external_inputs="Caller bindings, actual numeric specialization/precision, current dt/mass/space or static clamp setting; linked pins take precedence. Typed default reset—not catalogue default—governs unlinked blank pins; no complete simulation or SOLUM invocation proof",
        resource_binding="Pinned selected graph plus native node CompilePin→schema PinToNiagaraVariable→ResetVariableToDefaultValue. Float utility inherits CanProvideDefaultValue=false; registered FNiagaraFloat default0. Bool Select maps1/0; exact opcode HLSL templates retained")
    return contract


def verify_random_range(graph):
    nodes = graph["nodes"]
    if len(nodes) != 17:
        raise ValueError("RANDOM_RANGE_TOPOLOGY_CHANGED")
    for i, op in ((4,"Numeric::Subtract"),(5,"Numeric::Add"),(15,"Numeric::SeededRand Float"),(16,"Numeric::Rand Float")):
        if properties(nodes[i]).get("OpName") != op:
            raise ValueError("RANDOM_RANGE_OP_CHANGED")
    props = properties(nodes[11])
    if props.get("FunctionScript") != "/Script/Niagara.NiagaraScript'/Niagara/Functions/GetRandomInfo.GetRandomInfo'" or props.get("SelectedScriptVersion") != "00000000000000000000000000000000":
        raise ValueError("RANDOM_RANGE_CHILD_CHANGED")
    for i, name, links in ((0,"Result",["5:2"]),(4,"A",["3:0"]),(4,"B",["2:0"]),
        (5,"A",["6:1"]),(5,"B",["8:3"]),(6,"InputPin",["2:0"]),
        (8,"Condition",["12:1"]),(8,"Random if True",["15:4"]),(8,"Random if False",["16:1"]),
        (11,"Seed",["1:0"]),(11,"OverrideSeed",["9:0"]),(11,"Fixed Override Seed",["10:1"]),(11,"RandomnessMode",["7:0"]),
        (12,"InputPin",["14:1"]),(14,"InputPin",["11:5"]),(13,"Input 1",["11:4"]),
        (15,"Max",["4:2"]),(15,"Seed 1",["13:1"]),(15,"Seed 2",["13:3"]),(15,"Seed 3",["13:4"]),(16,"Max",["4:2"])):
        pin(nodes, i, name, links)
    for i, name in ((1, "Seed"), (2, "Min"), (3, "Max"), (7, "RandomnessMode"),
                    (9, "OverrideSeed"), (10, "Fixed Override Seed")):
        if 'Name="' + name + '"' not in properties(nodes[i]).get("Input", ""):
            raise ValueError("RANDOM_RANGE_INPUT_CHANGED")
    mapping = properties(nodes[13]).get("Connections", "")
    # Original graph hash is checked before admission; guard field order independently.
    expected = {("CE797FF84E65EDFF7710538FC772A137", name, guid, "Value")
                for name, guid in (("Seed1", "2E570F814E56EF9024711A933B113B7C"),
                                   ("Seed2", "2F28672043DC6960AE704989FC8491EF"),
                                   ("Seed3", "B9C321754B9422B249B94182DC66E8CE"))}
    actual = set(re.findall(r'SourcePinId=([A-F0-9]+),SourcePath=\("([^"]+)"\),DestinationPinId=([A-F0-9]+),DestinationPath=\("([^"]+)"\)', mapping))
    if actual != expected:
        raise ValueError("RANDOM_RANGE_SEED_PACKING_CHANGED")


def seeded_rand3_words(seed1, seed2, seed3, counter):
    """Analysis fixture for exact shader integer mixing; counter is a supplied input."""
    mask = 0xffffffff
    v = [(x*1664525+1013904223)&mask for x in (seed1, seed2, (counter | (seed3 << 16)) & mask)]
    for _ in range(2):
        v[0]=(v[0]+v[1]*v[2])&mask
        v[1]=(v[1]+v[2]*v[0])&mask
        v[2]=(v[2]+v[0]*v[1])&mask
    return tuple((x >> 8)&0xffffff for x in v)


def stream_fraction_step(seed):
    """One FRandomStream source step, not a claim about VM lane evaluation order."""
    seed = (seed*196314165+907633515)&0xffffffff
    fraction = struct.unpack('<f',struct.pack('<I',0x3f800000 | (seed >> 9)))[0]-1
    return seed, fraction


RNG_SOURCE = {
    "NiagaraEmitterInstanceShader.usf": ("Shaders/Private/NiagaraEmitterInstanceShader.usf",
        "b56f11f360d7b61543d4626d0d61db1812ab9b57fe7624e47c624a05e0814968"),
    "VectorVM.cpp": ("../../../Source/Runtime/VectorVM/Private/VectorVM.cpp",
        "cfb8dd243898229cc4e6aaa587890d880dd3832cf66b683176ac0a6d5ac61f08"),
    "RandomStream.h": ("../../../Source/Runtime/Core/Public/Math/RandomStream.h",
        "4218efc108f73497d4464b50d97b145d929501c9716468321dec58bc7c6b2c8a"),
}


def verify_rng_source(source_dir):
    for name, (relative, expected) in RNG_SOURCE.items():
        if sha_file(source_dir / relative) != expected:
            raise ValueError("RANDOM_RANGE_SOURCE_CHANGED:" + name)
    shader = (source_dir / RNG_SOURCE["NiagaraEmitterInstanceShader.usf"][0]).read_text()
    vm = (source_dir / RNG_SOURCE["VectorVM.cpp"][0]).read_text()
    stream = (source_dir / RNG_SOURCE["RandomStream.h"][0]).read_text()
    ops = (source_dir / SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    needles = (
        (ops, 'TEXT("rand_float({0})")'),
        (ops, 'TEXT("rand_float({0}, {1}, {2}, {3})")'),
        (shader, 'int3 v = int3(Seed1, Seed2, Seed4 | (Seed3 << 16)) * 1664525 + 1013904223;'),
        (shader, 'static int RandomCounterDeterministic = 0;'),
        (shader, 'static int RandomCounterNonDeterministic = -1;'),
        (shader, 'return rand3(Seed1, Seed2, Seed3, RandomCounterDeterministic).x * x;'),
        (shader, 'return rand4(GLinearThreadId, EmitterTickCounter, GLinearThreadId, RandomCounterNonDeterministic).x * x;'),
        (shader, 'float rand(float x); // Invokes EVectorVMOp::random'),
        (shader, 'return float3(rand_float(x.x), rand_float(x.y), rand_float(x.z));'),
        (vm, 'case EVectorVMOp::random: FVectorKernelRandom::Exec(Context); break;'),
        (vm, '*Dst = VectorMultiply(Result, Src0);'),
        (stream, 'Seed = (Seed * 196314165U) + 907633515U;'),
        (stream, '0x3F800000U | (Seed >> 9)'),
    )
    if any(needle not in body for body, needle in needles):
        raise ValueError("RANDOM_RANGE_SOURCE_RULE_CHANGED")


def random_range_contract():
    contract = pure_contract(
        "Caller Min/Max float or resolved floating vector, Seed int32, OverrideSeed bool, Fixed Override Seed bool, RandomnessMode enum; selected GetRandomInfo seed triple/use flag",
        "Saved generic Min/Max each VarData=(0), Seed int32=-1, OverrideSeed=false, Fixed Override Seed=false, RandomnessMode=Simulation Defaults. Generic numeric requires actual caller specialization; VarData=(0) is not a certified float layout. No generic Min=0/Max=1 substitution for caller bindings",
        "GetRandomInfo Use Deterministic Randoms chooses seeded rand_float(Max-Min,Seed1,Seed2,Seed3) when true, unseeded rand_float(Max-Min) when false",
        "Subtract Max-Min, preserve exact Seed1/2/3 field packing, then Min+selected random output. No sort of reversed bounds, abs, saturation or Max-inclusive integer conversion. NodeIf compiles both input paths before emitting branch assignments; do not assume only the selected producer advances RNG",
        "Floating caller units preserved, componentwise range; finite positive extent maps unit [0,1) to [Min,Max) before rounding. Zero/reversed extents retain source arithmetic",
        "Result only; RNG state/counters are source invocation inputs, not a global effect-level guessed seed")
    contract.update(
        rng="Seeded shader counter starts0 and increments before each call. Scalar/float2/float3 use rand3; float4 uses rand4; seeded vector consumes ONE counter. Unseeded rand_float vectors invoke scalar per component, consuming separate draws. GPU unseeded counter starts-1 then decrements before each scalar call, separately from deterministic counter; rand4 seeds=(GLinearThreadId,EmitterTickCounter,GLinearThreadId,counter). CPU unseeded scalar maps EVectorVMOp::random to four FRandomStream.GetFraction draws per SIMD kernel; lane evaluation/packing not assumed. FRandomStream mutates uint32 seed=seed*196314165+907633515 and builds fraction from 0x3F800000|(seed>>9), minus1. CPU unseeded stream is NOT GPU rand4",
        state="rand3 int32 wrapping: v=(Seed1,Seed2,counter|(Seed3<<16))*1664525+1013904223; two SEQUENTIAL x+=y*z,y+=z*x,z+=x*y rounds; return ((v>>8)&0xffffff)/16777216. rand4 starts(counter,Seed1,Seed2,Seed3), two sequential x+=y*w,y+=z*x,z+=x*y,w+=y*z rounds. No counter reset at each particle property invented",
        resource_binding="Pinned NiagaraEditorCommon operation templates → exact NiagaraEmitterInstanceShader overloads; CPU unseeded opcode → pinned VectorVM random kernel → FRandomStream.GetFraction. Source GetRandomInfo child version must already be certified",
        typed_external_inputs="Actual numeric specialization, stage usage, seed/tick/UniqueID producers, compiler call evaluation order, current deterministic/nondeterministic counters, GPU thread ID or CPU stream seed/lane history remain explicit source-context dependencies. This rule is NOT compiled-dispatch/RNG-sequence, SOLUM or visual parity proof")
    return contract


def verify_random_info(graph):
    nodes = graph["nodes"]
    if len(nodes) != 23:
        raise ValueError("RANDOM_INFO_TOPOLOGY_CHANGED")
    for i, op in ((14,"Boolean::LogicOr"),(16,"Numeric::CmpEQ"),(17,"Numeric::CmpEQ"),(18,"Boolean::LogicAnd")):
        if properties(nodes[i]).get("OpName") != op:
            raise ValueError("RANDOM_INFO_OP_CHANGED")
    for i in (3,7,21):
        if nodes[i]["class"] != "NiagaraNodeUsageSelector":
            raise ValueError("RANDOM_INFO_USAGE_CHANGED")
    links = [(0,"RandomInfo",["13:1"]),(0,"Use Deterministic Randoms",["22:1"]),
             (3,"Seed if Particle",["1:0"]),(3,"Seed if Emitter",[]),(3,"Seed if System",[]),
             (7,"Seed if Particle",["8:0"]),(7,"Seed if Emitter",["8:0"]),(7,"Seed if System",[]),
             (6,"Condition",["9:0"]),(6,"Seed if True",["2:0"]),(6,"Seed if False",["7:3"]),
             (10,"Condition",["11:1"]),(10,"Seed1 if True",["6:3"]),(10,"Seed2 if True",[]),(10,"Seed3 if True",[]),
             (10,"Seed1 if False",["3:3"]),(10,"Seed2 if False",["4:0"]),(10,"Seed3 if False",["6:3"]),
             (12,"Condition",["14:2"]),(12,"Seed1 if True",["10:7"]),(12,"Seed2 if True",["10:8"]),(12,"Seed3 if True",["10:9"]),
             (13,"Seed 1",["12:7"]),(13,"Seed 2",["12:8"]),(13,"Seed 3",["12:9"]),
             (14,"A",["18:2"]),(14,"B",["17:2"]),(18,"A",["21:3"]),(18,"B",["16:2"]),
             (16,"A",["15:0"]),(17,"A",["15:0"]),(22,"InputPin",["14:2"]),
             (21,"Determinism if Particle",["20:0"]),(21,"Determinism if Emitter",["20:0"])]
    for i, name, value in links:
        pin(nodes, i, name, value)
    for i, name, value in ((16,"B","NewEnumerator0"),(17,"B","NewEnumerator1"),
                           (21,"Determinism if System","true"),
                           (3,"Seed if Emitter",""),(3,"Seed if System",""),(7,"Seed if System",""),
                           (10,"Seed2 if True",""),(10,"Seed3 if True",""),
                           (12,"Seed1 if False","-1"),(12,"Seed2 if False","-1"),(12,"Seed3 if False","-1")):
        pin(nodes, i, name, [], value)
    for i, name in ((1,"Particles.UniqueID"),(2,"Seed"),(4,"Engine.System.TickCount"),
                    (8,"Emitter.RandomSeed"),(9,"OverrideSeed"),(11,"Fixed Override Seed"),
                    (15,"RandomnessMode"),(20,"Emitter.Determinism")):
        if 'Name="' + name + '"' not in properties(nodes[i]).get("Input", ""):
            raise ValueError("RANDOM_INFO_INPUT_CHANGED")
    mapping = properties(nodes[13]).get("Connections", "")
    actual = set(re.findall(r'SourcePinId=([A-F0-9]+),SourcePath=\("([^"]+)"\),DestinationPinId=([A-F0-9]+),DestinationPath=\("([^"]+)"\)', mapping))
    expected = {(guid,"Value","57D9565C4FB4AD1225374DAF602DC864",name) for guid,name in (
        ("D922984249A1C482D8BF70A408305534","Seed1"), ("71B6F735435B988E4BD7B78E2F9524EB","Seed2"), ("A9DFF0D54871F8CB414553A1C949011E","Seed3"))}
    if actual != expected:
        raise ValueError("RANDOM_INFO_PACKING_CHANGED")


def random_info_reference(group, mode, deterministic, unique, tick, emitter_seed, seed=-1, override=False, fixed=False):
    """Seed-selection analysis fixture, not an RNG or a UE execution trace."""
    if group not in ("Particle", "Emitter", "System") or mode not in (0,1,2):
        raise ValueError("RANDOM_INFO_CONTEXT_UNASSESSED")
    use = mode == 1 or (mode == 0 and (True if group == "System" else deterministic))
    base = seed if override else emitter_seed if group != "System" else 0
    values = (base,0,0) if fixed else (unique if group == "Particle" else 0,tick,base)
    return (values if use else (-1,-1,-1)), use


def verify_apply_rotation(graph):
    nodes = graph["nodes"]
    if len(nodes) != 17:
        raise ValueError("APPLY_ROTATION_TOPOLOGY_CHANGED")
    for i, script, version in ((3, "DirectionAndLengthSafe", "25933E6F43129927B4A40B91DF6E2B1E"),
                               (4, "Rotation/MultiplyQuaternion", "00000000000000000000000000000000"),
                               (5, "Rotation/AxisAngleToQuaternion", "00000000000000000000000000000000")):
        path, name = script.rsplit("/", 1) if "/" in script else ("", script)
        full = "/Niagara/Functions/" + (path + "/" if path else "") + name + "." + name
        if properties(nodes[i]).get("FunctionScript") != "/Script/Niagara.NiagaraScript'" + full + "'" or properties(nodes[i]).get("SelectedScriptVersion") != version:
            raise ValueError("APPLY_ROTATION_CHILD_CHANGED")
    for i, op in ((8, "Numeric::Mul"), (14, "Numeric::Mul"), (15, "Numeric::TWO_PI")):
        if properties(nodes[i]).get("OpName") != op:
            raise ValueError("APPLY_ROTATION_OP_CHANGED")
    if properties(nodes[13]).get("InputParameterName") != "Normalize Rotations":
        raise ValueError("APPLY_ROTATION_SWITCH_CHANGED")
    connections = properties(nodes[2]).get("Connections", "")
    actual = set(re.findall(r'SourcePinId=([A-F0-9]+),SourcePath=\("([^"]+)"\),DestinationPinId=([A-F0-9]+),DestinationPath=\("([^"]+)"\)', connections))
    expected = {( "017D0F164E8597792F8DFC9683584EE5", a, "1B4C6EE94FFF224B14B867B822D9A853", a) for a in "XYZ"}
    expected.add(("FD1DFBE64237C10D28F8A59CAD433C86", "Value", "1B4C6EE94FFF224B14B867B822D9A853", "W"))
    if actual != expected:
        raise ValueError("APPLY_ROTATION_AXIS_PACKING_CHANGED")
    for i, name, links in ((0,"New Orientation Quat",["6:3"]), (8,"A",["1:0"]),
        (8,"B",["10:0"]), (14,"A",["15:0"]), (14,"B",["8:2"]),
        (13,"Vector if true",["14:2"]), (13,"Vector if false",["16:1"]),
        (16,"InputPin",["8:2"]), (3,"V",["13:2"]),
        (2,"Vector",["3:4"]), (2,"NiagaraFloat",["3:5"]),
        (5,"Axis Angle",["2:3"]), (4,"Quaternion A",["5:2"]),
        (4,"Quaternion B",["11:0"]), (6,"Quat if True",["12:0"]),
        (6,"Quat if False",["4:2"]), (6,"Condition",["7:1"]),
        (7,"InputPin",["9:1"]), (9,"InputPin",["3:6"])):
        pin(nodes, i, name, links)
    pin(nodes, 3, "Fallback", [], "0.000,0.000,0.000000")
    pin(nodes, 3, "Threshold", [], "0.000010")
    pin(nodes, 5, "Normalize Axis", [], "true")


def verify_find_quaternion(graph):
    nodes = graph["nodes"]
    if len(nodes) != 7 or nodes[3]["class"] != "NiagaraNodeCustomHlsl":
        raise ValueError("FIND_QUAT_GRAPH_CHANGED")
    custom = properties(nodes[3])
    code = custom["CustomHlsl"]
    if hashlib.sha256(code.encode()).hexdigest() != FIND_CODE_SHA:
        raise ValueError("FIND_QUAT_HLSL_CHANGED")
    if custom.get("AbsoluteIncludeFilePaths") or custom.get("VirtualIncludeFilePaths"):
        raise ValueError("FIND_QUAT_INCLUDE_CHANGED")
    for i, name in ((1, "From"), (2, "To")):
        if 'VarData=(0,0,128,63,0,0,0,0,0,0,0,0),Name="' + name + '"' not in properties(nodes[i])["Input"]:
            raise ValueError("FIND_QUAT_INPUT_CHANGED")
    for i, upstream in ((4, "2:0"), (5, "1:0")):
        props = properties(nodes[i])
        if (props.get("FunctionScript") != "/Script/Niagara.NiagaraScript'/Niagara/Functions/DirectionAndLengthSafe.DirectionAndLengthSafe'" or
                props.get("SelectedScriptVersion") != "25933E6F43129927B4A40B91DF6E2B1E"):
            raise ValueError("FIND_QUAT_DIRECTION_VERSION_CHANGED")
        pin(nodes, i, "V", [upstream])
        pin(nodes, i, "Fallback", [], "1.000000,0.000,0.000000")
        pin(nodes, i, "Threshold", [], "0.000010")
        pin(nodes, i, "Fallback Length", [], "1.000000")
    pin(nodes, 3, "From", ["5:4"])
    pin(nodes, 3, "To", ["4:4"])
    pin(nodes, 0, "NewOutput", ["3:2"])


def find_quaternion_reference(a, b):
    """Analysis fixture for the inline body; graph normalization is a separate child."""
    norm = math.sqrt(sum(v*v for v in a) * sum(v*v for v in b))
    w = norm + sum(x*y for x, y in zip(a, b))
    result = [-a[2], 0., a[0], 0.] if abs(a[0]) > abs(a[1]) else [0., -a[2], a[1], 0.]
    if w >= 1e-6 * norm:
        result = [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0], w]
    if norm < 1e-6:
        return [0., 0., 0., 1.]
    length = math.sqrt(sum(v*v for v in result))
    return [v/length for v in result]


def verify_source(source_dir):
    for name, (relative, expected) in SOURCE.items():
        if sha_file(source_dir / relative) != expected:
            raise ValueError("EASY_VECTOR_UE_SOURCE_CHANGED:" + name)
    ops = (source_dir / SOURCE["NiagaraEditorCommon.cpp"][0]).read_text()
    translator = (source_dir / SOURCE["NiagaraHlslTranslator.cpp"][0]).read_text()
    get = (source_dir / SOURCE["NiagaraNodeParameterMapGet.cpp"][0]).read_text()
    switch = (source_dir / SOURCE["NiagaraNodeStaticSwitch.cpp"][0]).read_text()
    if_node = (source_dir / SOURCE["NiagaraNodeIf.cpp"][0]).read_text()
    native = (source_dir / SOURCE["NiagaraFunctionLibrary.cpp"][0]).read_text()
    additional_rules = {
        "NiagaraNodeUsageSelector.cpp": ('Translator->GetCurrentUsage()', 'UNiagaraScript::ConvertUsageToGroup(CurrentUsage, UsageGroup)', 'Translator->CompilePin(InputPins[VarIdx + i])'),
        "NiagaraScript.cpp": ('IsParticleScript(InUsage) || IsStandaloneScript(InUsage)', 'OutGroup = ENiagaraScriptGroup::Particle;', 'OutGroup = ENiagaraScriptGroup::Emitter;', 'OutGroup = ENiagaraScriptGroup::System;'),
        "EdGraphSchema_Niagara.cpp": ('Pin->DefaultValue.IsEmpty() == false', 'if (bNeedsValue && bHasValue == false)', 'FNiagaraEditorUtilities::ResetVariableToDefaultValue(Var);'),
        "NiagaraEditorUtilities.cpp": ('TypeEditorUtilities->CanProvideDefaultValue()', 'ScriptStruct->InitializeDefaultValue(Variable.GetData());'),
        "INiagaraEditorTypeUtilities.h": ('virtual bool CanProvideDefaultValue() const override { return false; }',),
        "NiagaraIntegerTypeEditorUtilities.h": ('class FNiagaraEditorIntegerTypeUtilities : public FNiagaraEditorTypeUtilities',),
        "NiagaraEditorModule.cpp": ('RegisterTypeUtilities(FNiagaraTypeDefinition::GetIntDef(), MakeShareable(new FNiagaraEditorIntegerTypeUtilities()));',),
        "NiagaraTypes.h": ('struct FNiagaraInt32', 'int32 Value = 0;'),
    }
    for name, needles in additional_rules.items():
        body = (source_dir / SOURCE[name][0]).read_text()
        if any(needle not in body for needle in needles):
            raise ValueError("RANDOM_INFO_SOURCE_RULE_CHANGED:" + name)
    required = (
        (ops, 'Op->BuildName(TEXT("Dot"), CategoryName);'),
        (ops, 'Op->BuildName(TEXT("RSqrt"), CategoryName);'),
        (ops, 'Op->BuildName(TEXT("CmpLT"), CategoryName);'),
        (ops, 'Op->BuildName(TEXT("Length"), CategoryName);'),
        (ops, 'Op->BuildName(TEXT("Rcp"), CategoryName);'),
        (ops, 'Op->BuildName(TEXT("Sine"), CategoryName);'),
        (ops, 'Op->BuildName(TEXT("Cosine"), CategoryName);'),
        (ops, 'TEXT("sin({0}*(TWO_PI/{1}))")'),
        (ops, 'TEXT("cos({0}*(TWO_PI/{1}))")'),
        (ops, 'TEXT("cross({0},{1})")'),
        (ops, 'TEXT("sin({0})")'), (ops, 'TEXT("cos({0})")'),
        (ops, 'TEXT("acos({0})")'), (ops, 'TEXT("(180.0f/PI)*acos({0})")'),
        (ops, 'TEXT("{0} * {1}")'),
        (ops, 'TEXT("{0} / {1}")'),
        (ops, 'TEXT("{0} || {1}")'),
        (ops, 'TEXT("NiagaraAll({0} == {1})")'),
        (ops, 'TEXT("ExecIndex()")'),
        (translator, 'FunctionBody.Body = InCustomHlsl;'),
        (translator, 'OutCustomHlsl = CustomFunctionHlsl->GetCustomHlsl();'),
        (native, 'OutFunc = FVMExternalFunction::CreateStatic(FVectorKernelFastMatrixToQuaternion::Exec);'),
        (native, 'VectorVMOpsHLSL.Emplace(FVectorKernelFastMatrixToQuaternion::GetFunctionHLSL());'),
        (native, 'Mat.M[j >> 2][j & 3] = InMatrix[j].GetAndAdvance();'),
        (native, '!bIgnoreConsoleVariable && (GAllowFastPathFunctionLibrary == 0)'),
        (native, 'const int32 i = VectorVMOps.IndexOfByKey(FunctionSignature);'),
        (if_node, 'LoadGuid(ConditionPinGuid, ConditionPinName.ToString(), EGPD_Input);'),
        (switch, 'VarIndexOut = Value ? 0 : InputPinCount / 2;'),
        (switch, 'OptionValues = { 1, 0 };'),
        (switch, 'Enum->GetDisplayNameTextByValue(Case)'),
        (switch, 'VarIndexOut = Value * (InputPinCount / MaxValue);'),
        (ops, 'TEXT("(PI/180.0f)*({0})")'), (ops, 'TEXT("(180.0f/PI)*({0})")'),
        (ops, 'TEXT("abs({0})")'), (ops, 'TEXT("NiagaraAll({0} > {1})")'),
        (ops, 'TEXT("{0} && {1}")'),
        (if_node, 'Translator->If(this, OutputVars, Condition, PathTrue, PathFalse, Outputs);'),
        (translator, 'BranchChunk.AddSourceChunk(PathA[i]);'),
        (translator, 'BranchChunk.AddSourceChunk(PathB[i]);'),
        (translator, 'void FHlslNiagaraTranslator::Select('),
        (translator, 'void FHlslNiagaraTranslator::Convert('),
        (translator, 'void FHlslNiagaraTranslator::ParameterMapSet('),
        (get, 'GetDefaultPin(UEdGraphPin* OutputPin)'),
    )
    if any(needle not in source for source, needle in required):
        raise ValueError("EASY_VECTOR_UE_RULE_CHANGED")


def direction_contract(has_unused_input):
    return {
        "inputs": ("V and Fallback vectors" if has_unused_input else
                   "Vector and Fallback Vector vectors") +
                  ", Threshold scalar from caller; V denotes the first vector below",
        "defaults_overrides": "Graph carries typed input defaults; caller may override; " +
                              ("serialized Fallback Length input is unused by output graph"
                               if has_unused_input else "no separate Fallback Length input"),
        "branch": "dot(V,V) < Threshold*Threshold selects fallback, equality selects normalized path",
        "ordering": "Compute dot(V,V), Threshold squared, RSqrt(dot); if below: Direction=Fallback, Length=length(Fallback); otherwise Direction=V*RSqrt(dot), Length=Rcp(RSqrt(dot)); Below Threshold is compare result",
        "time": "Pure function, caller stage supplies invocation; no independent clock",
        "units": "V and Threshold use caller-provided compatible vector magnitude units",
        "space": "No transform; V/Fallback coordinate space belongs to caller",
        "rng": "NOT_APPLICABLE: no RNG",
        "state": "No persistent state",
        "outputs": "Direction vector, Length scalar, Below Threshold bool",
        "side_effects": "No parameter-map write, spawn or event",
        "resource_binding": "NOT_APPLICABLE: no external DI/resource",
        "typed_external_inputs": "No hidden epsilon; when Threshold=0 and V=0 the false branch has undefined RSqrt(0), not silently repaired",
    }


def vector_contract():
    return {
        "inputs": "Module.Value scalar read from caller parameter map",
        "defaults_overrides": "Unbound Module.Value falls back to exported 1; map value may override",
        "branch": "MapGet value-or-default, no other branch",
        "ordering": "Broadcast Module.Value to X, Y and Z of Vec3",
        "time": "Pure conversion at caller invocation",
        "units": "All three components retain scalar input units",
        "space": "No space conversion",
        "rng": "NOT_APPLICABLE: no RNG",
        "state": "No persistent state",
        "outputs": "Vec3=(value,value,value)",
        "side_effects": "No parameter-map write, spawn or event",
        "resource_binding": "NOT_APPLICABLE: no external DI/resource",
        "typed_external_inputs": "Caller supplies Module.Value when present; exact convert mapping checked",
    }


def camera_contract():
    return {
        "inputs": "Module.Camera Offset Amount from caller parameter map",
        "defaults_overrides": "Unbound Camera Offset Amount falls back to exported 0",
        "branch": "MapGet value-or-default, no other branch",
        "ordering": "overwrite Particles.CameraOffset with Camera Offset Amount; do not add to prior value",
        "time": "Writes in caller's update stage; no own timer",
        "units": "Numeric camera-offset amount; renderer interpretation is separate",
        "space": "No position transform in this graph",
        "rng": "NOT_APPLICABLE: no RNG",
        "state": "Current particle parameter-map value overwritten, no independent persistent state",
        "outputs": "Particles.CameraOffset",
        "side_effects": "One parameter-map write; no spawn or event",
        "resource_binding": "NOT_APPLICABLE: no external DI/resource inside module",
        "typed_external_inputs": "Caller map supplies amount when present; downstream sprite renderer camera-offset binding separate",
    }


def polar_contract():
    return {
        "inputs": "Theta normalized phase, Radius scalar, Period scalar from caller",
        "defaults_overrides": "Source input defaults are serialized; caller may override; Period zero is not given a synthetic fallback",
        "branch": "No branch: periodic Sine/Cosine operations use the supplied Period",
        "ordering": "c=cos(Theta*(TWO_PI/Period)), s=sin(Theta*(TWO_PI/Period)); X=Radius*c, Y=Radius*s, XY=(X,Y); dX=-s, dY=c, dXdY=(-s,c) without Radius or angle-scale multiplication",
        "time": "Pure function; caller supplies Theta per invocation",
        "units": "Theta and Period must be compatible phase units; Radius units pass to X/Y",
        "space": "Two-dimensional result; caller owns spatial frame",
        "rng": "NOT_APPLICABLE: no RNG",
        "state": "No persistent state",
        "outputs": "XY, X, Y, dXdY, dX, dY",
        "side_effects": "No parameter-map write, spawn or event",
        "resource_binding": "NOT_APPLICABLE: no DI/resource",
        "typed_external_inputs": "No hidden time or radius factor on dX/dY outputs; downstream meaning is caller-owned",
    }


def rotate_contract():
    return {
        "inputs": "Vector2D=(x,y), NormalizedAngle scalar from caller",
        "defaults_overrides": "Both Sine/Cosine Period pins are unconnected with exported default 1.0",
        "branch": "No branch or angle-unit switch",
        "ordering": "For normalized full-turn angle a, c=cos(a*TWO_PI), s=sin(a*TWO_PI); output=(x*c-y*s, x*s+y*c)",
        "time": "Pure function; caller supplies angle per invocation",
        "units": "NormalizedAngle is turns (period 1), not radians/degrees",
        "space": "Rotation in caller-provided 2D frame",
        "rng": "NOT_APPLICABLE: no RNG",
        "state": "No persistent state",
        "outputs": "Rotated Vector2D",
        "side_effects": "No parameter-map write, spawn or event",
        "resource_binding": "NOT_APPLICABLE: no DI/resource",
        "typed_external_inputs": "Caller supplies vector and normalized angle; no hidden handedness correction",
    }


def select_v4_contract():
    return {
        "inputs": "Float4=(X,Y,Z,W) and caller Target Channel selector",
        "defaults_overrides": "Caller may override Float4 and Target Channel; source graph carries typed input defaults",
        "branch": "Target Channel selects corresponding X, Y, Z or W float branch; no interpolation",
        "ordering": "Convert Float4 into four scalar Values, then Select returns selected component",
        "time": "Pure function at caller invocation; no own clock",
        "units": "Output preserves units of selected Float4 component",
        "space": "No coordinate transform",
        "rng": "NOT_APPLICABLE: no RNG",
        "state": "No persistent state",
        "outputs": "One NiagaraFloat component",
        "side_effects": "No parameter-map write, spawn or event",
        "resource_binding": "NOT_APPLICABLE: no DI/resource",
        "typed_external_inputs": "Target Channel enum numeric mapping is caller/UE enum owned; graph branch labels X/Y/Z/W verified",
    }


def quat_vector_contract():
    return {
        "inputs": "Vector v and Quaternion q=(u.x,u.y,u.z,w) from caller",
        "defaults_overrides": "Two output-connected scalar Mul pins have explicit default 2; an alternative cross-product branch is authored but unused by final output; no normalization default",
        "branch": "No runtime branch; only output-connected 16-node chain contributes",
        "ordering": "Convert q to u=xyz,w; result=2*dot(u,v)*u + (w*w-dot(u,u))*v + 2*w*cross(u,v); graph output is node11, not unused alternative node18",
        "time": "Pure graph function at caller invocation",
        "units": "Output retains v units when q is a unit quaternion; non-unit q is not repaired",
        "space": "u and v are in caller-provided common vector frame; no explicit space conversion",
        "rng": "NOT_APPLICABLE: no RNG",
        "state": "No persistent state",
        "outputs": "Vector3 result from output-connected algebraic chain",
        "side_effects": "No parameter-map write, spawn or event",
        "resource_binding": "NOT_APPLICABLE: no DI/resource",
        "typed_external_inputs": "Caller owns q normalization and vector frame; do not substitute textbook inverse-quaternion path",
    }


def pure_contract(inputs, defaults, branch, equation, units, outputs):
    return {
        "inputs": inputs, "defaults_overrides": defaults, "branch": branch,
        "ordering": equation, "time": "Pure function at caller invocation; no own clock",
        "units": units, "space": "Caller owns coordinate frame; no hidden transform",
        "rng": "NOT_APPLICABLE: no RNG", "state": "No persistent state",
        "outputs": outputs, "side_effects": "No parameter-map write, spawn or event",
        "resource_binding": "NOT_APPLICABLE: no DI/resource",
        "typed_external_inputs": "Inputs and switches retain their source types; caller supplies values/overrides",
    }


def spherical_contract():
    return pure_contract(
        "Azimuthal Angle A and Polar Angle P; static bools Use Radians As Input and Use Polar Coodinate Form",
        "Angles have serialized zero defaults; four periodic trig Period pins explicitly default1.0; caller owns static bool selection",
        "Radians switch true uses sin/cos(A,P) directly; false uses sin/cos(A*TWO_PI,P*TWO_PI). Both coordinate-form branches certified",
        "Let ca=cos(A),sa=sin(A),cp=cos(P),sp=sin(P) after selected angle conversion. Form false: (cp*ca,cp*sa,sp); form true: (cp*sa,sp*sa,ca). Vector and X/Y/Z outputs all use the selected form",
        "Angle input is radians when switch true, otherwise full turns; output has unit radius with no radius input",
        "Vector3 and its X/Y/Z components")


def angle_contract():
    return pure_contract(
        "Normalized Vector A and Normalized Vector B",
        "Serialized input vectors are zero; caller must supply normalized vectors; no normalization or clamp is inserted",
        "No branch", "d=dot(A,B); radians=acos(d); degrees=(180/PI)*acos(d)",
        "Input vectors dimensionless; outputs explicitly radians/degrees; acos outside [-1,1] is not repaired",
        "Angle in Degrees and Angle in Radians")


def longest_contract():
    return pure_contract(
        "Vector V", "Serialized Vector default (0,0,0); three false masks default (1,1,1)",
        "Strict abs(X)>abs(Y) AND abs(X)>abs(Z) selects X mask; analogous strict tests for Y and Z. If maximal absolute components tie, no mask wins and original V passes through",
        "a=abs(V); multiply three masks (unique-largest axis basis if true, (1,1,1) if false); output=V*combined_mask; signed winning component is retained",
        "Vector units pass through; no normalization", "Result Vector3")


def angle_units_contract():
    return pure_contract(
        "Angle float; static Angle Input and Angle Output typed ENiagara_AngleInput selectors",
        "Angle default0; case labels come from saved enum display map and UEnum GetDisplayNameTextByValue, not guessed pin ordinals; caller supplies selectors",
        "All nine named Degrees/Normalized Angle (0-1)/Radians input/output pairs; equal input/output units return Angle unchanged",
        "Degrees→turns=A/360; Degrees→radians=(PI/180)*A; turns→Degrees=A*360; turns→radians=(PI/180)*(A*360); radians→Degrees=(180/PI)*A; radians→turns=((180/PI)*A)/360. Source operation order retained; no wrapping/clamping",
        "Degree, full-turn or radian units selected explicitly", "ConvertedAngle float")


SMALL_CONTRACTS = {
    MUL_VECTOR: ("Module.A vec3 and Module.B vec3", "Both default (1,1,1)",
                 "result=(A.x*B.x,A.y*B.y,A.z*B.z), not dot product", "Product units", "Result vec3"),
    MAKE_VEC2: ("Module.X float and Module.Y float", "Both default0",
                "Vec2=(X,Y)", "Component units pass through", "Vec2"),
    COLOR_VEC3: ("Module.Color LinearColor", "Default RGBA=(1,1,1,1)",
                 "Vector=(Color.R,Color.G,Color.B); A is discarded; no gamma conversion",
                 "Linear color components pass through", "Vector3"),
    BROADCAST_VEC2: ("Module.Value float", "Default1", "Vec2=(Value,Value)",
                     "Scalar units pass through", "Vec2"),
}


def build_proof(data, graphs, source_dir):
    data = derive(data)
    if data["stage2_native_source_batch"]["ue_commit"] != \
            "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b":
        raise ValueError("EASY_VECTOR_UE_COMMIT_CHANGED")
    if set(graphs) != set(GRAPHS):
        raise ValueError("EASY_VECTOR_GRAPH_SET_CHANGED")
    verify_source(source_dir)
    if data["stage2_selection_batch"]["source_commit"] != "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b" or \
            data["stage2_selection_batch"]["enum_display_maps"].get(ANGLE_ENUM) != {
                "NewEnumerator0": "Degrees", "NewEnumerator1": "Normalized Angle (0-1)",
                "NewEnumerator2": "Radians"}:
        raise ValueError("EASY_VECTOR_ANGLE_ENUM_BINDING_CHANGED")
    # Archive/cache insertion order is not dependency order. Publish the shared
    # child before its parent consistently on cold and warm cache paths.
    v2_base = None
    v2_integer = None
    for item in GRAPHS:
        graph = graphs[item]
        verify_graph(item, graph)
        if item == DISTANCE_OLD or (item in LOCATION_KEYS and VERSION not in
                data["stage2_active_dependency_worklist"]["items"][item]["control"]["version_proofs"]):
            # This graph is a comparison fixture exported by the current Editor,
            # but the ledger only requests its original UE5.0 behavior. Do not
            # promote that source boundary using UE5.1.1 implementation evidence.
            continue
        if item == INITIAL_FORCES:
            if data["stage2_active_dependency_worklist"]["items"][item]["control"]["outgoing_graph_edges"]:
                raise ValueError("INITIAL_FORCES_NEW_DEPENDENCY")
            contract = initial_forces_contract(data,graph,source_dir)
        elif item in TRANSFORM_KEYS:
            if item != TRANSFORM_BASE:
                items = data["stage2_active_dependency_worklist"]["items"]
                child = items[TRANSFORM_BASE]["control"]
                if (items[item]["control"]["outgoing_graph_edges"] != [child["id"]] or
                        child["version_proofs"][VERSION]["ue_rule"] != "PROVEN"):
                    raise ValueError("TRANSFORM_BASE_JOIN_NOT_PROVEN")
            contract = transform_contract(item, data, graph, source_dir)
        elif item in LOCATION_KEYS:
            dependencies = ({SIM_POSITION: (TRANSFORM_VECTOR_OLD,),
                             SYSTEM_LOCATION: (TRANSFORM_VECTOR,SIM_POSITION)}).get(item, ())
            items = data["stage2_active_dependency_worklist"]["items"]
            expected_children = [items[key]["control"]["id"] for key in dependencies]
            if (sorted(items[item]["control"]["outgoing_graph_edges"]) != sorted(expected_children) or
                    any(items[key]["control"]["version_proofs"][VERSION]["ue_rule"] != "PROVEN" for key in dependencies)):
                raise ValueError("LOCATION_CHILD_JOIN_NOT_PROVEN")
            contract = location_contract(item, data, graph)
        elif item == SCALE_SPRITE:
            contract = sprite_scale_contract(data, graph, source_dir)
        elif item == BOOL_TIMER:
            contract = bool_timer_contract(source_dir)
        elif item in V2_RANDOM_KEYS:
            maps = data["stage2_selection_batch"]["enum_display_maps"]
            if maps.get("/Niagara/Enums/ENiagaraRandomnessEvaluation.ENiagaraRandomnessEvaluation") != {
                    "NewEnumerator0": "Spawn Only", "NewEnumerator1": "Every Frame"}:
                raise ValueError("V2_RANDOM_FLOAT_EVALUATION_ENUM_CHANGED")
            if maps.get(RANDOM_ENUM) != {"NewEnumerator0":"Simulation Defaults", "NewEnumerator1":"Determinisitic", "NewEnumerator2":"Non-Deterministic"}:
                raise ValueError("V2_RANDOM_FLOAT_MODE_ENUM_CHANGED")
            if v2_base is None:
                v2_base = v2_random_float_contract(source_dir)
            items = data["stage2_active_dependency_worklist"]["items"]
            if item == V2_RANDOM_BOOL:
                child = items[V2_RANDOM_INTEGER]["control"]
                if (items[item]["control"]["outgoing_graph_edges"] != [child["id"]] or
                        child["version_proofs"][VERSION]["ue_rule"] != "PROVEN" or v2_integer is None):
                    raise ValueError("V2_RANDOM_BOOL_CHILD_JOIN_NOT_PROVEN")
                contract = v2_bool_contract(v2_integer, source_dir)
            else:
                if items[item]["control"]["outgoing_graph_edges"]:
                    raise ValueError("V2_RANDOM_FLOAT_NEW_DEPENDENCY")
                contract = dict(v2_base) if item == V2_RANDOM_FLOAT else v2_range_contract(item, v2_base, source_dir)
                if item == V2_RANDOM_INTEGER:
                    v2_integer = contract
        elif item in (DIRECTION_14, DIRECTION_13):
            contract = direction_contract(item == DIRECTION_14)
        elif item == VECTOR:
            contract = vector_contract()
        elif item == CAMERA:
            contract = camera_contract()
        elif item == POLAR:
            contract = polar_contract()
        elif item == ROTATE:
            contract = rotate_contract()
        elif item == SELECT_V4:
            contract = select_v4_contract()
        elif item == QUAT_VECTOR:
            contract = quat_vector_contract()
        elif item == SPHERICAL:
            contract = spherical_contract()
        elif item == ANGLE:
            contract = angle_contract()
        elif item == LONGEST:
            contract = longest_contract()
        elif item == BASIS_QUAT:
            contract = basis_quaternion_contract()
            child = data["stage2_active_dependency_worklist"]["items"][MATRIX_QUAT]
            if data["stage2_active_dependency_worklist"]["items"][BASIS_QUAT]["control"]["outgoing_graph_edges"] != [child["control"]["id"]]:
                raise ValueError("BASIS_MATRIX_DEPENDENCY_JOIN_CHANGED")
        elif item == RANDOM_INFO:
            if data["stage2_selection_batch"]["enum_display_maps"].get(RANDOM_ENUM) != {
                    "NewEnumerator0":"Simulation Defaults", "NewEnumerator1":"Determinisitic", "NewEnumerator2":"Non-Deterministic"}:
                raise ValueError("RANDOM_INFO_ENUM_CHANGED")
            contract = pure_contract(
                "Current compiler UsageGroup; Particles.UniqueID, Engine.System.TickCount, Emitter.RandomSeed/Determinism; caller Seed, OverrideSeed, Fixed Override Seed, RandomnessMode enum",
                "Seed defaults -1, OverrideSeed=false, Fixed Override Seed=false, mode=Simulation Defaults. Unlinked empty int pins are zero through schema reset, registered integer utility inherited CanProvideDefaultValue=false, FNiagaraInt32.Value=0",
                "Particle selects UniqueID and emitter seed/determinism; Emitter selects zero ID and emitter seed/determinism; System selects zero ID/seed and Determinism=true. Standalone scripts compile in Particle group. Invalid usage group raises compiler error",
                "base=OverrideSeed?Seed:usage-selected emitterSeed; fixed selects (base,0,0), otherwise (usage-selected UniqueID,TickCount,base). use=(mode==SimulationDefaults && usageDeterminism) || mode==Determinisitic. Output use?selectedTriple:(-1,-1,-1), plus use bool; preserve Seed1/2/3 field packing",
                "Integer seed triple, caller coordinate-independent metadata; not a random sample",
                "RandomInfo.Seed1/Seed2/Seed3 and Use Deterministic Randoms. RNG generator/hash/counter advancement is downstream and NOT certified by this graph")
            contract.update(rng="This graph chooses seed metadata and deterministic flag only; downstream random draws and CPU/GPU sequence remain separate dependencies", typed_external_inputs="Exact actual stage usage, UniqueID producer, system tick/seed inputs and caller overrides; no fabricated execution context or seeded values")
        elif item == RANDOM_RANGE:
            verify_rng_source(source_dir)
            items = data["stage2_active_dependency_worklist"]["items"]
            child = items[RANDOM_INFO]
            if items[item]["control"]["outgoing_graph_edges"] != [child["control"]["id"]]:
                raise ValueError("RANDOM_RANGE_CHILD_JOIN_CHANGED")
            if child["control"]["version_proofs"][VERSION]["ue_rule"] != "PROVEN":
                raise ValueError("RANDOM_RANGE_CHILD_NOT_PROVEN")
            contract = random_range_contract()
        elif item in (DRAG_VELOCITY, REMAP_RANGE):
            verify_arithmetic_source(source_dir)
            if data["stage2_active_dependency_worklist"]["items"][item]["control"]["outgoing_graph_edges"]:
                raise ValueError("ARITHMETIC_NEW_DEPENDENCY")
            contract = arithmetic_contract(item)
        elif item == SATURATE:
            contract = saturate_contract(source_dir)
            items = data["stage2_active_dependency_worklist"]["items"]
            child = items[SATURATE_INLINE]
            if (items[item]["control"]["outgoing_graph_edges"] != [child["control"]["id"]] or
                child["source_graph_sha256"] != GRAPHS[item][0] or child["code_sha256"] != SATURATE_CODE_SHA):
                raise ValueError("SATURATE_INLINE_JOIN_CHANGED")
            publish_version_proof(data, SATURATE_INLINE, VERSION, contract,
                ["UE_EDITOR_GRAPH:" + GRAPHS[item][0], "CUSTOM_HLSL_SHA256:" + SATURATE_CODE_SHA],
                ["tools/ue_asset_tool/tests/test_ue_stage2_easy_vector_contract.py:saturate"],
                "ue_stage2_easy_vector_contract_v1")
        elif item in (DISTANCE_OLD, DISTANCE_CURRENT, FALLOFF_CURRENT):
            verify_arithmetic_source(source_dir)
            items = data["stage2_active_dependency_worklist"]["items"]
            dependencies = {
                DISTANCE_OLD: (DIRECTION_14,),
                DISTANCE_CURRENT: (DIRECTION_13, SATURATE),
                FALLOFF_CURRENT: (DISTANCE_CURRENT, SATURATE),
            }[item]
            expected = {items[key]["control"]["id"] for key in dependencies}
            if set(items[item]["control"]["outgoing_graph_edges"]) != expected:
                raise ValueError("DISTANCE_CHILD_JOIN_CHANGED")
            for key in dependencies:
                if items[key]["control"]["version_proofs"][VERSION]["ue_rule"] != "PROVEN":
                    raise ValueError("DISTANCE_CHILD_NOT_PROVEN:" + key)
            contract = distance_contract(item)
        elif item == APPLY_ROTATION:
            contract = pure_contract(
                "Rotational Velocity Vector float3, DeltaTime float, Existing Orientation Quat, caller static bool Normalize Rotations",
                "Velocity and DeltaTime default zero; both Existing Orientation inputs identity; Direction v14 Fallback=(0,0,0), Threshold=0.000010; AxisAngle Normalize Axis=true",
                "Normalize Rotations true multiplies velocity*dt by TWO_PI, false keeps velocity*dt. Below Threshold from selected Direction v14 selects unchanged existing orientation",
                "velocity*dt -> optional TWO_PI -> DirectionAndLengthSafe v14 -> pack Direction.xyz and Length.w -> AxisAngleToQuaternion -> MultiplyQuaternion(A=delta,B=existing); If below threshold returns existing, else product. No assumed lazy evaluation of unselected branch",
                "True interprets velocity as turns/time, false radians/time; DeltaTime in matching time units; caller vector space preserved",
                "New Orientation Quat only; no persistent write or invented normalization of final product")
            contract.update(typed_external_inputs="Actual caller velocity/dt/orientation/static-switch binding and selected child versions; source contract is not a SOLUM runtime receipt")
            items = data["stage2_active_dependency_worklist"]["items"]
            expected = {items[k]["control"]["id"] for k in (DIRECTION_14, AXIS_QUAT, MUL_QUAT)}
            if set(items[item]["control"]["outgoing_graph_edges"]) != expected:
                raise ValueError("APPLY_ROTATION_DEPENDENCY_JOIN_CHANGED")
        elif item == FIND_QUAT:
            contract = pure_contract(
                "From and To float3 caller vectors; inline child receives DirectionAndLengthSafe v14 outputs",
                "Both exposed vectors default +X; both normalization calls override Fallback=+X, Threshold=0.000010, unused Fallback Length=1",
                "Inline: choose FallbackX when abs(From.x)>abs(From.y), else FallbackY; replace with cross/W when W>=1e-6*NormAB; NormAB<1e-6 gives identity, otherwise normalize quaternion",
                "Normalize caller vectors via exact selected DirectionAndLengthSafe v14 first. NormAB=sqrt(dot(From,From)*dot(To,To)); W=NormAB+dot(From,To). Valid=(cross(From,To),W); FallbackX=(-From.z,0,From.x,0); FallbackY=(0,-From.z,From.y,0). Preserve threshold ordering and signs",
                "Caller coordinate space, dimensionless normalized quaternion xyzw",
                "NewOutput quaternion; no generic native FindBetween replacement based only on the code comment")
            contract.update(typed_external_inputs="Caller vectors and selected CPU/GPU precision/intrinsic behavior; source proof does not establish SOLUM invocation or interpolation sign policy")
            items = data["stage2_active_dependency_worklist"]["items"]
            inline = items[FIND_INLINE]
            if inline["code_sha256"] != FIND_CODE_SHA or inline["source_graph_sha256"] != GRAPHS[FIND_QUAT][0]:
                raise ValueError("FIND_INLINE_SOURCE_JOIN_CHANGED")
            if set(items[FIND_QUAT]["control"]["outgoing_graph_edges"]) != {items[DIRECTION_14]["control"]["id"], inline["control"]["id"]}:
                raise ValueError("FIND_INLINE_DEPENDENCY_JOIN_CHANGED")
            publish_version_proof(data, FIND_INLINE, VERSION, contract,
                ["UE_EDITOR_GRAPH:" + GRAPHS[FIND_QUAT][0], "CUSTOM_HLSL_SHA256:" + FIND_CODE_SHA,
                 "UE5.1.1:NiagaraHlslTranslator.cpp:source_sha256=" + SOURCE["NiagaraHlslTranslator.cpp"][1]],
                ["tools/ue_asset_tool/tests/test_ue_stage2_easy_vector_contract.py:find_quaternion"],
                "ue_stage2_easy_vector_contract_v1")
        elif item == MATRIX_QUAT:
            contract = matrix_quaternion_contract()
            child = data["stage2_active_dependency_worklist"]["items"][MATRIX_SIGNATURE]
            if data["stage2_active_dependency_worklist"]["items"][MATRIX_QUAT]["control"]["outgoing_graph_edges"] != [child["control"]["id"]]:
                raise ValueError("MATRIX_NATIVE_DEPENDENCY_JOIN_CHANGED")
            publish_version_proof(data, MATRIX_SIGNATURE, VERSION, contract,
                ["UE_EDITOR_GRAPH:" + GRAPHS[MATRIX_QUAT][0], "UE5.1.1:NiagaraFunctionLibrary.cpp:source_sha256=" + SOURCE["NiagaraFunctionLibrary.cpp"][1]],
                ["tools/ue_asset_tool/tests/test_ue_stage2_easy_vector_contract.py:matrix_quaternion"],
                "ue_stage2_easy_vector_contract_v1")
        elif item == XYZ_QUAT:
            contract = xyz_quaternion_contract()
            inline = data["stage2_active_dependency_worklist"]["items"][XYZ_INLINE]
            if inline["code_sha256"] != XYZ_CODE_SHA or inline["source_graph_sha256"] != GRAPHS[XYZ_QUAT][0]:
                raise ValueError("XYZ_INLINE_SOURCE_JOIN_CHANGED")
            if data["stage2_active_dependency_worklist"]["items"][XYZ_QUAT]["control"]["outgoing_graph_edges"] != [inline["control"]["id"]]:
                raise ValueError("XYZ_INLINE_DEPENDENCY_JOIN_CHANGED")
            publish_version_proof(data, XYZ_INLINE, VERSION, contract,
                ["UE_EDITOR_GRAPH:" + GRAPHS[XYZ_QUAT][0], "CUSTOM_HLSL_SHA256:" + XYZ_CODE_SHA,
                 "UE5.1.1:NiagaraHlslTranslator.cpp:source_sha256=" + SOURCE["NiagaraHlslTranslator.cpp"][1]],
                ["tools/ue_asset_tool/tests/test_ue_stage2_easy_vector_contract.py:xyz_quaternion"],
                "ue_stage2_easy_vector_contract_v1")
        elif item == NORMALIZED_EXEC:
            contract = pure_contract(
                "Current invocation ExecIndex() int32, caller Engine Execution Count int32 N, caller bool IncludesOne",
                "Serialized N bytes=0 and IncludesOne=true; exposed required caller inputs may override. Do not substitute current live particle population",
                "IncludesOne true selects N-1, false selects N; source If PostLoad associates named True/False pins with persistent GUIDs",
                "Convert execution index and selected denominator int32→float; output=float(execIndex)/float(IncludesOne?N-1:N). No max/clamp/saturate inserted",
                "Execution-lane index, not stable particle ID; dimensionless float quotient",
                "Normalized Exec Index; source graph contains no zero-denominator guard. Nonfinite/backend division behavior is not guessed as a finite replacement")
            contract.update(typed_external_inputs="Actual source invocation ExecIndex producer, caller count/bool, selected CPU/GPU execution context and zero-divide backend semantics remain separately required; not a stable-ID or final-position contract")
        elif item == ANGLE_UNITS:
            contract = angle_units_contract()
        else:
            inputs, defaults, equation, units, outputs = SMALL_CONTRACTS[item]
            contract = pure_contract(inputs, defaults + "; caller may override", "No branch",
                                     equation, units, outputs)
        publish_version_proof(
            data, item, VERSION, contract,
            ["UE_EDITOR_GRAPH:" + GRAPHS[item][0] + ":" +
             data["stage2_active_dependency_worklist"]["items"][item]["source_graph_file"],
             "UE5.1.1:NiagaraEditorCommon.cpp:source_sha256=" +
             SOURCE["NiagaraEditorCommon.cpp"][1],
             "UE5.1.1:NiagaraHlslTranslator.cpp:source_sha256=" +
             SOURCE["NiagaraHlslTranslator.cpp"][1],
             "UE5.1.1:NiagaraNodeParameterMapGet.cpp:source_sha256=" +
             SOURCE["NiagaraNodeParameterMapGet.cpp"][1],
             "UE5.1.1:NiagaraNodeStaticSwitch.cpp:source_sha256=" +
             SOURCE["NiagaraNodeStaticSwitch.cpp"][1],
             "UE5.1.1:NiagaraNodeIf.cpp:source_sha256=" + SOURCE["NiagaraNodeIf.cpp"][1],
             "stage2_selection_batch.enum_display_maps:" + ANGLE_ENUM] +
            (["UE5.1.1:" + name + ":source_sha256=" + RNG_SOURCE[name][1]
              for name in RNG_SOURCE] if item in (RANDOM_RANGE,) + V2_RANDOM_KEYS else []) +
            (["UE5.1.1:" + name + ":source_sha256=" + CONTEXT_SOURCE[name][1]
              for name in CONTEXT_SOURCE] if item in (SATURATE,) + V2_RANDOM_KEYS else []) +
            (["CUSTOM_HLSL_SHA256:" + SATURATE_CODE_SHA] if item == SATURATE else []) +
            (["UE5.1.1:" + name + ":source_sha256=" + ARITHMETIC_SOURCE[name][1]
              for name in ARITHMETIC_SOURCE] +
             ["UE5.1.1:" + name + ":source_sha256=" + SOURCE[name][1]
              for name in ("EdGraphSchema_Niagara.cpp", "NiagaraEditorUtilities.cpp", "INiagaraEditorTypeUtilities.h", "NiagaraEditorModule.cpp", "NiagaraTypes.h")]
             if item in (DRAG_VELOCITY, REMAP_RANGE, SATURATE, DISTANCE_OLD, DISTANCE_CURRENT, FALLOFF_CURRENT, SCALE_SPRITE, BOOL_TIMER, INITIAL_FORCES) + TRANSFORM_KEYS else []) +
            (["CURRENT_PIN_MAP_SHA256:" + contract["pin_map_sha256"],
              "SUPPLEMENT_ARCHIVE_SHA256:" + data["stage2_editor_supplement"]["archive_sha256"]]
             if "pin_map_sha256" in contract else []) +
            (["UE5.1.1:" + name + ":source_sha256=" + MATRIX_DEFAULT_SOURCE[name][1]
              for name in MATRIX_DEFAULT_SOURCE] if item == TRANSFORM_VECTOR else []) +
            (["UE5.1.1:" + name + ":source_sha256=" + SOURCE[name][1]
              for name in ("NiagaraNodeUsageSelector.cpp", "NiagaraScript.cpp", "EdGraphSchema_Niagara.cpp", "NiagaraEditorUtilities.cpp", "INiagaraEditorTypeUtilities.h", "NiagaraIntegerTypeEditorUtilities.h", "NiagaraEditorModule.cpp", "NiagaraTypes.h")] +
             ["stage2_selection_batch.enum_display_maps:" + RANDOM_ENUM] if item in (RANDOM_INFO,) + V2_RANDOM_KEYS else []),
            ["ue_stage2_easy_vector_contract.py:source_graph_and_negative_mutations"],
            "ue_stage2_easy_vector_contract_v1")
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--ue-source", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = json.loads(original)
    updated = build_proof(data, load_graphs(data, args.archive), args.ue_source)
    if args.write:
        write_atomic(args.requirements, original, updated)
    print_status(updated)


if __name__ == "__main__":
    main()
