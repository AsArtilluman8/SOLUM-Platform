# Matter — текущий проход: цельный металлический лист

Первое видео пользователь отверг: недостаточно читаемая форма и неправдоподобное
поведение. Ни старые тесты, ни следующие проверки не заменяют visual verdict.

## Исправления механики

- В pinned Jolt 5.3 implementation `Optimize` выдаёт исходные индексы в новом
  порядке. Наш код раньше трактовал их наоборот (как ошибочно описано в header).
  Теперь строится обратная перестановка; constructor проверяет реальные vertex IDs
  каждого seam constraint. Старые fracture/plastic counters без этого ненадёжны.
- В разрывной сетке добавлена диагональная flexure, убрана лишняя cross-brace.
- Для цельного металла используется явный `separable=false`: общие вершины
  соседних треугольников, площадь-взвешенные массы, никаких zero-length welds.
- Solver bending compliance, curvature/yield и bending dissipation используют
  один barycentric dual-width/edge-length weight. Есть signed-angle wrapping.
- Добавлено изменение rest lengths membrane edges при пластическом растяжении/
  сжатии. Это дискретная bar/shell approximation, не полный plane-stress FEM.
- Panel recipe v3 хранит separable; v2 читается с прежним separable=true.
  Старый JNI create symbol оставлен; новый V2 принимает явный topology mode.

Основа геометрической discretization: [Discrete Shells, Grinspun et al.](https://www.cs.columbia.edu/cg/pdfs/10_ds.pdf).
Это не заявление о полном воспроизведении метода статьи или FEM convergence.

## Числа и показ

Для металлического demo: 1.6×1.6m, 1mm, density2700, E70GPa, Poisson.33,
yield strain.0006, fixed perimeter, grid12×12. Это явные representative значения,
не сертифицированный конкретный сплав. Ударник4kg, .5Ns затем36Ns.
В isolated native control слабый peak≈29.95mm, residual≈1.04mm;
сильный peak≈336.16mm, residual≈185.33mm. Сильный не ломает цельную сетку.
Не переносить эти числа на любую геометрию/толщину/скорость без проверки.

C++ выдаёт XYZ и tangent quaternion. Нормали цельной поверхности вычисляются из
реальных треугольников после physics join, с переиспользованием одного cold-sized
массива; render-reader только читает cache под body lock. Filament получает
обычный lit material/тени, не нарисованную normal map. Металл показан с матовым
диэлектрическим покрытием, чтобы не скрывать вмятину тёмным зеркальным отражением.
IsolatePanel убирает лишние образцы ТОЛЬКО из Scene; тела/силы не меняются.

Проверки текущего native пути:23 core +24 deformation +23 water regression PASS.
Connected P3/authoring:35 PASS. Source overlay, НЕ новый APK. Основные receipts
в прежнем `_work/matter_deformation_20261107/`. Текущая камера/показ:
`capture_720_metal_raking/`; экспорт `tools/matter_deformation/export_metal.py`.
Raw state traces раннего тёмного metal capture и финального показа побайтно
совпадают: свет/нормали/покрытие не меняли движение. Сильный uniform SH fill скрывал
контраст; финальный стенд уменьшает его до1000 при прежнем скользящем key light.
Единичный LAB_EXIT_-9 оказался uncaught assertion из-за нового715KiB lit package
при прежнем512KiB budget, не memory diagnosis. Budget теперь bounded1MiB;
outer harness ловит Throwable и печатает spawn.reason, не теряет причину.

## Что пока НЕ доказано

Сходимость при изменении сетки/шага, эталонный force-deflection curve реального
сплава, физически достоверное хрупкое разрушение, все деформируемые модели,
накопление повреждений в game-save. `plastic_work` stats — bending dissipation,
не полный энергетический баланс membrane+contact. Для continuous topology
legacy bending_strain diagnostic пока не включает все hinges; не трактовать0
как отсутствие напряжений. Рабочие функциональные проверки не равны реализму.
Сначала пользовательская оценка нового металла, затем измеренный reference/
convergence и отдельные elastic/brittle задачи. UI/VFX/decals/audio не начинались.

---

# Исторический первый стенд — пользователь НЕ принял

Это первый ограниченный инженерный стенд,не универсальный FEM/разрушение любых
импортированных моделей. Видео:Download/SOLUM_MATTER/SOLUM_MATTER_DEFORMATION_20261107.mp4.
12сек,720кадров,960x540;движение вычисляют production C++/Jolt owners,не анимация.
Видео записано с обновлёнными source-классами через overlay;новый APK с деформацией
пока НЕ собран/не установлен. Прежние APK не изменены.

## Владельцы

- `SolumMatterDeformation.h`:переносимые SI-параметры и правила изменения rest angle,
  диссипации пластической энергии,начала/распространения трещины.
- `SolumJoltDeformablePanel.h`:уникальный per-body settings object,геометрия и
  перевод правил в публичные edge/dihedral constraints закреплённого Jolt5.3.
- Существующий native `World`:один fixed step,Jolt collisions/XPBD,затем joined
  post-step update материала. Не новый solver/PhysicsManager и не форк Jolt.
- `SolumJoltPhysicsBackend`:тонкие холодные JNI create/config/launch и bounded
  caller-owned direct vertex buffers. Нет Java-формул деформации.
- `SolumFilamentDeformablePanel`:только показ native world triangles,три reusable
  буфера с callbacks/Executor;in-flight buffer не перезаписывается. Нет per-frame
  arrays/лямбд в этом upload path. Старые SceneBridge snapshot allocations остаются.
- Существующий P3/runtime:владение телами/ресурсами,атомарная смена сценария,
  одна новая кнопка. Большой UI/VFX redesign не начинался.

## Модель и единицы

Сохраняемый профиль содержит8значений:плотность kg/m3,Young E Pa,Poisson,
толщина m,yield strain,fracture strain,plastic rate 1/s,K_IC Pa*sqrt(m).
Сгибательная жёсткость D=E*t^3/[12*(1-v^2)]. Стенка разбита на плитки с собственными
вершинами;плитки соединены weld и bend constraints. Поэтому после разрыва шва
render triangles не растягиваются через разрыв. Оптимизационные remap индексы Jolt
учтены;settings уникален для каждого тела и меняется только после join Update.

Три набора — явно авторские демонстрационные значения,НЕ сертифицированные
свойства резины/алюминия/стекла. Начальные8Matter density/contact presets не стали
автоматически полноценной таблицей упругости/разрушения. Связывание нового набора
механических параметров с общей палитрой/произвольными props — следующий scope.

Solver projection gap не выдаётся за физическую tensile strain. Здесь используется
измеренный угол изгиба/толщина/шаг;разрыв при tensile loading ещё не квалифицирован.
Для crack-tip propagation используется coarse LEFM-inspired K=E*strain*sqrt(pi*h),
Y=1 и crack length в один шаг сетки. Это подрешёточная аппроксимация,не решение
поля напряжений FEM;сходимость по разрешению не доказана.
Источники:прикреплённый Jolt5.3 source0373ec0dd762e4bc2f6acdb08371ee84fa23c6db,
[Jolt soft settings](https://jrouwe.github.io/JoltPhysicsDocs/5.3.0/class_soft_body_shared_settings.html),
[Stanford fracture mechanics](https://web.stanford.edu/class/me111/handouts/lecture_16.pdf).

## Контрольный опыт

Геометрия и опоры одинаковые. Ударники4kg получают одинаковые для всех образцов
импульсы по Z:.5N*s наtick30,36N*s наtick270 при60Hz. Это явный reset/launch
экспериментального ударника,не изменение координат листа по таймеру.
Гравитация/контакт и обратное действие рассчитываются Jolt. Панели закреплены по
периметру;рамки/ноги показаны static boxes. Reset восстанавливает исходный опыт.

Основной real-device контроль:упругий max≈14.5cm иостаток≈4.3mm;пластичный остаток
≈44.7mm;слабый хрупкий цел,сильный50broken seams и14tiles отсоединены от опор.
В Scene capture числа немного отличаются из-за присутствия физических рамок;
это записано вtrace.csv,не скрыто визуальной подгонкой. Все720кадров загружены,
2163panel uploads,0stale slots. Native trajectories/mesh,не красивые counters,
использованы совместно;user visual verdict ещё не получен.

## Инструменты / доказательства

`build.py` —17pureC++ controls и маленький JNI relink с прежним libJolt.a,
без пересборки renderer/Jolt core.
`check.py` —20actual deformation controls +23water regression в одном serial batch.
`check_lab.py` —35controls всех5P3сценариев:create,capture,recreate,run.
`python tools/matter_buoyancy/preview.py 60 _suffix --deformation` —bounded smoke.
`python tools/matter_buoyancy/preview.py 720 _suffix --deformation` —12s через Reel.
Оба используюттеже production owners;это НЕ APK-level acceptance.

Evidence:_work/matter_deformation_20261107/{build_receipt.json,core.log,
device_receipt.json,deformation/trajectories.csv,water_regression/,
lab_receipt.json,capture_720_full/{receipt.json,run.log,trace.csv,frame_*.png,reel.mp4}}.
Пик full capture322179072bytes;начальная/последняя измеренная batterytemperature37C.
Это не FPS benchmark и не доказательство скорости на большом игровом мире.

## Границы и остаток

Нет произвольного volumetric mesh fracture,self-collision fragments qualification,
natural crack remeshing,cloth/hair,анимации/рагдолла персонажа и уже подключённого
общемирового gameplay character. Сетка6x6крупная;разрушение имеет её гранулярность.
SLP3 сохраняет ПАРАМЕТРЫ опыта/панелей и читаетSLP1/2;panel recipe2 хранит8параметров.
Как и прочая P3 preview simulation,это не game-save текущих осколков,скоростей,
plastic rest angles. После reopen опыт начинается заново,не обещать persistence
повреждённого игрового мира. UI/MCP авторинг/доступный palette editor ещё не сделаны.

Новый native binary пока изолирован в_work;не заменять проверенный Water artifact
без staging/build plan. APK — отдельный следующий шаг при наличии места.
Запрошено разрешение удалить ТОЛЬКО старый CPP20261106 APK287MiB;без ответа не удалять.
Никакие auth/источники/старыеAPK не очищались. Новая миссия/точный NEXT — в существующем
Matter checkpoint,а не в root VFX mission. Не повторять завершённые прогоны без изменения
соответствующей зависимости.
