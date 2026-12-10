# Diagnostic Contract

## Обязательный typed record

Для серьёзного runtime/build/state решения нельзя выдавать только `INVALID`, `FAILED`, `FALLBACK` или `UNKNOWN`.

Минимальные поля:

- `OWNER`
- `REASON_CODE`
- `INPUT_STATE`
- `EXPECTED`
- `ACTUAL`
- `ACTION_TAKEN`

Рекомендуемые поля:

- `REVISION/GENERATION`
- `FRAME/CAPTURE`
- `SEVERITY`
- `RETRYABLE`
- `SOURCE_FALLBACK_USED`

Пример:

```text
owner=Forma
reason_code=DYNAMIC_BOUNDS_STALE
input_state=cardinal_generation_145
expected=bounds_generation_145
actual=bounds_generation_144
action_taken=SOURCE_RENDER
severity=SAFE_FALLBACK
```

## Severity

- `REAL_FATAL`: correctness/resource/state invariant нарушен.
- `SAFE_FALLBACK`: SOURCE/render сохраняет correctness.
- `NOT_APPLICABLE`: условие в этой сцене отсутствует.
- `NOT_MEASURED`: доказательство недоступно, нули не подставлять.
- `PERFORMANCE_UNSTABLE`: sample не causal/comparable.
- `BLOCKED_BY_API`: exact capability недоступна.
- `HARNESS_INTERNAL_ERROR`: measurement workflow сломан, renderer не обвинять.

## NORMAL telemetry

- агрегированные counters;
- bounded reason-code counts;
- bounded ring buffer последних событий;
- first failure и last transition;
- no per-object spam.

## TARGETED TRACE

Включается явно и ограничивается:

- системой;
- entity/chunk ID;
- frame/capture range;
- максимальным числом records;
- временем жизни.

После trace система возвращается в NORMAL. Trace не должен становиться production overhead.

## Fail-closed

Если decision metadata stale/invalid/unknown:

1. использовать SOURCE/RENDER;
2. записать exact owner/reason;
3. не скрывать fallback как active optimization;
4. не создавать fallback storm подробным логированием.

## Evidence rules

- Downstream abort не заменяет first causal owner.
- Missing counter остаётся `UNKNOWN/NOT_MEASURED`, а не zero.
- Proxy не считается измеренным FPS/GPU saving.
- Retry допустим только для typed transient state и bounded progress.
- User cancel не является renderer INVALID.

