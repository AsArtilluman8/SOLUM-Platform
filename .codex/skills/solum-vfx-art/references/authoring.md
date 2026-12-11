# VFX_GUIDE — как агенту делать сильный VFX в SOLUM

> Исправленная копия от 2026-11-11. Оригинал сохранён. Художественное дополнение не внесено; исправлены технические факты, границы доказательств и правила итераций.

Ядро. Читай целиком перед любой VFX-задачей. Рецепты лежат в `recipes.md`, открывай только нужный.
Источник фактов: аудит движка (`VFX_ENGINE_ANSWERS.txt`, коммит `e29c4c48`, ветка `patch/perf-v3-t3-r20`).

---

## 0. Главные правила

1. **Не выдумывай.** Если в этом файле нет модуля, поля или диапазона, не угадывай. Спроси `vfx.inspect` (capabilities/dependencies) или смотри в `VFX_ENGINE_ANSWERS.txt`.
2. **Сначала замысел, потом команды.** Перед первым `vfx.edit` напиши план: слои, фазы, кривые, палитра, референс-ощущение (см. раздел 2).
3. **Смотри результат.** Без `vfx.preview` не заявляй, что эффект хорош. «Скомпилировалось» не равно «красиво».
4. **Не обещай AAA.** Ни один инструмент не даёт гарантии. Ты приближаешь результат и честно сообщаешь, что не проверено.
5. **Не навязывай шаблон.** Чёрный слэш или тёмный дым может быть намеренно не ярким. Проверки идут от замысла, а не от «обязательно свет, distortion и яркость больше 1».

### Шкала доказательств (используй в отчётах)

| Уровень | Что значит |
|---|---|
| `MODEL` | Есть в enum или модели данных |
| `ADMITTED` | Проходит compiler и валидацию |
| `CONNECTED` | Подключено к MCP, и ты можешь это вызвать |
| `GPU_PROVEN` | Реально отрисовано через `vfx.preview` |
| `USER_ACCEPTED` | Пользователь подтвердил, что выглядит хорошо |

В финальном отчёте для каждого слоя и фичи пиши максимум, чего достиг. Не поднимай уровень на словах.

---

## 1. Что реально есть в MCP

Девять VFX-инструментов после пакета 2026-11-11 (остальные `solum_*` служебные: статус, отчёты, Telegram):

| Инструмент | Для чего | Обязательные поля |
|---|---|---|
| `vfx.open` | открыть проект и сессию | `project`; `document`, `pack`, `preview_profile` необязательны [К1] |
| `vfx.inspect` | прочитать документ, capabilities, dependencies | `session_id` |
| `vfx.edit` | одна атомарная команда | `session_id`, `expected_revision`, `operation` (object) |
| `vfx.preview` | кадр с GPU | `session_id`, `expected_revision`; `action` необязателен, если задан — `step` или `restart` [К1] |
| `vfx.save` | сохранить | `session_id`, `expected_revision`, `document`; для `bundle` дополнительно нужны `rights` и `pack` [К1–К2] |
| `vfx.resources` | ресурсы проекта | `session_id` |
| `vfx.close` | закрыть сессию | `session_id` |
| `vfx.catalog` | parser-derived формы 39 edit-команд, enums и source hashes; не semantic admission | нет; `dry_run=false` для чтения |
| `vfx.capture` | restart/replay, выбранные native кадры и контактный лист | `session_id`, `expected_revision`, отсортированные уникальные `steps` (1..8 индексов 0..114); `sheet` необязателен, true по умолчанию |

`vfx.capture` использует существующий host, не отдельный renderer/clock. Индекс0 — фактический первый подтверждённый baseline age, не обещание t=0. Начальные шаги без GPU readiness отмечаются UNAVAILABLE и учитываются отдельно (не более12 дополнительных шагов); при отсутствии готовности — отказ. Общий бюджет120с; при ошибке остаётся partial receipt в `.captures`, но complete/PASS не возвращается. Контактный лист уменьшает реальные кадры и не объявляется оригинальным native кадром. Видео остаётся отдельным capture/reel workflow.

### Ловушки, о которых надо знать заранее

- **`dry_run` по умолчанию `true`.** Без `dry_run: false` ничего реально не происходит. Ответ явно содержит `executed:false`, `validation_scope:ENVELOPE_ONLY_NOT_CANONICAL_OPERATION`. Это НЕ проверка внутренней `operation`; она не доходит до canonical owner. [К1–К3]
- **Каждая правка требует `expected_revision`.** Устаревшая ревизия отклоняется. Бери актуальную из ответа предыдущего вызова.
- **Одна команда на вызов `vfx.edit`.** Пакетного режима нет (атомарность `SINGLE_CANONICAL_COMMAND`). Эффект из 6 слоёв это десятки вызовов, планируй заранее.
- **Схема `operation`:** `tools/list` выдаёт parser-derived `oneOf` из 39 разрешённых edit-команд; те же формы — в `vfx.catalog`. Это метаданные формы, не полная semantic validation: kind-dependent source fields, значения и renderer-комбинации проверяет canonical owner. Defaults/ranges нельзя выдумывать.
- **Для stateful authoring нужно постоянное соединение.** Сессия живёт в одном stdio-процессе. Stateless `vfx.catalog` доступен и одиночным CLI-вызовом.
- **Превью:** управляющие действия — `step` и `restart`; action необязателен. Произвольные time/seed/размер/камера не являются аргументами этого MCP-вызова. Размер/камера берутся из профиля host; `vfx.open(preview_profile=...)` проверяет и привязывает его hash, но сам не перенастраивает host. Seed не является полем preview-profile. Шаг 0.035 с подтверждён только для проверенного isolated host. [К1–К2, К5]
- **Превью работает только на Vulkan** и при настроенном `SOLUM_VFX_PREVIEW_ACCESS`. Иначе честный `BLOCKED`, не подделывай кадр.
- **При `BLOCKED` не делай ретраев вслепую.** Прочитай `REASON_CODE`, исправь причину.

---

## 2. Как думать об эффекте

Перед командами заполни этот шаблон (в ответе пользователю или в своих заметках):

```
ЭФФЕКТ: <название>   ДЛИТЕЛЬНОСТЬ: <сек, recipe.duration допускает 0.7..4>
ЧУВСТВО: <3 слова: тяжёлый, резкий, зловещий...>
ПАЛИТРА: доминантная / акцент / нейтральная или тёмная, если нужна
ФАЗЫ: только нужные замыслу (ожидание/удар/удержание/рассеивание/цикл), с временем
СЛОИ: id | роль | renderer | shape | budget | ключевые модули | ресурс
КРИВЫЕ: что меняется по возрасту (размер, прозрачность, цвет, скорость)
ВТОРИЧНОЕ: свет, искры, дым-след, подпрыгивающий мусор
РИСКИ: что может не сработать в движке (см. раздел 4)
```

### Принципы (то, что отличает «прототип» от результата)

1. **Роли, а не количество слоёв.** Выбери только нужные замыслу роли: тело, ядро, след, мелкие детали, контакт с окружением и т.д. Роль может быть реализована одним или несколькими слоями; один слой тоже допустим. Свет, дым и искры не обязательны.
2. **Фазы по замыслу.** Задерживай появление только там, где это выражает ожидание, удар или последствия. Одновременный burst и постоянный цикл тоже допустимы. Инструменты: `LAYER_DELAY`, `EMISSION_PHASE`, `INSTANT_BURST`, `ON_AGE`/`START_MOTION`.
3. **Осмысленная динамика.** Меняй размер, прозрачность и цвет по возрасту там, где этого требует замысел. Константы и стабильные циклы тоже допустимы. Инструменты: `GRADIENT_OVER_LIFETIME`, `SCALE_OVER_LIFETIME`, `OPACITY_OVER_LIFETIME`, `module.source` / `material.source`.
4. **HDR-цвет.** RGB в градиенте не обрезается единицей (`material.gradient`: RGB 0..64, альфа 0..1). Ядру можно давать значения больше 1. Bloom включается профилем превью и в рендере, но формат буфера не подтверждён, поэтому проверяй глазами.
5. **Упорядоченность или вариативность по замыслу.** Для органического огня может понадобиться контролируемый разброс; для руны — точная симметрия. Не добавляй шум ради сложности. При необходимости используй `RANDOM_RANGE`, `NOISE`, `COHERENT_ADVECTION`, `TURBULENCE`, `ANGULAR_VELOCITY`.
6. **Контраст масштабов.** Крупные медленные формы плюс мелкие быстрые детали.
7. **Читаемый силуэт в нужный момент.** Мгновенная атака должна читаться сразу; накопление энергии может раскрывать форму постепенно. Не навязывай единые «2–3 кадра» всем эффектам.

---

## 3. Рабочий процесс (цель: 5-10 минут на эффект из проверенного рецепта)

```
1. open       vfx.open(project, document?, pack?, dry_run=false) → session_id, revision
2. orient     vfx.inspect → capabilities, dependencies
              vfx.resources → какие ресурсы доступны
3. plan       заполнить шаблон из раздела 2
4. base       vfx.edit op=create archetype=<...>  (даёт заготовку слоёв) ИЛИ layer.add
5. build      по слою: layer.renderer / layer.spawn / layer.emission / layer.texture
              → module.add ×N → material.gradient / material.scalar / material.surface
              (каждый вызов с актуальным expected_revision)
6. verify     vfx.preview action=restart, затем step несколько раз
              смотреть кадры: ранний, пик, середина, хвост
7. critique   чеклист из раздела 6; назвать дефект, причину и проверяемый признак
8. repeat     максимум 3 круга правок/проверок; правила остановки — раздел 6.1
9. save       vfx.save(session_id, expected_revision, document, dry_run=false), затем vfx.close
10. report    что сделано, на каком уровне доказательств, что не проверено
```

**Как смотреть «кадр N».** Произвольного seek нет. Делай `restart`, затем `step` нужное число раз. Для набора контрольных кадров снимай последовательность (например после 3, 10, 30 шагов) и сравнивай. Один красивый кадр не доказывает красоту движения: смотри несколько.

---

## 4. Границы движка (чего НЕ обещать)

Это важно для честных планов. Всё ниже взято из аудита.

| Тема | Статус |
|---|---|
| Soft particles | `DepthBehavior.SOFT_PARTICLE_HOOK` отклоняется compiler. DepthFade есть только в prepared-source материалах, не для любого authored-материала через MCP |
| Distortion / рефракция | Общий `distortionHook` отклоняется. Source-путь есть, но не для любой комбинации |
| Blend | `ADDITIVE`, `ALPHA`, `PREMULTIPLIED`, `MASKED`, `OPAQUE`. **MULTIPLY нет** |
| Свет от частиц | Один общий POINT-свет с огибающей сильнейшего слоя. Не по свету на частицу. `lighting.configure`: RGB 0..1, intensity 0..4000 |
| Rejected event actions | `SET_PARAMETER`, `LIGHT_PULSE`, `AUDIO_REQUEST_HOOK` отклоняются. Рабочие: `SPAWN_CHILD`, `ENABLE/DISABLE_LAYER`, `START_MOTION`, `WORLD_EFFECT_REQUEST` |
| Motion blur | Полноценный VFX motion-vector/blur путь НЕ ПОДТВЕРЖДЁН аудитом. `STREAK_SHUTTER`/`STREAK_SEGMENTS` — геометрия-шлейф, не доказательство motion blur [К6] |
| Дым | `CROSS_PLANE_VOLUME` — 3 ортогональные карточки, не fluid volume. Lit-дым есть; объёмное самозатенение НЕ ПОДТВЕРЖДЕНО аудитом [К6–К7] |
| Столкновения | Есть ground response и граница внешнего `SolumVfxSceneQuery.traceSegment`; screen-depth collision для этого authoring-пути НЕ ПОДТВЕРЖДЁН. Material SceneDepth не доказывает collision [К4, К6] |
| Постобработка | В VFX MCP нет DOF, chromatic aberration, vignette, grain, тряски камеры |
| Tonemapping | Селектора ACES/Reinhard нет |
| Сортировка | Общий OIT НЕ ПОДТВЕРЖДЁН аудитом; source sorting реализован отдельно. Пересекающиеся прозрачные слои требуют проверки [К6] |
| Процедурные текстуры | Нет `resource.generate`. Маски и атласы готовятся вне MCP (cold tools) |
| Сжатие текстур | ASTC/ETC2/BC в VFX-контракте не подтверждены (PNG8, RGBA16F, R32F) |
| Лимиты | ≤24 слоёв, ≤128 бюджет на слой, суммарно ≤256 state slots и ≤512 quads (legacy recipe). Native-популяция до 4096, но это другая единица, не складывай |
| Платформа | Android/Vulkan подтверждён. iOS, desktop, консоли не доказаны |
| Производительность | FPS тяжёлого эффекта не измерен. Не заявляй цифры |

Если замысел требует ограниченной или неподтверждённой возможности, сначала проверь существующий доступный путь и зависимости. Неподтверждённость не означает отсутствие. Если точный путь недоступен, обозначь блокер; замену можно предложить явно, но кольцо не является distortion и не считается выполнением исходного требования.

---

## 5. Справочник команд `vfx.edit`

Формат: `operation = { "op": "<имя>", ...поля }`. Формат каждого поля сверяй с canonical parser и transport allowlist. **Не используй dry-run как validator внутренней команды:** до owner она не доходит. CLI и MCP имеют разные allowlists; наличие `case` в CLI не означает доступность через `vfx.edit`. [К1–К3]

| op | Поля | Заметки |
|---|---|---|
| `create` | `archetype`, `theme`, `speed`, `size`, `duration`, `sparks`, `attachment` | Создаёт заготовку слоёв по архетипу (всего 13 типов, список смотри в `inspect`). Известные: `FIRE`, `PROJECTILE`. Пример из проверенного генератора: `archetype=FIRE theme=SOLAR_GOLD attachment=WORLD size=1.45 speed=4.2 duration=2.6 sparks=28`. Заменяет слои, поэтому делай первым |
| `recipe.duration` | `value` | 0.7..4 с |
| `lighting.configure` | `r g b intensity` | RGB 0..1, intensity 0..4000. Меняет recipe palette/light settings и сохраняет точный `previous.system` через `withSystem(previous.system)`; слои не пересоздаёт. Source-identity recipe отклоняется [К3] |
| `layer.add` | `id` | новый пустой слой |
| `layer.remove`, `layer.duplicate` (`id`,`new_id`), `layer.enabled` (`id`,`enabled`), `layers.keep` (`ids` через запятую) | | `layer.require` есть в CLI, но не в MCP `EDIT` allowlist [К2–К3] |
| `layer.space` | `id`, `space` | `WORLD`, `ENTITY`, `SOCKET`, `PARENT`, `EVENT`. `MESH` — renderer, не space [К4] |
| `layer.renderer` | `id`, `renderer` | Видели: `FLIPBOOK`, `BEAM_LINE`, `LIGHT`, `MESH`. Также `SPRITE`, `RIBBON` |
| `layer.spawn` | `id`, `shape` | Видели: `DISC`, `HEMISPHERE`, `CONE`, `POINT`. Также `LINE` |
| `layer.emission` | `id`, `budget`, `lifetime`, `radius` | budget ≤128 |
| `layer.size` / `layer.size_source` | `id`, `value` / source | |
| `layer.texture` | `id`, `texture`, `columns`, `rows` | ресурс из каталога, сетка флипбука 1..16 |
| `layer.resources` / `layer.mesh` | `id, mesh, mask` / `id, mesh` | `layer.mesh` сохраняет прежний mask [К3] |
| `layer.baked` | `id texture columns rows frames duration onset repeat fade_in fade_out size` | готовый клип из атласа |
| `module.add` / `module.set` | `id`, `module_id`, `type`, `x`, `y`, `z`, `value` | `type` из enum модулей |
| `module.source` | `id`, `module_id`, `slot` (`x/y/z/value`), + описание источника | кривые, рандом, шум |
| `module.remove`, `module.enabled`, `module.move` (`delta` только -1/1) | | `module.inspect` есть в CLI, но не в MCP `EDIT`; чтение стека — через `vfx.inspect` [К2–К3] |
| `event.bind` | `id event_id trigger action target threshold` | см. раздел 4 про запрещённые действия |
| `material.color` | `id r g b a` | константа |
| `material.gradient` | `id start end` | `start`,`end` = `r,g,b,a` через запятую; RGB 0..64, A 0..1 |
| `material.scalar` / `material.source` | `id`, `field`, `value` / source | поля вроде opacity, emissive |
| `material.surface` | `id texture columns rows blend lighting lighting_emission` | `blend`: ADDITIVE/ALPHA/... |
| `material.erosion` | `id mask scale_u scale_v scroll_u scroll_v invert` | dissolve. scale 0.01..64, scroll ±8 |
| `material.channel` | `id channel resource strength` | `OPACITY/EMISSIVE/ALPHA_REMAP/NORMAL/FLOW` |
| `material.flow_velocity` | `id u v` | |
| `material.emission_mode` | `id mode` | |
| `material.program` | `id resource` | authored-функция материала |
| `construction.stages` | `sources` — project-relative пути через запятую | Atomic recook всех текущих слоёв; узкий native profile, это не автоматический перевод любого legacy preset [К3, К5] |
| `gesture` | `id target curve_id x y min max smoothing max_deviation` | рисованная кривая |
| `undo`, `redo` | | |
| `resource.texture` / `resource.mesh` / `resource.material` | `path`, `alias`, остальные поля — по parser | Вызывать через `vfx.resources(operation=...)`, НЕ `vfx.edit`. Только до pack.open, не более 32 prepared descriptors [К2–К3] |

Кривые: 2..256 ключей в транспорте, времена 0..1, интерполяция `CONSTANT/LINEAR/CUBIC` (для CUBIC нужны `arrive` и `leave`).

### Модули по ролям (enum `ModuleType`, всё из аудита)

- **Рождение:** `CONTINUOUS_EMISSION`, `SPAWN_RATE` (>0..1000/с), `INSTANT_BURST`, `EMISSION_PHASE`, `LAYER_DELAY`, `POSITION_OFFSET`, `SPRITE_PIVOT`, `SPRITE_SIZE_RANGE`, `SPRITE_SIZE_RECT_RANGE`
- **Движение:** `INITIAL_VELOCITY`, `RADIAL_VELOCITY`, `ACCELERATION`, `GRAVITY`, `DRAG`, `ORBIT`, `VORTEX`, `ATTRACTOR`, `REPULSOR`, `TURBULENCE`, `COHERENT_ADVECTION`, `TARGET_INFLUENCE`, `ANGULAR_VELOCITY`
- **Ориентация:** `ALIGN_TO_VELOCITY`, `ALIGN_TO_SURFACE`, `SURFACE_OFFSET`, `RECEIVER_HEMISPHERE`, `MESH_VELOCITY_FRAME`, `MESH_INITIAL_ROTATION`
- **Жизнь:** `SCALE_OVER_LIFETIME`, `AXIS_SCALE_OVER_LIFETIME`, `COLOR_OVER_LIFETIME`, `OPACITY_OVER_LIFETIME`, `UV_ANIMATION`, `DYNAMIC_MATERIAL_0`
- **Ленты и объём:** `RIBBON_LENGTH`, `RIBBON_FLOW`, `RIBBON_PROFILE`, `RIBBON_VOLUME`, `LINKED_PARTICLE_TUBE`, `BEAM_DIRECTION`, `BRANCH_SHAPE`, `CROSS_PLANE_VOLUME`, `STREAK_SHUTTER`, `STREAK_SEGMENTS`
- **Прочее:** `COLLISION`, `PARTICLE_STATE_CLOCK` (служебный, не трогать для «арта»)

Диапазоны слотов `x/y/z/value` для многих модулей не документированы. **Не придумывай значения по умолчанию.** Бери числа из рабочих примеров (`fire` в аудите, раздел 6.3) и подгоняй по превью.

---

## 6. Чеклист самокритики (после каждого превью)

Отвечай честно, по каждому пункту «да / нет / не применимо»:

1. Силуэт читается в первых кадрах? Понятно, что это за эффект?
2. Представлены ли нужные замыслу роли без лишних слоёв? Минимального количества нет.
3. Соответствует ли порядок появления фаз замыслу? Задержка, одновременный burst или непрерывное действие допустимы.
4. Соответствуют ли изменения или стабильность размера, прозрачности и цвета замыслу?
5. Соответствуют ли вариативность и симметрия замыслу? Отсутствие рандома само по себе не дефект.
6. Есть **контраст**: крупное медленное и мелкое быстрое?
7. Соответствует ли яркость замыслу и условиям просмотра? HDR зависит от контракта цвета/эмиссии/экспозиции, не только от числа RGB градиента. Bloom и белое ядро не обязательны.
8. Хвост рассеивается плавно, а не обрывается на месте?
9. Нет ли видимых швов атласа, зерна или «карточности» (плоские спрайты под одним углом)?
10. Нет ли пересекающихся прозрачных слоёв с видимым мерцанием порядка?
11. Не противоречит ли что-то замыслу (слишком светлый «злой» эффект, слишком чистый «грязный» и т.д.)?
12. Укладывается в лимиты (слои, бюджет, quads)? Нет ли предупреждений coverage/overlap?

### 6.1. Ограниченные итерации и остановка

Исходное превью — baseline, затем **максимум 3 круга «правка → проверка»** в рамках задачи. Не требуется находить три дефекта, если их нет.

Перед каждым кругом запиши:
- наблюдаемый дефект и кадр/интервал;
- названную причину: подтверждённую или явно помеченную гипотезу;
- ограниченный набор изменений;
- проверяемый признак: что именно должно измениться и что обязано сохраниться;
- сравнение с тем же baseline/profile и результат: исправлено / не исправлено / не удалось проверить.

Остановись раньше трёх кругов, если критерии задачи выполнены; если упёрся в недоступную capability/ресурс/host; либо проверка не дала новой информации и повторение не обосновано. После третьего круга сохрани текущий результат и остаточные дефекты, сообщи статус и запроси решение для дальнейших итераций. **Предел кругов не означает PASS или USER_ACCEPTED.** Не обходи его переименованием той же задачи. Проверки безопасности и сохранение evidence не являются дополнительной художественной полировкой.

### Типичные реальные ошибки (из проверенных артефактов)

- Одна detail-маска как вся прозрачность: нет отдельного управления телом и эрозией. Разделяй через `material.channel` (OPACITY, ALPHA_REMAP) и `material.erosion`.
- Сложная детальная текстура даёт «зерно» (stipple) при обычной выборке. Помогает `TRILINEAR`, но для атласов он отклоняется без gutter.
- Cross-plane и mesh-оболочки приняты за объём. Это карточки, ожидания «как у fluid» будут обмануты.
- Красивый статичный кадр при плохой временной связности. Смотри последовательность.
- Расширить кольцо не равно повернуть его сечение на 90°. Проверяй, что именно просил пользователь.

---

## 7. Что сообщать пользователю в конце

Коротко, без пересказа шагов:

1. Что получилось (название, длительность, слои).
2. Уровень доказательств по шкале из раздела 0 (самый высокий реально достигнутый).
3. Что **не проверено**: производительность, другие устройства, поведение с реальным игровым миром.
4. Что имитировано обходным путём (например «distortion» через кольцо).
5. Один следующий шаг.

---

## 8. Обратная связь для разработчика движка

Если ты упёрся в ограничение движка (отклонённый hook, отсутствующая возможность, неясный диапазон), **допиши строку в `/storage/emulated/0/Download/ENGINE_TODO_CORRECTED.md`** в раздел «Найдено агентами», по формату:

```
- [дата] <что пытался> | <ответ/ошибка движка, REASON_CODE> | <что сделал вместо> 
```

Не молчи об ограничениях. Это главный способ улучшить движок.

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
