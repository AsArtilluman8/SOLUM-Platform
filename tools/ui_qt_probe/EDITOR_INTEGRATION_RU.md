# Подключение общего редактора SOLUM

## Текущее подключение — 2026-11-15

OWNER UX correction: граф сам является редактором, без кнопок входа в
редактирование/черновик/применить. GAME-операции непосредственные; внутреннее
состояние автора живёт в существующем UiGameplayDocument и том же C++ Program.
Незавершённая схема сохраняется тем же Document codec с отдельной schema
solum.gameplay.authoring; executable decode её не принимает, Runtime по-прежнему
строго валидирует перед исполнением. Загрузка предпочитает authoring и никогда
не подменяет его повреждение старым compiled файлом. Новая функция/событие
получает подключаемый Sequence-entry, а не тупиковый End. Локальный void/zero-arg
Call использует существующий native Op::Call. Typed signatures/world linkage
из нижнего списка этим не реализованы.
50 UX вопросов и решений: Download/SOLUM_GRAPH_UX_50_20261115.txt; первичный
аудит записи: Download/SOLUM_UI_UX_REVIEW_20261115.txt.

ACTIVE correction after owner screenshots: Ink II layout/silver-ink palette are the
reference; Matte Foundry only informs node styling. The opaque fullscreen shell and
legacy Back navigation were REJECTED, not accepted Editor behavior.
EditorShell now reserves a transparent live viewport. A bounded Android UI adapter
positions the existing Filament SurfaceView and forwards gestures starting inside it.
No captured-image viewport, new camera, renderer or scene owner. Surface composition,
input and rotation still require device proof for this change.
Android density / Qt Screen DPR normalizes physical-pixel embedded hosts once.
Portrait uses context docks; landscape side panels. Back closes dock/document within Qt.
Legacy presentation is no longer exposed by the Qt menu. Diagnostics uses the
same exportRenderDebugZip owner via diagnostics.export; MOVE/ROTATE/SCALE use
the same scene controller via revision/epoch-fenced gizmo.mode. Do not delete
old renderer/controllers or engine SOURCE fail-closed paths with the old UI.
The entire legacy render/environment/test toolbox is NOT yet migrated.
Curve/data editors are contextual documents, not permanent feature tabs; missing scene
bindings/codecs below remain missing. Current APK identity/checks: external mission/handoff.
Package identities below are HISTORICAL and must not determine the current candidate.

Единый подписанный APK: `/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk`,
338646733bytes, SHA256 `11f1661f3019543dcf0080a271a9fe33113e5e310bdfeeb9f9e0441e32d9ce4a`.
17 package checks PASS: `_work/ui_engine_build/verification/receipt.json`.
Общая оболочка включена через opt-in в существующую Activity, сохранены физика/Filament/STL.
Установка/Activity/IME/rotation/Surface/RAM/visual verdict пока НЕ проверены.
В опубликованном ранее APK GAME Blueprint authoring не подключено. Новый исходный Qt-адаптер
UiGameplayDocument использует существующий C++ Document/Program/Runtime:43 host-проверки PASS,
включая typed links, выполнение, save/reload/history и защищённый от устаревания layout sidecar.
Это отдельный пользовательский GAME-документ; привязки к объекту/событиям мира ещё нет.
Нельзя загружать неподдерживаемый этим первым UI документ как будто он полностью редактируем:
вызовы/host calls/сложные сигнатуры должны явно отклоняться с сохранением файла.
Curve scene bindings отсутствуют, data editors scaffold.
Это готовый пакет для проверки интеграции, не заявление полного Editor DONE.

Текущий экономный путь: `python tools/ui_qt_probe/run_engine_build.py payload`, затем
`tools/matter_foundation/stream_apk.py --qt-editor --output` с новой собственной папкой результата.
Это настоящие Gradle DEX/compiled resources + исходные assets, без промежуточных652MiB копий.
Не повторять полный Gradle assemble с теми же нехваткой места/данными; сборка не нужна без изменений.
Точное продолжение и источники доказательств — external CURRENT_MISSION/LAST_HANDOFF.

Режим ENGINEERING, 2026-11-14. Одобрено владельцем после обсуждения UI/Blueprint.
Внешний mission/handoff — текущая задача; этот файл — контракт и порядок, не второй ledger.

## Согласовано

- Основа оформления: Download/solum_ui_ink_v2.html. Компактность, шапки нод/пины,
  общие контролы; не увеличивать кнопки до типичного Android. HTML — референс, не runtime.
- Граф поверх сцены в общей системе вкладок. Переключение сохраняет документ, выделение,
  положение/масштаб. Scene/Filament owner один, вкладка не создаёт вторую сцену.
- На узком экране панели по контексту, не все одновременно. В landscape те же документы
  и действия с другой раскладкой; сохранение layout не означает сохранение проекта.
- Дерево сцены, каталог ресурсов, свойства, поиск/фильтры, общие меню/диалоги,
  палитра/числа, сохранение и граф — единый пользовательский путь, не только Blueprint.
- «Настраивать у объекта»: по умолчанию выключено. Значение default задаёт автор,
  это не обязательно 0. Отдельно от public/private и глобальных параметров.
- Inspector показывает только отмеченные параметры выбранного экземпляра, изменяет
  только его, показывает переопределение и сброс к default. Тип и причина отказа сохраняются.
- В графе создавать/переименовывать переменные, функции, пользовательские события.
  У функций нужны именованные typed inputs/outputs; у custom events/dispatchers — typed inputs,
  без синхронного Return из события. Контекстный «+ Пин» только у нод с таким контрактом:
  Sequence добавляет exec-ветку, вариативная операция — разрешённый тип аргумента.
  Не добавлять произвольные пины в фиксированные ноды и не обходить type/budget validation.
  Смена сигнатуры должна выявлять все затронутые Call/Emit/связи и явно разрешать несовместимость,
  не удалять пользовательскую логику молча. Текущий C++ имеет позиционные inputs и один optional
  return Value, не именованные multi-output signatures: это известный implementation gap,
  не готовность по наличию кнопки. Не менять binary-op arity только ради «+» в UI.
- Поиск одновременно по RU/EN, независимо от выбранного языка интерфейса: canonical name,
  обе локализации, авторские aliases/keywords. Это касается встроенных нод и пользовательских
  функций/событий/переменных в доступной области. Не показывать недоступный private Call.
  Авторское отображаемое имя (включая русский) отделено от стабильного internal ID; rename
  не должен ломать связи. Поиск без регистра, с нормализацией пробелов и ё/е, exact/prefix
  выше keyword-match, одинаковые имена различать owner/path/signature. Не обещать автоматический
  перевод произвольных авторских имён: для второго языка автор задаёт label/alias; MCP может помочь.
  Сейчас VFX GraphPalette ищет kind+русское имя, общий GAME catalogue/custom localization ещё
  не реализован; C++ identifiers ASCII и являются текущими ссылками, нужна versioned миграция
  reference/display metadata, а не молчаливая замена identifier русским текстом.

## Владельцы, которые нельзя дублировать

### Документы данных — согласованная заготовка, не нодовый граф

Владелец 2026-11-14 отдельно подтвердил Enum, Structure, Data Table. Открывать как документы
в общей системе вкладок, не как canvas с пинами. Enum: список элементов сверху вниз;
Structure: строки полей имя/тип/default сверху вниз; Data Table: записи и их поля по схеме
структуры, компактное вертикальное редактирование для телефона, без принудительного широкого
Excel. Конкретные controls/стиль/полный функционал ещё не согласованы. На первом подключении
нужны общая оболочка документа, список/выбор записи, состояние несохранённого, доступность
действий — не фальшивые рабочие Save/Undo. Не заводить отдельное хранилище данных прямо в QML.
Стабильные IDs элементов/полей/строк, AssetID и typed references должны быть согласованы
с действующими asset/creator owners до реализации codec; rename не должен означать удаление
всех ссылок. Enum и Structure пока не реализованные gameplay Value types, Data Table не новый
scene owner. Это будущая source integration, не обещание работающего функционала в текущем APK.

Source scaffold `DataDocumentList.qml`: общая вертикальная virtualized ListView для ENUM /
STRUCTURE / DATA_TABLE, строка id/label/typeLabel/valueText от владельца данных, выбор и
viewState/restoreView (только UI selection/scroll). Нет редактирования значений, нового codec,
Save/Undo/создания assets и скрытой постоянной копии таблицы. Неизвестный kind не трактуется
как Enum. `check_data_documents.py` запускает настоящий QML offscreen/software, проверяет
портрет/landscape, стабильность входных данных/выбора, ограниченное число delegates для10000
строк. Это механика списка, не измерение RAM/FPS Android, не visual acceptance. Следующее
подключение получает страницу записей от существующего owner; Table schema/type semantics
сначала определить в Creator, не дописывать их в JS ради демонстрации.

### Карта существующих владельцев

| Данные / исполнение | Владелец | UI обязан |
| --- | --- | --- |
| Gameplay definitions / instances | cpp/creator/SolumGameplayGraph.h | Вызывать типизированные editor-операции; не считать в JS/Java |
| Сохранение определения графа | SolumGameplayDocument.h v1/v2 | Не терять instanceEditable; не сохранять Runtime IDs как scene IDs |
| Сцена и её сохранение | SolumColiseumController, Dispatcher | Использовать существующий document owner/revision; не второй serializer |
| AssetID / generation / зависимости | SolumAssetRegistryV1 | Existing list/closure/readSnapshot; не сканировать весь архив каждый кадр |
| Renderer / Surface | FilamentRenderController | Один Engine/Surface; UI не владеет ресурсами сцены |
| Layout / controls | UiWorkspace, UiPreferences, PropertyInspector, NumberEditor | Переиспользовать; presentation не owner доменных значений |
| VFX authoring | UiGraphBridge / GraphSession | Не объявлять этот специализированный граф gameplay runtime |

Пути C++ относительны apps/engine/src/main; Qt — tools/ui_qt_probe.
Наличие исходника не означает Android подключение.

## Очередь до APK (без искусственного процента готовности)

1. **Контракт свойств экземпляра.** Флаг/default/value/reset в существующем C++ owner,
   v1 совместимость, v2 сохранение, MCP и JNI source. CHECK_FAST с отрицательными кейсами.
   Не обещать сохранение instance overrides в scene document: этой связи ещё нет.
2. **Android integration boundary.** Существующий Qt — Linux/Termux preview. До production
   нужен отдельный Android Qt kit (ABI/toolchain/version/license/размер) и isolated host proof:
   input/IME/insets/rotation/lifecycle + совместное владение Surface. Linux Qt .so не копировать.
   Не скачивать kit и не менять Gradle/Activity вслепую; нужен scoped approval на packages/build.
3. **Оболочка и общие компоненты.** Общие tokens/styles под принятый образец, вкладки,
   панели, меню, search, numeric rate-drag и color. Сначала проверить reuse работающего Qt,
   старый V15 имеет известные регрессии, не считать его принятой реализацией Ink II.
4. **Один сквозной путь.** Открыть существующий документ сцены → выбрать объект → свойства →
   открыть привязанный граф → сохранить → вернуться. Отдельно нужен versioned scene/component
   graph-reference и durable instance overrides с revision/epoch guards. Не подменять полный
   Project Open переключением папки. Полноценный PM остаётся отдельной недоделанной зависимостью.
5. **Редактирование графа.** Touch pan/zoom/drag/connect/select, compatible-node search,
   комментарий-область, типы/ошибки, author checkbox, общий edit/undo/save owner.
   Неподключённые действия не изображать рабочими. Для GAME нет готового UI edit-history owner;
   не переиспользовать VFX Undo как будто это тот же документ.
6. **Бюджет памяти и lifecycle.** Неактивные документы не держат лишние previews/GPU targets;
   при непрозрачном перекрытии сцены рендер можно приостановить, но симуляцию не останавливать
   автоматически без режима Play. Видимые-only списки/ноды, bounded thumbnails/history/cache,
   release при close/trimMemory. Точные размеры/лимиты назначать по замерам, не выдумывать.
7. **Сборка и проверка устройства.** Только после source gates и отдельной build authority:
   native ABI2 packaging receipt, freshness/STL checks, APK, then explicit install authority.
   Portrait/landscape/IME/back/restore, граф/параметры/сохранение. PSS/RSS/native/graphics:
   empty-editor → scene → graph → несколько вкладок → close/reopen; одинаковая сцена/качество.
   Проверить не монотонно ли растёт память; host checks не доказывают target RAM/FPS.

## Успешный пользовательский результат

Автор отмечает переменную в Blueprint. Техдизайнер выделяет объект, меняет её в свойствах
без открытия графа, может сбросить; соседний объект и class default неизменны. После сохранения
и повторного открытия сохраняются именно авторские настройки, а не случайное игровое состояние.
Сейчас source C++/MCP подтверждены отдельно от будущего Android UI и scene persistence.
Color/HDR, группы/подсказки/диапазоны и глобальные параметры не объявлять готовыми по одному bool.
