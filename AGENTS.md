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
11. UE asset batch workflow
12. Storage и контекст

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
- Перед source edit определить владельца логики и затронутый hot path; не вводить второй источник истины или новый manager без конкретной необходимости.
- Перед добавлением engine API сверить `tools/mcp_server/ENGINE_API_INDEX.md`, `engine.api_index` и поиск объявлений `engine.api_search`; при уже доступном runtime-канале — `engine.catalog` (для VFX — `vfx.catalog`). Не возобновлять ради каталога отложенные APK-проверки. При stale source inventory обновить его `python tools/api_inventory/build.py`; не создавать новую функцию лишь из-за отсутствия результата в устаревшем/неполном каталоге. Индекс имеет явные границы Java/C++/preprocessor scope: отсутствие записи не доказывает отсутствие функции. Новую опубликованную функцию связать с существующим owner, контрактом вызова и проверками; объявление не означает подключение MCP/Blueprint или runtime PASS.
- В hot path проверять фактические allocation/copy/lock/log/JNI/GPU-sync costs; число строк не является метрикой качества.
- Перед сдачей source patch кратко проверить свой diff: поведение, ownership/lifetime, временный код и логи, релевантные тесты. Cleanup ограничен своим изменением, не соседней чужой работой.
- Замеченный по пути дефект исправлять в том же patch только если он связан, понятен и проверяем; иначе оставить точное место и риск без незапрошенного рефакторинга.
- Зрелые технологии использовать как низкоуровневые building blocks там, где они уже хорошо решают задачу.
- C++ — основной язык переносимого ядра SOLUM: новые engine systems, Matter/physics rules,
  simulation, rendering integration и performance-sensitive code реализовать в C++ там, где это
  технически оправдано. Java/Kotlin оставлять для необходимых Android API/lifecycle и тонких
  JNI/DTO adapters; не размещать там второй semantic owner или дублирующие правила движка.
- Существующий Java core переносить постепенно в рамках активной mission с сохранением
  поведения/данных и проверкой подключённого native пути, не массовой незапрошенной переписью.
  Сам язык не доказывает ускорение: allocation/copy/JNI/sync и target evidence обязательны.
- Не заменять Sensus, Tessera и другие принятые core concepts сторонней библиотекой только из-за её наличия.
- Готовая технология может быть кирпичом внутри уникальной управляющей architecture SOLUM.
- Filament — текущий основной renderer backend SOLUM.
- Vulkan — целевой backend Filament; backendRequested/backendActual/fallback должны быть явными.
  Не заменять Filament самописным Vulkan renderer и не удалять принятый SOURCE/fallback без
  отдельного доказанного решения. Physics/Matter не должны зависеть от графического API.
- Принятые возможности существующего Solum Filament fork — valid current infrastructure.
- Сначала проверять current/public integration; новый invasive fork scope требует доказанного blocker.
- Не переписывать принятую fork functionality без evidence.
- Старый custom Vulkan renderer не является текущей целью.
- Control truth предшествует новым visual features.
- User остаётся владельцем финального visual verdict.
- Частные данные, токены, ключи и device/account details не раскрывать.

## 4. Work modes

## Cortex bootstrap

Для любой нетривиальной задачи по SOLUM, UDS, renderer, assets, VFX, editor, diagnostics или architecture используй Cortex как проектный memory/router, если он доступен.

1. Найди Cortex через `CORTEX_ROOT`, соседний repo `../cortex-memory-ultimate` или известный Android/Termux workspace path.
2. Запусти один route-запрос:

```bash
python "$CORTEX_ROOT/scripts/cortex.py" route "<user request>" --json
```

3. Прочитай возвращённый project `state.md`, затем максимум два дополнительных memory/skill файла.
4. Для SOLUM загружай `PROJECTS/solum/state.md`; для UDS также `PROJECTS/uds/state.md`.
5. Не читай весь Cortex vault и не копируй полный чат в память.
6. Текущий repo, текущие artifacts и свежие tests важнее Cortex summary.
7. Если Cortex недоступен или сломан, не имитируй его использование. Укажи это в PRE-PATCH CHECK/RESULT и продолжай по локальным docs.

Разрешён read-only доступ к явно найденному Cortex repo для routing/memory/skills. Редактирование вне текущего repo запрещено без прямой cross-repo команды пользователя.

После проверенного этапа предлагай/update Cortex state только если результат подтверждён source evidence, tests и, когда разрешено, logical commit. Не сохраняй неподтверждённые гипотезы как durable truth.

## Mandatory Codex model decision

Перед тем как принять или сформировать нетривиальную Codex-задачу, прочитай:

```text
docs/CODEX_MODEL_SELECTION.md
```

Каждая задача обязана начинаться с:

```text
MODEL DECISION
- Recommended model:
- Reasoning effort:
- Why this configuration:
- Cheaper acceptable fallback:
- When to switch/restart with another model:
- Subagents/Ultra:
- Android/usage risk:
```

Правила выбора:

- Sol high/xhigh: architecture, unknown UE/binary layouts, renderer truth, difficult root cause, multi-system UDS/VFX/material work, final high-risk audit.
- Terra medium/high: bounded implementation, refactor, build repair, tests, UI/editor code по зрелому контракту.
- Luna low/medium: deterministic extraction, classification, fixtures, manifests, reports, repetitive conversions.
- Не назначай максимальную модель автоматически.
- Делай mixed work отдельными verified phases и меняй модель между фазами вручную.
- Не предполагай, что текущий Codex может сам выполнить `/model` внутри своей интерактивной сессии.
- Nested Codex, Ultra и subagents по умолчанию выключены на Android для memory-heavy parsing/builds и общих файлов.

## Low-Chatter Mode

Если пользователь включает LOW-CHATTER MODE:
- не писать длинные объяснения во время работы;
- писать только короткие milestone строки;
- подробный отчёт давать только в финальном `RESULT`;
- не повторять проверки без причины;
- Telegram/HTML report делать только один раз в конце;
- build runner запускать только когда scope реально требует.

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
- Любой uncaught Java failure, native/process exit и серьёзный runtime failure движка обязан
  сохранять bounded durable causal receipt до перезапуска: последний action, subsystem/entity,
  backend, build identity и точные `OWNER/REASON/INPUT/EXPECTED/ACTUAL/ACTION`.
- После следующего запуска предыдущий crash/process-exit receipt должен быть доступен для
  диагностики или экспорта. Ошибка самой диагностики не должна становиться причиной падения.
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

Перед любой задачей прочитай:
1. docs/PROJECT_MEMORY_INDEX.md
2. docs/CURRENT_STAGE.md
3. docs/AGENT_RULES.md
4. docs/ARCHITECTURE_RULES.md
5. docs/UX_AND_WORKFLOW_RULES.md
6. docs/PATCH_ROADMAP.md
7. docs/CODEX_MODEL_SELECTION.md

Для Vulkan/render/build/runtime задач также:
8. docs/RENDERING_TARGET_SPEC.md
9. docs/errors/ERROR_KNOWLEDGE_BASE.md
10. docs/BUILD_ENV_SPEC.md
11. docs/DIAGNOSTICS_SPEC.md
12. docs/PERFORMANCE_BUDGETS.md

Для SOLUM/UDS renderer, atmosphere, performance, asset format, cluster renderer, VFX или engine-roadmap задач также:
13. docs/SOLUM_UDS_RENDERER_WORKING_PLAN.md

Перед изменениями сначала выведи PRE-PATCH CHECK:
Stage / Patch, Docs read, Cortex route/state, Model decision, Scope, Out of scope, Evidence plan, Risk.

Разрешено:
- читать/редактировать файлы внутри текущего repo;
- читать явно найденный Cortex repo только для routing/memory/skills;
- писать отчёты в _work/agent_reports;
- запускать bash tools/agent_build_runner.sh;
- запускать git status --short, git diff --stat, git diff;
- запускать python3 для локальных tools/scripts проекта.

Запрещено без прямой команды пользователя:
- git push;
- git commit;
- git reset --hard;
- git clean;
- git checkout на другую ветку;
- merge/rebase;
- rm -rf;
- wildcard-удаления;
- читать ~/.ssh, ~/.config, токены, пароли, ключи;
- менять файлы вне текущего repo;
- устанавливать пакеты;
- запускать curl | bash;
- автоустанавливать APK;
- fake/throwaway production systems;
- OpenGL/Canvas/fake renderer вместо Vulkan/Filament target.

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
- Активные mission/handoff должны иметь одну непротиворечивую цель и NEXT_ACTION; routing alias
  не хранит собственные устаревшие задачи. При смене scope старый NEXT становится историей,
  а не остаётся рядом как ещё одна инструкция. Исторические evidence сохранять без потери.
- External state не заменяет Git/history; важный checkpoint можно snapshot в rescue/report или authorized Git artifact.
- Процесс: `.codex/harness_v2/docs/SESSION_RELAY.md`.

## 10. Completion contract

Output:
- не засоряй Download.
- preferred root: /storage/emulated/0/SOLUMCreative
- fallback: /sdcard/SOLUMCreative
- Ubuntu fallback: ~/SOLUMCreative

После работы выводи RESULT:
Changed, Checks, Output, Known issues, Next step.

## Local SOLUM Skills

Project-specific skills live in:

.codex/skills/

Use them when relevant:

- solum-systematic-debugging: any failure or bug.
- solum-verification-before-completion: before saying task is done.
- solum-build-fixer: Gradle/Android/Termux/build/APK issues.
- solum-code-reviewer: review changes before final result.
- solum-github-pr-worker: branch/commit/push/PR workflow.
- solum-mobile-ux-designer: UI/UX/design/mobile editor work.
- solum-vulkan-architecture-guard: Vulkan/Filament/render/material/shadow/engine architecture.
- solum-autopilot-work-session: longer bounded work sessions.

Default work mode:
supervised-autopilot

In supervised-autopilot Codex may:
- work through a bounded scope;
- run allowed runner commands;
- repeat fix loop up to 3 times;
- write reports;
- prepare a PR only if user explicitly allows PR mode.

In supervised-autopilot Codex may not:
- merge main;
- force push;
- git reset --hard;
- git clean;
- install packages;
- delete large folders;
- read secrets;
- change roadmap silently.

## supervised-autopilot-pr

Режим активен только когда пользователь явно пишет:

```text
Режим: supervised-autopilot-pr
```

Только в этом режиме или после равнозначной прямой команды пользователя Codex может автоматически:

- создать scoped branch;
- сделать один logical commit;
- push branch;
- создать PR в main.

Правила merge:

- merge main запрещён без отдельной явной команды пользователя;
- auto-merge запрещён без отдельной явной команды пользователя;
- force push запрещён.

Правило длинной задачи:

- если задача рассчитана на 2-3 часа или пользователь просит autopilot PR, Codex должен подготовить report и PR-ready результат, а не останавливаться после мелкой правки;
- если PR mode явно разрешён, Codex должен создать branch, commit, push и PR, если не сработал stop condition.

Детали workflow:

- docs/AGENT_AUTOPILOT_WORKFLOW.md

- `DONE` означает выполненные success criteria, а не только compilation.
- Финал перечисляет: Changed, Evidence, Checks, Output, Known issues, Next action.
- Не скрывать unavailable evidence и честно писать `UNKNOWN` с missing proof.
- Visual/performance acceptance не приписывать host test.
- Перед крупным завершением использовать HARDENING и требуемый FULL_GATE.
- Текущую truth сохранять в mission/handoff, не раздувая этот файл.

## 11. UE asset batch workflow

- Для переноса UE assets/систем в SOLUM (включая VFX, UDS, ULS) применять
  `.codex/skills/solum-ue-asset-batch/SKILL.md`; не загружать его для несвязанных задач.
- Цикл: source/version → active dependency closure → пакетный список расхождений →
  приоритетные общие capabilities → точная семантика UE/GH → согласованный пакет исправлений →
  повторный пакетный прогон → функциональное/визуальное доказательство.
- Не заменять неизвестную исходную логику художественной подгонкой или патчем по имени ассета.
  Сначала установить причину: extraction, binding, semantics, execution или presentation.
- Узкие проверки внутри пакета обязательны по риску, но не заменяют итоговый прогон
  выбранных assets и их реально активных стадий. Отсутствие известных rejects не означает parity.
- Использовать текущие проверенные данные и существующий pipeline; не повторять весь аудит,
  extraction, build или длинный тест без изменившейся зависимости/новой причины.
- Один компактный ledger хранит пакет, coverage, закрытые/оставшиеся причины, evidence и next action.
  Видео требуется для визуального результата, не автоматически для каждого типа asset.
- Перед пакетом исправлений собрать по каждому asset все доступные независимые расхождения
  активных цепочек, не только первый reject. Не исполнять неизвестную операцию, но продолжать
  исследование независимых зависимостей. CONFIRMED_GAP, UNASSESSED и BLOCKED_BY_DEPENDENCY
  различаются; непроверенное не считается отсутствием дефектов. Затем объединить общие причины
  и чинить пакетно, используя существующие данные и пересчитывая только затронутое.
- Перед edit, после общего пакета и в handoff явно сверять: SCOPE → shared capability bundle →
  affected assets → source-behavior requirements → checks → remaining unknowns → NEXT_ACTION.
  Если пример/видео вытеснил утверждённый общий scope, это SCOPE_DRIFT: сначала исправить план.
- Диагностировать требования исходной системы, включая ещё не поддержанные lowerer операции.
  Состояние во времени выводится из точной семантики и необходимых входов/истории шагов;
  совпадение двух собственных реализаций или красивый кадр не заменяет source authority.
- Отдельный эффект допустим как regression/test fixture общего исправления, но не как молчаливая
  замена пакетной mission. Видео не требуется после каждой функции; пакетная проверка обязательна.
- Реестр переводить в очередь общих пакетов с исходными requirement IDs, владельцами, зависимостями
  и критериями закрытия. При разрешённой делегации независимые обзоры read-only; основной агент —
  единственный writer общего ledger/checkpoint. Готовые данные/проверки не повторять без причины.
- Пользователю сообщать реальный этап и один зафиксированный счётчик закрытых/всех пакетов,
  процент и остаток. Внутренние counts не смешивать; до фиксации baseline процент не выдумывать.
  Изменение знаменателя объяснять явно. Подробный метод — в указанном выше domain Skill.
- Для выбранного parent зафиксировать единый список завершения: все активные зависимости → точная
  source/version семантика → существующий Java/C++ owner → прежнее evidence → недостающая работа →
  критерий закрытия. Не повторять Stage/registry proof с совпадающими зависимостями.
- Диагностический batch собирает все независимые ошибки; unsafe цепочку не исполнять, её siblings
  проверять дальше. Ошибки запуска учитывать отдельно от фиксированного списка implementation work.
  Пользовательский прогресс: закрыто/всего обязательных пунктов выбранного parent, остаток и этап;
  новое требование или изменение baseline объяснить, а не молча увеличивать знаменатель.

## 12. Storage и контекст

- При запросе очистки сначала проверить свободное место и размеры только известных корней:
  `Download/SOLUM_VFX_DONORS`, repo `_work`, нужный account `sessions`/кэши сборки.
  Не сканировать весь телефон без причины; размеры вложенных каталогов не суммировать с родителем.
- Найти exact targets и разделить на SOURCE/актуальный ledger/checkpoint/уникальное evidence,
  воспроизводимый кэш/build/temp и доказанный устаревший дубликат. Возраст или `untracked` не
  доказывают ненужность. Перед удалением проверить текущий процесс/writer, ссылки из mission/ledger,
  замену и возможность восстановить. Сомнительное — список на подтверждение, не удаление.
- Данные UE Stage 2 сохранять до закрытия source dependency, исполнения перевода в SOLUM и принятого
  функционального/визуального доказательства. После этого чистить точечно: старые промежуточные
  прогоны и доказанные дубликаты; оставить source provenance/hash, компактный ledger и итоговое evidence.
  Простое объединение файлов само по себе не разрешает удалять исходные данные.
- Контекст передавать через компактные `CURRENT_MISSION.md`, `LAST_HANDOFF.md` и ledger с точными
  ссылками/хешами/`NEXT_ACTION`, а не через старые беседы или новые отчёты. Skills содержат методы,
  не текущий статус. Историю диалогов удалять только по явному запросу после проверки checkpoint;
  активные сессии и auth не трогать. `/clear`/`/compact` не считать очисткой дисковых логов.
- Результат очистки фиксировать в существующем handoff: точные targets, освобождённый объём,
  что сохранено и что ещё требует подтверждения. Не создавать отдельный cleanup-report по умолчанию.
