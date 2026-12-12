# Fluxter — SOLUM liquids plan (owner brief 2026-12-05)

Owner: one liquids system (river, lake, sea, puddles, blood, swamp, drinks...). AAA look and feel "as in life",
but no full fluid simulation — that would kill the phone. Convincing result at mobile cost.

Principle: **every phenomenon gets the cheapest model that is still physically driven** (weather, wind, geometry,
time), deterministic where possible (no history = no drift, no cost when off-screen), local simulation only in small
windows around the camera or an interaction, everything else analytic, spectral or baked.

Status words: done (CPU reference + frames), partial, todo. GPU/Filament port is a separate column for all rows.

Server review without a phone: run `tools/host_frames/run.sh lake` or `tools/host_frames/run.sh river`
from the engine root. Each command builds its renderer on first use and writes a PNG under `out/water/`.
Use `build-lake` or `build-river` to rebuild after changing sources. If the generated Orrery headers are
absent from the source tree, the build reads them from `SOLUM_REF_BRANCH` (the phone snapshot by default).
These CPU reference frames are for visual review, not mobile performance measurements.

| Phenomenon | Model (cost class) | Status |
|---|---|---|
| Wind waves lake/sea | JONSWAP spectrum -> N Gerstner components, dispersion, wind from Orrery (analytic, O(N) per vertex) | done (SolumFluxterWaterBody.h, frames v10) |
| Distant water without aliasing | unresolved slope variance -> roughness (LEAN-style) | done |
| Reflections | sky/clouds from Orrery dome + screen-space/terrain march, glossy by slope variance | done (CPU), SSR on GPU todo |
| Refraction, depth colour | Snell + Beer-Lambert pure-water absorption (Pope & Fry) + particle terms | done |
| Turbidity / mud stirred by wind | particle terms x wind near shore | done (labelled) |
| Whitecap foam | Gerstner Jacobian, area = Monahan fraction | done (labelled threshold) |
| Surf / shore foam | depth < wave height band, streak noise | partial (needs advected foam texture) |
| Foam streaks, "дуги разводы" (foam lines/curves drifting) | foam texture advected by a low-res flow field, decays (one 128^2 ping-pong) | todo |
| Rain on water | ripple rings, footprint filtered, + unresolved roughness | done |
| Puddles form, flow, soak, dry | shallow-water virtual pipes on a local 10 cm grid (200^2) around camera, idle when dry | done (SolumFluxterSurfaceWater.h, frames v9) |
| Evaporation / drying | Penman-like rate from Orrery temp/wind/sun | done (labelled) |
| Freezing / ice / thaw | ice layer in the same grid; lake ice sheet from temperature history | partial (grid only) |
| Rivers / flow | Manning speed, lateral profile, potential flow around rocks + wakes, two-phase flow-mapped ripples, stateless advected foam | partial: SolumFluxterRiver.h, frames v13 |
| Waterfall | ballistic sheet (ropes fbm, tearing low/edges, glassy lip), drops + impact plume as seeded analytic particles, mist volume, rainbow at 42 deg | partial: CPU ref v14 (render_fluxter_river.cpp); runtime particles -> SOLUM VFX ParticleBirth (SolumVfxConstructionParticles.h) |
| Splashes (objects, footsteps, impacts) | GPU particle bursts from contacts (Jolt) + decal ring wave on the surface (local wave grid 64^2 only where touched) | todo |
| Interactive wakes (boats, characters) | local wave-equation window 64^2 following the actor, blended onto spectrum | todo |
| Wet surfaces, streaks on walls | Lagarde wetness + running-drop streak textures on vertical faces, driven by rain/wind | partial (wetness done, streaks todo) |
| Drinking / pouring / cups | container fill level + surface plane + tilt slosh (damped 2-DOF oscillator), pour = ribbon + particles | todo |
| Blood / swamp / oil / lava | same pipeline, material sets: viscosity (flow speed), colour/absorption, foam off, film | todo |
| Underwater view | fog by absorption, caustics (projected animated texture from the spectrum), god rays | todo |
| Caustics on bed/shore | spectrum-derived caustic texture, depth-attenuated | todo |
| Sound | wave/surf intensity, rain on water, splash events -> audio system | todo |
| Buoyancy | existing Matter FluidSurface queries | exists (SolumMatterFluid.h) |

Performance budget targets (mid phone, GPU): water surface <= 1.5 ms, local simulations <= 0.5 ms each and only when
active, particles <= 0.5 ms. CPU references exist to check physics and frames; they are not the runtime.

Labelled design values must stay marked in code until measured/sourced.

## Owner scope additions (2026-12-05)

All liquid kinds in ONE system: stream, river, waterfall, fountain, lake, sea, puddle, swamp/mud, blood, wine in a
glass, milk, oil, honey, lava. Profiles: `SolumFluxterLiquids.h` (density/viscosity/surface tension/freezing are textbook
values; optics mostly labelled). Viscosity damps short waves (Lamb), surface tension sets ripple dispersion, density sets
float draft and sink speed, so liquids differ by physics, not by separate code.

Existing owners to connect, not duplicate (read before adding anything):
- `ROADMAP.md` stage 5 (buoyancy floating/sinking, physical materials) and stage 6 (water/liquid master system, VFX).
- `docs/research/WATER_SYSTEM_FIRST_SLICE_20261119.md`: Matter `FluidSurface`/`sample_surface` + Jolt
  `ApplyBuoyancyImpulse`, `SolumWaterWetDepth.inc` runup, Filament `solum_water_surface_v1.mat`, owner acceptance scenes
  (night puddle, mountain river, sunset lake, pond, ocean, raft wake, swamp, wine glass, underwater).
- SOLUM VFX (`apps/engine/src/main/cpp/vfx`, MCP tools): seeded analytic particles (`ParticleBirth`: birth, life, size,
  drag, gravity, colour/fade keys) = the runtime for spray, splashes, drops, mist sprites. Use as is; small extensions ok.

Fountain: jets = ballistic ribbons + drop particles (same code as waterfall drops), basin = small water body with
splash rings. Glass/cup: container fill level + tilt slosh oscillator; pouring = ribbon + drops; volume conserved.

Open quality notes (owner: quality over quantity):
- v14 waterfall better but cliff is a height field (no overhang), sheet detail weak at distance.
- liquids lineup test (blood/honey) not accepted internally: blood too pink, honey purple (needs IOR per liquid and
  thick-layer colour check) -> not published.
