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
