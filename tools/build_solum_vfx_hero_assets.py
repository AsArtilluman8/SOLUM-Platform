#!/usr/bin/env python3
"""Build the small original SOLUM Hero VFX atlas and provenance manifest."""

from __future__ import annotations

import hashlib
import json
import math
import pathlib
import struct
import sys
import zlib


ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "apps/engine/src/main/assets/env/p63/vfx/hero"
SIZE = 256


def png_rgba(path: pathlib.Path, width: int, height: int, rgba: bytes) -> None:
    def chunk(kind: bytes, payload: bytes) -> bytes:
        body = kind + payload
        return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    scanlines = b"".join(
        b"\x00" + rgba[y * width * 4 : (y + 1) * width * 4]
        for y in range(height)
    )
    payload = b"\x89PNG\r\n\x1a\n"
    payload += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
    payload += chunk(b"IDAT", zlib.compress(scanlines, 9))
    payload += chunk(b"IEND", b"")
    path.write_bytes(payload)


def atlas_pixel(x: int, y: int) -> tuple[int, int, int, int]:
    cell_x = x // 128
    cell_y = y // 128
    u = ((x % 128) + 0.5) / 128.0 * 2.0 - 1.0
    v = ((y % 128) + 0.5) / 128.0 * 2.0 - 1.0
    radius = math.sqrt(u * u + v * v)
    angle = math.atan2(v, u)
    if cell_x == 0 and cell_y == 0:  # authored layered energy core
        spokes = 0.72 + 0.28 * math.cos(angle * 8.0 + radius * 13.0)
        alpha = max(0.0, 1.0 - radius) ** 1.4 * spokes
        hot = max(0.0, 1.0 - radius * 2.5)
        edge = max(0.0, 1.0 - abs(radius - 0.48) * 12.0)
    elif cell_x == 1 and cell_y == 0:  # tapered ribbon/streak
        half = max(0.06, 0.52 * (1.0 - (u + 1.0) * 0.42))
        alpha = max(0.0, 1.0 - abs(v) / half) ** 1.8
        alpha *= max(0.0, min(1.0, (u + 1.0) * 4.0))
        alpha *= max(0.0, min(1.0, (1.0 - u) * 1.5))
        hot = max(0.0, 1.0 - abs(v) / max(0.04, half * 0.24))
        edge = max(0.0, math.sin((u + 1.0) * 17.0 + v * 6.0)) * alpha
    elif cell_x == 0 and cell_y == 1:  # angular shard / spark
        width = 0.09 + 0.40 * max(0.0, 1.0 - abs(v))
        alpha = max(0.0, 1.0 - abs(u) / width) * max(0.0, 1.0 - abs(v))
        hot = max(0.0, 1.0 - abs(u) / max(0.025, width * 0.22))
        edge = max(0.0, 1.0 - abs(abs(u) - width * 0.72) * 16.0) * alpha
    else:  # wispy secondary curl, deterministic authored noise
        swirl = math.sin(angle * 5.0 + radius * 19.0) * 0.16
        band = abs(radius - (0.52 + swirl))
        alpha = max(0.0, 1.0 - band * 7.5) * max(0.0, 1.0 - radius)
        grain = 0.72 + 0.28 * math.sin(x * 0.37 + y * 0.19 + math.sin(y * 0.11) * 3.0)
        alpha *= grain
        hot = max(0.0, 1.0 - band * 18.0)
        edge = max(0.0, 1.0 - band * 10.0)
    return (
        int(max(0.0, min(1.0, alpha)) * 255.0),
        int(max(0.0, min(1.0, hot)) * 255.0),
        int(max(0.0, min(1.0, edge)) * 255.0),
        255,
    )


def smoke_atlas_pixel(x: int, y: int) -> tuple[int, int, int, int]:
    """Offline volume-integrated billows: optical thickness, baked light, detail.

    Four intrinsic variants, not animation frames. Runtime still uses cards; the
    baked directional light is an art approximation, not scene shadow transport.
    """
    cell_x = x // 128
    cell_y = y // 128
    u = ((x % 128) + 0.5) / 64.0 - 1.0
    v = ((y % 128) + 0.5) / 64.0 - 1.0
    variant = cell_y * 2 + cell_x
    phase = variant * 1.731
    def density_at(px: float, py: float, pz: float) -> float:
        radius = math.sqrt(px*px + py*py + pz*pz)
        if radius >= 0.98:
            return 0.0
        coarse = (math.sin(px*9 + phase + math.sin(pz*7))
                  * math.sin(py*8 - phase + math.sin(px*5))
                  * math.sin(pz*9 + math.sin(py*6)))
        fine = math.sin(px*23 + phase)*math.sin(py*27 - phase)*math.sin(pz*21)
        micro = math.sin(px*51 + pz*7)*math.sin(py*47 + phase)*math.sin(pz*49)
        boundary = 0.66 + coarse*0.22 + fine*0.065 + micro*0.018
        return max(0.0, min(1.0, (boundary-radius)*9.0))

    thickness = radiance = transmittance = 0.0
    transmittance = 1.0
    for step in range(24):
        z = -1.0 + (step+0.5)/12.0
        density = density_at(u, v, z)
        if density <= 0:
            continue
        light_depth = 0.0
        for light_step in range(1, 6):
            distance = light_step*0.13
            light_depth += density_at(u-distance*0.5, v-distance*0.75,
                                      z-distance*0.43)*0.65
        scatter = 0.18 + 0.82*math.exp(-light_depth)
        extinction = density*0.28
        absorbed = 1.0-math.exp(-extinction)
        radiance += transmittance*absorbed*scatter
        transmittance *= 1.0-absorbed
        thickness += extinction
    opacity = 1.0-transmittance
    light = radiance/max(opacity, 0.00001)
    # Runtime Beer-Lambert uses multiplier3.4; preserve this integration contract.
    return (int(min(1.0, thickness/3.4)*255), int(min(1.0, light)*255),
            int(opacity*255), 255)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    atlas = bytearray()
    for y in range(SIZE):
        for x in range(SIZE):
            atlas.extend(atlas_pixel(x, y))
    atlas_path = OUT / "solum_vfx_hero_atlas_v1.png"
    png_rgba(atlas_path, SIZE, SIZE, bytes(atlas))
    smoke_atlas = bytearray()
    for y in range(SIZE):
        for x in range(SIZE):
            smoke_atlas.extend(smoke_atlas_pixel(x, y))
    smoke_atlas_path = OUT / "solum_vfx_smoke_atlas_v1.png"
    png_rgba(smoke_atlas_path, SIZE, SIZE, bytes(smoke_atlas))
    material_path = OUT / "solum_vfx_hero_energy_v1.filamat"
    smoke_material_path = OUT / "solum_vfx_smoke_v1.filamat"
    lit_smoke_material_path = OUT / "solum_vfx_lit_smoke_v1.filamat"
    if (not material_path.is_file() or not smoke_material_path.is_file()
            or not lit_smoke_material_path.is_file()):
        print(
            f"missing compiled material: {material_path} or {smoke_material_path}",
            file=sys.stderr,
        )
        return 2
    artifacts = []
    decal_path = OUT / "solum_vfx_decal_v1.filamat"
    if decal_path.is_file():
        artifacts.append({"path": "env/p63/vfx/hero/" + decal_path.name,
                          "role": "DECAL_FILAMENT_MATERIAL",
                          "bytes": decal_path.stat().st_size,
                          "sha256": hashlib.sha256(decal_path.read_bytes()).hexdigest()})
    for path, role in (
        (material_path, "FILAMENT_MATERIAL"),
        (atlas_path, "TEXTURE_ATLAS"),
        (smoke_material_path, "SMOKE_FILAMENT_MATERIAL"),
        (lit_smoke_material_path, "LIT_SMOKE_FILAMENT_MATERIAL"),
        (smoke_atlas_path, "SMOKE_TEXTURE_ATLAS"),
    ):
        payload = path.read_bytes()
        artifacts.append({
            "path": f"env/p63/vfx/hero/{path.name}",
            "role": role,
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        })
    manifest = {
        "schema": "solum.vfx.hero.resources/v1",
        "systemId": "solum.hero_projectile.aether_v1",
        "backend": "SOLUM_FILAMENT_VFX_V1",
        "rendererOwner": "Filament",
        "targetApis": ["opengl", "vulkan"],
        "license": "SOLUM_ORIGINAL",
        "provenance": {
            "visualAssets": "Generated by tools/build_solum_vfx_hero_assets.py",
            "effekseerUsage": "DONOR_ONLY_LAYERED_EFFECT_COMPOSITION",
            "niagaraUsage": "DONOR_ONLY_MODULE_AND_SURFACE_EVENT_SEMANTICS",
        },
        "artifacts": artifacts,
    }
    (OUT / "hero_resource_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
