# Performance / Quality Contract

## Закон

SOLUM optimization по умолчанию не должна заметно ухудшать результат пользователя.

## Класс A — IDENTICAL

- математически или функционально тот же результат;
- удаляется доказанно ненужная работа;
- меняется execution, не output semantics;
- пример: proven-hidden cluster не emits work.

## Класс B — PERCEPTUALLY_EQUIVALENT

- различие практически незаметно человеку в declared range;
- сохраняются silhouette, density, lighting identity, motion и interaction;
- сравнение проводится fixed/corresponding observation;
- user visual review остаётся обязательным для спорных случаев.

Классы A и B являются нормальной Sensus optimization.

## Класс C — NOTICEABLE_DEGRADATION

- видимая потеря качества, density, effects, resolution или stability;
- не принимается как normal Sensus optimization;
- допустима только в явно отдельном `EMERGENCY/LOW-END QUALITY MODE`;
- никогда не используется для доказательства Cardinal/Sensus value;
- требует отдельного user opt-in и маркировки.

## Обязательная parity card

- device/build identity;
- SOURCE и TEST mode;
- scene/camera path;
- render scale/resolution;
- texture/quality tiers;
- population/content counts;
- lighting/weather/time;
- thermal/power context;
- sample count и settle;
- visual verdict owner;
- fallback/contamination counters.

## Performance evidence

- primary Presented FPS/frame interval — device-native, не Java callback;
- GPU/Main/Structure/pass timers при наличии;
- p50/p95/p99/worst и `n`;
- не суммировать nested timers;
- не превращать triangle/work proxy в GPU/FPS result;
- слабый delta внутри noise = не доказан.

## Acceptance

Optimization принимается, если:

- class A/B quality;
- реальный owner work уменьшается;
- relevant target metric улучшается выше noise;
- tails не получают неприемлемую regression;
- fallback не загрязняет измерение;
- user visual verdict получен там, где нужен.

Если выигрыш слабый — DROP/REJECT, сохранив SOURCE. Нельзя компенсировать слабую technology quality cut.

