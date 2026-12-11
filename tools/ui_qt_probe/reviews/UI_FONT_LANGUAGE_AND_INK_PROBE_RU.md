# Проба шрифтов, языка и материала UI

2026-11-13. Отдельные HTML-прототипы по прямому запросу владельца.
Ни исходники движка, ни Qt/native UI не менялись; APK/build/install не запускались.

## Файлы в Download

- `solum_ui_font_language.html` — база v3 с новым расположением управления панелями,
  временным «Aa», пятью шрифтами и RU/EN.
- `solum_ui_silver_ink.html` — то же плюс отдельный эксперимент по `7324445407.jpg`.
  Тёмные тонированные поверхности, статические серебристые микровкрапления и границы-блики.
  Без яркой упаковки, крупных звёзд, анимации или fullscreen blur. Это CSS/SVG-представление,
  не материал Filament и не утверждённая визуальная система всего движка.
- v3, A, B и исходный HTML сохранены. Владелец счёл A/B слишком близкими; финальной темы нет.

## Панели и временный тест

Верхняя кнопка «Панели» удалена; строка документов использует доступную ширину.
В нижнем/боковом доке кнопка панели открывает список с checkbox, не переключателями-switch.
Скрытые панели возвращаются прежними handles/меню. «Aa» временно занимает место
неработавшей кнопки Redo в шапке; пункт Redo в меню остаётся, engine-функции не удалялись.
Это тестовый control, не постоянное требование к финальной шапке.

Шрифты: Onest, Inter, Roboto, IBM Plex Sans, Source Sans 3. Сравнение на одинаковом CSS-размере,
но их естественные пропорции/x-height отличаются. Onest уже был встроен; четыре остальных
получены через Google Fonts, кириллица + латиница, variable normal 400–600.
Файлы WOFF2 и лицензии OFL встроены в каждый HTML; при просмотре интернет не нужен.
Provenance/hashes/licenses: `_work/ui_font_language_probe/{font_sources.json,*_OFL.txt}`.
Сборщик generated payload: `embed_fonts.py` в той же папке; это не установка пакетов/ML.

RU/EN — disposable presentation adapter для этой fixture, не новый переводчик движка.
Не меняет graph IDs, значения или данные. Редактируемые пользовательские имена/строковые
значения не обязаны переводиться: например имя переменной в поле может остаться русским.
Фильтры node/assets понимают русские и английские названия демонстрационных элементов.
После перезагрузки настройки теста сбрасываются, в движок/диск они не записываются.

## Проверки и границы

Скрипт: `_work/ui_font_language_probe/check.py` (один browser, serial, HTTP(S) blocked).
Результаты: `_work/ui_font_language_probe/checks.json`, `_work/ui_silver_ink_probe/checks.json`.
Оба финальных файла: 45/45 bounded browser checks PASS каждый; кадры просмотрены основным агентом.
Проверяются фактическая загрузка custom fonts и разные метрики пяти семейств, оба языка,
отсутствие незапланированной кириллицы в статических видимых EN-подписях выбранного сценария,
сохранение значения при выборе языка/шрифта/повороте, checkbox hide/reopen, ширина вкладок,
поиск English asset/node, отсутствие пойманных JS errors и HTTP-загрузок.
Кадры ru_default/font_menu/english_inter/landscape_english находятся рядом с receipts.
Это не полный функциональный, IME, performance или native acceptance gate.
Ранее найденное расхождение pinch .35 / fit .08 не исправлялось в этом художественном scope.

## Дальше

ТЕКУЩИЙ ПОСЛЕДНИЙ ВАРИАНТ: `Download/solum_ui_ink_v2.html`.
Refined пользователь отверг: градиент слишком слабый и статусный значок не понравился.
Один read-only критик сравнил refined с ранним Silver Ink и reference photo, предложил
вернуть пигмент/темноту/локальный серебристый рефлекс и не делать очередную микропиктограмму.
Header mixing усилен с33% до57% category color, midpoint31%; переход после43%, без brown-for-all.
Корпус без большого светло-серого radial пятна, с направленной глубиной.
Состояние: «изм.»/«mod.» внутри числового поля, оттенок числа и рамки; сброс убирает сигнал.
Одна метка у вкладки документа; дубли title/save скрыты. Никакой анимации/конфетти.
Aa/five embedded fonts/RU-EN/panels/pin-wire semantics сохранены.
54 bounded browser checks PASS, `_work/ui_ink_v2_probe/`; главный агент и критик
самостоятельно просмотрели actual ru_default/category_palette. Критик видит более
выразительную материальность без явного регресса, но пользовательский verdict ещё pending.
Это последняя версия этого прохода; не начинать очередной цикл или native-перенос автоматически.

НОВЕЙШАЯ ВЕРСИЯ ПО ОТДЕЛЬНОМУ ЗАПРОСУ: `Download/solum_ui_graph_refined.html`.
Предыдущий gradient_nodes.html сохранён как предыдущий результат, не последняя рекомендация.
Референс кадра: `/storage/emulated/0/Pictures/Screenshot/Screenshot_20261113-212109.png`.
Переход шапки начинается после43%, основной цвет приглушён, endpoint нейтральный графит.
Жёсткий before-блик убран: вместо линии — мягкие широкие radial reflections у верхнего края.
Корпус сохраняет объёмный graphite falloff. Нет white flakes/звёзд/анимации.
Modified: заметный тёплый amber-язычок со срезом и прорезью, не карандаш/круг/ошибка/exclamation.
Для поля — passive contextual indicator + accessible label, существующий reset сохраняется;
header dirty использует родственный компактный силуэт, не новый Save owner.
Pins: меньше вложенных обводок, hollow/filled + формы типов, tooltip типа и connected-state.
Wires: неизменные endpoints/топология, 12px прямой участок перед/после Bezier, exec тяжелее data.
Не реализованы wire dragging/type conversion/router/runtime; существующие reroutes сохранены.
53 bounded checks PASS, включая reset -> hidden marker -> edit -> marker reappears;
`_work/ui_graph_refined_probe/` содержит receipts/кадры/palette proof.
Один независимый критик участвовал до патча и просмотрел итоговые реальные кадры;
явного регресса не увидел, читаемость маленького badge оставил пользователю на телефоне.
Гайды (исследование UX, не UE runtime parity):
https://dev.epicgames.com/documentation/en-us/unreal-engine/connecting-nodes-in-unreal-engine
https://www.nngroup.com/articles/indicators-validations-notifications/
Это всё ещё offline HTML prototype, не native UI; выбранный шрифт/язык и final theme pending.

Последующий проход по фидбэку: `Download/solum_ui_gradient_nodes.html`.
Декоративные white flakes и точечная сетка убраны; сохранены оттенки/краевой рефлекс.
Все категории нод используют существующий `--tr` (и пользовательский tint override),
Последняя схема после нового фидбэка: ШАПКА category tint → родственный дымчатый → графит;
общий коричневый midpoint отвергнут для синего/зелёного. `color-mix(in oklab, ...)`
выводит ступени из существующего `--tr` + нейтралей, `linear-gradient(in oklab, ...)`
интерполирует их. Блик локальный и слегка тонирован своим цветом; нет всерамочного glow.
Корпус — графит с широким слабым радиальным светом/диагональной глубиной, не плоский.
Предусмотрен fallback без современных CSS color functions (тот же hue + графит, без brown).
Источники техники, не доказательство вкуса:
https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Values/color_value/color-mix
https://developer.chrome.com/docs/modern-web-guidance/guides/visual-design/visual-effects
Пины: тёмные углублённые гнёзда с тонким матовым металлическим ободком;
подключённые заполнены контактом типа, свободные полые. Исходные формы exec/vector/object
и цвета типов сохранены. Это presentation существующих связей, не новый drag-connect runtime.
Modified field marker — pencil mask + tooltip, существующий reset не заменён.
Document dirty — нейтральный ромб вместо оранжевого кружка; состояния не смешивать.
Getter «Энергия» без отдельного тела целиком оформлен как шапка. Промежуточные варианты
«цветная рамка» и «цветной корпус» не выражали намерение пользователя и заменены.
Семантические цвета пинов,
геометрия, Aa/пять шрифтов/RU-EN сохранены. 50 bounded checks PASS;
receipt/кадры `_work/ui_gradient_nodes_probe/`. Визуальная приёмка нового файла pending.
`category_palette.png` — component-only proof всех пяти существующих категорий;
это не новый экран продукта. Пользовательская копия Download/SOLUM_UI_NODE_PALETTE.png.

Пользователь выбирает шрифт/язык и оценивает материал. Не считать запрос теста выбором
Inter/English или одобрением серебряной темы. Сначала обновить профиль по конкретному
фидбэку, затем согласовать следующий ограниченный пакет; не продолжать старую очередь молча.
