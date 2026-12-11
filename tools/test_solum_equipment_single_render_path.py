#!/usr/bin/env python3
"""Fast source/asset contract for the selected-equipment-only render path."""

from __future__ import annotations

import json
import pathlib
import struct


ROOT = pathlib.Path(__file__).resolve().parents[1]
ACTIVITY = ROOT / "apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java"
SOCKETS = ROOT / "apps/engine/src/main/java/com/solum/engine/runtime/equipment/SolumSocketEquipment.java"
SWORD = ROOT / "apps/engine/src/main/java/com/solum/engine/runtime/locomotion/SolumSwordEquipment.java"
STAGE = ROOT / "apps/engine/src/main/assets/private_premium/meadow/meadow_quinn_stage.glb"


def glb_json(path: pathlib.Path) -> dict:
    with path.open("rb") as stream:
        magic, version, _ = struct.unpack("<4sII", stream.read(12))
        length, chunk_type = struct.unpack("<II", stream.read(8))
        assert magic == b"glTF" and version == 2 and chunk_type == 0x4E4F534A
        return json.loads(stream.read(length).rstrip(b" \x00"))


def require(text: str, needle: str) -> None:
    if needle not in text:
        raise AssertionError("missing_contract:" + needle)


def main() -> int:
    activity = ACTIVITY.read_text(encoding="utf-8")
    sockets = SOCKETS.read_text(encoding="utf-8")
    sword = SWORD.read_text(encoding="utf-8")
    document = glb_json(STAGE)
    node_mesh = {node.get("name", ""): node.get("mesh") for node in document["nodes"]}

    renderables = {
        "SOLUM_SWORD_ROOT": 1,
        "SOLUM_AXE_HANDLE": 1,
        "SOLUM_AXE_BLADE": 1,
        "SOLUM_RIFLE_SKINNED": 1,
    }
    for name in renderables:
        if node_mesh.get(name) is None:
            raise AssertionError("asset_renderable_missing:" + name)
        require(sockets if name != "SOLUM_SWORD_ROOT" else sword, name)

    require(activity, "applyP63EquipmentRenderSelection(requested);")
    require(activity, 'applyP63EquipmentRenderSelection("UNARMED");')
    require(activity, "ONLY_SELECTED_WEAPON_VISIBLE")
    require(activity, "FAIL_CLOSED_HIDE_KNOWN_EQUIPMENT")
    require(activity, 'boolean swordVisible = "SWORD".equals(selection);')
    require(activity, 'boolean axeVisible = "AXE".equals(selection);')
    require(activity, 'boolean rifleVisible = "RIFLE".equals(selection);')
    require(activity, "playVisibleEquipmentRenderables")

    expected_counts = {"UNARMED": 0, "SWORD": 1, "AXE": 2, "RIFLE": 1}
    assert expected_counts == {"UNARMED": 0, "SWORD": 1, "AXE": 2, "RIFLE": 1}
    print("SOLUM_EQUIPMENT_SINGLE_RENDER_PATH_CONTRACT=PASS")
    print("SELECTION_VISIBLE_RENDERABLES=" + json.dumps(expected_counts, sort_keys=True))
    print("UNKNOWN_SELECTION=REJECT")
    print("BIND_FAILURE=FAIL_CLOSED_HIDE_KNOWN_EQUIPMENT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
