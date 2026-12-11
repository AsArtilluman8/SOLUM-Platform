#!/usr/bin/env python3
"""Bounded same-native material-program probe; no proxy-to-FPS extrapolation."""
import argparse
import collections
import json
from pathlib import Path

from analyze_caelion_p1_same_process import timings
from analyze_device_twin_v3_aba import image_similarity, stage_card


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    names = ('A0_NATIVE_SOURCE', 'B_OPTIMIZED', 'A1_NATIVE_SOURCE')
    stages = {}
    for name in names:
        path = args.root / name
        raw = json.loads((path / 'termux_full_scene_metrics.json').read_text())
        overlay = json.loads((path / 'device_twin_overlay_receipt.json').read_text())
        stages[name] = dict(truth=stage_card(path), timings=timings(raw['gpuProfile']),
                            native=overlay['nativeLibraries'])
    fields = ('backend', 'frameContextHash', 'context', 'scenario', 'codeId',
              'sceneEntities', 'sceneRenderables', 'vegetationInstances', 'vegetationGroups')
    a, b, z = (stages[n] for n in names)
    mismatch = {n: [k for k in fields if stages[n]['truth'][k] != a['truth'][k]]
                for n in names}
    native_match = all(stages[n]['native'] == a['native'] for n in names)
    stats = [stage['timings']['ownersMs'] for stage in (a, b, z)]
    comparisons = {}
    for owner in stats[0].keys() & stats[1].keys() & stats[2].keys():
        if not all('p50' in s[owner] for s in stats):
            continue
        x, y, w = (s[owner]['p50'] for s in stats)
        ref = (x + w) / 2
        comparisons[owner] = dict(sourceMidpointMs=ref, candidateMs=y,
            rawNetMs=ref-y, anchorDriftPercent=100*abs(w-x)/max(x, 1e-9),
            minimumAnchorSavingMs=min(x, w)-y)
    rows = [line.split('\t') for line in (args.root/'program_receipt.tsv').read_text().splitlines()]
    admitted = [r for r in rows if r[1] == 'PREPARED_PROGRAM_ACTUAL']
    image = image_similarity(args.root/names[0]/'termux_full_scene_source.png',
                             args.root/names[1]/'termux_full_scene_source.png')
    restored_image = image_similarity(args.root/names[0]/'termux_full_scene_source.png',
                                      args.root/names[2]/'termux_full_scene_source.png')
    failures = []
    if any(mismatch.values()) or not native_match:
        failures.append('SOURCE_CANDIDATE_PARITY_MISMATCH')
    if not admitted:
        failures.append('NO_OPTIMIZED_PROGRAM_ACTUAL')
    for n, s in stages.items():
        integrity = s['timings']['profileIntegrity']
        if integrity.get('errorScopes', 0) or integrity.get('droppedScopes', 0):
            failures.append(n + ':QUERY_ERRORS_OR_DROPPED_SCOPES')
    for owner in ('FRAME', 'MAIN_COLOR'):
        if owner not in comparisons:
            failures.append(owner + ':MISSING_GPU_OWNER')
        elif comparisons[owner]['anchorDriftPercent'] > 5:
            failures.append(owner + ':SOURCE_DRIFT_OVER_5_PERCENT')
        elif min(s[owner]['n'] for s in stats) < 16:
            failures.append(owner + ':INSUFFICIENT_GPU_SAMPLES')
    if image.get('ssim') is None:
        failures.append('IMAGE_COMPARISON_UNAVAILABLE')
    if image.get('ssim', 1) < .990:
        verdict = 'KILL_STATIC_QUALITY'
    elif failures:
        verdict = 'INCONCLUSIVE_NO_PROMOTION'
    else:
        net = comparisons['FRAME']['rawNetMs']
        # Net must exceed both source drift and the minimum physical-value gate.
        uncertainty = abs(stats[0]['FRAME']['p50'] - stats[2]['FRAME']['p50'])
        if net >= 5 and net > uncertainty:
            verdict = 'PHYSICAL_VALUE_CANDIDATE_MOTION_VISUAL_REVIEW_REQUIRED'
        elif net >= 2 and net > uncertainty:
            verdict = 'SUPPORTING_ONLY_NO_ARCHITECTURE_ROLLOUT'
        else:
            verdict = 'KILL_NO_MEANINGFUL_NET_VALUE'
    result = dict(schema='solum.post_specialized_program.analysis/v1', stages=stages,
        comparisons=comparisons, image=image, sourceRestoreImage=restored_image,
        parityMismatches=mismatch, nativeMatch=native_match,
        programReasons=dict(collections.Counter(r[1] for r in rows)),
        admittedProgramIds=sorted(set(r[0] for r in admitted)),
        failures=failures, verdict=verdict, presentedFps='NOT_MEASURED_HEADLESS',
        liveAssetImporter='NOT_IMPLEMENTED_PROBE_ONLY', motionQuality='NOT_TESTED',
        exactPerOwnerOverheadMs='NOT_SEPARATELY_MEASURED_INCLUDED_IN_FRAME',
        preparation='OFFLINE_PER_CONTENT_ID_SEE_material_programs/preparation.json')
    (args.root/'analysis.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'stages'}, indent=2))


if __name__ == '__main__':
    main()
