# Roadmap integration: Agent Operations

Этот пункт должен быть связан с основным roadmap Solum.

## Позиция в текущем процессе

```text
CONTROLLED BASELINE
        ↓
SIMPLE HARNESS CRASH TEST
        ↓
HARNESS GOOD ENOUGH / FREEZE
        ↓
AGENT OPERATIONS DOCUMENTATION
        ↓
RUNTIME ATTRIBUTION
        ↓
SOURCE vs SAFE
        ↓
PROBE
        ↓
ENGINEERING только доказанных идей
        ↓
HARDENING
```

## Почему документация обязательна

Процесс разработки Solum не должен зависеть от существования одного чата.

Документация должна позволить:
- восстановить Harness workflow;
- правильно ставить задачи агентам;
- безопасно менять сессии/аккаунты;
- продолжить после usage limit;
- не потерять checkpoints;
- не вернуть старый тяжёлый startup;
- не начать production complexity до доказательства ценности.

## Definition of Done

Agent Operations documentation считается достаточной, когда новый помощник,
не видевший текущий чат, может:

1. понять startup sequence;
2. различить PROBE/ENGINEERING/HARDENING;
3. сформировать безопасную task specification;
4. продолжить session relay;
5. не испортить dirty work;
6. понимать checkpoint authority;
7. применять targeted validation;
8. не улучшать Harness без доказанной проблемы.

После этого работа над Harness/Agent Operations прекращается до появления
реального дефекта.
