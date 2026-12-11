#!/usr/bin/env python3
"""Diagnostic execution controls, not an imported effect or visual parity proof."""
from pathlib import Path
import sys
from ueassettool.material_kernel import filament_distortion_resolve_source

output=Path(sys.argv[1]);output.mkdir(parents=True,exist_ok=True)
(output/'background.mat').write_text('''material {
 name : SolumDistortionControlBackground, shadingModel : unlit,
 blending : opaque, culling : none, requires : [uv0]
}
fragment { void material(inout MaterialInputs material) {
 prepareMaterial(material);
 float stripe = step(0.5,fract(getUV0().x * 20.0));
 material.baseColor = vec4(stripe,1.0-stripe,0.1,1.0);
} }
''')
(output/'accumulation.mat').write_text('''material {
 name : SolumDistortionExecutionControl, shadingModel : unlit,
 blending : opaque, culling : none, depthWrite : false, depthCulling : false,
 requires : [uv0],
 outputs : [{name : sourceDistortion, target : color, type : float4}],
 parameters : [
 {type : float4, name : sourceDistortionParams},
 {type : float2, name : sourceViewportToBuffer},
 {type : float4, name : sourceClipWFromSolumWorld},
 {type : mat3, name : sourceViewFromSolumWorld}]
}
fragment { void material(inout MaterialInputs material) {
 prepareMaterial(material);
 float currentW = dot(materialParams.sourceClipWFromSolumWorld,vec4(getWorldPosition(),1.0));
 vec3 normal = materialParams.sourceViewFromSolumWorld * vec3(1.0,0.0,0.0);
 float delta = 0.02 * materialParams.sourceDistortionParams.x
     * materialParams.sourceDistortionParams.y * materialParams.sourceViewportToBuffer.x
     * abs(normal.x) * step(0.01,currentW);
 material.sourceDistortion = vec4(delta,0.0,0.0,0.0);
} }
''')
(output/'resolve.mat').write_text(filament_distortion_resolve_source())
