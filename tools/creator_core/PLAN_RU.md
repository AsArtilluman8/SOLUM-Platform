# Creator Core: источники и порядок работы

АКТУАЛЬНО 2026-11-14: владелец возобновил source-интеграцию общего Editor и параметров
экземпляров Blueprint. Согласованный маршрут tools/ui_qt_probe/EDITOR_INTEGRATION_RU.md;
текущая задача/следующее действие во внешнем CURRENT_MISSION, не старый STOP.
instanceEditable независимо от access реализуется в существующем C++ Runtime, граф v1/v2,
JNI source ABI2. Android UI/сохранение scene overrides не следуют из host PASS.
Без пакетов/Gradle/APK/native-library build/install до отдельного integration разрешения.

Режим ENGINEERING. Работа с исходниками без сборки/установки APK. Предложение из буфера —
направление, не доказательство устройства кода. Этот план не объявляет будущие функции готовыми.

## Уже найденные владельцы

| Область | Существующий код | Граница |
| --- | --- | --- |
| Сцена, transforms, история, сохранение | `coliseum/SolumColiseumController.java` | Document v3, AtomicFile, physics subsection; не общий Project Manager |
| Typed authoring | `editor/SolumAuthoringOperationV1.java`, `SolumAuthoringAdaptersV1.java` | Dispatcher/permissions/receipts; не VM исполнения игры |
| AssetID и зависимости | `runtime/assets/SolumAssetRegistryV1.java` | Свой registry generation, не версия сцены |
| Текущая модель | `scene/SceneRegistry.java` | Список active_model; не проект и не scene serializer |
| VFX graph | `tools/vfx_graph_session.py`, `tools/ui_qt_probe/UiGraphBridge.h` | Cold VFX authoring/transport; не gameplay Blueprint |
| Действия персонажа | `runtime/action/SolumActionGraph.java` | Single-slot action state machine; не общий граф игры |
| Blueprint schedule extraction | `tools/p63_10_blueprint_schedule_ir.py` | Извлечение source control flow/call chains; само по себе не подключённая VM |
| Project manifest | `schemas/project_manifest.schema.json` | Контракт метаданных; не доказательство работающего Create/Open/Save проекта |

Java-пути в таблице относительны `apps/engine/src/main/java/com/solum/engine/`.
Наличие других старых путей не исключено. Перед новым owner — точечный поиск через
`engine.api_index`, `engine.api_search` и проверка найденных исходников, не повторный полный аудит.

## Порядок

1. **Текущий ограниченный пакет:** document inspect/save/reload в существующий Dispatcher;
   обычные UI-команды через тот же путь, фиксированный файл, identity/revision/discard guards.
   Готовность различать: source подключение / host guards / Android persistence / APK lifecycle.
   Последние два сейчас отложены владельцем, не выдавать их за PASS.
2. **Проект:** проследить имеющийся manifest/Create/Open/Save до реального owner. До изменения
   схемы определить projectId/sceneId/AssetID, зависимости, восстановление и версии. Не заводить
   второй serializer для текущей сцены и не называть её файл полноценным проектом.
3. **Общий игровой Blueprint:** установить существующие исполняемые пути и выбрать один owner.
   Новое переносимое исполнение/вычисления — C++, холодные Android/UI adapters остаются тонкими.
   VFX graph остаётся специализированным authoring, а не заменой логики игры.
4. **Связки:** зарегистрированные типизированные вызовы к реальным scene/physics/render/VFX
   owners, один контракт для MCP и UI. Индекс — навигация, фактический каталог — authority.
   Не сериализовать JSON и не делать JNI-вызов на каждый узел/Tick.

## Обязательный охват gameplay Blueprint

- Float, Integer, Boolean, String, Vector, Transform; явно определённые разрядность, диапазоны,
  преобразования и единицы. Constants и instance variables с сохранением значений.
- BeginPlay, Tick и пользовательские events: определённые порядок/время/жизненный цикл,
  activation/deactivation, запрет обращений к уничтоженным объектам.
- Branch, Sequence, функции, inputs/outputs, Return, Call, public/private; private проверяется
  исполнителем, а не только скрывается интерфейсом.
- Межграфовые вызовы и Event Dispatchers с подпиской/отпиской и безопасным временем жизни.
- Сохраняемый версионированный граф, проверка типов/ссылок до запуска, ограничение циклов,
  рекурсии и работы за шаг; причинная диагностика, а не зависание игры.
- Preview/Play/Stop должны использовать тот же исполнитель с явным контекстом и восстановлением;
  не вводить отдельную Java/HTML «демонстрационную» семантику.

Это требования, **не список уже реализованного**. Закрывать по подключённым проверкам:
арифметика и типовые ошибки; события ровно в нужном порядке; private Call rejected;
перекрёстный public Call; уничтожение подписчика; ограниченный бесконечный цикл;
save/load эквивалентность графа. Host tests не заменяют будущую Android-интеграцию.

## Сборка позже

Изменение Java src/main будет включено будущей компиляцией. C++ требует реального native
build и включения нового `.so`: нынешние prebuilt jniLibs/AAR сами из исходников не обновляются.
Сейчас не запускать Gradle/APK/AAR/native builds и не просить владельца обновить приложение.
Нет заявления о готовности общего Project Manager или полного Creator Core.

## Продолжение 2026-11-13: подтверждённый scope

Проверены исходники приложения Java/C++, имена graph/project файлов, прямые consumers
`solum.project`/`project_manifest` в apps/tools/schemas. Общий PM или gameplay VM там не подтверждён.
UiAssetBridge.openProject переключает только папку реестра; Android использует существующий
`solum/assets/asset_registry_v1.properties`. Не мигрировать его молча в новые project folders.

Новый переносимый source scope — `apps/engine/src/main/cpp/creator/`:

- `SolumProjectManifest.h`: строгий codec существующего manifest v1, не файловый/scene owner.
  Ограничения: 64 KiB, depth16, 64 opaque assetRoots; строки имеют UTF-8/byte budgets. Пути из
  manifest не открываются. validationState — сохранённая декларация, не текущий результат проверки.
  Ни sceneId, ни graph references в v1 не придумывать: для полного проекта нужен явный versioned
  contract и связки с действующими domain owners.
- `SolumGameplayGraph.h`: один C++ owner программ/экземпляров игровой логики. Double Float,
  int64 Integer, bool/String/Vector/Transform; SI translation, quaternion xyzw, nonzero scale.
  Private — граница graph class, public — внешние Call. Монотонные instance IDs не являются EntityID.
  BeginPlay один раз; Tick от host с dt секунд; Stop не перезапускает instance. Для нового Play
  создаётся новый instance. Нет Tick binding — безопасный no-op.
- Функции, Branch/Sequence, межграфовые Call, типизированные dispatchers; подписки удаляются при
  Stop/Destroy/fault. Общий лимит 10 000 шагов и depth16 на входное событие; Sequence continuation64.
  При runtime fault уже выполненные записи НЕ откатываются; участники становятся Faulted, receipt
  сохраняет причину/instance/graph/function/node. Не обещать транзакцию игровых side effects.

Это выполненный **host-executable C++ source**, не gameplay в установленном APK. Вызовы пока
делают host checks/MCP offline preview. JNI source adapter добавлен ниже; Android lifecycle/world
binding, Preview/Play UI и packaged `.so` отсутствуют.
Новый `solum_creator_core` должен получить отдельную явную native packaging boundary, не скрытую
зависимость от VFX-библиотеки. Пока такой build/install запрещён. CHECK_FAST компилирует только
временный маленький unit harness, без engine/native-library build.

Выполнено далее: SolumGameplayDocument.h сохраняет игровой граф v1 без потери int64;
gameplay.validate/preview в существующем MCP исполняют тот же C++ core offline.
JNI source boundary SolumCreatorCoreJni.cpp/SolumGameplayCore.java + отдельный CMake target
описаны в NATIVE_BOUNDARY.md. Проверяются compilation/syntax/14 signatures и Java fail-closed,
не реальная Android `.so`. Gradle/native library не собирались и не подключались.

Следующие source пакеты: версия проектных ссылок и связь с существующими scene/asset owners,
permissions и source UI/MCP adapter; реальное native packaging/lifecycle доказательство остаётся
отложено. Не останавливаться после каждого PASS; хранить остаток и unavailable evidence в checkpoint.
