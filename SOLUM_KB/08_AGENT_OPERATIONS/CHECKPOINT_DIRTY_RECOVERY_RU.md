# Checkpoints, dirty tree и recovery

## Основная идея

Не пытаться получить красивый `git status` ценой потери работы.

Приоритет:

`NO DATA LOSS > PERFECT HISTORY`

## Checkpoint

Checkpoint нужен, когда доказанный ценный closure можно сохранить отдельно.

Перед commit:
- exact file list;
- explicit staging paths;
- staged == expected closure;
- unexpected files = 0.

Запрещены для смешанного repo:
- `git add .`;
- `git add -A`;
- большой случайный mixed commit.

## Shared / multi-owner file

Если один файл содержит несколько workstreams и hunks нельзя безопасно разделить,
не надо насильно создавать идеальную историю.

Лучше:
- сохранить atomic closure целиком;
или
- сохранить legacy state во внешнем recovery capsule.

## Legacy recovery capsule

Для старой смешанной dirty-ветки допустима стратегия:

```text
tracked dirty
    → binary-capable patch

untracked non-ignored
    → archive + manifest + SHA256

ignored valuable
    → не трогать
```

До cleanup capsule должен быть проверен.

Нужны:
- base HEAD;
- file manifests;
- hashes;
- restore instructions.

После доказанного preservation разрешён exact-list cleanup.

Нельзя использовать broad destructive cleanup, который может задеть ignored valuable data.

## Controlled baseline

Controlled baseline — это не обязательно исторически идеальный repo.

Это состояние, где:
- текущее важное состояние понятно;
- valuable legacy сохранён;
- неожиданный dirty отсутствует;
- агент может безопасно начать новую mission.

После достижения controlled baseline recovery заканчивается.
Не продолжать археологию ради археологии.
