# Разлом плиты при реальном контакте — первый runtime slice

Результат: `Download/SOLUM_MATTER/SOLUM_MATTER_RUNTIME_FRACTURE_20261107.mp4`.
10,5 секунды, три фрагмента по3,5с, без ускорения. Геометрия возникает при
контакте Jolt, не из подготовленного ассета и не по таймеру. Таймер стенда
запускает только ударник4kg/36Ns. Визуальная приёмка пользователя ещё не получена.

## Владельцы

- C++ `matter/SolumMatterFracture.h`: ограниченное выпуклое отсечение Voronoi,
  радиальные точки/нерегулярные точки/направленная метрика; площадь, масса,
  центры, опоры. В runtime generate вызывается только после энергетического gate.
- `physics/SolumJoltFractureSlab.h`: per-object state внутри существующего World;
  ContactListener сохраняет фиксированный запрос, после join Update создаются
  convex hulls и тела, затем заменяется SOURCE. До полного prepare SOURCE остаётся.
- Существующий `tools/physics_p2/solum_jolt_physics_jni.cpp` World владеет объектом;
  тот владеет своими Jolt bodies. Корректная очистка до разрушения PhysicsSystem.
- Java Spec/JNI — холодные данные и owner-checked refs, не второй физический solver.
  Старый `SolumFilamentDeformablePanel` теперь общий трёхбуферный consumer для
  native triangles листа, разлома и box; никакой Java-анимации осколков.
- `SolumFractureLabFixtureGroup` — рабочий SOURCE consumer native API; Source
  overlay на устройстве, НЕ новая APK/Project authoring интеграция.

Ограничение24части/32угла ячейки/8928render vertices;один fracture parent наWorld.
Настоящие замкнутые призмы с convex colliders и массами; не плоские спрайты.
Перед ударом одна целая плита (36vertices), partition/chunks отсутствуют.

## Реакция и пределы честности

Исходная закреплённая плита сначала участвует в обычном решении столкновения.
Затем часть измеренной потери полной KE и нормального импульса ударника,
после вычета authored threshold, идёт на центр-массовые импульсы освобождённых
частей. И энергия, и нормальный импульс ограничены входным остатком. Остальное
поглощают повреждение/опоры. Это консервативная ОТЛОЖЕННАЯ АППРОКСИМАЦИЯ,
не измеренный contact impulse, не точное решение напряжений/разрыва/всех моментов.
Нет случайного художественного разлёта и добавления энергии без бюджета.

Профили demo: хрупкий8mm/density2500; минеральный80mm/2400; волокнистый24mm/650.
Размер1,6×1,6м. Плотность/толщина/threshold/supports различаются: это не чистый
опыт с единственной изменяемой константой. Минеральный профиль≈492kg, части
после разлома могут удерживаться опорой/соседями; не выдавать это за летящие сколы.
Волокнистый профиль означает направленную геометрию разлома, НЕ полную механику
реальных древесных волокон. Оpaque diagnostic material не является настоящим
стеклом. Формы хрупкого рисунка — эвристическая процедурная аппроксимация.

Нет arbitrary mesh cutting, progressive cracks/fatigue, повторного дробления
фрагментов, stress-FEM, сохранения повреждённого мира, общего UI/MCP/palette
authoring. Fragment IDs пока внутренние, не полностью подключены к обычным
gameplay contact/entity событиям. Старый tiled soft-body остаётся regression
fixture; новый путь не заменил молча все прежние сцены. Native lib не staged вAPK.

## Проверки и воспроизведение

`build.py`:23старыхcore +697geometry assertions и relink существующего libJolt.a.
`check.py`:36fracture+24deformation+23water PASS; `check_lab.py`:35старых connected
checks и compile нового consumer. Есть слабый реальный контакт без разлома,
сильный контакт, масса/ориентированный render volume, падение, бюджеты release,
stale/cross-world refs, реальное исчерпание64body slots и rollback/SOURCE receipt.
Это не доказательство калиброванного реализма.

Три свежих captures `capture_240_fracture_{radial,granular,fibrous}_wide/` сохранены,
как и trace/PNG/log/receipts; native/source identities проверяются перед запуском.
`preview.py 240 _new --fracture --panel 0/1/2` — по одному serial запуску с45C,
850MiB RSS /768MiB reserve. `export_fracture.py` — trim/labels/concat, не motion.
Пик final wide capture≈331MB(decimal), начальная температура40–40,2C; gameFPS
не измерялся. Ни guard, ни качество для форсирования PASS не ослаблялись.

После запроса пользователя очистить место старые unlabelled промежуточные
записи физики удалены точечным `cleanup_generated.py`; свежие три capture,
последний металл, Water APK capture и готовые Download-видео сохранены.
Численные данные/кадры/receipts старых прогонов не удалены. Повторный монтаж
удалённого старого raw требует повторной записи, не считать missing raw регрессией.
