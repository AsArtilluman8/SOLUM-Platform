# SOLUM Agent Runtime and Package Hub

Status: strategic future design.

This document describes a long-term architecture direction. It is not a claim that these systems already exist.

SOLUM should eventually support AI-assisted game creation through an Agent Console and a package ecosystem for reusable mechanics, assets, materials, VFX, animations, UI kits, audio, and templates.

## Vision

Users should be able to connect a local or cloud agent that can help inspect a project, suggest changes, create mechanics, configure scenes, run tests, explain errors, and prepare packages under explicit permission rules.

The goal is not to give an agent unlimited shell access by default. The goal is a controlled, understandable, auditable workflow.

## VPS для разработки SOLUM — черновик обсуждения от 2026-12-10

Это внутренний пилот для владельца SOLUM, отдельно от продуктовой Agent Console и текущей миссии по APK. План, цены и меню ещё не утверждены; эта заметка ничего не запускает и не разрешает покупать сервер или аккаунты.

- **Начать без покупок.** Локально проверить очередь и восстановление: две независимые задачи, остановить первого тестового исполнителя посреди правки, передать второму исходный SHA, ветку/патч, результаты и точный следующий шаг. Не потерять чужие изменения и не отметить задачу готовой без проверки. Затем один настоящий запуск на уже доступном аккаунте. Только после этого обсуждать VPS на месяц; ориентир аренды — до 1 500 ₽/мес, допрасходы отдельно. 2–10 самостоятельных исполнителей — цель масштабирования, не стартовая закупка; сборки допускается ограничить одной очередью.
- **Автономность.** Диспетчер берёт готовые пакеты из Roadmap (зависимости, границы правок, критерии, тесты), выбирает свободного исполнителя в доступном бюджете, сохраняет работу при сбое, а при блокере продолжает независимые задачи. Ветка и рабочая копия отдельные; перед переносом проверить, что приватный baseline включает нужное актуальное состояние, а не только старый Git HEAD. Остановка, передача задачи и лимиты должны быть измеримы, а не зависеть от ответа модели. Владелец даёт фидбэк и меняет приоритеты по мере необходимости, а не выдаёт следующий пункт вручную.
- **Сессии и правила.** Новая самостоятельная задача — новая сессия; незаконченная — продолжение по компактному чекпоинту. Roadmap, права и критерии хранятся в проекте и у диспетчера. Автопамять Claude не использовать как источник постоянных правил и отдельно проверить её отключение у рабочих исполнителей. Freehand 0.1.4 ответил на тест в отдельной папке через вход ChatGPT, но это не доказательство интеграции с Hub или изоляции файлов. Проектировать адаптеры Freehand, Codex и Claude Code независимо; аккаунты не нужны в количестве сессий.
- **Доступ и безопасность.** Не переносить действующие токены, не хранить пароли в Telegram и не удалять `.claude.json` по расписанию. Проверка местной копии показала идентификаторы клиента, но не причину блокировки, IP или часовой пояс; версия о продавце остаётся гипотезой. Claude подключать только при поддерживаемом доступе: первый вход в штатный CLI подтверждает владелец, для программной интеграции — отдельный разрешённый API-доступ с контролем расходов. IP VPS сам по себе не доказывает допустимость доступа или отсутствие риска. Приватный Git — ограниченный доступ; ключ подписи APK вне рабочих агентов.
- **Ревью — условие принятия пакета.** Автор проверяет свой Git diff на каждой правке. Второй, независимый исполнитель читает diff и evidence без записи в ветку для важных изменений: рендер, производительность, загрузка, сохранения, авторизация и правила агентов. Проверяет, не подменён ли результат ослаблением тестов. Ревью не заменяет тест или визуальную приёмку и не блокирует работу над независимыми задачами. Владельцу — краткий итог, риск и кадр/видео, когда нужен визуальный вердикт.
- **Telegram и артефакты.** Приватное управление только для владельца; точное меню и сценарий общения ещё обсудить. Для пересылки частей архива до 1 999 МБ предусмотреть локальный Bot API: исходные имена, комплектность, целостность и запас диска на распаковку. Большие архивы — приватное хранилище по необходимости. APK скачивается по приватной ссылке с проверкой хеша и подписи; пользователь сам подтверждает установку.
- **Проверки.** VPS/CI — C++/Qt, сборки и проверка UI; эмулятор полезен для разрешений и ориентации, но не доказывает FPS и драйвер конкретного Mali. Прогноз нагрузки — отдельный [черновик метрик](../PERFORMANCE_BUDGETS.md#идея-прогноз-стоимости-сцены-без-запуска-apk); калибровка и важные изменения требуют физического телефона-раннера или сопоставимого устройства в Test Lab. Установка тестов на личный телефон не требуется по умолчанию.

Когда владелец вернётся к VPS: сначала согласовать сценарий «дал задачи вечером → утром есть результаты без ручного вмешательства», правила для спорных решений и бюджет; потом бесплатный тест восстановления. Результат этого пилота, а не срок обновления квоты, определяет, покупать ли сервер.

## Agent Console

The Agent Console may eventually allow users to connect:

- local models;
- cloud AI services;
- code agents;
- project-specific assistants;
- testing/build agents;
- package authoring agents.

Potential agent capabilities:

- read project structure;
- inspect scene and asset metadata;
- suggest patches;
- create mechanic packages;
- configure render/scene settings;
- run tests and builds;
- explain failures;
- generate documentation;
- create package manifests.

## Permission Levels

Agents should operate under explicit permissions:

| Level | Description |
|---|---|
| Read Only | Agent can inspect project files and explain state |
| Suggest Patch | Agent can propose changes, user applies manually |
| Edit Project | Agent can edit project files within project scope |
| Build/Test | Agent can run approved build/test commands |
| Package Author | Agent can create package manifests and test scenes |
| Advanced Dev | Explicit high-trust mode for experienced users |

Dangerous unrestricted shell access should not be the default UX.

## Package Types

Future package types may include:

- `assetpack`
- `materialpack`
- `vfxpack`
- `mechanicpack`
- `animationpack`
- `uipack`
- `audiopack`
- `scene-template`
- `agent-skill`

## Package Manifest

Each package should include a manifest with:

```json
{
  "name": "Example Package",
  "type": "mechanicpack",
  "version": "1.0.0",
  "author": "creator-name",
  "license": "MIT OR CC0 OR CC-BY-4.0",
  "permissions": ["read_scene", "add_components"],
  "dependencies": ["solum.scene", "solum.animation"],
  "entrypoints": [],
  "preview": [],
  "docs": []
}
```

The exact schema will evolve, but the platform should support:

- author;
- version;
- license;
- dependencies;
- permissions;
- preview assets;
- documentation;
- test scene;
- compatibility info.

## Mechanic Packages

Mechanic packages should make common systems reusable:

- third-person camera;
- inventory;
- dialogue;
- climbing;
- swimming;
- lock-on combat;
- quest system;
- save system;
- vehicle controller;
- AI behaviors;
- interaction prompts;
- item pickup;
- ability system.

Users should be able to install a mechanic package, assign it to scene objects, configure values, and inspect what the package changes.

## Agent + Package Workflow

Example future workflow:

1. User asks for a climbing mechanic.
2. Agent searches installed packages or remote Package Hub.
3. Agent explains package permissions.
4. User approves installation.
5. Agent adds package to project.
6. Agent creates a test scene.
7. Agent runs diagnostics/build.
8. User tunes values through UI/nodes/API.

## Safety Principles

- show what the agent wants to change;
- require permissions;
- keep project backups/checkpoints;
- log changes;
- expose package dependencies;
- distinguish generated code from user code;
- do not hide license requirements.

## Future Connection To Labs

Labs can produce packages:

- Material Lab -> `materialpack`
- VFX Lab -> `vfxpack`
- Animation Lab -> `animationpack`
- UI Lab -> `uipack`
- Agent Console -> `agent-skill`
- Scene Workspace -> `scene-template`

The engine/editor should consume those packages through common APIs.
