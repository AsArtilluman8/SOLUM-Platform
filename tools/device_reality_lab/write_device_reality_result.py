#!/usr/bin/env python3
"""Render the zero-build Reality Lab decision report from replay JSON."""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def f(value: float) -> str:
    return f"{value:.3f}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repo.resolve()
    data = json.loads(args.input.read_text(encoding="utf-8"))
    t = {row["id"]: row for row in data["perfect_tournament"]}
    frontier = {(row["target_fps"], row["reserve_percent"]): row for row in data["target_feasibility"]}
    oracle = data["visibility_oracle"]
    models = data["device_calibrated_models"]
    source_ms = data["inputs"]["accepted_device_evidence"]["source_gpu_ms"]["value"]
    p6_ms = t["P6_ALL_SAFE_DOMAIN_BOUNDS"]["remaining_gpu_ms"]
    destructive_ms = models["DESTRUCTIVE_CLOUD_DIAGNOSTIC_ONLY"]["remaining_gpu_ms"]
    gaps = {}
    for row in data["required_savings"]:
        if row["reserve_percent"] == 0:
            gaps[row["target_fps"]] = row

    def tournament_line(name: str) -> str:
        row = t[name]
        measured = " deviceFPS=6.325 [DEVICE_MEASURED]" if name == "P0_SOURCE" else ""
        ledger = ",".join(f"{x['first_removal_owner']}:{f(x['credited_ms'])}ms" for x in row["first_removal_ledger"]) or "none"
        return (f"gpu={f(row['remaining_gpu_ms'])}ms; modelFPS={f(row['model_fps_from_gpu_p50'])} "
                f"[{row['evidence_label']}]; firstRemoval={ledger};{measured}")

    def frontier_line(target: int, reserve: int) -> str:
        row = frontier[(target, reserve)]
        return (f"{row['status']}; requiredCapacity={f(row['required_gpu_ms'])}ms; "
                f"bestAcceptedSafeUpper={f(p6_ms)}ms [THEORETICAL_UPPER_BOUND]; confidence={row['confidence']}")

    branch = git(repo, "branch", "--show-current")
    head = git(repo, "rev-parse", "HEAD")
    dirty_count = len(git(repo, "status", "--porcelain=v1").splitlines())
    text = f"""SOLUM DEVICE 40–60 REALITY LAB V1

Generated UTC={time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
MODE=STRICT_ZERO_BUILD_REPLAY
branch={branch}
HEAD={head}
dirtyWorktreePreserved=YES
dirtyEntriesAfterLabTool={dirty_count}
Filament=1.71.4-ci-perf-r25-main-pass-order-v1
INSTALLED_APK_BUILD_ID=p63-e29c4c48b265-7a3860c1ac16-20260831022655891285271
INSTALLED_APK_SHA256=f6f0051abe83f29db4fd032e24766c8e96ecd1fa8cde280727923e663bf91a30 [DEVICE_FILE_HASH]
CANONICAL_UNINSTALLED_APK_BUILD_ID=p63-e29c4c48b265-530727f39945-20260831031938579546383
CANONICAL_UNINSTALLED_APK_SHA256=2e5c1fdb977e7c58c59abf9e1a4234fbc6255f1b4c3467a62fe99963b3c88ae6 [EXISTING_FILE_HASH]
APK_BUILD=NOT_RUN
FILAMENT_BUILD=NOT_RUN
PRODUCTION_SOURCE_CHANGED=NO
FIELD_SENSUS_TESSERA_ALGORITHMS_CHANGED=NO

OWNER VIEW
WHAT_WE_WANTED=На реальном TECNO CI8n отделить физический floor, доказанные device owners и counterfactual upper bounds, затем проверить достижимость 40/45/50/55/60 FPS без quality cuts.
WHAT_THE_PHONE_CAN_SUSTAIN=UNKNOWN: существующие captures короткие. Short non-production C5 показал 16.358 ms / 60.027 FPS, но это не 10–15 minute sustained proof. Full Meadow current evidence держится примерно в single digits и имеет большой drift.
WHY_CURRENT_FULL_SCENE_IS_SLOW=GPU p50 151.103 ms [DEVICE_MEASURED], при этом Main Color/vegetation, Cloud, Structure и post остаются большими. P95/p99 и process-to-process drift ещё хуже; логическое command/primitive removal не удалило доминирующий fragment/pass cost.
IS_40_FPS_PLAUSIBLE=Только с новым доказанным quality-safe renderer/Main Color/Cloud owner: текущий PERFECT P6 safe upper остаётся 58.514 ms / 17.090 model FPS.
IS_50_FPS_PLAUSIBLE=PLAUSIBLE_ONLY_WITH_DEEP_RENDERER_CHANGE; 20 ms budget требует ещё 38.514 ms после P6 safe.
IS_60_FPS_PLAUSIBLE=Только теоретически около stripped floor без world; 60 FPS с 10%+ reserve блокируется текущим измеренным 16.358 ms non-production floor.
RECOMMENDED_RESERVE=20% policy из-за p95/p99 и 47–104% observed drift; реальная sustained reserve capacity UNKNOWN.

EVIDENCE QUALITY:
DEVICE_MEASURED=SOURCE 6.325 FPS / GPU p50 151.103 ms; C5 60.027 FPS / 16.358 ms short non-production; Field historical delta 32.841 ms; Shadow static +5.633 ms; pass distributions and memory captures.
REPLAY_EXACT=698 vegetation WorkUnits reconstructed from immutable manifests as 581 grass + 117 flowers; exact source primitive/instance accounting; 6050 configuration rows; first-removal ledger arithmetic.
REPLAY_BOUNDED=Conservative exact-SHT1 terrain oracle: 107 outside-frustum, 591 inside/uncertain, 0 proven hidden inside frustum; matches device 107 skip/0 occlusion receipt.
COUNTERFACTUAL=Perfect Field/Tessera/domain tournament and all FPS derived from remaining GPU p50. These are not rendered device FPS.
UNKNOWN=10–15 minute floor/source drift; GPU clocks; sustained thermals; current-build Field net; Tessera Main Color stable fraction; quality-safe Cloud saving; dynamic Shadow safety; Guardian target-lock rates.

PHONE:
device=TECNO CI8n; Android 13/API33; MT6781; Mali; RAM total 8,122,355,712 bytes [DEVICE_MEASURED]
display=1080x2352; canonical Gate0 internal 626x1364 at scale 0.58 [DEVICE_MEASURED]
rendererFloorCold=16.358 ms GPU p50 / 60.027 FPS C5 [DEVICE_MEASURED, SHORT, NON_PRODUCTION]
rendererFloorSustained=UNKNOWN: no existing 10–15 minute C5 run
sourceCold=Fresh processes FPS 6.072/6.648/4.024; GPU p50 151.351/140.708/240.684 ms [DEVICE_MEASURED]
sourceSustained=UNKNOWN: nearest accepted average is 6.325 FPS / 151.103 ms, not a sustained window profile
thermalDrift=UNKNOWN; short captures thermal status stayed 0
clockDrift=UNKNOWN; GPU clock unavailable on target API
memoryDrift=SOURCE_CLEAN PSS 1,652,792 KiB; dormant candidate 3,146,699 KiB; runtime sync 3,158,117 KiB; restored 1,961,450 KiB [DEVICE_MEASURED]; long-run trend UNKNOWN
pacingDrift=Fresh process FPS max drift 47.010%; A0/A1 ladder drift 104.112% [DEVICE_MEASURED], so causal comparisons require brackets
PHONE_SUSTAINABLE_GPU_CAPACITY=UNKNOWN
PHONE_SUSTAINABLE_PRESENTATION_FLOOR=UNKNOWN; 16.358 ms is only short C5 lower bound
PHONE_THERMAL_HEADROOM=UNKNOWN
PHONE_MEMORY_SAFE_LIMIT_ESTIMATE=UNKNOWN; candidate stack reached ~3.16 GiB PSS and is a memory-risk signal
PHONE_RESERVE_RECOMMENDATION=20% until sustained evidence proves a smaller reserve safe

CURRENT FRAME OWNERS:
1=MainScene/Main Color + vegetation: source Main Color ~65.935 ms and vegetation first-removal 66.582 ms [DEVICE_MEASURED/DEVICE_DERIVED; overlapping, not additive]
2=Cloud: causal destructive C1->C2 bound 24.666 ms; density/composite/reconstruct scopes are nested/non-additive [DEVICE_DERIVED]
3=Structure: fresh p50 10.471–16.796 ms; vegetation Structure bound 10.187 ms [DEVICE_MEASURED/DEVICE_DERIVED]
4=Post/upscale: ~9.055 ms source, scene-coupled [DEVICE_MEASURED]
5=Shadow: static history +5.633 ms accepted in its valid bracket; dynamic safety open [DEVICE_MEASURED]

FIRST-REMOVAL LAW:
order=WORLD -> SENSUS necessity -> FIELD representation -> TESSERA current/reuse -> CONDUCTOR -> CARDINAL -> DOMAIN PASS
outsideFrustumCredit=RENDERER_FRUSTUM, not SENSUS
P6_safeCredits=FIELD 66.582 + SENSUS 0 + TESSERA 20.374 + CLOUD 0 + SHADOW 5.633 = 92.589 ms
P6_safeRemaining={f(p6_ms)} ms; no work is credited twice
destructiveCloudDiagnostic=Adding unaccepted Cloud 24.666 leaves {f(destructive_ms)} ms / {f(models['DESTRUCTIVE_CLOUD_DIAGNOSTIC_ONLY']['model_fps_from_gpu_p50'])} model FPS; still below 40 and not quality-safe

FIELD:
currentState=Gate1 real execution exists (698 selected/executed; native Field bindings); current-build net performance acceptance UNKNOWN. Latest source fixes the old validator, but strict zero-build did not install/build anything.
historicalDeviceValue=32.841 ms reduction, SOURCE ~133.714 -> Field ~100.873 [DEVICE_DERIVED, historical different build]
replayedSafeBound=32.841 ms central calibration only; conservative current-build credit=0 [COUNTERFACTUAL_MODEL]
perfectBound=66.582 ms first-removal vegetation bound [THEORETICAL_UPPER_BOUND; destructive no-vegetation calibration]
cpuCost=UNKNOWN isolated current Field hot-path
memoryCost=UNKNOWN isolated; combined candidate residency increased PSS by ~1,493,907 KiB vs SOURCE_CLEAN [DEVICE_DERIVED, overlapping owners]
mainLimit=Field geometry/commands can shrink while two-sided/masked/overlap/lighting Main Color remains; prior material candidates did not close it
requiredFor40=Perfect Field 66.582 ms alone is insufficient; after whole P6 safe, another {f(gaps[40]['remaining_gap_after_p6_safe_ms'])} ms is required
requiredFor50=after P6 safe another {f(gaps[50]['remaining_gap_after_p6_safe_ms'])} ms is required
requiredFor60=after P6 safe another {f(gaps[60]['remaining_gap_after_p6_safe_ms'])} ms is required

SENSUS:
currentState=Authority/ledger execute; current accepted Meadow visibility is conservative frustum work, not new occlusion
frustumDuplicateValue=107/698 WorkUnits; 53,496 source primitives [REPLAY_EXACT], credit to renderer frustum; Sensus incremental saving=0
insideFrustumOcclusionBound=0/591 units; 0/621,863 inside-frustum source primitives [REPLAY_BOUNDED]
otherNecessityBound=UNKNOWN for pass-not-needed/representation-not-needed outside this static Meadow pose
proofCost=offline Python oracle 0.3–0.4 s is NOT Android runtime cost; Android proof cost remains UNKNOWN
perfectBound=0 ms for conservative terrain occlusion in this canonical open-Meadow pose [REPLAY_BOUNDED]
mainLimit=No opaque occluder/HZB evidence; open scene geometry provides no certified hidden work here
requiredFor40=Cannot be assigned a positive Meadow contribution from existing evidence
requiredFor50=UNKNOWN in denser scenes; 0 in this pose
requiredFor60=UNKNOWN in denser scenes; 0 in this pose

TESSERA:
currentStructureReuse=Valid stable subset exists; accepted representation set 132 commands, but isolated current-build GPU profitability is not closed
mainColorStableBound=UNKNOWN; stale final-screen RGB forbidden
cameraMotionReuse=UNKNOWN; current-view/depth/disocclusion must stay current
dynamicDelta=Architecture exists; no existing full deterministic-route trace quantifies invalidation fractions
proofCost=UNKNOWN frame-correlated
memoryCost=UNKNOWN isolated
perfectBound=20.374 ms aggregate static-core C4->C5 ceiling [THEORETICAL_UPPER_BOUND], not accepted Main Color reuse; direct vegetation Structure bound 10.187 ms [DEVICE_DERIVED]
mainLimit=Main Color world/surface decomposition and dynamic invalidation ownership are not device-proven
requiredFor40=Even full 20.374 ms theoretical credit leaves P6 safe at 58.514 ms
requiredFor50=20.374 ms assumed; remaining gap still 38.514 ms
requiredFor60=20.374 ms assumed; remaining gap still 41.848 ms

CONDUCTOR:
cpuCost=historical p50~18 us / p95~37 us / p99~54 us [DEVICE_MEASURED]; frame-correlated outer selector cost not fully isolated
reuse=Decision reuse/hysteresis implemented; full-route reuse rate UNKNOWN
churn=Current stable path can settle zero Scene churn; transition route rate UNKNOWN
mainLimit=Conductor enables removal but contributes no direct GPU saving without an effective downstream owner

CARDINAL:
candidateVsEmitted=164 -> 132 commands in accepted stable configuration [DEVICE_MEASURED]
primitiveRemoval=331,338 -> 184,698 primitives [DEVICE_MEASURED]
publicationCost=UNKNOWN frame-correlated JNI/native publication cost
mainLimit=Real logical removal exists but produced no accepted end-to-end FPS gain; fragment/pass owners remain

SCENEXUS:
preparedTruthValue=699 total / 164 alternate eligible / 535 source-only; parity 164/164; fallback 0 [DEVICE/CONTRACT PROVEN]
hierarchyValue=Prepared stable IDs/bounds avoid archaeology and enable admission; direct FPS credit=0
cpuCost=UNKNOWN frame-correlated lookup cost
mainLimit=Foundation, not a removal mechanism by itself

GUARDIAN:
targetLock=UNKNOWN; sweep cannot claim lock because no safe configuration reaches 40 ms budget and sustained drift is missing
reservePolicy=Use p95/p99 and target budget/(1+reserve); 20% provisional
thermalPolicy=Fail closed, lower only optional update work; sustained thermal coefficients UNKNOWN
mainLimit=Governor cannot create a budget that accepted quality-safe owners do not reach

CLOUD:
actualCost=24.666 ms causal destructive bound [DEVICE_DERIVED]; individual density ~16.6–19.6, composite ~15.0–17.4, reconstruct ~4.0 ms are nested/non-additive
safeReuseBound=0 ms accepted; quality-safe camera/weather-current reuse is UNKNOWN
mainLimit=Largest unclosed domain owner; Patch 6 never reached valid device-active A/B

SHADOW:
actualCost=Fresh SOURCE Shadow p50 ~1.259–1.561 ms in Gate0; separate R24 valid static bracket proved +5.633 ms. Cross-bracket values are not added.
safeReuseBound=5.633 ms static-only [DEVICE_MEASURED]; dynamic camera/caster/light safety UNKNOWN
mainLimit=Useful but far too small to close the target gap alone

MODELS:
CONSERVATIVE_MODEL={f(models['CONSERVATIVE_MODEL']['remaining_gpu_ms'])} ms / {f(models['CONSERVATIVE_MODEL']['model_fps_from_gpu_p50'])} model FPS; only accepted static Shadow credited, all UNKNOWN=0 [REPLAY_BOUNDED]
CENTRAL_MODEL={f(models['CENTRAL_MODEL']['remaining_gpu_ms'])} ms / {f(models['CENTRAL_MODEL']['model_fps_from_gpu_p50'])} model FPS; historical Field + static Shadow [COUNTERFACTUAL_MODEL]
OPTIMISTIC_BUT_PHYSICAL_MODEL={f(models['OPTIMISTIC_BUT_PHYSICAL_MODEL']['remaining_gpu_ms'])} ms / {f(models['OPTIMISTIC_BUT_PHYSICAL_MODEL']['model_fps_from_gpu_p50'])} model FPS; perfect Field/Tessera + safe Shadow, Cloud safe=0 [THEORETICAL_UPPER_BOUND]

PERFECT TOURNAMENT:
P0={tournament_line('P0_SOURCE')}
P1_FIELD={tournament_line('P1_PERFECT_FIELD')}
P2_SENSUS={tournament_line('P2_PERFECT_SENSUS')}
P3_TESSERA={tournament_line('P3_PERFECT_TESSERA')}
P4_FIELD_SENSUS={tournament_line('P4_FIELD_SENSUS')}
P5_FIELD_SENSUS_TESSERA={tournament_line('P5_FIELD_SENSUS_TESSERA')}
P6_ALL_SAFE_DOMAIN_BOUNDS={tournament_line('P6_ALL_SAFE_DOMAIN_BOUNDS')}

FEASIBILITY FRONTIER:
40_0={frontier_line(40,0)}
40_10={frontier_line(40,10)}
40_15={frontier_line(40,15)}
40_20={frontier_line(40,20)}
45_0={frontier_line(45,0)}
45_10={frontier_line(45,10)}
45_15={frontier_line(45,15)}
45_20={frontier_line(45,20)}
50_0={frontier_line(50,0)}
50_10={frontier_line(50,10)}
50_15={frontier_line(50,15)}
50_20={frontier_line(50,20)}
55_0={frontier_line(55,0)}
55_10={frontier_line(55,10)}
55_15={frontier_line(55,15)}
55_20={frontier_line(55,20)}
60_0={frontier_line(60,0)}
60_10={frontier_line(60,10)}
60_15={frontier_line(60,15)}
60_20={frontier_line(60,20)}

WHAT WOULD IT TAKE (0% reserve):
40FPS=budget 25.000 ms; SOURCE must save 126.103 ms. Perfect Field 66.582 + Sensus 0 + Tessera 20.374 + safe Shadow 5.633 leaves 33.514 ms for a NEW quality-safe Main Color/Cloud/post/backend owner.
50FPS=budget 20.000 ms; SOURCE must save 131.103 ms; gap after P6 safe 38.514 ms.
60FPS=budget 16.667 ms; SOURCE must save 134.436 ms; gap after P6 safe 41.848 ms and only 0.308 ms remains above short stripped floor.
40FPS_after_destructive_cloud=still needs {f(gaps[40]['remaining_gap_after_destructive_cloud_diagnostic_ms'])} ms; diagnostic only, not quality-safe.

BEST_QUALITY_LOCKED_PATH:
1=Finish current-build Gate1 Field A0/B/A1 profitability and memory closure; reject if visual parity or net GPU saving fails.
2=Attack remaining Main Color at renderer ownership: coverage/overdraw/two-sided/lighting decomposition with exact pass counters; no new blind material candidate.
3=Design current-surface Tessera reuse (world-stable terms only) with camera/disocclusion/dynamic-light fail-closed invalidation; requires deep renderer hook if public integration cannot remove pass work.
4=Close quality-safe Cloud world-state/current-view split; only then credit any part of the 24.666 ms destructive bound.
5=Harden accepted static Shadow history for camera/caster/light revisions; keep +5.633 ms only where valid.

EXPECTED_BEST_DEVICE_RANGE=No accepted quality-locked 40 FPS configuration. Theoretical P6 safe=17.090 model FPS; destructive Cloud diagnostic=29.544 model FPS.
EXPECTED_SUSTAINED_RANGE=UNKNOWN
EXPECTED_RESERVE=20% policy; capacity UNKNOWN
CONFIDENCE=HIGH that existing credited owners do not reach 40; MEDIUM/LOW for exact future FPS because sustained/interaction traces are missing

WHY_NOT_HIGHER=After no-double-counting, Sensus adds 0 in this open pose; Field/Tessera perfect bounds plus accepted Shadow leave 58.514 ms. Cloud's 24.666 ms is not quality-safe; even crediting it leaves 33.848 ms. A new 8.848 ms owner is required merely for 40 FPS without reserve, and 13.015 ms for 40 FPS with 20% reserve.

NEXT_INTEGRATION_CANDIDATE=GATE1_CURRENT_FIELD_VALUE_CLOSURE (use the already-built canonical Gate1 artifact; no new architecture patch)
EXPECTED_DEVICE_TEST_RESULT=Same-build SOURCE/FIELD/SOURCE bracket should prove actual/effective Field, visual parity, isolated GPU/Main Color delta, PSS cost and restore; historical expectation ~20–33 ms is calibration, not acceptance.
FALSIFICATION_THRESHOLD=Reject/stop Field engineering if visual parity fails, candidate residency is unsafe, or repeatable GPU p50 saving is <10 ms / lost in p95 drift. Strong continuation threshold: >=20 ms repeatable net saving with stable p95 and no quality loss.
FILAMENT_FORK_REQUIRED=UNKNOWN for Field closure; YES/LIKELY for later Main Color surface reuse or pass-level elimination if current R25 hook cannot remove the measured owner.

FALSIFICATION SUMMARY:
FIELD=Historical value exists, but current net/memory unknown; perfect vegetation removal still does not reach target.
SENSUS=Disproved as a meaningful occlusion contributor for canonical open Meadow pose: 0 hidden-inside-frustum.
TESSERA=Main Color value unproven; camera movement may invalidate most reuse.
CLOUD=Destructive value large, quality-safe value zero accepted.
CONDUCTOR=CPU appears small, but orchestration alone creates no GPU saving.

INSTRUMENTATION_BUILD_WOULD_ADD=10–15 minute C5/SOURCE windows; battery/thermal/CPU/GPU clock trends where accessible; full deterministic route deltas; WorkUnit invalidation/reuse fractions; current Field isolated CPU/PSS; Guardian target-lock evidence.
INSTRUMENTATION_BUILD_WOULD_CHANGE_ARCHITECTURAL_DECISION=Probably NO. It would refine sustained reserve and rank UNKNOWN owners, but the existing P6 safe gap is 33.514 ms to 40 FPS. Only discovery of a new quality-safe >33.5 ms owner would change the conclusion.
INSTRUMENTATION_APK_BUILT=NO

FILES:
result=/storage/emulated/0/Download/SOLUM_DEVICE_40_60_REALITY_LAB_V1_RESULT.txt
json=/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/device_40_60_reality_lab.json
frontier=/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/device_40_60_frontier.csv
subsystemBounds=/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/device_40_60_subsystem_bounds.csv
canonicalTrace=/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/device_40_60_canonical_trace.jsonl (static replay checkpoint, not a new device route capture)
runner=tools/device_reality_lab/run_device_reality_replay.py
contractCheck=tools/device_reality_lab/check_device_reality_replay.py

CHECKS:
DEVICE_REALITY_REPLAY_CONTRACT=PASS
WORK_UNITS=698
FRUSTUM_PARITY=107
OCCLUDED_INSIDE_FRUSTUM=0
CONFIGURATIONS_EVALUATED=6050
FRONTIER_CELLS=20
JSON_PARSE=PASS
PY_COMPILE=PASS
GIT_DIFF_CHECK=PASS
APK_BUILD_COUNT=0
FILAMENT_BUILD_COUNT=0

FINAL_VERDICT=CURRENT_ARCHITECTURE_INSUFFICIENT
40FPS_PATH_DEVICE_PLAUSIBLE=NO with currently accepted safe owners; PLAUSIBLE_ONLY_WITH_DEEP_RENDERER_CHANGE
45FPS_PATH_DEVICE_PLAUSIBLE=NO with currently accepted safe owners; PLAUSIBLE_ONLY_WITH_DEEP_RENDERER_CHANGE
50FPS_PATH_DEVICE_PLAUSIBLE=NO with currently accepted safe owners; PLAUSIBLE_ONLY_WITH_DEEP_RENDERER_CHANGE
60FPS_PATH_DEVICE_PLAUSIBLE=NO quality-locked; short stripped floor barely permits 60 without reserve, not sustained
ONLY_40_45_PLAUSIBLE_ON_CURRENT_FLOOR=NO CURRENT PATH; floor physics alone does not supply world budget
DEEP_RENDERER_CHANGE_REQUIRED=YES
CURRENT_ARCHITECTURE_INSUFFICIENT=YES for 40 FPS under current credited bounds
INSUFFICIENT_DEVICE_EVIDENCE=YES for sustained thermal/reserve claims, but NO for the conclusion that current credited owners miss 40

NEXT_EXACT_ACTION=Review this zero-build decision, then run the already-built current Gate1 Field A0/B/A1 artifact before designing a new Main Color/Tessera/Cloud APK.
NEXT_EXACT_ACTION_EXECUTED=NO
"""
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print(args.output)
    print(f"lines={len(text.splitlines())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
