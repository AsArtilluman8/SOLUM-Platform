# VFX_RECIPES — рецепты слоёв под SOLUM

> Исправленная копия от 2026-11-11. Оригинал сохранён. Художественное дополнение не внесено; исправлены технические факты, границы доказательств и правила итераций.

Читай вместе с `authoring.md`. Открывай только нужный рецепт.

## Как читать статус рецепта

| Статус | Значение |
|---|---|
| `ПРОВЕРЕН-СТРУКТУРА` | Структура слоёв и модулей взята из реального файла эффекта (host_receipt PASS: компиляция, undo/redo, перезагрузка). Визуальный результат в этом прогоне НЕ оценивался |
| `ПЛАН` | Составлен по возможностям движка из аудита. Не собирался и не рендерился. Каждый слой может потребовать правки при первом превью |

Числа в рецептах: где написано «из примера», это реальные значения из файла. Где написано «подбери», у модуля нет задокументированного диапазона, начни с малого и смотри превью. **Не копируй числа из других игр или движков.**

Ресурсы указаны по ID каталога (`vfx.resources` покажет, что реально доступно в проекте). Известные сетки: `fire_flipbook`, `fire_sparks`, `ignition_rgba` это 4×4. Для остальных сетку (`columns`/`rows`) проверь через `vfx.resources` до `layer.texture`.

---

## Рецепт 0. Общий каркас слоя

```
layer.add          id=<имя>
layer.space        id=<имя> space=WORLD
layer.renderer     id=<имя> renderer=<FLIPBOOK|BEAM_LINE|LIGHT|MESH|...>
layer.spawn        id=<имя> shape=<DISC|HEMISPHERE|CONE|POINT|...>
layer.emission     id=<имя> budget=<N> lifetime=<сек> radius=<м>
layer.texture      id=<имя> texture=<resource_id> columns=<c> rows=<r>
module.add ×N      (см. рецепт)
material.gradient  id=<имя> start=r,g,b,a end=r,g,b,a
material.surface   id=<имя> texture=... columns=... rows=... blend=ADDITIVE lighting=UNLIT lighting_emission=0
```

Порядок модулей по стадиям: `INITIALIZE` (рождение, скорость, ориентация) → `UPDATE` (размер, прозрачность, движение по жизни). Стадию движок назначает сам (`defaultStage`).

После согласованного пакета слоёв: проверить admission и доступность пути preview, затем `vfx.preview restart` → `step` → чеклист. Legacy preset не становится typed GPU effect автоматически: preview требует документ с GPU-stage. Не перезапускай художественный цикл отдельно для каждого слоя. Общий предел задачи — максимум 3 круга с причиной и проверяемым признаком, затем остановка с честным статусом (раздел 6.1 руководства). [К2, К5]

---

## Рецепт 1. Огонь (костёр / пламя) — `ПРОВЕРЕН-СТРУКТУРА`

Источник: реальный `fire/effect.svfx` из аудита (`recipe.archetype FIRE`, 5 слоёв, схема `layered_fire_plume_v2`). Запуск: `op=create archetype=FIRE theme=<...> attachment=WORLD size=<..> speed=<..> duration=<..> sparks=<..>`, затем правки.

| Слой | Роль | renderer | shape | budget | Модули (в порядке) | Ресурс |
|---|---|---|---|---|---|---|
| `fire_body` | тело пламени | FLIPBOOK | DISC | 11 | CONTINUOUS_EMISSION, SPRITE_PIVOT, INITIAL_VELOCITY, COHERENT_ADVECTION, AXIS_SCALE_OVER_LIFETIME, SCALE_OVER_LIFETIME, OPACITY_OVER_LIFETIME, UV_ANIMATION, ANGULAR_VELOCITY | `effekseer_cc0.fire_flipbook` 4×4 |
| `fire_core` | яркое ядро | FLIPBOOK | DISC | 7 | CONTINUOUS_EMISSION, SPRITE_PIVOT, INITIAL_VELOCITY, SCALE_OVER_LIFETIME, AXIS_SCALE_OVER_LIFETIME, OPACITY_OVER_LIFETIME, UV_ANIMATION | то же |
| `fire_smoke_mantle` | дым над огнём | FLIPBOOK | HEMISPHERE | 3 | CONTINUOUS_EMISSION, INITIAL_VELOCITY, COHERENT_ADVECTION, SCALE_OVER_LIFETIME, OPACITY_OVER_LIFETIME | подбери из дымовых (`smoke01/02`) |
| `fire_embers` | искры | BEAM_LINE | CONE | 14 | CONTINUOUS_EMISSION, ALIGN_TO_VELOCITY, INITIAL_VELOCITY, DRAG, OPACITY_OVER_LIFETIME | `effekseer_cc0.fire_sparks` 4×4 |
| `fire_light` | свет | LIGHT | POINT | 1 | CONTINUOUS_EMISSION, OPACITY_OVER_LIFETIME | нет |

Материал `fire_body` из примера: `blend=ADDITIVE`, `depth=TEST_NO_WRITE`, цвет `GRADIENT_OVER_LIFETIME`, emissive константой около 1.3, прозрачность кривой по возрасту (рост до пика, затем спад). Время жизни слоя из примера около 0.8 с. Тема в примере `AETHER_BLUE` (голубой), для обычного огня возьми тёплую (`SOLAR_GOLD` встречается в генераторе).

Что улучшать после превью (типично):
- добавить разброс размера и поворота (`SPRITE_SIZE_RANGE`, `RANDOM_RANGE` через `module.source`);
- у искр поднять яркость выше 1 в градиенте;
- дым делать `ALPHA`, а не `ADDITIVE` (аддитивный дым светится, а не затеняет);
- свет: `lighting.configure` с тёплым RGB.

---

## Рецепт 2. Взрыв — `ПЛАН`

Идея: короткий яркий удар, огненный шар, искры, ударное кольцо, дым, мусор, вспышка света. Фазы: удар (0 с) → шар и искры (0-0.15 с) → дым и мусор (задержка) → рассеивание.

| Слой | Роль | renderer / shape | Ключевые модули | Ресурс | Старт |
|---|---|---|---|---|---|
| `flash_core` | вспышка | FLIPBOOK / POINT | INSTANT_BURST, SCALE_OVER_LIFETIME (быстрый рост), OPACITY_OVER_LIFETIME (мгновенный пик, быстрый спад) | `solum.plasma_hit` или `effekseer_cc0.hit` | 0 |
| `fireball` | огненный шар | FLIPBOOK / HEMISPHERE | INSTANT_BURST, INITIAL_VELOCITY, DRAG, SCALE_OVER_LIFETIME, ANGULAR_VELOCITY, UV_ANIMATION, COHERENT_ADVECTION | `effekseer_cc0.fire_flipbook` | 0 |
| `sparks` | искры | BEAM_LINE / CONE или HEMISPHERE | INSTANT_BURST, ALIGN_TO_VELOCITY, INITIAL_VELOCITY или RADIAL_VELOCITY, GRAVITY, DRAG, OPACITY_OVER_LIFETIME | `effekseer_cc0.fire_sparks` | 0 |
| `shockwave` | ударное кольцо (замена distortion) | FLIPBOOK / POINT | INSTANT_BURST, SCALE_OVER_LIFETIME (быстро), OPACITY_OVER_LIFETIME | `effekseer_cc0.shockring` / `shockring02` | 0 |
| `debris` | обломки | FLIPBOOK / HEMISPHERE | INSTANT_BURST, INITIAL_VELOCITY, GRAVITY, ANGULAR_VELOCITY, COLLISION (GROUND) | `effekseer_cc0.debris` | 0 |
| `smoke` | дым | FLIPBOOK / HEMISPHERE | LAYER_DELAY, EMISSION_PHASE, INITIAL_VELOCITY, COHERENT_ADVECTION, SCALE_OVER_LIFETIME, OPACITY_OVER_LIFETIME | `effekseer_cc0.smoke01` / `smoke02` | с задержкой |
| `light` | свет | LIGHT / POINT | OPACITY_OVER_LIFETIME (пик в начале, спад) | нет | 0 |

Цвет шара (`material.gradient`): от почти белого с HDR (RGB больше 1 в начале) через жёлто-оранжевый к тёмно-красному, альфа вниз к 0. Диапазон RGB 0..64, A 0..1. Дым серо-коричневый, `ALPHA`.

Ограничения для этого рецепта:
- **Общий authored distortion hook отклоняется**, но prepared-source distortion путь существует. Доступность нужной комбинации для этого рецепта НЕ ПОДТВЕРЖДЕНА. `shockwave` — видимое кольцо, не эквивалент искажения фона; не считать требование distortion выполненным без реального пути и проверки. [К4, К6]
- **Тряски камеры и hit-stop нет** в VFX MCP. Если нужны, отметь в `ENGINE_TODO`.
- Столкновения мусора зависят от режима и подключённого scene-query провайдера. Если результат не получен, фиксируй конкретный capability/receipt: отсутствие нужного provider и дефект исполнения различаются; без диагностики не объявляй, что это «не баг». [К6]
- Свет один общий. Пульсация света через `LIGHT_PULSE` отклоняется, делай огибающую слоя `light`.
- Бюджет: считай сумму `budget` по слоям и quads (≤512). Старт с малого (например шар 6-10, искры 20-40) и добавляй по превью.

---

## Рецепт 3. Магический снаряд / руна — `ПРОВЕРЕН-СТРУКТУРА` (частично)

Источник: реальный `rune_circle01/effect.svfx` (схема v6, `recipe.archetype PROJECTILE`, 4 native-стадии, отрисован на Vulkan с bloom). Пользователь просил художественные правки, то есть **арт-приёмка не получена**. Используй как структурный образец, а не как эталон красоты.

Структура примера: 4 слоя `MESH` / `POINT` / `WORLD` с бюджетом 1: `ground`, `band_a`, `band_b`, `aura`. Слои собраны через `construction.stages` (типизированные стадии), ресурсы (маски, меш, материальные функции) подготовлены **вне MCP** (`tools/author_rune_circle.py`) и добавлены `resource.*` до открытия pack.

Для быстрого магического эффекта без cold-инструментов (`ПЛАН`):

| Слой | Роль | renderer / shape | Модули | Ресурс |
|---|---|---|---|---|
| `core` | светящееся ядро | FLIPBOOK / POINT | CONTINUOUS_EMISSION, SCALE_OVER_LIFETIME (пульс), OPACITY_OVER_LIFETIME | `solum.plasma_core` |
| `trail` | шлейф | RIBBON или BEAM_LINE | RIBBON_LENGTH, RIBBON_FLOW, RIBBON_PROFILE (толще у головы) | `solum.plasma_wake` / `effekseer_cc0.trail03` |
| `dust` | пыль и искры | FLIPBOOK / CONE | SPAWN_RATE, INITIAL_VELOCITY, DRAG, OPACITY_OVER_LIFETIME | `solum.plasma_dust` |
| `ring` | руна / кольцо | MESH / POINT | MESH_VELOCITY_FRAME или MESH_INITIAL_ROTATION, SCALE_OVER_LIFETIME | `procedural.mesh.ring` + `effekseer_cc0.magiccircle` |
| `impact` | удар в конце | FLIPBOOK / HEMISPHERE | событие `ON_DEATH`/`ON_AGE` → `SPAWN_CHILD`, INSTANT_BURST | `solum.plasma_hit` |
| `glow` | свет | LIGHT / POINT | огибающая | нет |

Холодная палитра: ядро почти белое с голубым, середина насыщенно синяя, хвост тёмно-фиолетовый. Все `ADDITIVE`.

Эрозия и «живая» поверхность: `material.erosion` с `effekseer_cc0.noise03`, плюс `material.channel` для `OPACITY` и `FLOW` (`effekseer_cc0.flow03`).

---

## Рецепт 4. Удар (hit / impact) — `ПЛАН`

Короткий (0.3-0.6 с), должен читаться мгновенно.

| Слой | Роль | Модули | Ресурс |
|---|---|---|---|
| `hit_flash` | вспышка | INSTANT_BURST, быстрый рост и спад | `effekseer_cc0.hit` |
| `hit_ring` | кольцо | INSTANT_BURST, SCALE_OVER_LIFETIME | `effekseer_cc0.shockring` |
| `hit_sparks` | искры от поверхности | Для `BEAM_LINE`: ALIGN_TO_VELOCITY, GRAVITY, DRAG, без RECEIVER_HEMISPHERE. Если нужен именно RECEIVER_HEMISPHERE, отдельный sprite-вариант: renderer SPRITE/FLIPBOOK + space EVENT + shape HEMISPHERE; это другой способ изображения, его нужно проверить | `effekseer_cc0.fire_sparks` |
| `hit_dust` | пыль | ALPHA, медленный рост, быстрое затухание | `effekseer_cc0.smoke02` |

Если нужна привязка к точке попадания, проверь event-space/receiver bindings. `RECEIVER_HEMISPHERE` принимается только для `EVENT` + `HEMISPHERE` + `SPRITE/FLIPBOOK`; не добавляй его к BEAM_LINE. `SURFACE_OFFSET` — отдельная возможность, не снимающая ограничений модуля. [К4]

---

## Рецепт 5. Дым / пыль (фон, остаточный) — `ПЛАН`

Помни: `CROSS_PLANE_VOLUME` это три карточки, а не объём. Дым строится на многих полупрозрачных `FLIPBOOK`-слоях (`ALPHA`), медленном росте и затухании, `COHERENT_ADVECTION`/`TURBULENCE` для течения. Для authored **native mesh** lit-profile требуется TANGENTS; это нельзя автоматически распространять на все legacy lit-sprite пути. Объёмное самозатенение дыма этим аудитом НЕ ПОДТВЕРЖДЕНО. Аддитивный `SCENE_LIT` отклоняется canonical recipe compiler. [К4, К7]

Ресурсы: `effekseer_cc0.smoke01/02`, `smoke_atlas`, `smoke_density`, `solum.plasma_dust`.

---

## Шаблон нового рецепта

```
## Рецепт N. <Название> — <ПЛАН | ПРОВЕРЕН-СТРУКТУРА>
Идея, фазы, длительность.
| Слой | Роль | renderer / shape | Модули | Ресурс | Старт |
Цвет/кривые.
Ограничения движка, которые влияют.
Что проверить в превью.
```

Когда агент прогнал рецепт на GPU и пользователь подтвердил результат, поменяй статус на `ПРОВЕРЕН-ВИЗУАЛЬНО` и запиши, на каких кадрах и профиле превью. Структурные рецепты остаются структурными до такого подтверждения. Слои/шум/задержки выбираются по ролям и замыслу, обязательного минимума нет. После максимум 3 кругов остановись с остаточными дефектами, а не повышай статус ради завершения.

## Источники технических уточнений этой копии

Проверено по текущему рабочему дереву 2026-11-11. Исправления — документационные, код не изменялся.

- **К1:** `tools/mcp_server/solum_mcp_server.py`: `VFX_TOOLS`, `coerce_call_args()` — required/optional поля, внешняя schema.
- **К2:** `tools/mcp_server/vfx_tools.py`: `EDIT`, `VfxTools.invoke()`, `call()` — allowlists, resource transport, preview checks; dry-run возвращается до semantic owner.
- **К3:** `tools/java/com/solum/engine/vfx/SolumVfxAuthoringCli.java`: `execute()`, cases `lighting.configure`, `layer.space`, `layer.mesh`, `layer.resources`, `construction.stages`, `resource.*`; lighting сохраняет `previous.system`, source-identity edit rejected.
- **К4:** `apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxSystem.java`: `Space`, `RendererType`, `BlendMode`; `apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRecipeCompiler.java`: `compile()` — RECEIVER_HEMISPHERE требует EVENT+HEMISPHERE+SPRITE/FLIPBOOK; generic hooks/event rejects.
- **К5:** `tools/vfx_public_bundle.py`: `preview_profile()`; `tools/mcp_server/VFX_AUTHORING.md`; `tools/mcp_server/vfx_tools.py`: preview/open — profile hash, отсутствие seed в профиле, узкий native construction profile. Документ не заменяет runtime receipt.
- **К6:** `VFX_ENGINE_ANSWERS.txt`: 3.4–3.5, 3.12, 3.14, 3.16, 3.18, 7.3 — границы аудита. Code owners: `apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxSceneQuery.java`, `SolumVfxSourceRendererOrder.java`, `SolumFilamentHeroVfxPresenter.java`; `tools/ue_asset_tool/src/ueassettool/material_kernel.py`. Непроверенное не обозначается отсутствующим во всём движке.
- **К7:** `apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxMaterialProgram.java`: `requireNativeMeshProfile(int attributeMask)` — TANGENTS constraint native mesh consumer, не всех lit outputs.
- **К8:** `tools/device_reality_lab/probes/SolumReelRecorder.java`, `SolumReelEncoder.java`; `tools/capture_black_red_slash.py` — recording paths; GIF не подтверждён.
- **К9:** `tools/vfx_public_bundle.py`: `policy_entries()`, `export_bundle()`; `apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxResourceCatalog.java`: `RESOURCES` — naming/source identity не являются grant распространения.

Неподтверждённые возможности остаются вопросами проверки, а не автоматически задачами новой реализации.
