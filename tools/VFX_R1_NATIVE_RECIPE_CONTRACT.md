# R1 finite source recipe → existing SOLUM native GPU consumer

This is the fixed-camera R1 A/B profile, not the whole VFX Studio or Niagara
compatibility claim. `03`/`04`/later review movies are real Android/Vulkan SOLUM
captures, not Blender renders or particle-position playback.

## Ownership

- `export_vfx_recipe_coefficients.py`: cold original MT19937 births, original
  mesh geometry and camera-facing quad basis. Blender math is used to extract
  immutable data, never to render the SOLUM video.
- `prepare_vfx_recipe_gpu.py`: existing typed StageProgramme and authored material
  compiler inputs. Birth/death, drag/ballistics, gradients, UV/atlas time and fades
  execute in the existing C++/GPU StageExecution/GpuProgramme path.
- `SolumVfxRecipeAbCapture`: authoring publication, canonical backend component,
  scene/light inputs, lifecycle and readback. No Java particle simulation.
- `SolumVfxReviewStage`: the existing graphite checker receiver, shared with the
  previous review probe; legacy constructors keep their original flags.
- `vfx_recipe_presentation.py`: cold layer-order metadata for the exact source
  camera and 117 capture timestamps. Five single-particle billboard planes have
  one unchanged far-to-near order. Only draw ranks are consumed; no recorded
  particle state replaces simulation. Multi-particle or changing-order profiles
  are explicitly rejected by this bounded integration.

## Colour, lighting and depth

Source textures retain sRGB colour, straight alpha, nearest cell sampling and
straight-RGBA interpolation between atlas frames. Filament AgX NONE is active;
exact equivalence with Blender OCIO/AgX is not established.

`LINEAR_SURFACE_EXPOSURE_INDEPENDENT_EMISSION` is an explicit authored choice:
`solum.lit-linear-emission-independent/v1`, Filament emissive exposure weight 0.
Default/imported physical emission remains weight 1. This makes authored
screen-relative emission possible; it is not proof of radiometric equivalence.

The source flash envelope drives a real Filament point light. The existing lit
floor receives it. SH unit conversion is applied equally to RGB. The graphite
review scene keeps its declared camera exposure and directional light, so it is
deliberately not the original Blender backdrop/exposure comparison.

Public Filament shadow maps are used. Opaque mesh particles may cast/receive;
flat transparent cards do not cast rectangular silhouettes. Isolated receiver
shadow control uses the existing diagnostic target outside the movie only.
Binding flags alone do not establish that tiny particle shadows are visible.

GPU-deformed geometry keeps conservative/non-culling bounds. Its undeformed
mesh centre is not reliable transparency-sort truth. The fixed profile uses
explicit, verified global blend ranks through the existing Filament API.
This does not solve arbitrary camera motion or general live particle sorting.

After capture15 the owner explicitly requested a non-parity artistic variant:
stronger warm surface illumination, retaining roughly the feeling of the old
overexposed video at much lower strength, and playback speed 1.5–2x.
`--flash-gain` is a bounded explicit coarse light parameter (default1,range0–64),
not a global exposure/material edit. Capture16 uses16x the dim source/grid flash;
it is NOT a measured35% of the clipped old video. The reference's floor/exposure
differs, so that percentage cannot be established from its clipped pixels.
The 1.75x delivery is montage playback only; retain the1x source-clock capture
for analysis. Neither42fps encoding nor24fps capture is measured device FPS.

## Proof and limitations

`check_vfx_recipe_capture.py` verifies Vulkan, complete sequence, all six isolated
layers, publication, release, input hashes, movie decode, layer order, real floor
light response and a separate receiver shadow control. Pixel clipping counts are
measurements, not an artistic quality score. Capture 24 fps is not device FPS.

The reference itself uses five flipbook billboards plus eighteen polyhedral
sparks. Atlas detail provides apparent volume; neither this source nor this
profile is a freely viewable volumetric fire simulation. AREA light, finite source
radius/softness, Cycles emissive GI and arbitrary-camera volumetric scattering
are not silently replaced by brightness, bloom or invented lights. Their exact
parity remains unavailable. Final visual acceptance belongs to the user.
