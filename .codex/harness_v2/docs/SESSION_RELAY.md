# Sequential Session Relay

## Цель

SESSION B продолжает SESSION A почти от checkpoint без чтения всей истории.

## SESSION A — завершение рабочего отрезка

1. Дойти до логического checkpoint либо точного blocker.
2. Проверить actual branch/HEAD/dirty.
3. Обновить external per-repo `LAST_HANDOFF.md`, не добавляя историю прошлых эпох.
4. Записать только доказанное и не повторять broad audit.
5. Назвать exact `NEXT EXACT ACTION`.
6. Перечислить expected dirty files и причины.
7. Если был commit — указать hash; если нет — не выдумывать checkpoint.
8. Закрыть процессы либо честно указать active process/session.

## SESSION B — дешёвый startup

Читает только:

1. `AGENTS.md`;
2. external `<runtime>/<repo-key>/START_PACK.md`;
3. external `CURRENT_MISSION.md` и `LAST_HANDOFF.md`, уже включённые в pack;
4. Git branch/HEAD/dirty summary;
5. 1–3 docs/files, объявленных mission;
6. один основной Skill и максимум один зависимый, если trigger совпал.

## VERIFY до продолжения

- actual HEAD совпадает с handoff checkpoint либо расхождение объяснено;
- branch соответствует CURRENT_MISSION;
- expected dirty соответствует actual dirty;
- файлы из `FILES CHANGED` существуют и содержат заявленный result;
- последний test/run receipt существует, если на него опирается NEXT_ACTION;
- blocker ещё актуален;
- нет нового overlap с unrelated workstream.

VERIFY — это не повтор всей инженерной работы. Проверяется ровно checkpoint.

Git является truth для code и checkpoint. External mission state является truth для активной рабочей mission. Обычное обновление handoff не требует commit и не должно менять Git status.

## Результат VERIFY

- `MATCH`: продолжить NEXT_ACTION.
- `EXPLAINED_DELTA`: записать известное расхождение и продолжить в рамках authority.
- `UNEXPLAINED_MISMATCH`: не менять source; сообщить exact HEAD/dirty/result mismatch.

## Между аккаунтами/сессиями

- Не предполагается общая память.
- Истина переносится файлами mission/handoff и Git evidence.
- Один workstream имеет одного активного write-owner.
- Другие сессии могут выполнять read-only bounded audit, если scope не конфликтует.
- Merge/commit/push требуют отдельной authority.

## Что не переносить в compact handoff

- полный чат;
- весь KB;
- long logs без summary/path;
- старые rejected candidates;
- broad project philosophy, уже находящуюся в AGENTS;
- секреты/account data.

Rejected work фиксируется одной строкой `DO_NOT_REPEAT` + evidence path.

## Persistence / backup

- External runtime state не заменяет Git, reports или rescue history.
- При важном checkpoint mission/handoff можно сохранить в rescue/archive или explicit report.
- Git artifact допустим только если CURRENT_MISSION явно разрешает его.
- Обычная смена сессии обновляет external state и не dirty branch.
- Потеря runtime state означает `MISSING_CONTEXT`, а не восстановление догадками.

## Compaction recovery

После compaction агент перечитывает CURRENT_MISSION и LAST_HANDOFF, сверяет собственный последний action и продолжает. Он не перезапускает законченные проверки без нового mismatch.
