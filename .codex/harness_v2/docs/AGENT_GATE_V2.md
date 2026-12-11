# Agent Gate V2

## FAST_START — default

Проверяет только:

- repository path;
- branch;
- HEAD;
- dirty summary и список/sidecar;
- наличие CURRENT_MISSION;
- наличие LAST_HANDOFF;
- expected vs actual dirty sanity;
- declared checkpoint consistency.

Все active files хранятся вне Git worktree в одном per-repo user state/runtime path: CURRENT_MISSION, LAST_HANDOFF, START_PACK и dirty sidecar. FAST_START и relay не должны менять `git status`.

FAST_START не принимает architecture decisions и не запускает build.

Перед проверкой mission `fast_start_gate.sh` вызывает read-only `tools/agent_preflight.py`:
компактный JSON с Git counts (all nonignored; категории пересекаются), linked worktree,
remote/public-origin warning и configured/canonical context paths. Отдельный вызов:
`python3 .codex/harness_v2/tools/agent_preflight.py .`. Никаких repair или network calls.
Опциональный mission pin (вместо примера hash — реальные 64 hex chars):
```text
- Source SHA256: `repo/relative/path` `64 hex chars`
```
Максимум 16 pins, 8 MiB/file, 32 MiB total; отсутствие pins означает NOT_DECLARED,
не доказанное совпадение. Route alias только отображается; старые gate guards не обходятся.
Symlink route разрешается в canonical context; gate читает тот же файл через alias.
Declаred SHA mismatch/unavailable/limit overflow останавливает FAST_START.
Известный EXPECTED_DIRTY baseline — предупреждение, не запрет разработки.
Неожиданный dirty вне baseline, изменение pinned task files или неопределённый
ownership — STOP до выяснения; broad prefix не доказывает ownership конкретного файла.
Автозапуск доказан лишь при вызове FAST_START, не при каждом сообщении/старте Codex CLI:
AGENTS предписывает этот вызов, но глобальный CLI hook здесь не устанавливается.

Не выполнять автоматически:

- deep grep всей документации;
- полный security/public scan;
- чтение больших Java/native файлов;
- historical P50/P51/P52/Stage checks;
- full repo health traversal;
- tests/build/Gradle/Filament;
- все Skills.

`tools/make_agent_start_pack.sh` собирает факты. `tools/fast_start_gate.sh` выдаёт bounded verdict.

Единый `tools/runtime_paths.sh` является owner для repo-key и external paths. Environment overrides разрешены только для testing/recovery.

START_PACK содержит только lists для `RELEVANT_DOCS`/`RELEVANT_FILES`; их contents агент открывает on demand.

`EXPECTED_DIRTY` поддерживает exact path и directory prefix с типом `TRACKED`, `UNTRACKED` или `ANY`. Default untracked scan=`normal`, поэтому известная большая untracked directory сравнивается как один prefix и не требует full traversal.

## Verdicts

- `FAST_START_OK`: mission/handoff существуют, Git truth согласуется.
- `FAST_START_KNOWN_DIRTY`: строка перед `FAST_START_OK`, если dirty совпадает с объявленным EXPECTED_DIRTY; проверить scope задачи, не запрет.
- `FAST_START_WARN_DIRTY_MISMATCH`: работа запрещена до review mismatch.
- `FAST_START_MISSING_CONTEXT`: нет mission/handoff.
- `FAST_START_MISSING_CONTEXT`: также незаполненный placeholder или обязательное поле.
- `FAST_START_CHECKPOINT_MISMATCH`: HEAD/branch расходятся.
- `FAST_START_INTERNAL_ERROR`: gate не смог снять truth.

Ни один verdict не должен молча менять repository.

## DEEP_GATE — explicit only

Запускается:

- перед release;
- перед крупным integration checkpoint;
- после cross-domain/ABI migration;
- по специальной user mission.

Mission перечисляет exact deep checks. DEEP_GATE не означает автоматически «всё существующее»; он строится по dependency graph текущей integration.

## Design boundary

Gate доказывает mechanics и consistency. Он не решает, полезна ли optimization, правильна ли architecture или визуально принят result.
