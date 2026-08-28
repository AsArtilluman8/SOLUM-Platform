# AGENTS.md — SOLUM Codex Harness V2

## Содержание

1. Назначение
2. Дешёвый startup
3. Core laws
4. Work modes
5. Evidence и диагностика
6. Build policy
7. Skills policy
8. Dirty-worktree safety
9. Checkpoint и relay
10. Completion contract

## 1. Назначение

- Это долговечные правила, а не история проекта.
- Активная mission живёт во внешнем per-repo runtime `CURRENT_MISSION.md`.
- Последний relay живёт там же в `LAST_HANDOFF.md`; templates остаются в Harness.
- Git — truth для code/checkpoint; external state — truth для активной рабочей mission.
- Patch, Cloud, Character и другие временные статусы здесь не hardcode.
- Язык ответа пользователю: русский, кратко, доказательно.

## 2. Дешёвый startup

1. Прочитать этот файл полностью.
2. Запустить `FAST_START`, который создаёт pack вне Git working tree.
3. Прочитать external START_PACK: Git truth, mission, handoff и списки relevant paths.
4. Проверить checkpoint и ожидаемые dirty-файлы.
5. Открывать relevant doc/file только когда он нужен, точным range.
6. Если FAST_START недоступен, прочитать mission/handoff и Git truth вручную.

- Не читать весь Knowledge Base по умолчанию.
- Не читать исторический `CODEX_HANDOFF.md` по умолчанию.
- Не запускать deep gate, build или все Skills на старте.
- Если mission/handoff отсутствуют или противоречат Git truth — остановить изменение source и сообщить точный mismatch.

## 3. Core laws

- SOURCE всегда законный fail-closed fallback.
- `PROVEN_HIDDEN -> SKIP`.
- Если невидимость или совместимость не доказана — `SOURCE/RENDER`.
- `PROVE VALUE BEFORE COMPLEXITY`.
- Scripts prove mechanics; agent proves meaning.
- Build PASS не доказывает runtime, visual или performance success.
- Не заявлять planned system как implemented.
- Не делать performance claim без измерения на релевантном target.
- Не использовать Java callback FPS как primary FPS.
- Visual degradation запрещена по умолчанию.
- Сначала удалять ненужную работу или считать тот же результат дешевле.
- Зрелые технологии использовать как низкоуровневые building blocks там, где они уже хорошо решают задачу.
- Не заменять Sensus, Tessera и другие принятые core concepts сторонней библиотекой только из-за её наличия.
- Готовая технология может быть кирпичом внутри уникальной управляющей architecture SOLUM.
- Filament — текущий основной renderer backend SOLUM.
- Принятые возможности существующего Solum Filament fork — valid current infrastructure.
- Сначала проверять current/public integration; новый invasive fork scope требует доказанного blocker.
- Не переписывать принятую fork functionality без evidence.
- Старый custom Vulkan renderer не является текущей целью.
- Control truth предшествует новым visual features.
- User остаётся владельцем финального visual verdict.
- Частные данные, токены, ключи и device/account details не раскрывать.

## 4. Work modes

- Каждая mission объявляет ровно один режим: `PROBE`, `ENGINEERING` или `HARDENING`.
- `PROBE`: минимально и изолированно доказать ценность; SOURCE vs PROBE обязателен.
- Слабый или шумовой PROBE прекращается, а не превращается в архитектуру.
- `ENGINEERING`: только доказанная идея; ownership, safety, fallback, general cases, tests.
- `HARDENING`: edge cases, regression, UX, diagnostics, long run, final gate.
- Нельзя выдавать PROBE-код за production.
- Нельзя начинать HARDENING до рабочей architecture.
- Полные определения: `.codex/harness_v2/docs/WORK_MODES.md`.

## 5. Evidence и диагностика

- Серьёзный failure/fallback обязан иметь:
  `OWNER`, `REASON_CODE`, `INPUT_STATE`, `EXPECTED`, `ACTUAL`, `ACTION_TAKEN`.
- Голые `INVALID`, `FAILED`, `FALLBACK`, `UNKNOWN` запрещены как финальная диагностика.
- NORMAL telemetry: bounded counters, reason codes, ring buffer.
- TARGETED TRACE: только выбранная система/entity/frame range.
- Не логировать весь мир подробно каждый frame.
- Для performance фиксировать SOURCE/TEST parity, resolution, quality, thermal context и sample count.
- Не превращать proxy (triangles, counters) в FPS claim.

## 6. Build policy

- Проверки выбираются по scope: `CHECK_FAST`, `BUILD_TARGET`, `FULL_GATE`.
- Малое изменение не запускает unrelated sky/grass/VFX/UDS/character/native pipeline.
- Нет искусственного лимита в три полезные build attempts.
- После build failure сначала извлечь root cause и новую evidence.
- Та же ошибка без новой информации: `STOP BUILD LOOP`.
- `FULL_GATE` только перед release, крупным checkpoint или по явной mission.
- Build не запускать, если mission не требует бинарный artefact.
- Политика: `.codex/harness_v2/docs/BUILD_POLICY.md`.

## 7. Skills policy

- По умолчанию использовать 0 или 1 основной Skill.
- Допустим максимум 1 дополнительный Skill при реальной зависимости.
- Skill загружается только по узкому trigger текущей mission.
- Нельзя автоматически читать все Skills.
- Domain Skill не должен заставлять читать всю историю.
- Старый Vulkan Skill не определяет современную renderer architecture.
- Skills помогают workflow; инженерное решение остаётся за агентом.

## 8. Dirty-worktree safety

- Не трогать unrelated dirty files.
- Не считать untracked/generated автоматически ненужными.
- Не выполнять reset, clean, restore, stash, checkout или rebase чужой работы.
- Не удалять и не перемещать пользовательские файлы без явной команды.
- Перед edit сравнить actual dirty с `EXPECTED_DIRTY` mission.
- При overlap одного файла между workstreams — остановиться и сообщить риск.
- Не делать commit/push/PR без явной authority текущей mission.
- Без явной authority не читать `~/.ssh`, auth/token/password/credential files и не раскрывать secrets.
- Без явной authority не устанавливать packages и не выполнять `curl|bash`/remote execution.
- Не менять файлы вне разрешённого mission scope и Harness runtime location.
- Не удалять большие директории и не устанавливать APK автоматически.
- Push/merge/rebase/force operations требуют отдельной явной authority.

## 9. Checkpoint и relay

- После логического результата обновить external compact handoff; commit только ради relay не нужен.
- Handoff фиксирует только доказанное, изменённые файлы, runs, проблемы и следующий шаг.
- Новая сессия сначала VERIFY: HEAD, dirty, checkpoint, последний result.
- После VERIFY продолжить `NEXT_ACTION`; не повторять завершённый аудит.
- Большая история архивируется и открывается только по точной ссылке.
- External state не заменяет Git/history; важный checkpoint можно snapshot в rescue/report или authorized Git artifact.
- Процесс: `.codex/harness_v2/docs/SESSION_RELAY.md`.

## 10. Completion contract

- `DONE` означает выполненные success criteria, а не только compilation.
- Финал перечисляет: Changed, Evidence, Checks, Output, Known issues, Next action.
- Не скрывать unavailable evidence и честно писать `UNKNOWN` с missing proof.
- Visual/performance acceptance не приписывать host test.
- Перед крупным завершением использовать HARDENING и требуемый FULL_GATE.
- Текущую truth сохранять в mission/handoff, не раздувая этот файл.
