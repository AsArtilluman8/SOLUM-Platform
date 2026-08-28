# Work Modes

Каждая CURRENT_MISSION объявляет ровно один mode. Переход между modes — явный checkpoint, а не незаметное расширение scope.

## MODE 1 — PROBE

### Цель

Быстро доказать или опровергнуть одну гипотезу до дорогой architecture.

### Разрешено

- hardcode, фиксированная сцена, oracle data;
- временный experimental path;
- очень узкая реализация;
- ручной trigger и diagnostic-only controls;
- минимальные counters, необходимые для causal evidence.

### Обязательно

- код/данные изолированы и помечены `PROBE`;
- production default не меняется;
- SOURCE и PROBE сравниваются на одинаковых условиях;
- фиксируются quality, resolution, workload, camera, sample count;
- измеряется реальный результат, не только proxy;
- существует простой способ отключить/удалить probe;
- результат оформляется как `PROVEN`, `REJECTED` или `INCONCLUSIVE`.
- до реализации заполнен `PROBE_VALUE_GATE`: observable, mission-specific minimum и measurement/noise rule;
- заполнен `QUALITY_GATE`: только A/B допустимы, C запрещён для normal Sensus optimization.

Не существует одного глобального процента для всего SOLUM. Threshold выбирается по owner и цене будущей ENGINEERING реализации.

### Stop conditions

- выигрыш слабый, внутри noise или ломает quality: `STOP / DROP`;
- измерение contaminated и clean pair недоступна: `INCONCLUSIVE`;
- public API blocker доказан: сохранить exact blocker, не строить fake workaround;
- большой эффект и quality parity: перейти к ENGINEERING отдельной mission.

PROBE не считается final architecture, даже если compiled/build PASS.

## MODE 2 — ENGINEERING

### Entry gate

- идея доказана PROBE либо является обязательной correctness-функцией;
- owner и success criteria известны;
- SOURCE baseline зафиксирован;
- текущий worktree/checkpoint проверен.

### Задачи

- универсальность и correct ownership;
- Marketplace/general cases;
- fail-closed SOURCE fallback;
- bounded diagnostics и reason codes;
- resource lifetime и concurrency;
- migration/compatibility;
- targeted tests и target build по необходимости;
- отсутствие runtime fake/throwaway production path.

### Exit gate

- production path выполняет заявленную функцию;
- targeted mechanics checks PASS;
- known limits перечислены;
- performance/visual claims имеют device evidence или честно отложены;
- создан compact checkpoint для HARDENING или следующей engineering session.

## MODE 3 — HARDENING

### Entry gate

- architecture уже работает;
- ownership и fallback стабильны;
- scope не содержит новую blind feature.

### Задачи

- edge cases и regressions;
- state restoration и repeated lifecycle;
- diagnostics/UX cleanup;
- visual/device matrix;
- thermal и frame-pacing evidence;
- long run;
- security/privacy review по scope;
- final FULL_GATE перед крупным checkpoint/release.

### Exit gate

- success criteria доказаны;
- regression scope выбран по зависимости, а не по привычке;
- user-owned visual verdict не подменён host test;
- outputs/checks известны и воспроизводимы;
- handoff отражает final truth.

## Запрещённые переходы

- PROBE сразу объявляется production COMPLETE;
- слабый PROBE расширяется в большую architecture;
- ENGINEERING маскирует новую гипотезу без измерения;
- HARDENING добавляет новую feature и одновременно принимает её;
- build failure сам по себе меняет mode;
- истёкший лимит заставляет снижать acceptance.
