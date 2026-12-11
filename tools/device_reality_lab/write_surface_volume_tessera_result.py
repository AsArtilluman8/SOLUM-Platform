#!/usr/bin/env python3
"""Write the concise user decision for the Surface/Volume Tessera probe."""

import argparse
import json
from pathlib import Path


def n(value: float) -> str:
    return f"{value:.3f}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"))
    models = data["named_models"]
    requirements = data["target_requirements"]

    target_lines = []
    for row in requirements:
        equal = row["equal_reuse_required_percent"] / 100.0
        surface_required = 19.057231 * equal
        cloud_required = 24.666077 * equal
        key = f"{row['target_fps']}FPS" + (f"_{row['reserve_percent']}RESERVE" if row["reserve_percent"] else "")
        target_lines.append(
            f"{key}_POSSIBLE=NO\n"
            f"{key}_GPU_BUDGET_MS={n(row['gpu_budget_ms'])}\n"
            f"{key}_FIELD_REQUIRED_MS=66.582 [THEORETICAL_UPPER_BOUND]\n"
            f"{key}_SURFACE_TESSERA_REQUIRED_REUSE_PERCENT={n(row['equal_reuse_required_percent'])}% if Surface and Cloud use the same ratio\n"
            f"{key}_SURFACE_TESSERA_REQUIRED_MS={n(surface_required)} (available disjoint maximum 19.057)\n"
            f"{key}_CLOUD_VOLUME_REUSE_PERCENT={n(row['equal_reuse_required_percent'])}% at equal ratio\n"
            f"{key}_CLOUD_REQUIRED_MS={n(cloud_required)} (available destructive maximum 24.666; accepted safe=0)\n"
            f"{key}_SHADOW_MS=5.633 static-only [DEVICE_MEASURED]\n"
            f"{key}_SHORTFALL_AT_100_100_MS={n(row['shortfall_even_at_100_100_ms'])}\n"
        )

    text = f"""SOLUM — SURFACE/VOLUME TESSERA PATH TO 40 FPS — ZERO-BUILD PROBE

VERDICT=SURFACE_VOLUME_TESSERA_THEORY_INSUFFICIENT
APK_BUILD=NOT_RUN
FILAMENT_BUILD=NOT_RUN
PRODUCTION_CODE_CHANGED=NO
CONFIGURATIONS_EVALUATED={data['configurations_evaluated']}

SHORT ANSWER
Даже Perfect Field + 90% Surface reuse + 90% Cloud reuse + safe Shadow оставляют {n(models['THEORETICAL_90_90']['final_gpu_ms'])} ms = {n(models['THEORETICAL_90_90']['model_fps'])} model FPS.
Даже абсолютные 100% Surface + 100% Cloud оставляют {n(models['ABSOLUTE_100_100']['final_gpu_ms'])} ms = {n(models['ABSOLUTE_100_100']['model_fps'])} model FPS.
Следовательно Surface/Volume Tessera сами по себе не дают 40 FPS. При невозможных 100%+100% всё ещё нужен новый quality-safe owner минимум 10.165 ms.
IMPORTANT_CORRECTION=Исходные 58.514 ms уже содержали 20.374 ms старого PERFECT_TESSERA credit. Добавлять Surface Tessera поверх него нельзя: это double counting. В этом probe старый aggregate credit заменён точным disjoint no-vegetation Main Color envelope 19.057 ms.

FIRST-REMOVAL ACCOUNTING
SOURCE_GPU=151.103 ms [DEVICE_MEASURED]
FIELD_VEGETATION_TOTAL_BOUND=66.582 ms [DEVICE_DERIVED/THEORETICAL PERFECT]
SOURCE_MAIN_COLOR=65.935 ms [DEVICE_MEASURED]
VEGETATION_MAIN_COLOR=46.878 ms [DEVICE_DERIVED; already owned by FIELD, never credited again]
NON_VEGETATION_MAIN_COLOR_SURFACE_ENVELOPE=19.057 ms [DEVICE_MEASURED]
CLOUD_CAUSAL_DESTRUCTIVE_BOUND=24.666 ms [DEVICE_DERIVED; quality-safe accepted saving=0]
SHADOW_SAFE_STATIC=5.633 ms [DEVICE_MEASURED]
MAX_DISJOINT_SURFACE_PLUS_CLOUD=43.723 ms

MAIN COLOR STABILITY TRUTH
stable_surface_material=UNKNOWN subset of 19.057 ms
stable_diffuse_IBL=UNKNOWN subset of 19.057 ms; invalidated by light change
current_view_specular=UNKNOWN cost; MUST_REMAIN_CURRENT
current_visibility_depth_disocclusion=UNKNOWN cost; MUST_REMAIN_CURRENT
dynamic_vegetation=46.878 ms Main Color, but FIELD is first owner
dynamic_actors=UNKNOWN; MUST_REMAIN_CURRENT
light_shadow_delta=Main Color part UNKNOWN; separate static Shadow saving 5.633 ms
SSR_refraction_other=UNKNOWN; MUST_REMAIN_CURRENT
LAW=These UNKNOWN components are not additive and receive zero conservative saving.

CLOUD STABILITY TRUTH
WORLD_STABLE_VOLUME=UNKNOWN subset of 24.666 ms
WEATHER_DELTA=UNKNOWN; weather/light revision invalidates affected volume
CURRENT_VIEW=UNKNOWN; reconstruct/composite/current camera remain current
SAFE_ACCEPTED_REUSE=0 ms

REUSE SAFETY CLASSIFICATION
PHYSICALLY_SAFE=Only 0% is currently device-proven. Nonzero values below are architectural plausibility, not accepted safety.
STATIC: Surface 30/40/50/60/70%=PLAUSIBLE; 80/90%=UNSUPPORTED. Cloud 25/50/70%=PLAUSIBLE; 80/90%=UNSUPPORTED.
CAMERA_ROTATE: Surface 30/40/50%=PLAUSIBLE; 60/70/80/90%=UNSUPPORTED. Cloud 25/50%=PLAUSIBLE; 70/80/90%=UNSUPPORTED.
CAMERA_TRANSLATE: Surface 30/40%=PLAUSIBLE; 50/60/70/80/90%=UNSUPPORTED. Cloud 25/50%=PLAUSIBLE; 70/80/90%=UNSUPPORTED.
ACTOR_MOVE: Surface 30/40/50%=PLAUSIBLE; 60/70/80/90%=UNSUPPORTED. Cloud 25/50/70%=PLAUSIBLE; 80/90%=UNSUPPORTED.
LIGHT_CHANGE: Surface 30%=PLAUSIBLE; 40/50/60/70/80/90%=UNSUPPORTED. Cloud 25%=PLAUSIBLE; 50/70/80/90%=UNSUPPORTED.

MODEL CLASSES
CONSERVATIVE={n(models['CONSERVATIVE']['final_gpu_ms'])} ms / {n(models['CONSERVATIVE']['model_fps'])} model FPS; UNKNOWN Field/Surface/Cloud saving=0, static Shadow only [REPLAY_BOUNDED]
REALISTIC_CURRENT_EVIDENCE={n(models['REALISTIC_CURRENT_EVIDENCE']['final_gpu_ms'])} ms / {n(models['REALISTIC_CURRENT_EVIDENCE']['model_fps'])} model FPS; historical Field + Shadow, Surface/Cloud unknown=0 [COUNTERFACTUAL_MODEL]
PLAUSIBLE_STATIC_70_70={n(models['PLAUSIBLE_STATIC_70_70']['final_gpu_ms'])} ms / {n(models['PLAUSIBLE_STATIC_70_70']['model_fps'])} model FPS [THEORETICAL]
THEORETICAL_90_90={n(models['THEORETICAL_90_90']['final_gpu_ms'])} ms / {n(models['THEORETICAL_90_90']['model_fps'])} model FPS [UNSUPPORTED]
ABSOLUTE_100_100={n(models['ABSOLUTE_100_100']['final_gpu_ms'])} ms / {n(models['ABSOLUTE_100_100']['model_fps'])} model FPS [THEORETICAL_UPPER_BOUND]

TARGET REQUIREMENTS
{''.join(target_lines)}
REMAINING OWNER
AT_100_100_FINAL_GPU_MS=35.165
KNOWN_POST_UPSCALE_MS=9.055 [DEVICE_MEASURED, scene-coupled]
OTHER_REMAINING=Structure + current visibility/view shading + transparent/SSAO/other/backend [exact exclusive split UNKNOWN]
MINIMUM_NEW_OWNER_FOR_40_MS=10.165
MINIMUM_NEW_OWNER_FOR_40_PLUS_10_RESERVE_MS=12.437
MINIMUM_NEW_OWNER_FOR_40_PLUS_20_RESERVE_MS=14.331
MINIMUM_NEW_OWNER_FOR_50_MS=15.165
MINIMUM_NEW_OWNER_FOR_60_MS=18.498

FALSIFICATION
Perfect Field=credited full 66.582 ms.
Surface 80–90%=tested but UNSUPPORTED; 90% gives 17.152 ms.
Cloud 80–90%=tested but UNSUPPORTED; 90% gives 22.199 ms.
Safe Shadow=credited 5.633 ms.
Final at 90/90=39.537 ms >25.000 ms.
Final at absolute 100/100=35.165 ms >25.000 ms.
PROBE_VALUE_GATE=FAILED.

BEST ARCHITECTURAL INTERPRETATION
Surface Tessera and Volume Tessera can still be useful contributors, but they are not a complete 40 FPS architecture.
Do not implement them as the next large patch until an additional >=10.165 ms quality-safe post/Structure/current-view/backend owner is identified, and until nonzero reuse validity becomes device-proven.

FILES
JSON=/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/surface_volume_tessera_probe.json
GRID=/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/surface_volume_tessera_grid.csv
REQUIREMENTS=/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/surface_volume_tessera_requirements.csv
SAFETY=/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/surface_volume_tessera_reuse_safety.csv

NEXT_EXACT_ACTION=STOP Surface/Volume Tessera as a standalone 40 FPS claim; identify one disjoint >=10.165 ms quality-safe remaining renderer owner before any implementation authorization.
NEXT_EXACT_ACTION_EXECUTED=NO
"""
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
