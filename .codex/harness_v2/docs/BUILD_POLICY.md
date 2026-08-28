# Build Policy V2

## Основной цикл

`BUILD FAILED -> exact root cause -> scoped correction -> next useful attempt`.

Полезные попытки не имеют искусственного лимита. Если повторяется та же ошибка без новой информации:

`STOP BUILD LOOP -> inspect log/code/toolchain -> obtain new evidence`.

Запрещено запускать тот же build вслепую.

## CHECK_FAST

Использовать первым для локальной области:

- syntax/compile-check затронутого языка;
- targeted unit/contract test;
- manifest/schema/material validation;
- static check точного owner;
- `git diff --check` по затронутому scope;
- cheap native compile unit, если он действительно локален.

CHECK_FAST не обязан собирать APK и не должен запускать unrelated domains.

## BUILD_TARGET

Собирается минимальный artefact, требуемый mission:

- конкретный module/target;
- Android APK, если нужен device test;
- конкретная native library, если изменён её ABI/code;
- packaging только после targeted checks.

Mission должна назвать target и зачем он нужен. Build PASS доказывает только build/package mechanics.

## FULL_GATE

Использовать только:

- перед release;
- перед крупным integration checkpoint;
- после cross-domain/ABI change;
- перед final completion большой mission;
- по явной задаче пользователя.

FULL_GATE может включать весь regression pipeline, final build и device plan. Он не является startup action.

## Root-cause record для failure

- `OWNER` — tool/module/file;
- `REASON_CODE` — стабильный код;
- `FIRST_CAUSAL_ERROR` — не downstream noise;
- `ATTEMPT_DELTA` — что изменилось с предыдущей попытки;
- `NEXT_CHECK` — почему следующая попытка даст новую информацию.

## Stop build loop

Остановить повтор, если:

- first causal error одинаков;
- input/source/toolchain не изменились;
- нет новой diagnostic evidence;
- retry основан только на надежде или arbitrary sleep.

Продолжить после exact correction, environment-state proof или нового targeted diagnostic.

## Scope isolation

- Не запускать sky + grass + VFX + UDS + character + native + Gradle для маленького unrelated change.
- Не строить Filament, если не менялся Filament и нет ABI blocker.
- Не собирать APK для read-only audit/design/docs mission.
- Не изменять quality/settings ради успешной сборки или FPS claim.

## Outputs

Каждый build record содержит:

- command/runner and target;
- start/end or duration;
- result;
- first causal failure либо artefact identity/hash;
- что build не доказывает;
- следующий evidence gate.

