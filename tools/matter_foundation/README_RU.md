# Matter: первый исполняемый блок

Это развитие существующих Matter/Physics владельцев, не новая физическая библиотека.
UI/VFX остаются на паузе. Визуальные материалы и текстуры не менялись.

## Канонический язык и владелец (после решения пользователя)

`apps/engine/src/main/cpp/matter/SolumMatterCore.h` — единственный владелец
каталога,валидации физических профилей,массы/объёма и проверки согласованности.
Это переносимый C++17 без Android/JNI/Jolt/Filament. `SolumMatterJni.cpp` и
`SolumMatterNative.java` — холодная JNI-граница,не per-frame dispatcher.
JavaProfile/Binding/Catalog — DTO/cache/native calls,без параллельных формул
и без Java fallback физики. Не путать эту миграцию Matter с миграцией всего
старого SceneBridge/Android lifecycle:они пока остаются существующими адаптерами.
Правило C++ закреплено в AGENTS.md. Filament основной renderer,Vulkan целевой
backend;Matter независим от графического API. Сам C++ не является FPS evidence.

## Что подключено

`SolumMatterCatalog` содержит 8 общих профилей со стабильными ID:
камень, резина, сухой дуб, сухая сосна, сталь, алюминий, стекло, пробка.
Плотности — представительные приближения; трение и отскок — авторские стартовые
параметры. Это не сертифицированные измерения и не гарантия реализма всех сочетаний.
Источники/степень достоверности не скрыты за названием вещества.

`SolumMatterProfile` хранит неизменяемые SI-свойства. Никаких зависимостей от Jolt
или Filament. `SolumBodyMatterBinding` отделяет явную массу экземпляра от массы
сплошного физического объёма. `FixtureSpec.solidBox` получает объём из того же
BoxCollider, который уходит исполнителю. Старый публичный конструктор теперь
отклоняет несогласованную вычисленную массу. Масштаб задаётся размерами коллайдера,
а не незаметно отбрасывается из rigid transform.

`SolumPhysicsFixtureCodec` — версия ограниченной записи ОДНОГО тела:
stable/renderer IDs, вид тела, rigid transform, размеры коллайдера, снимок профиля,
политика массы и явное переопределение. Вычисленная масса восстанавливается
из геометрии. Пользовательский профиль сохраняется, даже если каталог обновится.
Запись ограничена16KiB, неизвестная версия/лишние байты/невалидные значения
отклоняются. Это payload для владельца документа, НЕ второй project serializer,
не atomic save проекта, не сериализация Jolt world и не восстановление скорости.

Существующий P3 Physics Lab теперь использует общий каталог через свою прежнюю
кнопку Matter;первые Stone/Rubber сохраняют численные настройки и порядок.
Остальные профили добавлены в цикл. Работающий предмет сначала надо Pause:
изменение профиля происходит через существующий reset/recreate,не через
неконтролируемое изменение массы движущегося тела.

## Проверка

`python tools/matter_foundation/build_native.py` — маленькая серийная сборка
C++ owner/JNI и прямой C++ тест;Jolt/renderer/APK не пересобираются.

`python tools/matter_foundation/check.py` — Java DTO/JNI контракты и реальные
файлы,без Jolt;требует проверенный native artifact,не чисто Java fallback.

`python tools/matter_foundation/check.py --native --compile-lab` — дополнительно
компиляция production P3 с имеющимися Android/Filament зависимостями и настоящее
JNI/Jolt исполнение на телефоне. Не APK и не рендер. Проверяются native readback
массы/трения/отскока всех8профилей,падение/контакты/покой и различие отскока
резины/камня. Нативная библиотека переиспользуется только после проверки её hash
и JNI source по существующему provenance. Jolt здесь single-threaded.

Результаты:`_work/matter_foundation_20261106/{host,native}/`.
`native_properties.csv` содержит фактические значения, не выдуманные показания UI.
Не смешивать check-count с процентом готовности всей Matter.

## Принятые границы и следующий результат

Пока только сплошные box-collider тела. Полая бочка не считается сплошным бруском;
объём renderable AABB не является физической конструкцией.
Стекло пока имеет только массу/контакт, а НЕ готовое разрушение.
Дерево пока не горит, пробка не доказывает плавучесть:эти исполнители не подключены.
Ground/body у P3 используют выбранный профиль как прежде;это лабораторный сценарий,
а не утверждение,что все поверхности мира имеют одно вещество.

Документ Coliseum расширен доv3 с physicsAuthoring в том же AtomicFile,
ограничением размера и SHA256. Есть prepare/commit/rollback через runtimeowner,
чтениеv1/v2 и запрет перезаписи после неудачного восстановления физики.
Android AtomicFile и реальные группы Filament/Jolt проверяются отдельно:
`check_document.py` и `check_physics_document.py`. Первый использует fault-injection
участника,не доказывает solver;второй создаёт реальные DROP/SLOPE/DOMINO.
Существующий Activity подключает document owner;UI не переписывается.

Следующий результат:собрать кандидат APK и проверить пользовательский путь
Matter→Spawn→Run→Pause→смена профиля→reopen. Для произвольной импортированной модели
сначала нужны её явные physical shape/construction и стабильная entity binding;
не назначать их по имени модели/текстуре и не создавать отдельную сцену ради PASS.
Если общего project-owner API нет,зафиксировать точный недостающий контракт.
Каталог расширять наследованием/вариантами после этого пути,не300пустыми строками.

Замена Jolt сохраняет Matter/записи,но требует нового Backend adapter и проверки
тех же сценариев. Контактные правила текущего Jolt:геометрическое среднее трения
и максимум restitution. Другой адаптер не должен молча менять эту семантику.

## Проверенный APK и согласованный renderer

Кандидат: `/storage/emulated/0/Download/SOLUM_MATTER/SOLUM_MATTER_CPP_20261106.apk`.
Сборка AGP9.1.0/Gradle9.6.1,без смены этих версий. Прежний canonical APK сохранён.
Generated APK перемещён из build outputs в Download после проверки hashes,
чтобы не занимать ещё300MB. APK не установлен автоматически.

Выбранный Filament Java AAR отставал от принятого JNI/C++ fork и не содержал
используемый VFX distortion API. Не удалять этот вызов и не добавлять заглушку.
Согласованные3AAR: `1.71.4-ci-source-runtime-155bfb72b121`,предыдущие сохранены.
Изолированный refresh/relink исключает diagnostic panic/тональный probe bridge,
сохраняет старые Java public/JNI API и необходимые gltfio/utils exports.
Освещённые A0/B/A1 на Vulkan/OpenGL идентичны;production distortion SOURCE/ON/OFF
возвращает SOURCE побайтно;21 real physical checks под новым пакетом PASS.

`verify_apk.py [apk_path]` проверяет публичную подпись,ZIP CRC,AGP/build identity,
принятые JNI/physical resource hashes. `check_candidate_apk.py [apk_path]`
исполняет production-классы ИМЕННО из APK;overlay содержит только test harness.
Из APK проверены21physical и15document случаев плюс Vulkan/GLTFIO rendering.
Это не автоматическая Activity/UI приёмка и не FPS measurement.
Scene GLB в актуальных source отличается от старого APK;для сравнения renderer
использованы одинаковые reference assets,а актуальная сцена снята отдельно.

Evidence: `_work/matter_foundation_20261106/{apk_receipt.json,apk_guard.json,candidate_device/}`
и `filament_bundle/{receipt.json,package_receipt.json,device/,distortion_device/}`.
Повторять эти проверки без изменения соответствующих зависимостей не нужно.
