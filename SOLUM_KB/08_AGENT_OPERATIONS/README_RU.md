# Solum Agent Operations

## Зачем существует этот раздел

Этот раздел хранит устойчивые правила работы с Codex/агентами вокруг Solum.
Он нужен не для описания архитектуры движка, а для сохранения правильного
процесса разработки между чатами, аккаунтами, моделями и месяцами работы.

Главный принцип:

> Агент должен быстро получить минимально достаточный контекст, безопасно
> продолжить текущую mission и оставить следующий checkpoint/handoff без
> повторного чтения всей истории Solum.

## Что считать источником истины

Порядок приоритета:

1. Реальная Git truth: branch, HEAD, status, diff.
2. External Harness state: CURRENT_MISSION, LAST_HANDOFF, START_PACK.
3. Узкие документы и исходники, перечисленные как relevant для текущей mission.
4. SOLUM_KB — только нужные разделы.
5. Исторические handoff/archive — только по запросу, а не startup context.

Старые большие handoff-файлы не являются обязательным startup-контекстом.

## Базовый цикл

```text
USER TASK
   ↓
AGENTS.md
   ↓
FAST_START
   ↓
branch / HEAD / dirty truth
   ↓
CURRENT_MISSION + LAST_HANDOFF
   ↓
0–1 основной Skill
   ↓
только relevant files/docs
   ↓
PROBE / ENGINEERING / HARDENING
   ↓
targeted validation
   ↓
checkpoint + compact handoff
```

## Закон достаточности Harness

Harness не является отдельным продуктом, который нужно бесконечно улучшать.

Если он:
- быстро запускает агента;
- не заставляет читать весь Solum;
- защищает чужую dirty-работу;
- правильно ведёт checkpoints/handoff;
- не запускает бессмысленный Full Gate;
- не создаёт критических рисков;

то он считается GOOD ENOUGH и замораживается.

Изменять Harness следует только после конкретной воспроизводимой проблемы.
