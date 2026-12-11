# SOLUM — карта систем для параллельной работы агентов (brainstorm A, только чтение)

Дата: 2026-12-05. Репозиторий: `/data/data/com.termux/files/home/SOLUM-P63-INTENSITY-TEST`,
ветка `patch/perf-v3-t3-r20`, HEAD `e29c4c4`. Ничего не изменялось, ничего не собиралось и не запускалось.

Шкала статусов (как в CLAUDE.local.md):
**идея** → **извлечено** (данные UDS вынуты) → **порт/код на хосте** → **тесты PASS** → **в рантайме APK** → **визуально проверено владельцем**.
Где доказательства нет — пишу «неизвестно».

---

## 0. Главная находка, которая важнее всей карты

**Почти весь новый код не в Git.**

- `git ls-files apps/engine/src/main/cpp` → **0 файлов**. Весь C++ (orrery, matter, vfx, creator, physics; 84 файла, ~26 тыс. строк) лежит как неотслеживаемый (`?? apps/engine/src/main/cpp/`).
- Java: в Git только 59 из 390 файлов в `apps/engine/src/main/java`.
- `tools/mcp_server`, `tools/orrery`, `tools/creator_core`, `apps/engine/src/main/materials`, `docs/FLUXTER_LIQUIDS_PLAN.md`: в Git всего 2 файла.
- `git status --short` даёт 885 строк, из них 810 неотслеживаемые.

Что это значит для команды агентов: **если агенту дать изолированный git worktree, он увидит HEAD без C++ и без большей части Java**. Тогда он либо начнёт «писать с нуля» то, что уже есть, либо не сможет ничего собрать. Поэтому до старта параллельной работы ведущий (lead) должен с разрешения владельца закрепить текущее состояние (WIP-коммит или ветку-чекпоинт). Без этого делить работу на зоны по worktree нельзя. Сам я ничего не коммитил.

Вторая находка: `CLAUDE.local.md` ссылается на `.cortex/handoff/STATE.json`, `DO_NOT_REDO.md` и `TEST_MATRIX.md`, но в этом worktree их нет. Фактический журнал — `_work/anvil_3d_20261121/claude_level_design_01/LAST_HANDOFF.md`.

---

## 1. Инвентарь систем

### 1.1 Render / Filament (основа рендера)
- **Зачем:** вывод кадра. Рантайм — Filament: по умолчанию с backend Vulkan, OpenGL — аварийный запасной путь (уточнение координатора; см. также `AGENTS.md` §3 о явном `backendRequested/backendActual/fallback`). Старые документы про «собственный Vulkan-фундамент» — это устаревшие формулировки.
- **Код:**
  - `apps/engine/src/main/java/com/solum/engine/render/`: `FilamentRenderController.java`, `RenderControlApi.java`, `RenderSettings.java`, `RenderActualState.java`, `RenderOwnershipMap.java` и мосты к форку: TAA upscaling, instance buffer, GPU profiler, shadow-reuse.
  - Форк Filament: `third_party/filament-solum/` (манифесты r24/r25/r30c–f, патчи, maven). CI: `.github/workflows/compile-filament-*.yml`.
  - Материалы: `apps/engine/src/main/materials/*.mat` (57 файлов).
- **Статус:** в рантайме (APK). Ревизии форка подтверждены манифестами. Визуальную проверку каждого моста по файлам подтвердить не могу — неизвестно.
- **Проблема:** главный «монолит» — `FilamentGlbPreviewActivity.java`, **45 818 строк**. Упоминаний в нём: `Vfx` 652, `Tessera` 591, `Sensus` 353, `EnvironmentController` 287, `Coliseum` 265, `Locomotion` 151, `PremiumGrass` 124. Roadmap P48 (`docs/roadmap/SOLUM_ROADMAP.md`) требовал вынести всё это из Activity. По факту не вынесено.
- **Документы:** `docs/RENDER_BACKEND_DECISION.md`, `docs/RENDERING_TARGET_SPEC.md`, `docs/RENDER_RESOURCE_LIFETIME_RULES.md`, `docs/filament/F2F_FILAMENT_FORK_CI_PLAN.md`.

### 1.2 Perception renderer: Sensus / Tessera / Unified Field / растительность
- **Зачем:** тратить GPU только там, где игрок увидит разницу (`docs/ideas/SOLUM_PERCEPTION_RENDERER_ROADMAP.md`).
- **Код:**
  - `runtime/renderexperiments/` (22 файла, ~9.5k строк; `SolumSensusConductor.java` — «единственный владелец решений Sensus»);
  - `runtime/tessera/` (~2.8k строк);
  - `render/field/SolumUnifiedFieldRuntimeV1.java`;
  - `render/vegetation/SolumPremiumGrassRenderer.java` (**10.6k строк**);
  - материалы `solum_sensus_*`, `solum_premium_grass_*`, `solum_aether_*`.
- **Статус:** в рантайме, есть device-бенчмарки (`TesseraDeviceProofBenchmark.java`, `tools/check_sensus_v2_l0_contract.py`). Визуальный вердикт — неизвестно.

### 1.3 Orrery: время, небо, погода (замена UDS)
- **Зачем:** собственная замена Ultra Dynamic Sky/Weather. Решение владельца от 04.12: UDS целиком на C++, Java остаётся эталоном для parity (сверки) (`LAST_HANDOFF.md`).
- **Два слоя кода:**
  1. **Java P63 (рантайм сейчас):** `apps/engine/src/main/java/com/solum/engine/environment/p63/` — 84 файла, ~25.9k строк. Внутри `SolumEnvironmentController`, `SolumAnalyticSkyRenderer`, `SolumUds*Values`, `SolumUdsLightShaftRenderer`, `SolumUdsSunLensFlareRenderer`, `SolumPrecipitationState`, `SolumSurfaceWeatherState`, `SolumEnvironmentAudioSystem`. Материалы `p63_3_analytic_sky.mat`, `p63_10_*` (облака, лучи, блик), `solum_uds_rain/snow/dust.mat`. **Статус: в APK.**
  2. **C++ Orrery (только на хосте):** `apps/engine/src/main/cpp/orrery/` (22 файла). Главный файл — `SolumOrreryEnvironment.h` (**5194 строки**, порт 29 Java-классов с помощью транспайлера `tools/orrery/transpile_env.py`).
     - Parity: `tools/orrery/run_env_parity.sh` — 8 сидов × 2000 шагов PASS, покрытие строк 95.6%, мутационный тест 20/20.
     - Дальше по журналу: Sun/Moon parity, `SkyAtmosphere` 10/10 PASS, Clouds v2, LensFlare, Bloom, Precipitation, Dust, ScreenFx, Lightning (UDS LUT).
- **Важное ограничение:** в JNI подключён только световой слой. `SolumOrreryJni.cpp` включает лишь `SolumOrreryFrame.h`. Java грузит `solum_orrery` (`SolumOrreryNative.java`), но в `apps/engine/src/main/jniLibs/` этой библиотеки **нет** (есть только `libsolum_engine.so`, `libsolum_matter.so`). Рецепта сборки в репозитории я не нашёл. Значит, на устройстве сейчас, скорее всего, работает честный fallback `LOAD_REASON`. Журнал это подтверждает: «C++ headers are not in Android CMake/JNI (host only)».
  - Clouds, Precipitation, Dust, LensFlare, ScreenFx, Lightning, Bloom используются только CPU-рендерами кадров в `tools/orrery/frames/*.cpp`.
- **Визуально:** CPU-кадры v2–v17 опубликованы владельцу. Вердикты по `LAST_HANDOFF.md`:
  - ночь и аврора UDS — хорошо;
  - молния v15 — **отклонена**;
  - v17 (капли на объективе, иней) — черновик.
  - Ни одна из этих систем на устройстве не проверена.
- **Документы:** `docs/UDS_VISUAL_PREVIEW.md` (P62B WebGL-превью), `docs/research/ULTRA_DYNAMIC_SKY_AUDIT.md`, `NOTE_0055..0057`. Досье `ORRERY_LUGH_DOSSIER_2026-12-04_RU.md` лежит в отдельном репо SOLUM-Roadmap и сюда не входит.

### 1.4 Lugh (свет / IBL / GI) и Vii (зонды)
- **Зачем:** весь свет, тени, GI без запекания (`tools/naming/SOLUM_CODENAMES.json`).
- **Статус: только идея и концепция.** Есть 2D-прототип вне репо (`LAST_HANDOFF.md`, «ночь-3»). В коде нет ни одного файла `Lugh*` или `Vii*`.
- **Что уже есть рядом:**
  - `SolumDynamicDiffuseIrradiance.java` — ограниченная двухполосная диффузная подсветка небо/земля, «Dream Reality V1 presence adapter»;
  - она же портирована в C++ внутри `SolumOrreryEnvironment.h`;
  - статический IBL из `assets/env/`.
- Это «амбиент от неба», а не GI.

### 1.5 Fluxter (жидкости) и вода
- **Зачем:** одна система для всех жидкостей (`docs/FLUXTER_LIQUIDS_PLAN.md`).
- **C++ (только CPU-эталон на хосте):** `matter/SolumFluxterWaterBody.h` (JONSWAP + Gerstner), `SolumFluxterSurfaceWater.h` (лужи, virtual pipes), `SolumFluxterRiver.h`, `SolumFluxterLiquids.h`. Кадры v9–v14: `tools/orrery/frames/render_fluxter_*.cpp`.
- **По плану:** «done» означает CPU-эталон с кадрами. GPU/Filament-порт не сделан ни для одной строки таблицы. Лайнап жидкостей (кровь, мёд) внутренне не принят.
- **Уже в рантайме (старая вода):**
  - `runtime/water/` (8 Java-классов: `SolumWaterBody`, `SolumWaveWaterBody`, `SolumSwimController`);
  - `physics/SolumFluidPlane.java`;
  - `matter/SolumMatterFluid.h` (`FluidSurface`/`sample_surface`, есть в `libsolum_matter.so`);
  - материалы `solum_water_surface_v1.mat`, `solum_physics_water_v1.mat`, `solum_water_*.inc`;
  - отчёт `docs/research/WATER_SYSTEM_FIRST_SLICE_20261119.md`.

### 1.6 Matter + физика Jolt
- **Matter** (`cpp/matter/SolumMatterCore.h`): «portable authoring semantics, без JNI/Jolt/рендера». Плюс `Deformation`, `Fracture`, `Fluid`. Java: `matter/SolumMatterNative.java`, `SolumMatterCatalog.java`. **Статус: в APK** (`libsolum_matter.so`), проверки в `tools/matter_foundation/`.
- **Jolt** (`cpp/physics/SolumJoltSpatialQueries.h`, `DeformablePanel.h`, `FractureSlab.h`; JNI в `tools/physics_p2/solum_jolt_physics_jni.cpp`; Java `physics/SolumJoltPhysicsBackend.java` и др., 14 файлов).
  - **Статус:** рантайм-путь существует. Есть device-регрессии (`tools/physics_p2/run_p3_device_regression.sh`, `tools/test_solum_physics_p3.py`).
  - **Странность:** JNI Jolt лежит в `tools/`, а не в `apps/.../cpp`. Библиотеки `libsolum_jolt_physics.so` в `jniLibs/` нет — собирается отдельно (`build_android_jolt_adapter.sh`). Как она попадает в APK — неизвестно.
- **Документы:** `docs/concepts/SOLUM_PHYSICAL_MATERIAL_SYSTEM.md`, ROADMAP Stage 5.

### 1.7 VFX (рантайм + Studio + MCP)
- **Самая зрелая и самая крупная зона.**
  - C++: `cpp/vfx/` (33 файла: `GpuProgramme`, `StageSource`-компилятор ~1.4k строк, `ConstructionParticles` = `ParticleBirth`, ribbons, mesh-facing, `SolumVfxStudioUi.cpp`).
  - Java: `vfx/` (85 файлов, ~30k строк; `SolumFilamentHeroVfxPresenter.java` ~5.9k строк).
  - Сборка: несколько `.so` (`solum-vfx-facing`, `solum-vfx-stage-compiler`), JNI внутри `filament-jni` (патч `tools/filament_vfx_stage_jni_exports.patch`).
  - Инструменты: около 150 `tools/vfx_*.py` и `tools/test_vfx_*.py`; контракты `tools/VFX_*_CONTRACT.md`.
- **Статус:** в рантайме и под тестами. MCP: `vfx.open/edit/preview/capture/save/inspect/catalog/resources/close` (`tools/mcp_server/vfx_tools.py`). Визуальные вердикты — в отчётах VFX, тут не перепроверял.

### 1.8 Anvil / Creator (редактор уровней, моделей, персонажей)
- **Код:** `cpp/creator/` (15 файлов):
  - `SolumSceneDocument.h` (v3, поле `models`);
  - `SolumBlockoutPrism.h`;
  - `SolumAnvilEditMesh.h` (n-gon, extrude, inset, loop cut, Catmull-Clark, modifier stack);
  - `SolumAnvilEditRecipe.h`, `SolumAnvilCharacter.h`, `SolumAnvilMaterial.h`;
  - `SolumGameplayGraph.h`, `SolumGameplayDocument.h`.
  - Java: `editor/` (15 файлов: гизмо, workbench, content browser), `creator/` (2 файла), `coliseum/`.
  - MCP: `anvil.*` (`tools/mcp_server/ANVIL_AUTHORING.md`), `gameplay.preview/validate`.
- **Статус:**
  - этап 1 принят владельцем на кадре a08;
  - editmesh 9/9 PASS на хосте;
  - регрессии после P3 по журналу «ЕЩЁ НЕ ПРОГОНЯЛИСЬ», затем частично прогнаны (architecture/props/materials/P1 PASS);
  - **риск из журнала:** `SolumCreatorCoreJni.cpp` теперь тянет editmesh-заголовки в Android-сборку, на APK не проверено;
  - работа остановлена на «СТОП перед светом».
- **Пробелы Anvil (из журнала):** bevel, UV (xatlas), boolean (Manifold), alpha-карты, окно редактора (Qt).

### 1.9 Ассеты, пакеты, cooker
- **Код:**
  - `SolumAndroidPackageCookerMvp.java`, `SolumPackageReaderMvp.java`, `SolumSlpkGlbRouteMvp.java`;
  - `runtime/slpk/`, `runtime/assets/SolumAssetRegistryV1.java`;
  - `tools/solum_cooker_mvp.py`, `tools/solum_package_mvp.py`, `tools/ue_asset_tool/` (46 грязных файлов);
  - пример `assets/solum/f5e_sample_cooked_scene.slpk`.
- **Документы:** `docs/SOLUM_COOKER_MVP_v1.md`, `SOLUM_PACKAGE_MVP_SPEC_v1.md`, `GLB_IMPORT_PIPELINE.md`, `ADR_0007`.
- **Статус:** MVP. Тест `tools/test_solum_package_validation.py` существует, результат не проверял — неизвестно.

### 1.10 UI / Studio
- Render Control Center живёт внутри Activity.
- `editor/` — workbench и content browser.
- VFX Studio: `SolumVfxStudioUi.cpp` и веб-редактор `tools/vfx_graph_editor.html/js`.
- Qt-пробник: `tools/ui_qt_probe`.
- Тесты `tools/test_solum_ui_redesign_shell.py`.
- Документы: `docs/STUDIO_APP_MODEL.md`, `EDITOR_UI_FOUNDATION.md`, `UI_PRODUCT_ROADMAP.md`, `DESIGN_TOKENS.md`.
- Статус: частично в рантайме. Единой оболочки Studio нет.

### 1.11 Аудио
- **Код:** `SolumEnvironmentAudioSystem.java` (UDS-петли ветер/дождь/снег/вода, `MediaPlayer`) и `runtime/audio/SolumLocomotionAudioSystem.java`.
- **Статус:** в рантайме, но примитивно. Гром у UDS-превью остаётся `UNKNOWN` (`docs/UDS_VISUAL_PREVIEW.md`). Общего аудио-движка, микшера или событийной шины нет.

### 1.12 Диагностика / QA
- **Код:**
  - `SolumDiagnosticDoctor.java`, `SolumOneTapPerformanceCapture.java` (2.1k строк), `SolumQaCaptureSession.java`, `SolumR1AutoProfiler.java`, `SolumDeviceTwinHeadlessRunner.java`;
  - `tools/device_reality_lab`, `tools/collect_diagnostics.sh`.
- **Документы:** `docs/DIAGNOSTICS_SPEC.md`, `VISUAL_QA_SPEC.md`, `PERFORMANCE_BUDGETS.md`, `DEVICE_AND_STACK_PROFILE.md` (нижний порог — Mali-G57 MC2).
- **Статус:** в рантайме.

### 1.13 MCP и инструменты агентов
- **Код:**
  - `tools/mcp_server/solum_mcp_server.py` (stdio) с модулями `engine_tools`, `vfx_tools`, `anvil_tools`, `gameplay_tools`;
  - индекс API `tools/mcp_server/ENGINE_API_INDEX.md` и `tools/api_inventory/`;
  - Agent Hub: `tools/agent_hub_tools`, `tools/agent_hub_registry`, приложение `apps/solum-companion` (Agent Hub V3);
  - `tools/naming/rename_codename.py`.
- **Статус:** работает на хосте, тесты `tools/test_engine_mcp.py` и `test_vfx_mcp*.py`.
- **Пробел:** MCP-команд для Orrery, Fluxter, Lugh, Matter-жидкостей, аудио нет вообще.

### 1.14 Геймплей / персонаж
- **Код:** `runtime/locomotion` (26 файлов), `character`, `animation`, `action`, `equipment`, `vehicle`, `input`, `scenexus`, `SolumSceneRuntimeCore.java`; C++ `SolumGameplayGraph.h`.
- **Статус:** в рантайме (Coliseum), тесты `tools/test_solum_*`.

### 1.15 Устаревшее: собственный Vulkan-движок
- **Код:** `engine-core/solum-vulkan-core/`, последний коммит 27.05.2026.
- `AGENTS.md`: «Старый custom Vulkan renderer не является текущей целью».
- Но `tools/build_native_engine.sh` по-прежнему собирает `solum_engine.cpp` отсюда, а TAA-мосты грузят `solum_engine`. Нужно выяснить, что сейчас реально внутри `libsolum_engine.so` — **неизвестно**.

---

## 2. Пересечения (где системы кормят друг друга)

| # | Цепочка | Какие данные должны течь | Кто должен владеть | Конфликты и дубли сейчас |
|---|---|---|---|---|
| A | Orrery → мокрота/снег → материалы → свет | `SurfaceWeather{wetness, puddleLevel, snowCover, temperature, rainRate, wind}` в мире и на кадр | Orrery производит, Material/Lugh потребляет | **Трижды:** Java `SolumSurfaceWeatherState.java` (в APK), C++ Lagarde в `SolumOrreryPrecipitation.h` (CPU), отдельный шорный `solum_water_shore_wetting.inc`. Общего «мокрого» слоя для всех PBR-материалов нет: wetness есть только в воде и ground-фикстуре. |
| B | Orrery → Fluxter (дождь → лужи, ветер → волны, температура → лёд) | `rain mm/h`, `wind vec + fetch`, `air temp`, `sun` | Orrery — источник, Fluxter — потребитель | Температуры воздуха в P63 нет («labelled TEMP_C», `LAST_HANDOFF.md`). Ветер: `SolumUdsCloudMovement` (Java), `SolumOrreryCloudMovement.h`, глобального поля ветра нет. |
| C | Fluxter ↔ Matter ↔ Jolt ↔ VFX | `FluidSurface.sample` (высота, нормаль, течение) → плавучесть Jolt; контакты Jolt → всплески (`ParticleBirth`) + кольца на воде | Matter — данные поверхности, Physics — тела, VFX — частицы | **Четыре воды:** `runtime/water/*` (Java), `physics/SolumFluidPlane.java`, `SolumMatterFluid.h`, `SolumFluxterWaterBody.h`. Плюс два шейдера воды. План Fluxter прямо требует «connect, not duplicate». |
| D | Sky → IBL → GI → экспозиция | sky-view LUT / SH / кубмапа, раз в N кадров, плюс автоэкспозиция | Orrery рисует небо, Lugh владеет IBL/GI и экспозицией | Экспозиция: `SolumOrreryExposure.h` (C++, UE-гистограмма) против её отсутствия в P63 (дефект №2 в журнале) и против экспозиции Filament. Диффузный свет: `DynamicDiffuseIrradiance` (Java + копия в C++). Динамического IBL нет. |
| E | Lens FX ↔ Post | видимость солнца (глубина + облака), блик, bloom, капли/иней | одна зона Post/Camera FX | **Дубли:** блик `SolumUdsSunLensFlareRenderer.java` + `p63_10_uds_sun_lens_flare.mat` (APK) против `SolumOrreryLensFlare.h` (CPU). Bloom: Filament bloom против `SolumOrreryBloom.h`. Лучи: `SolumUdsLightShaftRenderer.java` + `p63_10_uds_light_shafts*.mat`. |
| F | Облака: Java/форк против C++ | плотность, освещение, тени облаков | Orrery/Caelion | `p63_10_cloud_volume_trace/temporal_resolve.mat` + `SolumCaelionCloudWorldState*.java` (APK) против `SolumOrreryClouds.h` + dome (CPU). Найденная причина «призраков» — temporal history. Новая модель на устройство ещё не перенесена. |
| G | Осадки как частицы | поля капель/снега → рендер частиц | Orrery даёт поле, VFX рисует | `solum_uds_rain/snow/dust.mat` + `SolumPrecipitationState.java` против `SolumOrreryPrecipitation.h`, `SolumOrreryDust.h`. Решения, рисовать ли осадки через SOLUM VFX `GpuProgramme`, нет. |
| H | Молния → облака → свет → гром | событие удара (время, позиция) → вспышка облаков, точечный свет, задержка звука | Orrery — событие, Audio — гром, Lugh — свет | `SolumLightningState.java` (P63), `SolumOrreryLightning.h` (отклонён), `SolumOrreryLightningUdsLut.h` (новый). Привязка грома `UNKNOWN`. |
| I | Impact Field (удары, шаги, магия → трава, вода, пыль, звук, камера) | общее событие «импульс в точке» | отдельная шина событий | Есть только идея (`docs/ideas/SOLUM_IMPACT_FIELD_SYSTEM.md`, `docs/concepts/SOLUM_IMPACT_CRATER_SYSTEM.md`). Кода нет. Сейчас каждая система реагировала бы по-своему. |
| J | Anvil ↔ всё | SceneDocument — единственный документ сцены: модели, материалы, свет, вода, погода | Anvil/Creator | `SolumSceneDocument.h` (C++, MCP), `scene/SceneRegistry.java`, `SolumPhysicsDocumentOwner.java`, Coliseum-фикстуры, `SolumProjectSceneBridge.java`. Несколько «документов» без общей схемы. Погоды и воды в SceneDocument нет. |
| K | Java ↔ C++ parity | Java — эталон, C++ — будущий владелец | Orrery-зона | Риск «двух источников правды». Пока C++ не в APK, любая правка Java-контроллера должна повторяться в `transpile_env.py` (журнал: «правки — в транспайлере»). Иначе parity сломается. |
| L | Материалы ↔ Perception | бюджет качества материала по важности | Render/Perception | Идея `docs/ideas/SOLUM_ADAPTIVE_MATERIAL_BUDGET.md`, код Sensus/Tessera. Материалы Orrery и Fluxter пока не учитывают бюджет. |

---

## 3. Предлагаемые зоны для 4–10 агентов

Принцип: у каждой зоны есть **свои папки**, и только через **контракт-заголовок/DTO** она общается с соседями. Общие горячие файлы правит только lead или один назначенный владелец по очереди.

### Зона 0 — Lead / интеграция (обязательна)
- **Владеет:** `FilamentGlbPreviewActivity.java`, сборкой (`build.gradle`, `settings.gradle`, CMake/скрипты `tools/build_*`, `.github/workflows/`), `jniLibs/`, `third_party/filament-solum/`, `tools/naming/`, журналами и handoff.
- **Задачи:** порядок мержа, вехи APK, температура 65 °C, одна сборка за раз.

### Зона 1 — Контракты мира (проектируется ПЕРВОЙ)
- **Новая папка:** например `apps/engine/src/main/cpp/world_contracts/`. Только POD-структуры, без логики:
  - `WeatherFrame` (время, солнце/луна, ветер, осадки, температура, туман, облачная тень);
  - `SurfaceWeather` (мокрота, лужи, снег, лёд);
  - `FluidSample`;
  - `ImpactEvent`;
  - `LightEnvironment` (IBL/SH/экспозиция).
- От этих типов зависят все остальные зоны. Небольшая, но блокирующая работа.

### Зона 2 — Orrery (небо, атмосфера, облака, погода)
- **Владеет:** `cpp/orrery/*` кроме LensFlare/Bloom/ScreenFx, `java/.../environment/p63/*`, `tools/orrery/*`, материалы `p63_3_*`, `p63_10_cloud_*`, `solum_uds_*`.
- **Отдаёт:** `WeatherFrame`, `SurfaceWeather`.
- **Первая задача:** собрать `libsolum_orrery` в APK (он сейчас отсутствует), не ломая parity.

### Зона 3 — Lugh / Vii (свет, IBL, GI, экспозиция, тени)
- **Новые папки:** `cpp/lugh/`, `java/.../lighting/`.
- **Забирает к себе:** `SolumOrreryExposure.h`, `SolumDynamicDiffuseIrradiance` (после согласования с зоной 2).
- **Потребляет:** `WeatherFrame`. **Отдаёт:** `LightEnvironment`.
- Владелец остановил свет на «СТОП перед светом» — зону открывать только по его слову.

### Зона 4 — Camera FX / Post
- **Владеет:** `SolumOrreryLensFlare.h`, `SolumOrreryBloom.h`, `SolumOrreryScreenFx.h`, `SolumUdsSunLensFlare*`, `SolumUdsLightShaftRenderer`, `p63_10_uds_light_shafts*`, `p63_10_uds_sun_lens_flare.mat`, TAA-мосты.
- **Потребляет:** `WeatherFrame`, глубину.

### Зона 5 — Fluxter + вода
- **Владеет:** `cpp/matter/SolumFluxter*`, `SolumWater*.inc`, `runtime/water/*`, `physics/SolumFluidPlane.java`, `materials/solum_water_*`, `tools/orrery/frames/render_fluxter_*`.
- **Задача:** **сначала свести четыре воды к одной** (`FluidSample` через `SolumMatterFluid.h`).

### Зона 6 — Matter / Jolt Physics
- **Владеет:** `cpp/matter/SolumMatter*`, `cpp/physics/*`, `java/.../physics`, `java/.../matter`, `tools/physics_p*`, `tools/matter_*`.
- **Отдаёт:** контакты → `ImpactEvent`.

### Зона 7 — VFX
- **Владеет:** `cpp/vfx/*`, `java/.../vfx/*`, `tools/vfx_*`, `tools/VFX_*`, `materials/solum_vfx_*`.
- **Потребляет:** `ImpactEvent`, `WeatherFrame` (ветер), запросы частиц от Fluxter и Orrery.

### Зона 8 — Anvil / Creator / Editor UI
- **Владеет:** `cpp/creator/*`, `java/.../editor`, `java/.../creator`, `tools/creator_core/*`, `tools/mcp_server/anvil_*`, `gameplay_*`.
- **Владеет схемой SceneDocument.** Новые разделы (вода, погода, свет) добавляет по заявке других зон.

### Зона 9 — Perception / растительность / производительность
- **Владеет:** `runtime/renderexperiments`, `runtime/tessera`, `render/field`, `render/vegetation`, материалы `solum_sensus_*`, `solum_premium_grass_*`, `solum_aether_*`, `SolumOneTapPerformanceCapture`, профайлеры.

### Зона 10 (по желанию) — Аудио + Impact Field
- **Новые:** `cpp/audio/`, шина событий.
- **Потребляет:** `ImpactEvent`, гром из `WeatherFrame`.

### Порядок

1. **Зона 0:** закрепить неотслеживаемый код в Git (с согласия владельца).
2. **Зона 1:** контракты.
3. Параллельно:
   - зона 2 (Orrery в APK);
   - зона 5 (свести воду);
   - зона 6;
   - зона 7;
   - зона 8;
   - зона 9.
4. Затем зоны 4 и 10.
5. Зона 3 (Lugh) — только после решения владельца по свету и после того, как появится `WeatherFrame`.

### Горячие точки, где агенты будут конфликтовать

- `FilamentGlbPreviewActivity.java` (45.8k строк) — касаются все. **Правило:** зоны дают lead'у адаптер-класс, в Activity правит только lead.
- `SolumOrreryEnvironment.h` (5.2k строк) — генерируется. **Руками не править:** только `tools/orrery/transpile_env.py` и `env_hand/*.inc`, и только зона 2.
- `SolumOrreryUdsValues.h` / `UdsTypes.h` — тоже генерируются (`gen_uds_types.py`, `transpile_uds.py`).
- `SolumEnvironmentController.java` (1.9k строк) и `SolumFilamentEnvironmentAdapter.java` (2.0k строк) — Java-эталон. Его изменение ломает parity C++.
- `SolumSceneDocument.h` + `SolumAnvilProfile.h` + `solum_mcp_server.py`. Журнал прямо фиксирует, что их меняли «общими правками P3».
- `SolumCreatorCoreJni.cpp` — через include тянет в Android-сборку новые заголовки.
- Общие `.inc` шейдеры (`solum_water_*.inc`, `SolumWaterWetDepth.inc` — один файл и для C++, и для GLSL).
- Список материалов и CI компиляции материалов (`compile-filament-materials.yml`), версия форка Filament.
- `SolumFilamentHeroVfxPresenter.java` (5.9k строк), `SolumPremiumGrassRenderer.java` (10.6k строк) — внутри своих зон, но огромные.
- Общий стек `git stash` и общий телефон: одна сборка за раз, лимит 65 °C.

---

## 4. Пробелы и расхождения

### Roadmap ждёт, а кода нет
- **GI, динамический IBL, Lugh/Vii** — только концепция.
- **Impact Field / кратеры / реакция мира** (ROADMAP Stage 6) — только идея.
- **Physical Material DB** (Stage 5: плотность, твёрдость, звук, режим разрушения) — частично: `SolumMatterCatalog.java` и `SolumFluxterLiquids.h` для жидкостей. Единой базы для твёрдых тел не видно (неизвестно, насколько покрывает `MatterCatalog`).
- **Procedural Asset Economy** (маски грязи, мокроты, мха, вариации) — только `docs/concepts/SOLUM_PROCEDURAL_ASSET_ECONOMY.md`.
- **Общий слой мокроты/снега для всех материалов** — нет.
- **Глобальное поле ветра** с локальными импульсами (просьба владельца в журнале) — нет.
- **Weather/game API и проектный конфиг погоды** (просьба владельца) — нет. MCP для Orrery и Fluxter тоже нет.
- **Аудио-движок** (микшер, 3D, события) — нет, только `MediaPlayer`-петли.
- **Подводный вид, каустики, кильватер, всплески, наливание** — todo по `FLUXTER_LIQUIDS_PLAN.md`.
- **Anvil:** bevel, UV, boolean, alpha-карты, окно редактора.
- **Scene Save/Load, Animation Preview, Asset Shelf** (P53–P57) — есть частичные куски (`SolumContentBrowserV1`, `runtime/animation`). Полноту не проверял.

### Roadmap и код расходятся
- `docs/CURRENT_STAGE.md` говорит «Stage 0, кода нет, Vulkan Foundation». `docs/PATCH_ROADMAP.md` — Patch 01–07 про Vulkan. `docs/decisions/ADR_0001_final_target_vulkan.md` выглядит так же. Фактически же: Filament с форком (Vulkan backend по умолчанию, OpenGL — аварийный запасной путь), P63+. `AGENTS.md` прямо говорит, что свой Vulkan-рендер больше не цель. **Эти документы — устаревшие формулировки**, и новый агент может по ним уйти в сторону. Их стоит пометить LEGACY.
- `docs/PROJECT_STATUS.md` и `ROADMAP.md` не упоминают Orrery, Fluxter, Anvil, Matter, Jolt и VFX Studio, хотя код есть.
- `docs/roadmap/SOLUM_ROADMAP.md` заканчивается на P57. В P51 там написано «no weather, volumetric clouds», а в коде уже облака и погода P63.
- Свежий план (`CLAUDE_MASTER_PLAN_2026-12-04_RU.md`, `NAMING_CODENAMES_RU.md`) живёт в отдельном репо SOLUM-Roadmap и сюда не попал.
- `FUTURE_ENGINE_ROADMAP.md` откладывает физику, а Jolt, деформации и разрушения уже работают на устройстве.
- `docs/solum_engine_master/` — **пустая папка**.
- `CLAUDE.local.md` ссылается на несуществующие `.cortex/handoff/*`.
- Нативная библиотека `solum_orrery` ожидается в Java, но не собирается и не лежит в `jniLibs`. JNI Jolt живёт в `tools/`, а не в дереве движка.
- Статусы Fluxter «done» в плане означают CPU-эталон, а не рантайм. При делёжке задач нужно писать «done (CPU ref)».

### Что нужно, чтобы уточнить «неизвестно»
- Содержимое `libsolum_engine.so` (откуда собран).
- Способ доставки `libsolum_jolt_physics` в APK.
- Результаты тестов пакетов и cooker'а.
- Визуальные вердикты по VFX и Sensus — нужны журналы этих зон или ответ владельца.
