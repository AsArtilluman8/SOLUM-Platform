# Игровой Blueprint: текущая C++-основа

Owner: `apps/engine/src/main/cpp/creator/SolumGameplayGraph.h`. Формат:
`SolumGameplayDocument.h`, `solum.gameplay.graph` version1/2. Это общая **игровая логика**,
не VFX GraphSession, не UE Blueprint importer и пока не графический редактор.

## Параметры экземпляра / Inspector

У Variable есть `instanceEditable=false` по умолчанию — галочка «Настраивать у объекта».
Она НЕ означает public, глобальную переменную или общий параметр всех объектов.
`Runtime.instanceProperties(id)` возвращает только отмеченные параметры: name, typed defaultValue,
typed value, overridden. `configureInstance` и `resetInstance` меняют только выбранный instance.
Класс/соседние instances не изменяются. Доступ private/public по-прежнему защищает внешнюю
игровую логику; Inspector — доверенный editor-вход, его нельзя публиковать как generic game Call.
Старый `configure` остаётся public-only host API, не заменён галочкой.

Все три editor-операции разрешены только до Play (Created), stale/hidden/wrong-type отклоняются.
После Play это не runtime debugger и не способ случайно сбросить состояние игры. Inspector
snapshot — копии, до128 записей, создаётся по запросу, не каждый Tick; дополнительной копии
значений на каждый кадр и нового постоянного хранилища overrides нет. `overridden` означает
отличие от default до Play; равное default значение считается сброшенным. Это ещё не сохранение
переопределений в scene document и не привязка Runtime ID к scene EntityID.

Граф v1 читается без изменений и ничего автоматически не раскрывает. Если есть хотя бы одна
галочка, encoder пишет v2: обязательный bool instanceEditable у каждой переменной. Старые
readers отклонят v2, не потеряют флаг молча. При всех выключенных галочках canonical encoder
пишет v1. Неизвестные поля/версии и не-bool флаги отклоняются. JSON графа хранит defaults/флаги,
не значения живых экземпляров. Color пока не отдельный gameplay Value: не выдавать Vector за
готовый RGBA/HDR тип.

В существующем `gameplay.preview` доступны actions `inspect_instance` (alias),
`configure_instance` (alias/name/value), `reset_instance` (alias/name). Inspector action возвращает
properties в receipt. Это реальное выполнение тех же C++ headers, не Android/world proof.
JNI source ABI2 предоставляет те же три операции, fail-closed без проверенной библиотеки.
JNI output≤64KiB / MCP response≤256KiB: слишком большой снимок отклоняется, а не обрезается.
Qt/Android Inspector widget и scene persistence ещё не подключены.

## Что уже исполняется

Float=double, Integer=int64, Boolean, String, Vector3, Transform(TRS10); константы,
instance variables, функции и возвращаемые значения. Translation в метрах, rotation quaternion
xyzw, scale безразмерный ненулевой (отрицательный допускается). Строки UTF-8 с бюджетом4 KiB.
Нет неявного преобразования Integer/Boolean/Float. В документе Integer — десятичная **строка**,
поэтому JSON/JS не теряет последние биты int64. Float — конечное JSON number.

Порядок: `create(graphId)` → `start(instanceId)` (BeginPlay один раз) → `tick(dtSeconds)` или
`send(customEvent,args)`/`call(publicFunction,args)` → `stop` → `destroy`. Отсутствующий Tick
binding — no-op. Стопнутый instance не перезапускается: новое Play создаёт новый instance.
Идентификаторы instance монотонные внутри Runtime, не EntityID/AssetID и не сохраняемые адреса.

До start можно `configure(instance,publicVariable,typedValue)`: тип проверяет C++ owner,
private нельзя переопределить, defaults класса/соседних instances не меняются. После активации
initial override запрещён (для live изменений автор может определить public setter функцию).
Граф-файл хранит defaults определения, не runtime overrides; проектные component overrides
должны сохраняться отдельно, без сохранения временных instance IDs.

`startAll(ids)` сначала проверяет ВСЮ группу, затем активирует всех, затем доставляет BeginPlay
в host-порядке. Это позволяет вызовы к подготовленным peers во время первого BeginPlay.
Подписки можно подготовить в Created; доставка требует Active получателя. Общий budget10k на
группу; fault во время BeginPlay останавливает всю активируемую группу, уже выполненные записи
не откатывает. Неверный handle/повтор до активации не меняет ни одного участника.

Private ограничен graph class, public разрешает внешний Call. Host не может прямо вызвать
private функцию; событие вызывает явно привязанную локальную функцию. Подписки dispatcher
типизированы; порядок — порядок регистрации; Stop/Destroy/fault отписывает участника.
Lifecycle BeginPlay/Tick нельзя подделывать обычным send или подпиской.

Операции IR: CONSTANT, READ, WRITE, ADD, SUBTRACT, MULTIPLY, LESS, EQUAL, BRANCH, SEQUENCE,
CALL, EMIT, HOST_CALL, RETURN, END_PATH. ADD/SUBTRACT также Vector; MULTIPLY пока числовой.
Sequence исполняет branches по порядку, затем next; END_PATH завершает текущую ветку,
RETURN завершает функцию целиком. Результат функции пишется только при успешном Call.

HOST_CALL допускает только таблицу, переданную доверенным native host, не объявления authority
из документа. Текущая `SolumCreatorEngineBindings.h` использует **существующий** SolumMatterCore:
`matter.solid_mass(STRING presetId,FLOAT volumeM3,BOOLEAN certifiedSolid) -> FLOAT kg` и
`matter.box_volume(VECTOR halfExtentsM) -> FLOAT m3`. В JSON graph не копируются формулы;
неизвестный preset, неподтверждённый solid volume или незарегистрированная функция отклоняются.
`hostBindings` в ответе offline MCP показывает действительные имена/owner/types.
Это чистые вычисления, не создание тела/изменение сцены. Stateful HostCall пока не допускается;
для него нужны существующий world owner, lifetime/authority и отдельные checks.

Это линейный типизированный execution IR, **не утверждённый вид визуальных нод/пинов**.
UI layout/цвета/координаты не являются runtime state. Пример канонического файла:
[`counter.gameplay.json`](../creator_core/examples/counter.gameplay.json).

## Ошибки и ограничения

До загрузки проверяются схема/version, неизвестные/дублирующиеся поля, типы, ссылки,
доступ и размеры. Чтение неинициализированного register проверяется также при исполнении.
Общий budget на входное событие:10 000 узлов, depth16 вызовов; Sequence pending64.
Не допускаются NaN/Infinity и int64 overflow. При fault затронутые экземпляры останавливаются
в Faulted; уже выполненные записи **не откатываются**. Receipt содержит accepted/stateChanged,
reason, steps, instance/graph/function/node и causal diagnostic. Не делать автоматический retry.

Нет заявления об отсутствии allocations: function registers, arguments, strings и диагностический
контекст сейчас используют ограниченные контейнеры. Нет измеренного target performance/FPS.
Один serial host владеет Runtime; не вызывать его одновременно или reentrantly из callbacks.

## MCP: доступно без APK

- `gameplay.validate`: `{document: object, dry_run: false}`. Проверка документа тем же C++ codec.
- `gameplay.preview`: `{document, instances, actions, observe, dry_run: false}`.
  `instances` до8: `{alias:"a",graph:"Counter"}`.
  `actions` до64: `{op:"start",alias:"a"}`, `{op:"tick",alias:"a",seconds:0.25}`,
  `{op:"call",alias:"a",name:"add",args:[{type:"INTEGER",value:"4"}]}`;
  также send/custom event, stop, destroy.
  Подготовка: `{op:"configure",alias:"a",name:"count",value:{type:"INTEGER",value:"50"}}`,
  `{op:"start_all",aliases:["a","b"]}`. Подписка:
  `{op:"subscribe",source:"a",dispatcher:"Signal",target:"b",event:"Receive",subscription:"s"}`;
  отмена `{op:"unsubscribe",subscription:"s"}`.
  `observe` до8: `{alias:"a",variable:"count"}`; только public variable.

Прогон создаёт временный Runtime и возвращает реальные receipts/values. Независимые actions
проверяются далее после rejected action; общий accepted=false, если был reject или наблюдение
недоступно. Отсутствующее значение — unavailable с причиной, не PASS. Нет управления реальной
сценой, файлами проекта, рендером или физическими телами. Подписки проверяются тем же C++ owner,
не дополнительным Python/Java механизмом.

Dry-run по умолчанию ничего не компилирует/исполняет и **не проверяет семантику документа**.
Реальный прогон при необходимости компилирует один isolated CHECK_FAST host-helper, кешируя
по hashes исходников, compiler profile и RapidJSON headers; это не сборка `.so`/APK/Filament.
Сборки helper сериализованы, перед новой действует45°C guard; нет установки пакетов.
Если компилятор/проверенные headers недоступны, явный отказ — не Python/Java заменитель VM.
Вход≤1 MiB, выход≤256 KiB, timeout15s. Передача через stdin, без shell/клиентского executable.

## Что ещё не готово

JNI source adapter уже добавлен: [ABI/lifetime и доказанность](../creator_core/NATIVE_BOUNDARY.md).
Есть Java compilation, C++ syntax/signature проверки и fail-closed без библиотеки;
нет shared-library linkage/Android execution/packaging. Нет привязки к игровому world,
реальным scene entity handles, physics/VFX/render owners. Граф не может пока двигать объект
сцены: такого stateful HostCall здесь нет.
Нет полного Project Create/Open/Save/Recovery: manifest v1 codec — только метаданные.
Сохранение графа сохраняет его определение/initial values, **не runtime savegame**.

## AssetID → C++ source integration

`SolumGameplayAssets.open(registry,assetId,expectedGeneration)` использует существующий
Registry, не клиентский filename. Новый `Registry.readSmallPayload` возвращает private immutable
снимок байтов, проверяя **его** размер/SHA256. `copyBytes()` даёт отдельную копию. Точная
generation обязательна (0 не означает discovery); cold global limit8 MiB, граф limit1 MiB.
Нет изменений generation/metadata при чтении, чтение не запускается каждый кадр.

Loader принимает роль OTHER из текущего registry v1 (новый persisted enum молча не вводится),
проверяет объявленную closure тем же owner с бюджетом128 ресурсов/точной generation и передаёт
байты native codec. Java не проверяет графовые типы/операции вместо C++. `Loaded` сохраняет
AssetID, revision, SHA256, generation захваченного источника; обновление registry не переписывает
живой Runtime молча, требуется явная новая загрузка. Close освобождает native session.

Проверка root snapshot не пинит все внешние файлы. Closure проверяет объявленные зависимости
на момент проверки, не гарантирует их вечную неизменность. Будущие stateful bindings должны
отдельно получать проверенные payload/handles от их владельцев. При отсутствии `.so` Loader
отказывает до чтения ресурсов. Успешное Android/native открытие AssetID ещё UNAVAILABLE;
host tests доказывают реальные байты Registry и fail-closed ветвь, не JNI execution.

`python tools/test_solum_node07_asset_registry.py` — положительные/негативные snapshot tests,
отсутствие мутаций/утечки mutable bytes, corruption/missing/size/generation и native unavailable.
Receipt: `_work/creator_core_checks/assets/receipt.json`.
Существующие Java scene/asset owners не заменены. Новая `.so` не возникает от копирования C++:
будущий native build/package path ещё должен быть подключён. APK-проверки отложены владельцем.

Проверки: `python tools/creator_core/check_contract.py`,
`python tools/creator_core/check_gameplay.py`, `python tools/test_gameplay_mcp.py`.
Unit receipts: `_work/creator_core_checks/{manifest,gameplay}/receipt.json`.
