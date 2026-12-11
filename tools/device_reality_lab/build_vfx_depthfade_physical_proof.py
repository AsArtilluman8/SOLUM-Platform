#!/usr/bin/env python3
"""Build two bounded Filament materials from the importer output adapter.

The candidate uses the same current-depth reconstruction as imported UE kernels.
It is a backend/input proof, not a claim that Warrior's full material is executing.
"""
import argparse
import hashlib
import json
from pathlib import Path

from ueassettool.program_plan import compile_programs
from ueassettool.material_kernel import filament_mobile_decal_source


def kernel(depth, scene_debug=False, fragment_debug=False):
    required = ["particleColor"]
    if depth:
        required += ["linearSceneDepthCm", "linearFragmentDepthCm", "ueMobileDepthClamp"]
        body = (
            "float faded = 0.8 * clamp((linearSceneDepthCm - "
            "(ueMobileDepthClamp ? min(linearFragmentDepthCm, 65400.0) : "
            "linearFragmentDepthCm)) / 100.0, 0.0, 1.0);"
        )
        if scene_debug:
            color = "vec3(clamp(linearSceneDepthCm / 1000.0, 0.0, 1.0), 0.0, 0.0)"
            opacity = "1.0"
        elif fragment_debug:
            color = "vec3(clamp(linearFragmentDepthCm / 1000.0, 0.0, 1.0), 0.0, 0.0)"
            opacity = "1.0"
        else:
            color = "vec3(0.9, 0.08, 0.03)"
            opacity = "faded"
    else:
        body = "float unfaded = 0.8;"
        color = "vec3(0.9, 0.08, 0.03)"
        opacity = "unfaded"
    return {
        "status": "LOWERED_HOST_ONLY", "glsl_body": body,
        "required_inputs": required, "resources": [], "curve_atlas_rows": [],
        "outputs": {"EmissiveColor": [color, 3],
                    "Opacity": [opacity, 1]},
        "material_contract": {"blend": "transparent", "shading": "unlit",
                              "two_sided": True, "mask_threshold": 0.3333},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--projected-decal", action="store_true")
    parser.add_argument("--per-renderable-projection", action="store_true")
    parser.add_argument("--source-component-volume", action="store_true")
    args = parser.parse_args()
    if args.projected_decal:
        # Diagnostic kernel, not a Warrior parent or source actor substitution.
        current = {"status":"LOWERED_HOST_ONLY", "glsl_body":"float opacity = decalLifetimeOpacity;",
            "material_contract":{"domain":"MD_DeferredDecal","blend":"transparent"},
            "required_inputs":["sourceUv0","decalLifetimeOpacity"], "resources":[],
            "outputs":{"BaseColor":["vec3(sourceUv0.x,0.0,0.0)",3],"Opacity":["opacity",1]}}
        shader = filament_mobile_decal_source(current, render_contract={
            "source_engine":"5.1.1", "stage":"MOBILE_NON_STRATA",
            "depth_source":"FULL_RES_CURRENT_OPAQUE_COLOR_COPY",
            "projection_inputs":('CURRENT_SOURCE_COMPONENT_VOLUME' if args.source_component_volume else
                'CURRENT_RENDERABLE_TRANSFORM' if args.per_renderable_projection else 'MATERIAL_ROWS')})
        args.output.mkdir(parents=True,exist_ok=True)
        (args.output / "projected.mat").write_text(shader,encoding="utf-8")
        return
    contract = {"source": "FULL_RES_CURRENT_STRUCTURE", "ue_mobile_depth_clamp": True}
    items = [
        {"instance": "/Solum/PhysicalProbe/DepthControl", "kernel": kernel(False)},
        {"instance": "/Solum/PhysicalProbe/DepthFade", "kernel": kernel(True)},
        {"instance": "/Solum/PhysicalProbe/SceneDepthOnly", "kernel": kernel(True, True)},
        {"instance": "/Solum/PhysicalProbe/FragmentDepthOnly", "kernel": kernel(True, False, True)},
    ]
    result = compile_programs(items, args.output, scene_depth_contract=contract)
    if result["program_compiled_count"] != 4:
        raise RuntimeError("DEPTH_PROOF_PROGRAMS_NOT_COMPILED:" + str(result["blocker_counts"]))
    manifest = {"schema": "solum.vfx-depthfade-physical-proof/v1",
                "scene_depth_contract": contract, "programs": []}
    for row in result["programs"]:
        path = Path(row["binary_path"])
        manifest["programs"].append({"source_material": row["source_material"],
                                     "file": str(path),
                                     "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
