# Передача Solum между агентами, аккаунтами и сессиями

## Цель

Смена агента не должна означать повторное чтение всей истории проекта.

Нормальный relay:

```text
Agent A
  ↓
compact LAST_HANDOFF
  ↓
external runtime state
  ↓
Agent B
  ↓
FAST_START
  ↓
verify branch / HEAD / dirty
  ↓
continue NEXT_EXACT_ACTION
```

## Что читает новый агент

Обязательно:
- `AGENTS.md`;
- FAST_START result;
- external `CURRENT_MISSION`;
- external `LAST_HANDOFF`;
- `START_PACK`;
- 1–3 relevant docs/files, если они нужны.

Не обязательно:
- весь SOLUM_KB;
- старый гигантский CODEX_HANDOFF;
- история всех patches;
- все Skills;
- предыдущий чат.

## Если закончился usage limit

Новый агент должен продолжить с сохранённого checkpoint.

Нельзя автоматически:
- повторять уже завершённый recovery;
- повторять build/test только потому, что агент новый;
- делать полный аудит repo;
- заново анализировать сотни файлов.

Сначала проверить доказательства прошлого агента и Git truth.

## Если external state не совпадает с Git

Git truth имеет приоритет.

При mismatch:
1. не делать mutation;
2. определить, почему branch/HEAD/dirty изменились;
3. обновить mission только после понимания причины.

## LAST_HANDOFF должен быть компактным

Хороший handoff содержит:

```text
WHAT WAS PROVEN
WHAT CHANGED
CURRENT CHECKPOINT
KNOWN RISKS
VALIDATION
NEXT_EXACT_ACTION
```

Не вставлять сотни путей и полную историю проекта.

## Потерян чат / сменена модель

Если эта переписка недоступна:

1. открыть этот раздел SOLUM_KB;
2. прочитать `README_RU.md`;
3. прочитать `AGENT_WORKFLOW_RU.md`;
4. запустить FAST_START;
5. доверять текущей Git truth и external mission;
6. продолжить `NEXT_EXACT_ACTION`.

Этого должно быть достаточно для восстановления правильного процесса.
