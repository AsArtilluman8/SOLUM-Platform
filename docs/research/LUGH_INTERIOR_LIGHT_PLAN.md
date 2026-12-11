# Lugh: interior light for SOLUM. Plan and acceptance criteria (2026-12-05)

Evidence comes from the host light lab `tools/anvil_light/` on the Yellow Parrot restaurant. The reference is an unbiased
path tracer at 512 spp; the ladder of approximations is compared against it on the same primary samples.

| Model | Mean vs reference | Verdict |
|---|---|---|
| current SOLUM: shadowed direct + unshadowed sky IBL (diffuse) | x13–21 | wrong indoors |
| + unshadowed sky IBL specular | x4–5 on top | wrong indoors |
| AO on top of the unshadowed IBL | still x11–15 | AO cannot fix missing occlusion |
| DDGI volume (Majercik 2019) x AO | x0.94–0.97 | chosen for diffuse |
| + auto reflection probes (box projected, GGX prefiltered) x specular occlusion | x0.95–0.98 | chosen for specular |

SSR stays manual-only. On the owner's phone it drops a simple scene to 1–5 fps.

## Runtime design (all automatic, no per-scene constants)
1. **Probe volume (diffuse).**
   - Grid over the level bounds, 0.35–0.5 m spacing inside buildings.
   - Probes inside geometry are disabled automatically (backface share above 25 %).
   - Per probe: 8x8 octahedral irradiance and 16x16 depth moments; Chebyshev visibility; 3 bounces through recursion.
   - Rays are cast on the CPU against a proxy collision mesh, not the 2.4M-triangle render mesh.
   - Updates are amortised by a scheduler. The perception "eyes" decide which probes refresh: near the camera, in view, or
     after a light change.
   - The result is stored as a 2D atlas texture and sampled in the Filament materials.
2. **Reflection probes (specular).**
   - Placed automatically on a grid at 1.6 m above the floor; candidates inside walls are dropped.
   - Each probe's parallax box comes from 6 axis rays.
   - Capture = direct + probe-volume diffuse, then prefiltered into 5 roughness levels.
   - Recaptured only when lighting changes (sun or time of day), spread over frames.
3. **Specular occlusion.** Lagarde from AO; the GTAO that already exists in Filament supplies the AO.
4. **Sky IBL (Orrery)** stays for exteriors. Indoors it reaches surfaces only through probes, never unshadowed.
5. **Prerequisite (zone assets/cooker):** stop writing glTF defaults for un-evaluated UE graphs (see ROADMAP finding).
   Without it, mirrors and glossy wood stay matte grey.

## Acceptance criteria
- **A1.** On every lab camera: mean luminance within ±10 % of the path-traced reference, and |err| at most 30 % after a
  4-pixel blur, which removes the reference noise.
- **A2.** No visible leaks of light through walls, and no dark blotches on a close-up of a wall next to a window.
- **A3.** Budget on the Mali-G57: shading cost at most 1.5 ms per frame at 1080p; CPU probe update at most 2 ms per frame
  on one thread. A full refresh after a sun change may take a while, but each update must stay within that budget.
- **A4.** Nothing tuned per scene: the same code and parameters work on the restaurant and on a second scene (street).
- **A5.** Owner's visual check of side-by-side frames: reference, previous SOLUM, new.

## Order
1. Portable C++ module: `cpp/lugh/SolumLughProbeVolume.h` and `SolumLughReflectionProbes.h`, extracted from the lab, with
   an incremental update API, a proxy mesh BVH and an atlas layout. Host test: same results as the lab.
2. Measure the CPU cost on the phone with a proxy mesh. This gives rays per millisecond, the update rate and the A3 budget.
3. Filament integration in the fork: atlas sampler in the lit materials, local cubemaps, specular occlusion.
4. Device frames and the owner's verdict.

## Progress 2026-12-06
- Step 1a done: `apps/engine/src/main/cpp/lugh/SolumLughProbeVolume.h` (RayScene/DirectLight/SkyRadiance interfaces,
  incremental `update(rayBudget)`, priority queue hooks, random ray rotation, hysteresis, octahedral atlas writer with border).
  The host test inside the lab (`LUGH=1`) matches the lab DDGI. Shot1 against the cached reference: diffuse+AO |err| 35.9 %
  (lab 35.2 %); with reflection probes 34.2 %, 18.2 % after a 4-pixel blur, median ratio 0.92.
- Throughput on this phone (host, one thread, the full 2.42M-triangle render mesh, 9 lights with shadow rays at every hit):
  **113 probe rays per ms**. Full warm-up of 26k probes x 128 rays x 3 sweeps = 88 s.
  At the A3 budget (2 ms per frame, one thread) that is about 2 probes per frame, enough for static light but too slow for
  a moving sun. Levers, in order: (1) refresh only the probes around and in front of the camera (perception), about 1–3k
  instead of 26k; (2) 64 rays per probe with hysteresis; (3) a proxy collision mesh instead of the render mesh; (4) a second
  worker core. Re-measure on the Mali-G57 floor device. Whether this phone is the G57 floor device is unknown.
- Reference cache: an approximation edit costs ~12 s instead of 25 min (`restaurant_light_lab ... refCache.bin`).

## Progress 2026-12-06 (2): first device frame
- Sky: the lab now lights with the UE SkyLight gain (dome emissive 0.10577 x SkyLight Intensity 20 = 2.1154); the camera
  still sees the sky at 0.10577 (`skyview`). New references at 512 spp: `_work/anvil_light_lab/refcache/s20_c{0,8}_320.bin`.
- Lab, engine modules (`LUGH=1`): Shot1 x0.93, |err| 18.2 % after a 4-pixel blur; Shot2 x0.92, 21.6 %. **A1 passes on both.**
- Materials: `tools/lugh/make_lugh_material.py` now emits `solum_lugh_lit_{opaque,masked}`. Changes:
  - 64 reflection probes;
  - KHR_materials_specular factors. gltfio's Java MaterialKey has no hasSpecular, so any Java provider must accept them;
    specular textures are refused visibly;
  - the global IBL is removed only where a Lugh probe covers the pixel, so exteriors keep the sky.
- Device (Vulkan, offscreen app_process, no APK build):
  - Code: `tools/lugh/device/{LughStill,LughProvider}.java` and `run_lugh_still.py`.
  - Scene: the same restaurant scene, rig and exposure as the restaurant harness. 125 Lugh instances; 3 blended glass
    instances use the standard material.
  - Atlases come from the lab export (`LUGH_EXPORT`, half floats): irradiance 1620x1610, depth 2916x2898, reflection
    330x1914, 29 reflection probes.
  - Display mean at the harness exposure (x17.15): previous SOLUM path 55/255, Lugh 22/255, path-traced reference at the
    same exposure and an approximate ACES curve 15/255. Lugh agrees with physics; the previous path is about 3.7x too bright.
- Why UE looks brighter: the UE lights author `IndirectLightingIntensity` (sun x20; spots 182/184 x100 and 185 x50; rect
  light 142 x20; the others default to 1). This is source data, not physics.
- Next steps:
  1. A per-light `indirectScale` in Lugh's DirectLight, read from the source light automatically (default 1).
  2. Automatic exposure, to replace the hand-locked harness value.
  3. Measure the GPU cost (A3).
