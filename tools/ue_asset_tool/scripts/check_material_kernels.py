#!/usr/bin/env python3
"""Compile-only mobile Vulkan check of every active expression, including every output.

Uniform inputs intentionally stand in for unbound runtime streams. Never load these diagnostic
materials into a scene: this verifies shader syntax/types, not bindings, appearance or execution.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


INPUT_TYPES = {
    "meshColor": "float4", "particleColor": "float4", "sourceUv0": "float2",
    "gameTime": "float", "realTime": "float", "dynamic0": "float4",
    "dynamic1": "float4", "dynamic2": "float4", "dynamic3": "float4",
    "materialRandom": "float",
    "sourceTranslatedWorldPosition": "float3",
    "sourceTranslatedWorldPositionNoOffsets": "float3",
    "particleSubUv0": "float2", "particleSubUv1": "float2", "particleSubUvBlend": "float",
    "linearSceneDepthCm": "float", "linearFragmentDepthCm": "float", "ueMobileDepthClamp": "bool",
}
GLSL_TYPES = {"float2": "vec2", "float3": "vec3", "float4": "vec4", "float": "float", "bool": "bool"}


def diagnostic_shader(kernel):
    if kernel.get("status") != "LOWERED_HOST_ONLY":
        raise ValueError("CHECK_REQUIRES_LOWERED_KERNEL")
    params, declarations = [], []
    for name in kernel["required_inputs"]:
        if name in ("validatedSamplers", "validatedCurveAtlasRows"):
            continue
        kind = INPUT_TYPES[name]
        params.append("{ type: " + kind + ", name: " + name + " }")
        declarations.append(GLSL_TYPES[kind] + " " + name + " = materialParams." + name + ";")
    for bank in range(4):
        name = f"dynamic{bank}"
        if name in kernel["required_inputs"]:
            params.append("{ type: bool, name: " + name + "Bound }")
            declarations.append("bool " + name + "Bound = materialParams." + name + "Bound;")
    for resource in kernel["resources"]:
        params.append("{ type: sampler2d, name: " + resource["parameter"] + " }")
    for row in kernel.get("curve_atlas_rows", []):
        params.append("{ type: float, name: " + row["parameter"] + " }")
    # Consume each generated output to make compilation cover all reachable branches.
    terms = []
    for expression, width in kernel["outputs"].values():
        if width == 1:
            terms.append("vec3(" + expression + ")")
        elif width == 3:
            terms.append(expression)
        else:
            raise ValueError("CHECK_OUTPUT_WIDTH_UNSUPPORTED")
    return """material { name: SolumCompileCheckOnly, shadingModel: unlit,
parameters: [""" + ",".join(params) + """ ] }
fragment { void material(inout MaterialInputs material) {
prepareMaterial(material);
""" + "\n".join(declarations) + "\n" + kernel["glsl_body"] + "\nmaterial.baseColor = vec4(" + "+".join(terms) + ",1.0);\n} }\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kernels", type=Path)
    parser.add_argument("--matc", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    args = parser.parse_args()
    raw = args.kernels.read_bytes()
    data = json.loads(raw)
    if data.get("schema") != "solum.import-material-kernels/v1" or not 0 < len(data["kernels"]) <= 32:
        raise ValueError("CHECK_KERNEL_INPUT_INVALID")
    report = {"schema": "solum.material-kernel-compile-check/v1", "purpose": "COMPILE_ONLY_UNBOUND_INPUTS",
              "input_sha256": hashlib.sha256(raw).hexdigest(), "physical_executed": False,
              "ready_for_capture": False, "checks": []}
    with tempfile.TemporaryDirectory(prefix="solum-material-check-") as temp:
        for index, item in enumerate(data["kernels"]):
            receipt = {"instance": item["instance"], "status": "FAIL"}
            try:
                source = diagnostic_shader(item["kernel"])
                mat = Path(temp) / (str(index) + ".mat")
                binary = mat.with_suffix(".filamat")
                mat.write_text(source)
                completed = subprocess.run([str(args.matc.resolve()), "-p", "mobile", "-a", "vulkan", "-S",
                                            "-o", str(binary), str(mat)], capture_output=True, text=True, timeout=60)
                receipt.update(exit_code=completed.returncode, log=(completed.stdout + completed.stderr)[-4096:],
                               source_sha256=hashlib.sha256(source.encode()).hexdigest())
                if completed.returncode == 0 and binary.is_file():
                    receipt.update(status="PASS", compiled_bytes=binary.stat().st_size)
            except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
                receipt["reason"] = str(exc)
            report["checks"].append(receipt)
            args.result.parent.mkdir(parents=True, exist_ok=True)
            staging = args.result.with_suffix(".pending")
            staging.write_text(json.dumps(report, indent=2) + "\n")
            staging.replace(args.result)
            print(json.dumps(receipt), flush=True)
    return 0 if all(r["status"] == "PASS" for r in report["checks"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
