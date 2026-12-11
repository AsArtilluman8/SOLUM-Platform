#!/usr/bin/env python3
"""Bounded offline tournament for FIELD_SHARED_COVERAGE_V1.

The tool uses the real shared opacity texture, all ten flower SGB templates, the exact instance
population and one captured camera.  It does not predict FPS.  It establishes a conservative
representation/value gate before any Cardinal or Filament work:

* CERTIFIED_OPACITY_BLOCKS records EMPTY/FULL/MIXED but retains SOURCE raster and therefore gets
  no performance credit by itself.
* COVERAGE_MICRO_GEOMETRY is a contour approximation and is rejected when its conservative
  screen-space texel error exceeds 0.50 px or its mip/filter contract is not exact.
* HYBRID_EXACT_EMPTY_PRUNE partitions source triangles on a UV block grid.  A block is omitted
  only when every bilinear footprint in every generated mip is certified below the exact source
  cutoff.  Every non-empty piece retains the exact SOURCE masked material.

The hybrid needs one additional interpolated deformation-weight attribute so inserted vertices
reproduce the source triangle's already-vertex-evaluated deformation instead of re-evaluating the
non-linear UV function.  Until a physical Mali probe measures setup cost, the result is an offline
upper bound, never a production or FPS claim.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import struct
import zlib


SCHEMA = "solum.field_shared_coverage_offline_tournament/v1"
THRESHOLD = 0.3333 * 255.0
QUALITY_LIMIT_PX = 0.50
MIP_ROUNDING_GUARD = 2
SOURCE_MAIN_MS = 4.457192
SOURCE_SHADOW_MS = 8.492000
SOURCE_DIRECT_MS = SOURCE_MAIN_MS + SOURCE_SHADOW_MS
SOURCE_WHOLE_MS = 104.136008


def load_json(path: pathlib.Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"json_object_required:{path}")
    return value


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def decode_png_red(path: pathlib.Path) -> tuple[int, int, list[list[int]]]:
    payload = path.read_bytes()
    if not payload.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("opacity_png_signature")
    offset = 8
    compressed = bytearray()
    width = height = bit_depth = color_type = interlace = -1
    while offset < len(payload):
        length = struct.unpack_from(">I", payload, offset)[0]
        kind = payload[offset + 4:offset + 8]
        body = payload[offset + 8:offset + 8 + length]
        if kind == b"IHDR":
            width, height, bit_depth, color_type, compression, filtering, interlace = \
                struct.unpack(">IIBBBBB", body)
            if compression != 0 or filtering != 0:
                raise ValueError("opacity_png_method")
        elif kind == b"IDAT":
            compressed.extend(body)
        elif kind == b"IEND":
            break
        offset += length + 12
    if bit_depth != 8 or color_type != 6 or interlace != 0:
        raise ValueError(
            f"opacity_png_contract:{width}x{height}:bd{bit_depth}:ct{color_type}:i{interlace}")
    raw = zlib.decompress(bytes(compressed))
    channels = 4
    stride = width * channels
    previous = bytearray(stride)
    rows: list[list[int]] = []
    cursor = 0
    for _ in range(height):
        filter_type = raw[cursor]
        cursor += 1
        scan = bytearray(raw[cursor:cursor + stride])
        cursor += stride
        for index in range(stride):
            left = scan[index - channels] if index >= channels else 0
            above = previous[index]
            upper_left = previous[index - channels] if index >= channels else 0
            if filter_type == 1:
                scan[index] = (scan[index] + left) & 0xff
            elif filter_type == 2:
                scan[index] = (scan[index] + above) & 0xff
            elif filter_type == 3:
                scan[index] = (scan[index] + ((left + above) >> 1)) & 0xff
            elif filter_type == 4:
                scan[index] = (scan[index] + paeth(left, above, upper_left)) & 0xff
            elif filter_type != 0:
                raise ValueError(f"opacity_png_filter:{filter_type}")
        rows.append([scan[index] for index in range(0, stride, channels)])
        previous = scan
    if cursor != len(raw):
        raise ValueError("opacity_png_payload_size")
    return width, height, rows


def build_mips(base: list[list[int]]) -> list[list[list[int]]]:
    result = [base]
    while len(result[-1]) > 1 or len(result[-1][0]) > 1:
        source = result[-1]
        source_height = len(source)
        source_width = len(source[0])
        target_height = max(1, source_height // 2)
        target_width = max(1, source_width // 2)
        target = []
        for y in range(target_height):
            row = []
            for x in range(target_width):
                values = [
                    source[(2 * y + dy) % source_height][(2 * x + dx) % source_width]
                    for dy in (0, 1) for dx in (0, 1)
                ]
                row.append((sum(values) + 2) // 4)
            target.append(row)
        result.append(target)
    return result


def parse_sgb(path: pathlib.Path) -> dict:
    payload = path.read_bytes()
    if len(payload) < 24 or payload[:4] != b"SGB1":
        raise ValueError(f"sgb_header:{path}")
    version, vertex_count, index_count, stride, vertex_bytes = struct.unpack_from(
        "<5I", payload, 4)
    if version != 1 or stride != 32 or index_count % 3 != 0:
        raise ValueError(f"sgb_contract:{path}")
    if vertex_bytes != vertex_count * stride \
            or len(payload) != 24 + vertex_bytes + index_count * 2:
        raise ValueError(f"sgb_size:{path}")
    base = 24
    vertices = []
    for index in range(vertex_count):
        row = struct.unpack_from("<8f", payload, base + index * stride)
        vertices.append({
            "position": row[0:3],
            "normal": row[3:6],
            "uv": row[6:8],
            "sourceDeformationWeight": max(0.0, min(1.0, row[7])) ** 2.5,
        })
    index_offset = base + vertex_bytes
    indices = struct.unpack_from("<" + "H" * index_count, payload, index_offset)
    triangles = [indices[index:index + 3] for index in range(0, index_count, 3)]
    return {
        "path": path,
        "sha256": sha256(path),
        "bytes": len(payload),
        "vertices": vertices,
        "triangles": triangles,
    }


def polygon_area(polygon: list[tuple[float, float]]) -> float:
    if len(polygon) < 3:
        return 0.0
    return abs(sum(
        polygon[index][0] * polygon[(index + 1) % len(polygon)][1]
        - polygon[(index + 1) % len(polygon)][0] * polygon[index][1]
        for index in range(len(polygon)))) * 0.5


def clip_axis(polygon, axis: int, boundary: float, keep_above: bool):
    if not polygon:
        return []
    result = []
    previous = polygon[-1]
    previous_inside = previous[axis] >= boundary if keep_above else previous[axis] <= boundary
    for current in polygon:
        current_inside = current[axis] >= boundary if keep_above else current[axis] <= boundary
        if current_inside != previous_inside:
            delta = current[axis] - previous[axis]
            if abs(delta) > 1.0e-20:
                t = (boundary - previous[axis]) / delta
                result.append((
                    previous[0] + (current[0] - previous[0]) * t,
                    previous[1] + (current[1] - previous[1]) * t,
                ))
        if current_inside:
            result.append(current)
        previous = current
        previous_inside = current_inside
    return result


def clip_rect(polygon, x0: float, y0: float, x1: float, y1: float):
    polygon = clip_axis(polygon, 0, x0, True)
    polygon = clip_axis(polygon, 0, x1, False)
    polygon = clip_axis(polygon, 1, y0, True)
    return clip_axis(polygon, 1, y1, False)


def multiply(matrix: list[float], value: tuple[float, float, float, float]):
    x, y, z, w = value
    return (
        matrix[0] * x + matrix[4] * y + matrix[8] * z + matrix[12] * w,
        matrix[1] * x + matrix[5] * y + matrix[9] * z + matrix[13] * w,
        matrix[2] * x + matrix[6] * y + matrix[10] * z + matrix[14] * w,
        matrix[3] * x + matrix[7] * y + matrix[11] * z + matrix[15] * w,
    )


def project(position, affine, view, projection, width, height):
    x, y, z = position
    world = (
        affine[0] * x + affine[1] * y + affine[2] * z + affine[3],
        affine[4] * x + affine[5] * y + affine[6] * z + affine[7],
        affine[8] * x + affine[9] * y + affine[10] * z + affine[11],
        1.0,
    )
    camera = multiply(view, world)
    clip = multiply(projection, camera)
    if clip[3] <= 1.0e-7:
        return None
    return (
        (clip[0] / clip[3] * 0.5 + 0.5) * width,
        (clip[1] / clip[3] * 0.5 + 0.5) * height,
    )


class Classifier:
    def __init__(
            self, mips: list[list[list[int]]], block: int,
            levels: tuple[int, ...] | None = None):
        self.mips = mips
        self.block = block
        self.levels = levels if levels is not None else tuple(range(len(mips)))
        if not self.levels or min(self.levels) < 0 or max(self.levels) >= len(mips):
            raise ValueError(f"classifier_levels:{self.levels}")
        self.base_height = len(mips[0])
        self.base_width = len(mips[0][0])
        if self.base_width % block or self.base_height % block:
            raise ValueError(f"block_alignment:{block}")
        self.columns = self.base_width // block
        self.rows = self.base_height // block
        self.grid = [self._classify(x, y)
                     for y in range(self.rows) for x in range(self.columns)]

    def _classify(self, block_x: int, block_y: int) -> str:
        x0 = block_x * self.block
        y0 = block_y * self.block
        x1 = x0 + self.block
        y1 = y0 + self.block
        all_empty = True
        all_full = True
        for level in self.levels:
            image = self.mips[level]
            scale = 1 << level
            width = len(image[0])
            height = len(image)
            # Normalized texture coordinates address texel centres at i+0.5.  For the half-open
            # block [x0,x1), bilinear support is exactly floor(x/scale-0.5) and its +1 neighbour.
            # Do not add a third neighbour: mip value uncertainty is handled separately by the
            # two-byte value guard, not by changing the spatial footprint.  Wrap mode is REPEAT.
            x1_open = math.nextafter(float(x1), -math.inf)
            y1_open = math.nextafter(float(y1), -math.inf)
            lx0 = math.floor(x0 / scale - 0.5)
            lx1 = math.floor(x1_open / scale - 0.5) + 1
            ly0 = math.floor(y0 / scale - 0.5)
            ly1 = math.floor(y1_open / scale - 0.5) + 1
            minimum = 255
            maximum = 0
            for y in range(ly0, ly1 + 1):
                row = image[y % height]
                for x in range(lx0, lx1 + 1):
                    value = row[x % width]
                    minimum = min(minimum, value)
                    maximum = max(maximum, value)
            all_empty &= maximum + MIP_ROUNDING_GUARD < THRESHOLD
            all_full &= minimum - MIP_ROUNDING_GUARD >= THRESHOLD
            if not all_empty and not all_full:
                return "MIXED"
        if all_empty:
            return "EMPTY"
        if all_full:
            return "FULL"
        return "MIXED"

    def category(self, x: int, y: int) -> str:
        return self.grid[(y % self.rows) * self.columns + (x % self.columns)]

    def histogram(self) -> dict:
        total = len(self.grid)
        return {
            key: {"blocks": self.grid.count(key),
                  "percent": self.grid.count(key) * 100.0 / total}
            for key in ("EMPTY", "FULL", "MIXED")
        }


def partition_triangle(uv, classifier: Classifier) -> dict:
    width = classifier.base_width
    height = classifier.base_height
    polygon = [(point[0] * width, point[1] * height) for point in uv]
    source_area = polygon_area(polygon)
    if source_area <= 1.0e-12:
        return {"sourceArea": 0.0, "areas": {"EMPTY": 0.0, "FULL": 0.0,
                "MIXED": 0.0}, "triangles": {"FULL": 0, "MIXED": 0}}
    block = classifier.block
    min_x = math.floor(min(point[0] for point in polygon) / block)
    max_x = math.ceil(max(point[0] for point in polygon) / block) - 1
    min_y = math.floor(min(point[1] for point in polygon) / block)
    max_y = math.ceil(max(point[1] for point in polygon) / block) - 1
    areas = {"EMPTY": 0.0, "FULL": 0.0, "MIXED": 0.0}
    triangles = {"FULL": 0, "MIXED": 0}
    for by in range(min_y, max_y + 1):
        for bx in range(min_x, max_x + 1):
            clipped = clip_rect(
                polygon, bx * block, by * block, (bx + 1) * block,
                (by + 1) * block)
            area = polygon_area(clipped)
            if area <= 1.0e-9:
                continue
            category = classifier.category(bx, by)
            areas[category] += area
            if category != "EMPTY":
                triangles[category] += max(1, len(clipped) - 2)
    accounted = sum(areas.values())
    if abs(accounted - source_area) > max(1.0e-4, source_area * 1.0e-5):
        raise ValueError(f"partition_area_mismatch:{accounted}:{source_area}")
    return {"sourceArea": source_area, "areas": areas, "triangles": triangles}


def analyze_configuration(
        block: int, mips, families, transforms: bytes, view, projection,
        levels: tuple[int, ...] | None,
        screen_width: int, screen_height: int) -> dict:
    classifier = Classifier(mips, block, levels)
    source_uv_area = 0.0
    category_uv_area = {"EMPTY": 0.0, "FULL": 0.0, "MIXED": 0.0}
    source_weighted_triangles = 0
    candidate_weighted_triangles = 0
    template_candidate_triangles = 0
    template_candidate_vertices_upper = 0
    screen_source_area = 0.0
    screen_category_area = {"EMPTY": 0.0, "FULL": 0.0, "MIXED": 0.0}
    screen_source_by_lod = [0.0] * len(mips)
    screen_category_by_lod = [
        {"EMPTY": 0.0, "FULL": 0.0, "MIXED": 0.0} for _ in mips]
    max_screen_pixels_per_texel = 0.0
    family_rows = []
    for family in families:
        geometry = family["geometryData"]
        count = int(family["instanceCount"])
        base_instance = int(family["instanceBase"])
        triangle_parts = []
        family_source_uv = 0.0
        family_category_uv = {"EMPTY": 0.0, "FULL": 0.0, "MIXED": 0.0}
        family_candidate_triangles = 0
        for triangle in geometry["triangles"]:
            uv = [geometry["vertices"][index]["uv"] for index in triangle]
            part = partition_triangle(uv, classifier)
            triangle_parts.append(part)
            family_source_uv += part["sourceArea"]
            for key in family_category_uv:
                family_category_uv[key] += part["areas"][key]
            family_candidate_triangles += sum(part["triangles"].values())
        source_uv_area += family_source_uv * count
        for key in category_uv_area:
            category_uv_area[key] += family_category_uv[key] * count
        source_weighted_triangles += len(geometry["triangles"]) * count
        candidate_weighted_triangles += family_candidate_triangles * count
        template_candidate_triangles += family_candidate_triangles
        template_candidate_vertices_upper += family_candidate_triangles * 3

        family_screen_source = 0.0
        family_screen_category = {"EMPTY": 0.0, "FULL": 0.0, "MIXED": 0.0}
        for instance in range(base_instance, base_instance + count):
            transform_offset = instance * 48
            if transform_offset + 48 > len(transforms):
                raise ValueError(f"transform_range:{family['name']}:{instance}")
            affine = struct.unpack_from("<12f", transforms, transform_offset)
            projected = [project(
                vertex["position"], affine, view, projection,
                screen_width, screen_height) for vertex in geometry["vertices"]]
            for triangle_index, triangle in enumerate(geometry["triangles"]):
                if any(projected[index] is None for index in triangle):
                    continue
                screen_polygon = [projected[index] for index in triangle]
                screen_polygon = clip_rect(
                    screen_polygon, 0.0, 0.0, float(screen_width), float(screen_height))
                screen_area = polygon_area(screen_polygon)
                if screen_area <= 1.0e-9:
                    continue
                part = triangle_parts[triangle_index]
                if part["sourceArea"] <= 1.0e-12:
                    continue
                texture_pixels_per_screen_pixel = math.sqrt(
                    part["sourceArea"] / screen_area)
                lod = max(0.0, math.log2(max(1.0, texture_pixels_per_screen_pixel)))
                lod_band = min(len(mips) - 1, int(math.floor(lod)))
                family_screen_source += screen_area
                screen_source_by_lod[lod_band] += screen_area
                for key in family_screen_category:
                    fraction = part["areas"][key] / part["sourceArea"]
                    family_screen_category[key] += screen_area * fraction
                    screen_category_by_lod[lod_band][key] += screen_area * fraction
                pixels_per_texel = math.sqrt(screen_area / part["sourceArea"])
                max_screen_pixels_per_texel = max(
                    max_screen_pixels_per_texel, pixels_per_texel)
        screen_source_area += family_screen_source
        for key in screen_category_area:
            screen_category_area[key] += family_screen_category[key]
        family_rows.append({
            "diagnosticName": family["name"],
            "instances": count,
            "sourceTrianglesPerInstance": len(geometry["triangles"]),
            "candidateTrianglesPerInstance": family_candidate_triangles,
            "emptyUvPercent": 0.0 if family_source_uv == 0.0 else
                family_category_uv["EMPTY"] * 100.0 / family_source_uv,
            "fullUvPercent": 0.0 if family_source_uv == 0.0 else
                family_category_uv["FULL"] * 100.0 / family_source_uv,
            "mixedUvPercent": 0.0 if family_source_uv == 0.0 else
                family_category_uv["MIXED"] * 100.0 / family_source_uv,
        })

    uv_percent = {key: (0.0 if source_uv_area == 0.0 else
        category_uv_area[key] * 100.0 / source_uv_area) for key in category_uv_area}
    screen_percent = {key: (0.0 if screen_source_area == 0.0 else
        screen_category_area[key] * 100.0 / screen_source_area)
        for key in screen_category_area}
    conservative_empty_fraction = min(
        uv_percent["EMPTY"], screen_percent["EMPTY"]) / 100.0
    max_main = SOURCE_MAIN_MS * conservative_empty_fraction
    max_shadow = SOURCE_SHADOW_MS * conservative_empty_fraction
    max_direct = max_main + max_shadow
    # Candidate vertices carry position/UV + tangent quaternion + exact interpolated source
    # deformation weight.  No vertex sharing is credited, making this a memory upper bound.
    candidate_bytes_upper = template_candidate_vertices_upper * (20 + 16 + 4) \
        + template_candidate_triangles * 3 * 2
    geometry_growth = 0.0 if source_weighted_triangles == 0 else \
        candidate_weighted_triangles / source_weighted_triangles
    return {
        "blockTexels": block,
        "certifiedMipLevels": list(classifier.levels),
        "mipCertification": "SELECTED_LEVELS_BILINEAR_SUPPORT_REPEAT_WITH_2_BYTE_GUARD",
        "blockHistogram": classifier.histogram(),
        "weightedUvAreaPercent": uv_percent,
        "currentViewRasterProxyPercent": screen_percent,
        "currentViewSourceAreaByLod": {
            str(index): value for index, value in enumerate(screen_source_by_lod)},
        "currentViewCategoryAreaByLod": {
            str(index): value for index, value in enumerate(screen_category_by_lod)},
        "sourceWeightedTriangles": source_weighted_triangles,
        "candidateWeightedTriangles": candidate_weighted_triangles,
        "weightedPrimitiveGrowth": geometry_growth,
        "sharedTemplateCandidateTriangles": template_candidate_triangles,
        "sharedTemplateCandidateVerticesUpper": template_candidate_vertices_upper,
        "representationMemoryBytesUpper": candidate_bytes_upper,
        "maxCurrentScreenPixelsPerOpacityTexel": max_screen_pixels_per_texel,
        "exactHybridScreenErrorPixels": 0.0,
        "contourMicroGeometryErrorPixelsUpper":
            max_screen_pixels_per_texel * math.sqrt(2.0),
        "maxRemovableMainMs": max_main,
        "maxRemovableShadowMs": max_shadow,
        "maxRemovableDirectMainShadowMsBeforeOverhead": max_direct,
        "expectedNewCoverageCostMs": "REQUIRES_TARGET_VERTEX_SETUP_ORACLE",
        "expectedNetMs": "UNKNOWN_UNTIL_TARGET_VERTEX_SETUP_COST",
        "families": family_rows,
    }


def combine_multiband(block: int, rows: list[dict]) -> dict:
    level_count = len(rows)
    source = 0.0
    categories = {"EMPTY": 0.0, "FULL": 0.0, "MIXED": 0.0}
    lod_distribution = {}
    for level, row in enumerate(rows):
        level_source = row["currentViewSourceAreaByLod"][str(level)]
        source += level_source
        lod_distribution[str(level)] = level_source
        level_categories = row["currentViewCategoryAreaByLod"][str(level)]
        for key in categories:
            categories[key] += level_categories[key]
    screen_percent = {
        key: 0.0 if source == 0.0 else value * 100.0 / source
        for key, value in categories.items()
    }
    empty_fraction = screen_percent["EMPTY"] / 100.0
    # Main and Shadow consumers use the same immutable pyramid but choose a certified adjacent
    # mip pair from their own current projection.  Shadow's actual distribution remains a target
    # measurement; the current-view distribution is only a pre-build opportunity estimate.
    max_main = SOURCE_MAIN_MS * empty_fraction
    projected_shadow = SOURCE_SHADOW_MS * empty_fraction
    template_memory = sum(row["representationMemoryBytesUpper"] for row in rows)
    growth_values = [row["weightedPrimitiveGrowth"] for row in rows]
    return {
        "blockTexels": block,
        "mipBandCount": level_count,
        "mipBandContract": "BAND_N_CERTIFIES_TRILINEAR_LEVELS_N_AND_MIN_N_PLUS_1",
        "currentViewRasterProxyPercent": screen_percent,
        "currentViewSourceAreaByLod": lod_distribution,
        "representationMemoryAllBandsBytesUpper": template_memory,
        "weightedPrimitiveGrowthMinimum": min(growth_values),
        "weightedPrimitiveGrowthMaximum": max(growth_values),
        "maxCurrentViewRemovableMainMs": max_main,
        "projectedShadowRemovableMsNeedsLightSpaceReceipt": projected_shadow,
        "projectedDirectMainShadowMsBeforeSetup": max_main + projected_shadow,
        "shadowProjectionMeasured": False,
        "screenErrorPixels": 0.0,
        "sourceFallbackFraction": screen_percent["MIXED"] / 100.0,
        "validDomainFraction": (screen_percent["EMPTY"] + screen_percent["FULL"]) / 100.0,
        "bands": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--opacity", required=True)
    parser.add_argument("--transforms", required=True)
    parser.add_argument("--frame-context", required=True)
    parser.add_argument("--output-json", required=True)
    parser.add_argument("--output-txt", required=True)
    args = parser.parse_args()

    manifest_path = pathlib.Path(args.manifest)
    opacity_path = pathlib.Path(args.opacity)
    transforms_path = pathlib.Path(args.transforms)
    frame_path = pathlib.Path(args.frame_context)
    manifest = load_json(manifest_path)
    frame = load_json(frame_path)
    width, height, opacity = decode_png_red(opacity_path)
    if width != height or width not in (512, 1024):
        raise ValueError(f"opacity_dimensions:{width}x{height}")
    mips = build_mips(opacity)
    transforms = transforms_path.read_bytes()
    view = frame.get("viewMatrix")
    projection = frame.get("projectionMatrix")
    internal = frame.get("internalResolution", {})
    if not isinstance(view, list) or len(view) != 16 \
            or not isinstance(projection, list) or len(projection) != 16:
        raise ValueError("frame_camera_contract")
    screen_width = int(internal.get("width", 0))
    screen_height = int(internal.get("height", 0))
    if screen_width <= 0 or screen_height <= 0:
        raise ValueError("frame_resolution_contract")

    root = manifest_path.parent
    families = []
    for row in manifest.get("species", []):
        geometry_path = root / str(row.get("geometry", ""))
        geometry = parse_sgb(geometry_path)
        if geometry["sha256"] != manifest["outputs"][geometry_path.name]["sha256"]:
            raise ValueError(f"geometry_hash:{geometry_path.name}")
        families.append({
            "name": row.get("name", "UNKNOWN"),
            "instanceBase": int(row.get("instanceBase", -1)),
            "instanceCount": int(row.get("instanceCount", 0)),
            "geometryData": geometry,
        })
    if len(families) != 10 or sum(row["instanceCount"] for row in families) != 5512:
        raise ValueError("flower_domain_contract")

    all_mip_configurations = [analyze_configuration(
        block, mips, families, transforms, view, projection, None,
        screen_width, screen_height) for block in (8, 16, 32, 64, 128)]
    multiband_configurations = []
    for block in (16, 32, 64, 128):
        band_rows = []
        for level in range(len(mips)):
            next_level = min(len(mips) - 1, level + 1)
            levels = (level,) if next_level == level else (level, next_level)
            band_rows.append(analyze_configuration(
                block, mips, families, transforms, view, projection, levels,
                screen_width, screen_height))
        multiband_configurations.append(combine_multiband(block, band_rows))
    hybrid = max(multiband_configurations, key=lambda row: (
        row["projectedDirectMainShadowMsBeforeSetup"],
        -row["weightedPrimitiveGrowthMaximum"]))
    micro = analyze_configuration(
        8, mips, families, transforms, view, projection, (0, 1),
        screen_width, screen_height)
    micro_quality = micro["contourMicroGeometryErrorPixelsUpper"] <= QUALITY_LIMIT_PX
    # Approximate contour geometry is never accepted: its binary contour does not reproduce the
    # source trilinear/fwidth contract even when the static-camera pixel bound is small.
    micro_quality = micro_quality and False
    hybrid_upper_pass = hybrid["projectedDirectMainShadowMsBeforeSetup"] >= 5.0

    result = {
        "schema": SCHEMA,
        "mode": "PROBE",
        "inputs": {
            "manifest": str(manifest_path),
            "manifestSha256": sha256(manifest_path),
            "opacity": str(opacity_path),
            "opacitySha256": sha256(opacity_path),
            "transformsSha256": sha256(transforms_path),
            "frameContextSha256": sha256(frame_path),
            "domain": "MASKED_AND_SHADOW_CASTER",
            "workUnits": 117,
            "instances": 5512,
            "sourceTriangles": 154711,
            "maskThreshold": 0.3333,
            "twoSided": True,
            "windOrInteractionDeformation": "CURRENT_REQUIRED",
            "sourceDirectOwnerEnvelopeMs": SOURCE_DIRECT_MS,
            "sourceWholeFrameMs": SOURCE_WHOLE_MS,
        },
        "families": [
            {
                "id": "CERTIFIED_OPACITY_BLOCKS",
                "mechanism": "SHARED_INTRINSIC_EMPTY_FULL_MIXED_MAP",
                "oldSourceWorkPhysicallyAbsent": False,
                "performanceCredit": 0.0,
                "verdict": "KILL_STANDALONE_RETAINS_SOURCE_RASTER",
                "evidenceConfiguration": all_mip_configurations[2],
            },
            {
                "id": "COVERAGE_MICRO_GEOMETRY",
                "mechanism": "BASE_LEVEL_BINARY_CONTOUR_APPROXIMATION",
                "oldSourceWorkPhysicallyAbsent": True,
                "screenErrorLimitPx": QUALITY_LIMIT_PX,
                "screenErrorUpperPx": micro["contourMicroGeometryErrorPixelsUpper"],
                "mipFilterExact": False,
                "verdict": "KILL_SCREEN_ERROR_AND_MIP_FILTER_UNCERTAINTY",
                "evidenceConfiguration": micro,
            },
            {
                "id": "HYBRID_EXACT_EMPTY_PRUNE",
                "mechanism": "PER_MIP_CERTIFIED_EMPTY_OMITTED__REMAINDER_EXACT_MASKED",
                "oldSourceWorkPhysicallyAbsent": True,
                "fullPathCredit": 0.0,
                "mixedPath": "EXACT_SOURCE_MASKED",
                "deformationContract": "INSERTED_VERTEX_CARRIES_BARYCENTRIC_SOURCE_VERTEX_"
                    "DEFORMATION_WEIGHT;_CAMERA_CURRENT;_INTRINSIC_COVERAGE_VALID",
                "screenErrorPixels": 0.0,
                "offlineUpperGatePass": hybrid_upper_pass,
                "verdict": "PASS_TO_TARGET_SETUP_COST_ORACLE" if hybrid_upper_pass
                    else "KILL_BELOW_5MS_BEFORE_OVERHEAD",
                "winnerConfiguration": hybrid,
                "allConfigurations": multiband_configurations,
            },
        ],
        "hardBreakEven": {
            "validDomainFraction": (
                hybrid["currentViewRasterProxyPercent"]["EMPTY"]
                + hybrid["currentViewRasterProxyPercent"]["FULL"]) / 100.0,
            "expectedSourceFallbackFraction": hybrid["sourceFallbackFraction"],
            "representationMemoryBytesUpper":
                hybrid["representationMemoryAllBandsBytesUpper"],
            "expectedNewCoverageCostMs": "BLOCKED_BY_TARGET_VERTEX_SETUP_COST",
            "maxRemovableMainMs": hybrid["maxCurrentViewRemovableMainMs"],
            "maxRemovableShadowMs":
                hybrid["projectedShadowRemovableMsNeedsLightSpaceReceipt"],
            "expectedNetMs": "UNKNOWN_PENDING_ONE_EXISTING_ORACLE_EXTENSION",
            "nativeIntegrationAllowed": False,
            "nextGate": "MEASURE_EXTRA_MICROTRIANGLE_VERTEX_SETUP_ON_MALI" if
                hybrid_upper_pass else "STOP_FIELD_SHARED_COVERAGE",
        },
        "semanticChain": {
            "WorkUnit": "STABLE_FLOWER_GROUP_ID_BOUNDS_CAPABILITY_REVISIONS",
            "Sensus": "NOT_NEEDED_SKIPS_BEFORE_REPRESENTATION",
            "Field": "HYBRID_EXACT_EMPTY_PRUNE_REPRESENTATION",
            "Tessera": "OPACITY_MATERIAL_GEOMETRY_DEFORMATION_CONTRACT_GENERATION_VALIDITY",
            "Conductor": "ONE_IMMUTABLE_GENERATION_AND_LIFETIME",
            "Cardinal": "SOURCE_OR_FIELD_COVERAGE_OR_SKIP__EXACTLY_ONE",
            "MainAndShadow": "SAME_FIELD_ENTITY_AND_PARTITIONED_GEOMETRY",
            "fallback": "LOCAL_SOURCE",
        },
        "performanceClaim": "NONE_OFFLINE_ONLY",
    }

    output_json = pathlib.Path(args.output_json)
    output_txt = pathlib.Path(args.output_txt)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_txt.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    lines = [
        "FIELD_SHARED_COVERAGE_V1 OFFLINE TOURNAMENT",
        f"DOMAIN=117 WorkUnits / 5512 instances / 154711 triangles",
    ]
    for family in result["families"]:
        row = family["evidenceConfiguration"] if "evidenceConfiguration" in family \
            else family["winnerConfiguration"]
        area = row["weightedUvAreaPercent"] if "weightedUvAreaPercent" in row \
            else row["currentViewRasterProxyPercent"]
        growth = row["weightedPrimitiveGrowth"] if "weightedPrimitiveGrowth" in row \
            else row["weightedPrimitiveGrowthMaximum"]
        removable = row["maxRemovableDirectMainShadowMsBeforeOverhead"] \
            if "maxRemovableDirectMainShadowMsBeforeOverhead" in row \
            else row["projectedDirectMainShadowMsBeforeSetup"]
        lines.append(
            f"{family['id']} | block={row['blockTexels']} | "
            f"empty={area['EMPTY']:.3f}% | full={area['FULL']:.3f}% | "
            f"mixed={area['MIXED']:.3f}% | primitiveGrowthMax={growth:.3f}x | "
            f"maxDirectBeforeOverhead={removable:.3f}ms | "
            f"{family['verdict']}")
    lines.extend([
        f"NATIVE_INTEGRATION_ALLOWED={result['hardBreakEven']['nativeIntegrationAllowed']}",
        f"NEXT_GATE={result['hardBreakEven']['nextGate']}",
        "PERFORMANCE_CLAIM=NONE_OFFLINE_ONLY",
    ])
    output_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({
        "schema": SCHEMA,
        "winner": result["families"][2]["verdict"],
        "block": hybrid["blockTexels"],
        "emptyPercent": hybrid["currentViewRasterProxyPercent"]["EMPTY"],
        "screenEmptyPercent": hybrid["currentViewRasterProxyPercent"]["EMPTY"],
        "primitiveGrowth": hybrid["weightedPrimitiveGrowthMaximum"],
        "memoryBytesUpper": hybrid["representationMemoryAllBandsBytesUpper"],
        "maxDirectBeforeOverheadMs":
            hybrid["projectedDirectMainShadowMsBeforeSetup"],
        "nextGate": result["hardBreakEven"]["nextGate"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
