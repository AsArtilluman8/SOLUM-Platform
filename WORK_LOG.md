
## 2026-12-06 — Anvil character tools on the adventurer base (Claude)
- Owner: "it's someone else's model, not the adventurer" → base = V30 body/face imported once (`solum.anvil.base`,
  `adventurer_v30`, pinned by sha256 in `anvil_tools.BASES`). New MCP tools:
  - `anvil.base.outfit`, with module kinds fitted (+envelope), skirt and strap;
  - `anvil.base.hair`;
  - `anvil.base.body`;
  - `anvil.base.jiggle`.
- C++ headers: `SolumAnvilOutfit.h`, `SolumAnvilHair.h` (new), `SolumAnvilBaseShape.h` (new).
- Verified: the old HM08 outfit path produces identical output after the refactor, and the Vulkan device stills pass.
  Frames: `_work/anvil_3d_20261121/character_modules_01/girl_0*`, `Download/SOLUM_CLAUDE_ANVIL/CHARACTER_0[1-4]*`.
- Plan and status: `docs/research/CHARACTER_AAA_PLAN.md` (slices 1–4).

## 2026-12-06 — Editor UI pivot, part 1 (Claude)
- Owner pivoted from characters to the editor UI ("разрешаю всё"). Plan: `tools/ui_qt_probe/PLAN_EDITOR_UE_2026-12-06_RU.md`.
- Build fixes:
  - `qt_add_resources(... BIG_RESOURCES)` for the brand qrc → native PASS at 244 MiB (was MEMORY_RESERVE_STOP at 1.2 GiB).
  - `run_engine_build.py`: three thermal reads; `--online`; GRADLE_USER_HOME; `--java-check-without-physics-native` (java stage only).
- Map ANR root cause: `map.open(MEADOW)` read the 149.6 MB stage plus its SHA-256 on the UI thread.
  - Now read on `solum-map-stage-prepare`, and the hash is still verified before binding.
  - A resident verified Meadow is not reloaded.
  - Loading stages are real: Чтение карты → Сборка сцены → Первый кадр.
- P3 sky/weather editor: about 25 World-panel rows (Небо / Солнце и Луна / Облака / Погода / Ветер) on existing
  `SolumEnvironmentController` setters. A null read hides the row. QML world sections now come from the schema.
- Play: the legacy English "Back" corner button became a centered "■ Стоп" pill plus an "ИГРА" badge (same tag/owner).
- Create menu: real factories, Import GLB, and one disabled "Скоро" row with the reason.
- Java verified with a direct javac compile check (0 errors). Gradle APK is blocked by:
  1. disk: 1.03 GiB free, reserve 1.2, APK needs about 2 GiB;
  2. the Jolt fixture being stale against 11-20 fluid/buoyancy sources (needs `build_android_jolt_adapter.sh` + provenance).
