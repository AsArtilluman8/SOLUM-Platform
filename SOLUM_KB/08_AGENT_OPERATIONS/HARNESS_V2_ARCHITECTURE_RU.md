# Harness V2 — архитектура и ограничения

## Назначение

Harness V2 — тонкий слой управления агентом, а не замена мышлению агента.

Он должен:
- дать короткий startup;
- зафиксировать checkpoint;
- защитить dirty state;
- направить агента к нужному режиму работы;
- обеспечить relay между сессиями.

## External runtime state

Активное состояние mission хранится вне Git working tree.

Типовая структура:

```text
${SOLUM_AGENT_RUNTIME_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/solum-codex}/<repo-key>/
    CURRENT_MISSION.md
    LAST_HANDOFF.md
    START_PACK.md
    START_PACK_DIRTY_FILES.txt
```

Это предотвращает загрязнение Git при каждом handoff.

`repo-key` привязан к canonical repository path.
Если путь repo изменился, runtime state может потребовать явной миграции.

## START_PACK

START_PACK должен быть ограниченным.

Он может содержать:
- branch;
- HEAD;
- несколько последних commits;
- bounded dirty summary;
- mission/handoff;
- пути relevant docs/files.

Он не должен автоматически встраивать содержимое всего KB.

## FAST_START

FAST_START fail-closed.

Он проверяет:
- required mission fields;
- mode;
- branch;
- HEAD;
- expected dirty;
- missing/placeholder context.

При mismatch агент не должен продолжать source mutation.

## Dirty discipline

Нормальное состояние задачи:
- clean branch;
или
- небольшой полностью объяснённый EXPECTED_DIRTY одной mission.

Запрещено считать неизвестный untracked/generated мусором без доказательства.

## Harness freeze

После успешных практических тестов Harness замораживается.

Уже достаточные признаки:
- relay после смены агента работает;
- обычный новый агент сам делает FAST_START;
- clean state сохраняется;
- targeted reading работает;
- старый heavy startup не возвращается.

Не менять Harness ради косметических улучшений или небольшого процента startup.
