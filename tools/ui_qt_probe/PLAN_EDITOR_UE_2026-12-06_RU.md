# SOLUM Editor — аудит и большой план (ориентир Unreal Engine), 06.12.2026

Автор: Claude (Opus). Основание: указание владельца 06.12 «UI, editor, blueprint graph для разных
систем, типы файлов, загрузка карт и заставка, Play, редакторы для UDS/Anvil/воды, ориентир UE,
не выдумывать — в roadmap и коде есть заготовки; анализ, аудит, большой план, работай, разрешаю всё».

Статусы (не складываются в проценты): EXISTS_SOURCE · HOST_VERIFIED · BUILD_PASS ·
DEVICE_VERIFIED · OWNER_ACCEPTED · GAP · UNKNOWN.

---------------------------------------------------------------------------------------------------
## 0. Источники, прочитанные перед планом (не пересобирались заново)

- PRIVATE Roadmap `origin/main` 89162d1: `00_CURRENT_TRUTH.md`, `editor/EDITOR_MAP_PLAY_BUNDLE_2026-11-19.md`,
  `EDITOR_OWNER_FEEDBACK_AND_NEXT_UI_PLAN_2026-11-18.md` (P1–P7), `EDITOR_SPEC_RECONCILED_2026-11-17.txt`
  (§§05–14, 19–24), `EDITOR_LAUNCHER_APK_2026-11-18.md`, `07_CONCEPT_GUARDRAILS.md`.
- Engine: `tools/ui_qt_probe/CURRENT_CAPABILITY_MATRIX.md`, `EDITOR_INTEGRATION_RU.md`, `android/EditorShell.qml`,
  `android/CMakeLists.txt`, `run_engine_build.py`, `FilamentGlbPreviewActivity.java` (map/play/settings routes),
  `SolumEnvironmentController.java`, `SolumCelestialControlState.java`, `ResourcePresentation.qml`.
- Установленный APK: SHA256 `f283e6de…` = SOLUM_ENGINE_PROJECTS_20261118 (18.11). Пакет 19.11 в APK НЕ попал.

---------------------------------------------------------------------------------------------------
## 1. Аудит: что реально есть

Отметки в колонке «Статус» даны по [таблице соответствий в 04_EVIDENCE_POLICY.md](../../../roadmap/docs/04_EVIDENCE_POLICY.md#соответствие-техническим-статусам-отметок-владельца).
Для сокращённых и описательных статусов отметка отражает только уровень доказательств, указанный в строке.

| Область (UE аналог) | Что есть в SOLUM | Статус | Главный дефект/разрыв |
|---|---|---|---|
| Launcher / Project Browser | Home-сетка, Create (revision4), UiProjectSession/Store, обложки-шаблоны, видео загрузки | BUILD_PASS 18.11 🛠, OWNER_ACCEPTED revision4 ✅ | обложки «слишком солнечные»; реальных превью карт нет |
| Splash / загрузка | LoadingScreen.qml + видео + ранний Android poster (19.11) | 19.11 только SOURCE 🛠 | серый экран до Qt; заставка при смене карты не видна (см. §2) |
| Level Editor viewport | прозрачный Qt поверх Filament SurfaceView | BUILD_PASS 🛠 | white на host — норма; инструменты рельса только для фикстур |
| Toolbar (Play/Save/Undo) | header: ▷, ⋯, вкладки документов, undo/redo/save | HOST 🛠 | Play есть, но нет Stop-состояния в шапке/индикатора PIE, нет «Simulate» |
| World Outliner | objectTree: фиксированные фикстуры Coliseum | HOST/PARTIAL 🛠 | нет create/duplicate/delete/reparent сущностей в production owner |
| Details | objectInspector + PropertyInspector (typed) | HOST 🛠 | только фикстуры |
| World Settings | «Мир»: 22 настройки (Рендер/PostFX/Свет/Окружение/Камера/VFX) | BUILD_PASS 🛠 | Окружение = только время+пауза; UDS/UDW (небо, погода, ветер, луна) не выведены, хотя owner есть |
| Content Browser | Проект/Библиотека/Карты, дерево папок, цвета, SVG, плитки | HOST 19.11 🛠 | создать можно только Folder/Blueprint; типы — бейджи без фабрик |
| Blueprint Editor | GraphView, My Blueprint, функции/переменные/события, history, wire→node, preview | HOST 🛠 | только GAME-граф; удаление жестом — маленькая зона |
| Data assets (Enum/Struct/DataTable) | DataDocumentList.qml | SCAFFOLD 🛠 | не сохраняется (backend нет) |
| Niagara (VFX) | UiGraphBridge/GraphSession, native VFX | отдельный домен 🛠 | UI-редактора VFX в shell нет |
| Material Editor | — | GAP 💡 | owner материалов есть в C++ (Anvil material), UI нет |
| Play In Editor | scene.play.start/stop → enterP63PlayMode | 19.11 SOURCE 🛠 | только Meadow/Lab маршрут, не generic world |
| Project Settings | name/mainMap (19.11), Settings page | 19.11 SOURCE 🛠 | target/platform/advanced не все |
| Output Log / Message Log | toast + command result | PARTIAL 🛠 | журнала/консоли нет |
| Sky/Weather (UDS) editor | Java P63CelestialControlsView (старый), owner SolumEnvironmentController | EXISTS_SOURCE 🛠 | в Qt shell не выведен |
| Anvil (персонаж/3D) | MCP tools anvil.base.* + C++ owners | MCP only 🛠 | UI нет; персонаж отложен владельцем |
| Water (Fluxter) | docs/FLUXTER_LIQUIDS_PLAN.md | PLAN 💡 | runtime-owner жидкости не найден в shell → только план |

## 2. Найденные причины (факты, не гипотезы)

1. **ANR/«не видно заставки» при открытии Meadow.** `map.open` → `restoreMeadowMap()` → `loadModel(null)`
   синхронно на UI-потоке: `readAssetBuffer(meadow_quinn_stage.glb)` = **149.6 МБ** + SHA-256 + gltfio.
   Qt выставлял `qtEditorLoadPending`, но кадр с заставкой не успевал нарисоваться до блокировки.
   Повторное открытие уже открытого Meadow перезагружало все 150 МБ.
   → ИСПРАВЛЕНО в source (06.12): чтение+хеш в рабочем потоке, хеш по-прежнему сверяется с ожидаемым
   до привязки; уже резидентный проверенный Meadow не перезагружается; устаревший запрос отбрасывается
   по generation. gltfio/трава остаются на UI-потоке (владелец Filament) — остаток, см. P1.3.
2. **Сборка 19.11 остановлена MEMORY_RESERVE_STOP** на qrc с картинками бренда (~7 МБ как C++ массив).
   → ИСПРАВЛЕНО: `qt_add_resources(... BIG_RESOURCES ...)`; native PASS 244 MiB, 28 °C.
3. **Ложная остановка по датчику температуры** (termux-battery-status иногда не отвечает) →
   3 чтения подряд, fail-closed сохранён.
4. **Gradle кэш пуст** (`~/.gradle` в Termux home: каталоги AGP 9.1.0 без jar). Offline Java/APK сборка
   невозможна до повторной загрузки зависимостей. Плюс APK требует ~1.97 ГБ свободных (есть ~1.5 ГБ).
   → BLOCKER для APK, нужно решение владельца по месту (см. §7).

## 3. Вопросы «как пользователь» (и ответ плана)

| Я пользователь… | Что должно быть | Пакет |
|---|---|---|
| Открыл приложение — что вижу первые 2 секунды? | сразу постер/видео SOLUM, без серого экрана | P1 |
| Выбрал проект — понятно, что грузится и сколько? | заставка с названием карты и реальными этапами (чтение → сборка → первый кадр) | P1 |
| Переключил карту — не зависнет? | заставка видна, ввод не блокируется на секунды, ошибка → понятная причина и выход | P1 |
| Где кнопка Play и как остановить? | ▷ в шапке → в Play: красный ■ Stop + полоса «Игра»; Back = Stop | P2 |
| Где настроить небо, время, погоду? | Мир → Небо / Солнце и Луна / Облака / Погода / Ветер (как UDS/UDW Details в UE) | P3 |
| Как создать файл нужного типа в папке? | «+ Добавить» = только реальные фабрики; остальные типы видны «скоро» с причиной | P5 |
| Чем Blueprint отличается от карты/модели? | бейдж типа внутри плитки, иконка семейства, цвет типа ≠ цвет выделения | P5 |
| Как удалить ноду пальцем? | широкая полукруглая зона снизу (спека §12) | P6 |
| Как понять, что сохранено? | dirty-метка на вкладке, Save активен только при изменениях | P4 |
| Повернул телефон — всё на месте? | портрет: bottom sheet; ландшафт: доки; без обрезки | P4 |
| Где лог ошибок? | нижний док «Журнал» с результатами команд и причинами | P7 |

## 4. Целевая раскладка (UE → SOLUM, мобильная)

```
LANDSCAPE
┌ ≡ │ ▷ ■ │ Проект ▸ Карта │ [Сцена][BP_Player*][Небо]  ……… ↶ ↷ 💾 │ ⋯ ┐   ← Main Toolbar (UE: Level Editor toolbar)
│ ☰ │ Outliner │      VIEWPORT (рельс Select/Move/Rotate/Scale у края)      │ Details  │
│ ⌂ │ (сцена)  │                                                           │ (выбор)  │
│ ⚙ │          │                                                           │          │
└───┴──────────┴──────────── Ресурсы | Журнал | Профайлер (свёрнуто) ─────┴──────────┘
PORTRAIT: шапка; viewport/граф на весь экран; снизу контекстный лаунчер панелей → bottom sheet 4 состояния.
PLAY: шапка заменяется полосой «▶ Игра · ■ Стоп · время»; Qt-панели скрыты, ввод у игры.
```
Правила (из спеки §05–06, приняты): постоянны только меню, проект, вкладки, поиск, undo/redo, save, Play, MCP.
Редакторы = вкладки документов, НЕ нижний tabbar на 15 пунктов.

## 5. Пакеты работ (по порядку; каждый: owner → изменение → проверка)

### P0. Сборка и доставка (инфраструктура)
- [x] BIG_RESOURCES для brand qrc; native PASS.
- [x] Guard: повтор чтения датчика.
- [ ] Gradle зависимости (online один раз) + место ≥2.4 ГБ → Java compile → APK → package verifier.
- [ ] Обновить API/AST inventory один раз после freeze (19.11 помечено stale).

### P1. Загрузка и заставка
1. [x] Async чтение/хеш Meadow в map.open; без повторной загрузки резидентной карты.
2. [ ] Этапы в заставке из реального состояния: «Чтение карты» → «Сборка сцены» → «Первый кадр» → Готово
   (уже передаются в `qtEditorLoadStage`; LoadingScreen показывает их + имя карты). Без фальшивых процентов.
3. [ ] Остаток UI-потока: gltfio+трава. Разделить restore на кадры (destroy → post → bind) чтобы
   input timeout (5 c) не наступал; измерить на телефоне (нужен APK).
4. [ ] Ошибка загрузки: кнопки «Повторить» / «Открыть Meadow» / «К проектам», ввод не заблокирован.
5. [ ] Ранний Android poster (19.11) — проверить на телефоне cold/warm/rotation.

### P2. Play In Editor
1. [ ] Шапка в Play: ■ Stop (красный), «Игра» индикатор, таймер; Back/жест назад = Stop (не выход).
2. [ ] Play недоступен → кнопка disabled с причиной (нет персонажа/heightfield/карта не та) из реального guard.
3. [ ] После Stop — восстановление выбранной панели, камеры, вкладки.

### P3. Редактор неба и погоды (UDS/UDW) — в «Мир»
Реальные owners: `SolumEnvironmentController` setters + `SolumCelestialControlState`.
- Небо: время суток, скорость времени, длина дня, пауза, звёзды (яркость/плотность), сменa профиля климата.
- Солнце и Луна: яркость/размер диска, фаза луны, свечение (glow), lens flare (вкл/выкл).
- Облака: покрытие, плотность, скорость.
- Погода: дождь, снег, пыль, туман, молнии (потенциал), влажность поверхности, лужи/снег/лёд (manual).
- Ветер: скорость, порывы, турбулентность, направление.
- «Умная погода» вкл/выкл (отдаёт облака погоде), «Ручное управление облаками».
- QML: разделы мира строятся из schema (а не захардкоженный список).
Проверка: Java compile; host shell проверки разделов; телефон — визуально.

### P4. Оболочка редактора (UE-подобная)
1. [ ] Main toolbar: ≡ меню · ▷/■ · хлебные крошки Проект ▸ Карта · вкладки · ↶ ↷ 💾 · ⋯ · MCP.
2. [ ] Dirty-метка на вкладке (фирменная, маленькая), Save активен только при dirty.
3. [ ] Нижний док свёрнут: Ресурсы | Журнал | Профайлер.
4. [ ] Reset layout; портрет bottom sheet 4 состояния (collapsed/peek/⅓/full).
5. [ ] Рельс инструментов у края viewport (спека P01): Select/Move/Rotate/Scale/Frame.

### P5. Типы ресурсов и создание (Content Browser)
1. [ ] «+ Добавить» → поисковый picker типов: реальные фабрики (Папка, Blueprint, Карта: пустая/Meadow)
   + видимые «скоро» с причиной: Material, VFX, Enum, Struct, DataTable, Widget, Sound.
2. [ ] Каталог семейств из ResourcePresentation (единый): Blueprint/Map/Model/Material/Texture/VFX/Anim/Audio/
   Data/UI; цвет типа отличается от выделения/статуса.
3. [ ] Enum/Struct/DataTable: сохранить в манифест проекта через тот же Store (сейчас только UI).
4. [ ] Импорт: модель (asset.import.model есть), текстура/аудио — по реальным codec.

### P6. Blueprint / общий граф
1. [ ] Полукруглая зона удаления снизу (спека §12), не конфликтующая с pan.
2. [ ] Цвета пинов по типам едины для всех графов (GraphView.pinColor) + hollow/filled.
3. [ ] Comment/Group рамки, reroute, «выбрать связанные», minimap — по одному.
4. [ ] Граф для систем: VFX (UiGraphBridge), Weather/Sky события (OnHourChanged/OnWeatherChanged как
   события в GAME VM — только если runtime-owner публикует такие события; иначе отметить GAP).

### P7. Журнал / диагностика
- [ ] Нижний док «Журнал»: результаты Qt команд (код причины уже есть `setQtCommandResult`), фильтр ошибок.

### P8. Anvil в редакторе (минимально, без новых генераторов)
- [ ] Ресурс «Персонаж Anvil» (base.solum.json, outfit/hair/skin json) видим в Content Browser с бейджем и
  открывается как документ-свойства (read-only JSON-инспектор) — до решения владельца по персонажам.

### P9. Вода (немного)
- [ ] Только раздел «Вода» в Мир при наличии runtime-owner; сейчас — пункт плана Fluxter, без кнопок.

### P10. Обложки и превью карт
- [ ] Реальный thumbnail карты при сохранении (кадр viewport) вместо шаблонной иллюстрации.

## 6. Что НЕ делаю (границы)
- Не создаю второй VM, второй store, фиктивные фабрики, фейковые проценты/компиляцию.
- Не трогаю отвергнутое: opaque fullscreen shell, legacy Back, гибрид 17.11.
- Персонажи — отложены владельцем 06.12. VFX111/ECS — отдельно.
- Engine Git: без commit/push. Roadmap PRIVATE — только документы.

## 7. Нужно от владельца
1. Место под APK: свободно ~1.5 ГБ, нужно ~2.4 ГБ (APK 1.97 + Gradle зависимости). Крупные кандидаты
   (НЕ удалены, решение владельца): `_work/anvil_3d_20261121/gothic_street_01/ue_yellow_parrot_01/native/_source_cache`
   (801 МБ, кэш распаковки UE-пака), 20 версий `gothic_street_01/blender/*.blend` (~1.3 ГБ).
2. Разрешение на online загрузку Gradle зависимостей (кэш AGP пуст).
3. Визуальный вердикт на кадрах каждого пакета.
