# SOLUM CODEX HARNESS V2 R3 — кандидат для install review

Это автономный проектный пакет. Он ничего не устанавливает и не меняет в SOLUM.

## Назначение

- сократить старт новой сессии до mission-scoped контекста;
- продолжать работу от проверяемого checkpoint, а не от всей истории;
- разделить быстрый PROBE, production ENGINEERING и финальный HARDENING;
- загружать Skills только по узкому trigger;
- разделить быстрые проверки, целевую сборку и полный gate;
- сохранять Filament-first направление и SOURCE fail-closed;
- требовать измерение качества и производительности;
- выдавать typed reason вместо голых INVALID/FALLBACK.
- создавать runtime START_PACK вне Git working tree;
- fail-closed отклонять незаполненную mission;
- выполнять atomic OLD -> archive -> V2 Skills cutover.
- хранить active mission, handoff, pack и sidecar в одном external per-repo runtime root.

## Что читать для ревью

1. `AGENTS.md` — долговечные законы и startup.
2. `OLD_VS_NEW_SUMMARY.md` — главное отличие от старого harness.
3. `docs/WORK_MODES.md` и `docs/BUILD_POLICY.md`.
4. `templates/CURRENT_MISSION.md` и `templates/LAST_HANDOFF.md`.
5. `SKILLS_V2_PLAN.md` и семь Skills-кандидатов.
6. `MIGRATION_PLAN.md` — отдельная контролируемая установка.
7. `REVISION_R3_REPORT.md` — external-state architecture и 11 synthetic self-tests.

## Безопасность этого пакета

- исходный repository не менялся;
- старый Harness не отключался;
- Git не чистился и не переписывался;
- 11+ GiB ignored-данных не читались, не копировались и не удалялись;
- build, APK, device tests и Solum gates не запускались;
- секреты и account-файлы в пакет не включались.

## Статус

`R3_CANDIDATE_ONLY`. Перед установкой нужен human review и отдельная atomic migration-задача.
