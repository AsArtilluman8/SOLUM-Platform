# Creator native boundary: source-only, ABI2

Обновление 2026-11-14: ABI2 добавляет inspectInstance/configureInstance/resetInstance —
холодный editor transport к тому же C++ Runtime. Метаданные instanceEditable независимы от
public/private. Старую ABI1 библиотеку Java отклоняет до открытия сессии. Всего17 native
signatures проверяются против javac header; новая библиотека ещё не собрана/подключена.

Исполнитель: `apps/engine/src/main/cpp/creator/SolumGameplayGraph.h`.
Android transport: `SolumCreatorCoreJni.cpp` и
`apps/engine/src/main/java/com/solum/engine/creator/SolumGameplayCore.java`.
Отдельная библиотека `solum_creator_core`, не VFX/Filament/Jolt target.

## Ownership и время жизни

JNI имеет до4 живых сессий. Каждая владеет ровно одним каноническим C++ Runtime;
session handles монотонные, не pointers. `open` публикует handle только после проверки графа.
`close` освобождает Runtime и подписки; Java AutoCloseable/synchronized сериализует close/calls,
native mutex защищает handle table. Сохранять отдельные instance handles после close бессмысленно.
Должен быть явный close на release владельца; finalizer не заменяет lifecycle.

Java — UTF-8 transport и неизменяемый Result DTO, не семантика игры. Вход через byte[],
не JNI modified UTF-8, чтобы не портить не-ASCII/emoji. Имена графов/функций в текущем core ASCII.
Dispatch/Call arguments: `{"values":[{"type":"INTEGER","value":"4"}]}`.
Результат optional typed value — JSON только для cold authoring/inspection.
Legacy configure принимает один typed value object до активации; private запрещён
самим C++ owner. Editor configureInstance отдельно требует instanceEditable, независимо от access.
inspectInstance возвращает JSON-снимок name/defaultValue/value/overridden только до Play,
resetInstance возвращает authored default. Не вызывать каждый кадр. Это ещё не UI widget или
сохранение scene overrides. StartAll получает массив handles, проверяет всю группу до изменения состояния,
активирует peers до первого BeginPlay. Это не сохраняемые ссылки на scene entities.
`tick(instance, seconds)` передаёт double напрямую. Внутри C++ нет JNI/JSON на узел.

Это пока холодный integration adapter, **не подключение к frame loop/world**. На native side
mutex держится на время bounded dispatch и создания DTO. Нет заявления об allocation-free hot
path, target FPS или готовой архитектуре многопоточной симуляции. Будущий native world может
напрямую владеть тем же Runtime без отдельного JNI вызова на каждый объект/узел.

Native unavailable/ABI mismatch — явный отказ `KEEP_SOURCE_NO_JAVA_VM`. Другие подсистемы
движка продолжают работать; никто не включает старый ActionGraph вместо нового исполнителя.
Нет автоматической загрузки графа/Play из Activity, нет нового exposed component/permissions.
Будущий MCP adapter обязан получать authority от действующего Dispatcher host, не из документа.

## Что проверено

`python tools/creator_core/check_jni_source.py`:
Java compilation, C++ syntax-only, все17 native signatures против сгенерированного `javac -h`
header, constructor descriptor Result DTO, реальный Java fail-closed при отсутствующей библиотеке.
Receipt: `_work/creator_core_checks/jni_source/receipt.json`.

Проверка NDK shared-library linkage выделена ниже. Не проверены: загрузка `.so` в Android, JNI execution,
Activity lifecycle, scene/physics/VFX bindings. Они не становятся PASS от syntax-check.

## Изолированная сборка creator и smoke-тест xatlas

Из корня engine, на Ubuntu x86_64:

```bash
bash tools/creator_core/check_xatlas.sh host
bash tools/creator_core/check_xatlas.sh ndk
bash tools/creator_core/check_xatlas.sh manifold
bash tools/creator_core/check_xatlas.sh android
```

Host smoke-тест вызывает xatlas на индексированном квадрате и проверяет UV и связь с
исходными вершинами. Android-проверка собирает creator с Manifold и xatlas под
arm64-v8a / API 26 со статической libc++ и проверяет ELF-заголовок `.so`. Шаг `ndk`
загружает архив r27c и извлекает в `_work` только файлы для проверки arm64; с готовым NDK можно пропустить этот шаг и задать
`ANDROID_NDK_HOME`. Для сборки нужны CMake, Ninja, компилятор C++, curl, unzip,
Python 3, readelf (binutils) и заголовки `rapidjson-dev`. Это не проверка runtime и не сборка APK.

Настроить `SOLUM_CREATOR_PACKAGING_DIR` на
`_work/creator_core_artifacts/packaging`; build выдаст
`arm64-v8a/libsolum_creator_core.so`. Затем нужны:

1. Реальный build receipt: toolchain/source/dependency hashes, ABI/API/STL и SHA256 библиотеки.
2. Явная opt-in интеграция этого каталога в Gradle jniLibs с проверкой receipt/свежести source.
3. NDK/Android JNI runtime tests и только после этого ordinary UI/MCP включение capability.

Сейчас Gradle не изменён: копирование C++ **не включает эту библиотеку** в следующий APK.
Java source войдёт в обычную будущую компиляцию, но без проверенной `.so` available=false.
Изолированную сборку нельзя выдавать за уже подключённую игровую функцию.
