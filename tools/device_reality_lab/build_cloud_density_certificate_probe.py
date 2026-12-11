#!/usr/bin/env python3
"""Bounded Cloud shader probe. Generated packages never replace production assets.

The retained same-process runner toggles only reserved cloudRender0.y. A and B use the
same compiled packages and native library. No formation/erosion/ray quality changes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def once(source, needle, replacement):
    if source.count(needle) != 1:
        raise ValueError('SOURCE_CONTRACT_COUNT:' + needle[:70])
    return source.replace(needle, replacement)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    root = Path(__file__).resolve().parents[2]
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    source_path = root/'apps/engine/src/main/materials/p63_10_cloud_volume_trace.mat'
    source = source_path.read_text()
    source = once(source, '        highp float conservativeShape =', '''        // PROBE: SOURCE extinction multiplies this nonnegative profile channel.
        // An exact zero makes all following detailed density evaluations unobservable.
        if (materialParams.cloudRender0.y > 0.5 && profile.g == 0.0) return 0.0;
        highp float conservativeShape =''')
    source = once(source, '        highp float shape = conservativeShape - erosion;', '''        highp float shape = conservativeShape - erosion;
        // Both UBYTE/UNORM filtered HF reads are in [0,1]. SOURCE starts at .5;
        // at most two octaves contribute (R-.55)*1 and (R-.55)*.6.
        // Thus (highFrequency-.55) lies in [-.93,.67]. Account for either sign
        // of the authored amount, and use a conservative rounding margin.
        if (materialParams.cloudRender0.y > 0.5) {
            highp float coefficient = densityContext.highFrequencyAmount * erosionRgb.b;
            highp float upper = shape + max(0.67 * coefficient, -0.93 * coefficient);
            highp float margin = 0.00001 * (1.0 + abs(shape) + abs(coefficient));
            if (upper < -margin) return 0.0;
        }''')
    generated = out/'cloud_density_certificate.mat'
    generated.write_text(source)
    matc = root/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc'
    entries = []
    for name, define in [('cloud_density_trace_mobile','SOLUM_CLOUD_DENSITY_ONLY'),
                         ('cloud_composite_mobile','SOLUM_CLOUD_LIGHTING_ONLY')]:
        package = out/(name+'.filamat')
        subprocess.run([str(matc), '-p','mobile','-a','vulkan','-D'+define,
                        '-o',str(package),str(generated)],check=True)
        entries.append(dict(source=str(package),target='env/p63/'+package.name,
                            sha256=hashlib.sha256(package.read_bytes()).hexdigest()))
    template = json.loads((root/'tools/device_reality_lab/device_twin_v3_caelion_p1_same_process_manifest.json').read_text())
    template.update(candidateId='CLOUD_EXACT_DENSITY_CERTIFIED_ZERO_V1',
                    declaredVariable='CERTIFIED_ZERO_BEFORE_EROSION_HF_ONLY',assets=entries)
    template['experimentConfig'].update(densityCertificateProof=True,
        proofInitialSettleFrames=48,proofSettleFrames=32,proofSampleFrames=40,
        proofOutputDir=str(out/'device'))
    #48+32+32+3*40=232 proof frames, plus one final boundary; <240 runner cap.
    template['candidateContract']['experimentExact']['mechanism']='EXACT_DENSITY_CERTIFIED_ZERO'
    (out/'manifest.json').write_text(json.dumps(template,indent=2)+'\n')
    print('PROBE_PACKAGES_READY',out/'manifest.json',flush=True)


if __name__ == '__main__':
    main()
