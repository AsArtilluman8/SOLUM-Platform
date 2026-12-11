# Изолированный Qt Android host: граница интеграции

## V3: рабочая UI-архитектура (2026-11-15)

Актуальные authority/состояние/следующее действие — external CURRENT_MISSION и
LAST_HANDOFF. Ниже старые количественные результаты — история, не очередь работ.
APK использует **EditorShell.qml**, не desktop/probe Main.qml и не HTML-рендер.

### Интегрированное продолжение 2026-11-16

- `UiGameplayWorkspace` держит до8 открытых файлов, каждый через прежний
  `UiGameplayDocument`; новая VM/history не вводится. Закрытие: Save/Discard/Cancel,
  failed save оставляет dirty-документ. `UiEditorSession` хранит только представление:
  открытые файлы, функции, панели и ограниченные карты положения графов.
- Qt-адаптер поддерживает существующие native inputs/Return/Call для6типов.
  Entry-параметры типизированы, неверные связи отклоняются, rename сохраняет ссылки.
  Emit/HostCall пока не часть editable-подмножества UI. Полные сигнатуры core уже были:
  не создавать второй исполнитель из-за старого описания ниже.
- «Превью» создаёт отдельный экземпляр того же C++ Runtime. Public Float output
  интерпретируется как delta выбранной оси штатного gizmo (move/rotate/scale).
  Private instanceEditable-параметры меняются до Start без изменения defaults.
  Пример вращения — обычный Tick-граф с dt, Read/Multiply/Add/Write.
  UI передаёт Double, не JSON частиц/графа на каждом шаге.
- На стороне сцены используются capture/restoreAutomationSandbox и drag.
  Stop/pause/release возвращают исходное состояние при совпадающей revision/selection.
  При внешнем конфликте старый sandbox не затирает чужую правку: cancel, durable
  receipt, новые preview блокируются до подтверждённого восстановления.
  Это НЕ постоянный GameplayGraph-компонент сцены и НЕ изолированный viewer.
- Импорт GLB/GLTF в библиотеку: штатный SAF и SolumAssetRegistryV1, до64МиБ,
  резерв1ГиБ; import-only не вызывает loadModel и не заменяет мир.
- Проверки QML/C++ и scene-owner не доказывают Android-кадры, screen-off/on,
  поворот и визуальную приёмку. Их выполнить на итоговом APK.

- Оболочка: документы «Сцена / Blueprint», отдельно контекстные панели. В портрете
  одна нижняя панель со snap .15/.4/.88; в горизонтали — боковая. Положение камеры
  графа и выбор не сбрасываются при повороте. Панели не создают ещё один scene owner.
- `SolumButton/ValueField/NumberEditor/PropertyRow/SolumSegments/SolumSearchField`
  — общие компоненты. `Theme -> ScopedTheme -> UiPreferences` сохраняет один
  контракт `global -> component -> element`. Выбор типа/элемента не требует ввода ID.
  `PropertyRow` лениво создаёт только нужный тип редактора. Numeric — значение в
  одной строке с подписью, точный ввод и rate-scrub; `showStepper` опционален.
- `ColorEditor` — один modal picker оболочки, не дочерний Flickable. H/S/V/alpha
  редактируются локально, Apply вызывает текущего владельца. Синхронный отказ
  Preferences остаётся inline, с возвратом к исходному цвету. Hue/S сохраняются при
  V=0. `commitValue/validationMessage` нужны адаптерам с синхронной валидацией;
  обычный `commit` остаётся для существующего асинхронного transport.
- Onest загружается из Qt resources; семейство и реальные кириллические glyphs
  проверяются host-тестом. Источник/хеш/OFL: `../assets/fonts/PROVENANCE.json`.
  `UiPreferences.iconSource` использует исходную SVG-геометрию и текущий theme ink,
  bounded cache128, без GPU color-overlay. Лицензии Onest и Phosphor доступны в меню.
- `GraphView` владеет только жестами/представлением. Одна область ввода: ближайший
  видимый пин, протягивание в обе стороны, tap-pair, перемещение, blank deselect,
  pan/pinch и отмена жеста. Typed link/remove/history — **UiGameplayDocument**.
  Palette группируется по роли и ищет label/kind/aliases/имя пользовательской функции.
- `UiGameplayDocument` — cold adapter существующего C++ Program/Document/Runtime.
  Переменные, access/instanceEditable, typed Get/Set, функции/события, безопасные
  rename/delete, local Call и Sequence outputs изменяют тот же документ/history.
  Неиспользуемый выход можно убрать; связанный — сначала отсоединить. Entry защищён.
  Сохранение incomplete authoring не разрешает исполнение incomplete программы.
  Dirty identity включает native authoring и layout/captions; чтение snapshot не
  пересчитывает hash. Даже int64 defaults проходят QML как точная десятичная строка.
- Файлы: `UiFileBrowser` остаётся единственным rooted filesystem UI-owner; дерево
  ограничено128строк/8уровней/32раскрытиями и256сканируемыми каталогами за проход.
  Фильтрация/сортировка/поиск не перестраивают дерево без необходимости. Это НЕ
  AssetID registry. Библиотека берёт type/query/cursor/generation и сведения о
  зависимостях из прежнего registry через тонкий Activity DTO. AssetID — identity.
- Rendering extent и camera-input aperture различаются. Выдвижение панели не
  ресайзит SurfaceView/аспект камеры. Модальные окна отключают scene input; при
  смене геометрии старая область касаний закрывается немедленно, новая публикуется
  после layout. Поздняя готовность сцены повторяет публикацию без переключения панели.
  Обычные snapshot-обновления не перезапускают этот таймер и не блокируют ввод.
  При
  ошибочном rect сохранённая поверхность остаётся, input закрывается до валидного
  rect, причина сохраняется в существующем receipt. Runtime/UI/performance proof
  не выводится из одного Java compile или host PNG.

### Границы и задел — не выданные за готовые функции

Новые семейства подключать только с реальным owner, save/validation/history и
descriptor свойств. Анимация использует state/pose presenter; VFX — module stack
и expression presenter. Не форкать три VM и не включать пустые вкладки.
Полный world dispatcher, стабильные node UUID, multi-selection/comment frames
и world binding GAME остаются отдельными задачами, не результатом данного UI-пакета.
`instanceEditable` уже сохраняется core; это не доказательство привязки графа к
выбранному объекту мира. Curve/Data widgets не показывать вместо отсутствующего binding.

Пустой registry сейчас может быть корректным: packaged сцена загружается не через
импортированный AssetID catalog. Не дублировать все APK-assets на диске ради числа
плиток. Старый `importModelFromUri` одновременно регистрирует И меняет scene; его
нельзя слепо подключать как «Импорт в библиотеку». Текущий import-only маршрут
использует существующий registry/import owner без такого side effect. Registry
copy/hash/atomic commit сам по себе не доказывает GLB/material semantic validation.

`check_editor_shell.py` исполняет настоящие QML и C++ owners с теми же QRC assets,
включая pointer events и pixel assertions. Scene transport там — authored fixture,
не Android world. Dense graph/RSS/FPS/IME и фактические Android multi-touch/capture
нуждаются в отдельном target evidence; 1000нод или выигрыш FPS не заявлены.

## Точная причина из device ZIP 09:38 МСК

Установлен правильный38c18467 APK/build06e6e6c798b3; backend VULKAN verified,
native main/application/eventloop выполнены, publicQmlStatus READY. Ошибка адаптера:
QtQuickView.loadContent -> QtQuickViewContent.attachView заменяет View listener listener'ом
контента. У анонимного контента он был null. Теперь strong loadedContent хранится до detach,
listener установлен на нём ДО loadContent. Deadline сверяет public status и не уничтожает READY
View при потерянном callback. Это не увеличение timeout и не обход READY.
Лаборатория загружается primary stage через существующий scene core; Meadow/grass/его actors
не загружаются при входе, остаются доступны при явном переходе на Meadow. В direct lab optional
Meadow персонаж недоступен, не имитируется; коллайдер/стенды/общий physics owner сохранены.
Новая диагностика содержит labPrimaryStage/stageAssetPath/stageSha256/characterAvailable.

## Исправление startup по device ZIP 09:08 МСК, 2026-11-15

Build ID ZIP совпал с canonical6f56 APK: это не старая установка; actual backend OPENGL.
Qt bootstrap теперь на VISIBLE/alpha0 View без ввода, QML назначается ДО attach;
реальный Resume передаётся из Activity, не имитируется из open. READY остаётся
условием показа. Старый текст ниже про INVISIBLE bootstrap — история, не контракт.
Первый пользовательский кадр сцены ждёт residency/present лаборатории; source Meadow
остаётся внутренней зависимостью общих actors, не новым отдельным engine owner.
Однократная migration preference возвращает Vulkan primary, не отключая crash/failure fallback.
Export ZIP дополняется qt_editor_startup.json и qt_process_log_tail.txt:32события,
QML/public status,attach/layout/visibility,lab/backend/build identity, bounded own-PID Qt logs.
Native main пишет несколько SOLUM_QT_NATIVE_STAGE, не per-frame telemetry. Логи могут
быть UNAVAILABLE при ограничениях Android; это не PASS. Никакого READ_LOGS permission.
Это source исправление; Android READY/видимость требуют новой проверки владельцем.

## Текущий маршрут

Актуальные статус, запуск и NEXT_ACTION — только external CURRENT_MISSION/LAST_HANDOFF.
На 2026-11-15 источник дополнен Native.GameGraph: Qt-адаптер использует существующие
C++ Document/Program/Runtime, не Python worker. 43 host-проверки PASS; это не проверка
Android Activity, не привязка графа к объектам мира и не полный перенос Ink II.
Сборка выполняется последовательно. Vulkan — основной backend существующего Filament,
OpenGL — резерв; Qt не заменяет renderer. Старые notes ниже — исторические, не очередь работ.

## Исторические свидетельства (не активные инструкции)

OWNER RESUME2026-11-14: пользователь возобновил ту же задачу без внешних изменений кода.
Native оболочки пересобран успешно (6495888bytes); далее актуальные QML/preflight/package
проверки и scoped app compilation. Оболочка прошла11 host-проверок без QML warnings:
исправлены самоссылка темы в delegate, ранний null parent диалогов и repaint curve keys.
Свободно около1.1GiB; расчёт полного APK требует2033123550 bytes с резервом1GiB:
run_engine_build.py apk корректно отказался ДО Gradle. Это disk budget, не compile failure.
Компактный java stage допускается отдельно при64MiB headroom и ограничениях RAM/45C;
оба этапа без установки. Ничего не удалять для сборки без проверки/authority.
Ниже сохранено состояние предшествующей остановки; оно не запрещает текущий resume.

АКТУАЛЬНО ПО OWNER STOP2026-11-14: пользователь требует ОДИН engine APK com.solum.engine
с прежней физикой и UI, не отдельный тестовый APK. Код теперь содержит opt-in integration
в существующий app, но новый пакет НЕ собран, новых функций готового APK не заявлять.
Сборка была остановлена владельцем до длинного Gradle запуска. Исторический native witness
ниже был PASS, но сейчас STALE после добавления оболочки/UiPreferences/FileBrowser.
Сначала rebuild native → preflight → prepare_engine_package → scoped Gradle APK; не брать
старый binary/receipt. CMake alias error исправлен (configure PASS); typed Qt JNI context
исправлен через QJniObject conversion (target syntax PASS). Последний preflight5/6, FAIL
только stale native artifact; после расширения input hash list этот check ещё не перезапускался.

Новые части: EditorShell.qml (общие вкладки/scene DTO Inspector/asset pages/папки/оформление),
UiPreferences scoped styles25Cpp+11QmlPASS, root C++ registers UI singletons (не World/VM).
FileBrowser rooted app-private solum/user-content, не второй AssetID registry; реальные assets
идут из resident Java Registry, страницы≤8 и generation/cursor. Scene operations идут через
existing controller/Dispatcher, snapshots fenced by activity UUID+scene epoch+document/revision.
Автоматические style scopes пока только button/field/slider + shell panel, остальные вручную
через ScopedTheme; полного переноса Ink II или полного покрытия UI не заявлять.
Blueprint tab в оболочке disabled без graphReady, настоящая GAME authoring UI ещё не подключена.
CurveEditor/HsvPicker отвязаны от обязательного probe QObject, но scene curve bindings ещё нет;
curve pane readonly/empty, Data editors только ранее согласованная заготовка. Это НЕ full Editor DONE.

Opt-in SOLUM_QT_EDITOR=true включает Qt native/JAR/assets/res/Java adapter в apps:engine,
minSdk26 сохранён, Qt lazy-loaded толькоSDK≥28, legacy SOURCE остаётся. Activity orientation
открыта unspecified по согласованному требованию landscape, runtime restoration ещё не проверена.
Qt meta-data добавлены в существующую Activity; отдельные QtActivity/Application не добавлены.
Physics preBuild/provenance остались обязательными. Gradle preBuild rejects missing/stale native
source/payload manifest; старый stage PASS от предыдущего witness больше не подходит.
prepare_engine_package.py теперь требует актуальный native preflight PASS, сохраняет source и
payload hashes, исключает вторую libc++ из Qt native sourceSet. Не ослаблять gates ради build.
ADB device_count0: автоматическая установка не доказана/недоступна. termux-open может только
открыть системный установщик с подтверждением человека. Старые APK/данные не удалялись.
Свободно на STOP примерно1.1GiB: до Gradle оценить footprint, не уйти ниже безопасного
резерва; без blind SDK/cache deletion. Не использовать старый build_engine_apk.sh (P09 native
renderer rebuild) или full runner: scoped :apps:engine:assembleDebug с existing aapt2 override,
serial workers/limited heap, single canonical output. Пользователь остановил — не продолжать
source/build до нового resume. Старые инструкции standalone APK ниже — история, не очередь.

Это source witness, НЕ новая Activity движка, НЕ внедрённый Editor и НЕ второй Filament.
Дизайн EditorHostProbe.qml — только поле для будущей IME/input проверки, не замена принятого Ink II.

## Выполнено

- `SolumQtEditorOverlay.java` компилируется против настоящих Qt6Android/Quick6.11.1 JAR
  и Android34 API. Проверка: `python tools/ui_qt_probe/check_android_host.py`.
- `host_main.cpp` syntax-only на настоящих Android Qt headers + существующих NDK25 headers.
- Сильные dynamic C++-символы61 Qt libs:156 нужных символов покрываются фактическим
  app `libc++_shared.so` от NDK28 и libc stubsAPI28. Это subset proof, не полный ABI/runtime PASS.
- `androiddeployqt`6.11.1 собран на телефоне из неизменённых upstream source и проверен help.
  `python tools/ui_qt_probe/build_androiddeployqt.py`; binary483472bytes, только host tool.
  GPL/Qt exception/source URL/hash сохранены рядом, не новый SDK/Qt package manager.
- CMake configure/generate проходит; компилятор ABI-test и Qt/EGL/GLES/atomic checks реальны.
  TermuxCompilerOverrides использует документированный QT_TOOLCHAIN_INCLUDE_FILE hook,
  сохраняет stock NDK и headers, подставляет runnable Termux clang и путь к arm64 atomic/unwind.
  Ни x86 NDK binaries, ни MacOS executables из Qt target archives не выполняются.
- По продолжению владельца собран отдельный native witness `solum_editor_probe` (-j1),
  НЕ engine APK/AAR. Артефакт `_work/ui_android_cmake_preflight/v3/libsolum_editor_probe_arm64-v8a.so`
  около565KiB: настоящий AArch64 ELF с exported main и встроенным QML по тому же URI,
  что запрашивает Java adapter. Первая проверка обнаружила автоматически вставленный Termux
  RUNPATH к sysroot: исправлено -fno-termux-rpath для Android target и проверяется отсутствие
  RPATH/RUNPATH. App/SDK/STL не менялись. Итоговый preflight6 checks PASS включает fresh Ninja
  recipe и hash артефакта, не исполнение на Android. Сборка была при36–37°C, одним процессом.

## Воспроизведение проверки готового witness

Из корня репозитория:

```
python tools/ui_qt_probe/check_android_host.py
cmake -S tools/ui_qt_probe/android --preset android-termux-arm64
```

Preset предназначен для текущего Termux, не обещает переносимость чужого SDK без адаптации.
Ничего не устанавливает/не собирает APK; не имеет build preset. Native witness уже собран;
не повторять configure/получение kit вместо следующей packaging/runtime задачи.
Если witness менялся: проверить45°C/1GiB reserve и выполнить только
`cmake --build _work/ui_android_cmake_preflight/v3 --target solum_editor_probe --parallel 1`.
Preflight не достраивает молча: отсутствующий/stale артефакт не считается PASS.

## Жизненный цикл (SOURCE contract, пока не Android runtime proof)

Встраивать через QtQuickView как собственный дочерний View существующего FrameLayout.
Не заменять FilamentGlbPreviewActivity на QtActivity. Native main имеет только QGuiApplication
event loop: QtQuickView сам создаёт QML view, второй QQmlApplicationEngine не создаётся.
Адаптер не грузит Qt до admitted+API28+явного open/resume. Existing SOURCE UI и Surface
не удаляются. Во время загрузки свой View INVISIBLE, timeout15s/ошибка → SOURCE; READY
показывает его только если request/resume ещё действуют. Epoch отклоняет старые callbacks.
hide/пауза убирают свой overlay; trim скрытого View / close снимают listener/timeout и свой View.
Ошибки cleanup обозначаются UNVERIFIED, дальнейшее создание View запрещено; не quit Qt/process.
Не выдавать detach за освобождение всех Qt библиотек/кэшей или измерение RAM.
Последний bounded receipt доступен observer/lastReceipt; будущий Activity owner обязан сохранить
серьёзный failure durable, source adapter сам в private storage движка ещё не подключён.

## До подключения в production

1. Native witness выполнен; следующая граница — packaging AAR/test host, не engine migration.
   Записать hashes/recipe/ABI/API/STL. Install APK не разрешён. Полный app Gradle пока неизменён.
   Generated deployment JSON пока указывает ndk-host=linux-x86_64, llvm-readobj там x86;
   нужны runnable host tools через отдельный deployment view/profile, не правки SDK in-place
   и не blind execution официального x86 бинарника. Gradle/архивные staging расходы проверить
   заранее: свободное место после этого этапа около1.3GiB, резерв1GiB сохранять.
2. Один проверенный libc++ для объединённого APK: текущий owner app jniLibs NDK28.
   AAR из NDK25 может принести другую копию; нельзя лечить duplicate через случайный pickFirst.
   Подтвердить выбор/зависимости по artifact, затем на Android, без молчаливой замены app STL.
3. Qt6.11 требуетAPI28, основной app пока26. Не увеличивать minSdk всей программы без решения.
   Сначала отдельный host сAPI28; затем явная политика SOURCE для26/27 или согласованный minSdk.
4. Упаковка ресурсов/import plugins/Qt metadata, лицензий и source obligations.
5. Target host: input/IME/RU-EN/safe insets/rotation/back/pause/resume/close/reopen/stale callback;
   Qt Surface + существующий Filament Surface (ordering/touch/focus). Нет claims по javac/CMake.
6. Память/PSS/native/graphics и frame pacing при одинаковой сцене: SOURCE → overlay → tabs →
   закрыть/trim/reopen. Не останавливать симуляцию ради картинки; rendering pause только у
   существующего owner и после доказанной полной непрозрачности overlay.
7. Только затем подключать согласованную общую оболочку/компоненты и domain adapters.
   InstanceEditable C++ source готов отдельно; scene overrides, настоящий gameplay UI editing,
   named multi-output/+Pin/custom RU-EN/data types — не появляются от упаковки этого witness.

Источники: Qt6.11 [Qt Quick for Android](https://doc.qt.io/qt-6.11/qtquick-for-android.html),
[AAR build](https://doc.qt.io/qt-6.11/android-building-projects-from-commandline.html),
локальные JAR/headers/templates target kit6.11.1. Версии docs/latest могут отличаться;
native/JAR source truth проверяется по локальным hashes, не по названию веб-страницы.
