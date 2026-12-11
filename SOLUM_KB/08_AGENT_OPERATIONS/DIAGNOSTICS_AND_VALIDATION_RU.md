# Диагностика и доказательство результата

## Нельзя ограничиваться INVALID/FALLBACK

Для серьёзного fallback или отказа полезный контракт:

```text
OWNER
REASON_CODE
INPUT_STATE
EXPECTED
ACTUAL
ACTION_TAKEN
```

В обычном runtime диагностика должна быть дешёвой:
- counters;
- reason codes;
- bounded ring buffer.

Тяжёлый trace — только targeted/on-demand.

## Performance claims

FPS/quality вывод нельзя строить только по Java callback time или одному удобному
счётчику.

Для Runtime Attribution нужно связывать:
- реальное native/pass GPU timing;
- ownership pass;
- execution counters;
- emitted/removed work;
- итоговый runtime metric.

До оптимизации нужно доказать measurement integrity.

## Валидация результата

Агент должен отвечать на вопросы:

1. Изменился ли правильный execution path?
2. Реально ли эта логика исполнялась?
3. Что именно было выполнено/пропущено?
4. Как изменился FPS/quality/result?
5. Есть ли безопасный SOURCE fallback?
6. Не является ли улучшение артефактом неверного измерения?

Это важнее количества PASS-скриптов.
