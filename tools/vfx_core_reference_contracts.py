"""Russian C3 reference contracts;not new engine API or runtime feature flags.

Contracts describe the semantic group's required scope. Current availability,
actual API/source locations and proof are joined from canonical C2 assessments.
"""
CONTRACTS={}
def add(names,inputs,outputs,units,time,params,api,example,notes):
    for name in names.split():
        if name in CONTRACTS:raise ValueError('DUPLICATE_DOC_CONTRACT:'+name)
        CONTRACTS[name]=dict(inputs_ru=inputs,outputs_ru=outputs,units_ru=units,time_ru=time,
            parameters_ru=params,ordinary_api=api.split() if api else[],example_id=example,notes_ru=notes)
PURE='Чистая операция над переданными значениями;сама не продвигает время.'
WORLD='Обычные recipe/stage:метры,Y вверх;импорт UE:сантиметры,Z вверх до явного адаптера. Пространство указывается в данных,не угадывается.'
TICK='Выполняется по принятому шагу компонента;dt и состояние даёт текущий владелец. Пауза/сброс не заменяются взятием остатка времени.'
NO_PROVIDER='Полного обычного провайдера этой группы пока нет. Низкоуровневые буферы/схемы не являются готовым пользовательским вызовом.'

add('math_arithmetic','Типизированные скаляры/векторы,операция.','Значение того же согласованного типа/ширины.',
 'Единицы следуют формуле:сложение требует совместимых величин,умножение/деление меняет размерность. Автоматической проверки размерности сейчас нет.',PURE,
 'float/int/bool/Position различаются;ширина1..4;int32 add/sub/mul — wrap32;int division усекается к нулю,0 и INT_MIN/-1 вызывают quarantine. Variadic fold сохраняет тип каждого промежуточного результата.',
 'setConstructionProgram','arithmetic','Native14 подключён к ordinary main;74числовых результата и9отказов проверены. Mixed Madd/Lerp,PositionMadd,Position3 с усечением float4 до xyz поддержаны;float2 не растягивается до Position3. Полная исходная библиотека/все типовые варианты ещё не приняты;см. текущий реестр.')
add('math_comparison','Два согласованных значения и вид сравнения.','bool либо выбранное значение.',
 'bool безразмерен;сравниваемые величины должны иметь совместимые единицы.',PURE,'CMP_GT/LT/LE/GE/EQ/NE;текущий общий профиль — скалярное условие.',
 'setConstructionProgram','comparison','Не считать скалярные сравнения доказательством всех векторных и nominal-type вариантов Niagara.')
add('math_logic','bool-условия и значения ветвей.','bool/типизированный условный результат.','Логические значения без физических единиц.',PURE,
 'SELECT и scalar bool Boolean::LogicAnd/Or/Not/Eq/NEq;векторный bool профиль не принят.',
 'setConstructionProgram','logic_direct','Именованные bool операции добавлены в C4 P1 для authored stage. Imported source-профиль и ordinary app compiler provider этим не закрыты.')
add('math_bits','int32-значения,маска или число сдвига.','Целочисленный битовый результат.','Биты/целые,не float и не физические величины.',PURE,
 'Integer::BitAnd/Or/Xor/Not/LShift/RShift:scalar int32;сдвиг0..31,иначе health fault без публикации;left wrap32/right signed.',
 '', 'bits','Authored named builtin операции добавлены C4 P1.25числовых случаев общего C++/Mali пути см.evidence/core_p1_math_review.json. Полный imported/обычный app путь не заявлен.')
add('math_matrices','Матрицы/строки,позиция или направление.','Матрица/преобразованный вектор/позиция.',WORLD,PURE,
 'Порядок строк/столбцов,точка vs направление,w-компонента,scale/no-scale.',
 'setConstructionProgram','pack4','Четыре float-канала не означают Matrix4x4 API. Imported owner rows существуют,но не входят целиком в authored allowlist.')
add('math_rotations orientation','Ориентация,направление/reference-up и при необходимости текущая камера.','Ориентация/базис для конкретного renderer.',
 'Углы обычного ядра — радианы;quaternion безразмерен. Source degrees/порядок quaternion/оси сохраняются до адаптера.',PURE,
 'Facing/alignment,reference-up,initial rotation,angular velocity,world/local basis.',
 'addModule setModule','pack4','Pack4 — только пример хранения. Реальные mesh-facing и sprite-facing владельцы указаны в карте;произвольного rotation API этот пример не обещает.')
add('math_powers','База/показатель либо аргумент экспоненты/логарифма.','Числовой результат.',
 'Размерность задаётся формулой;log/exp обычно требуют безразмерного аргумента.',PURE,'Текущий POW предварительно ограничивает базу снизу нулём;Exp/Log варианты не закрыты.',
 'setConstructionProgram','powers','Нельзя считать pow(max(base,0),exponent) эквивалентом любого исходного Power без проверки домена.')
add('math_ranges','Значение,границы и при remap исходный/целевой диапазоны.','Ограниченное/переназначенное значение.',
 'Границы согласуются с единицами входа;выходной диапазон имеет свои единицы.',PURE,'Min/max/clamp/remap,равные границы,порядок диапазона.',
 'setConstructionProgram','clamp','Min/Max/Clamp поддерживают согласованные числовые типы и scalar broadcast;Position допускается только по исходным правилам. Step:целое scalar или float1..4. Исходные remap/normalize функции проходят тот же C++/GPU путь;статус полной группы — в реестре. Обратные clamp-границы дают health fault;пропущенные обязательные caller-данные не заменяются нулём.')
add('math_roots','float-значение и выбранная операция.','Корень/обратное значение.',
 'sqrt меняет размерность;reciprocal даёт обратную размерность.',PURE,'SQRT/RSQRT/RCP;нулевой/отрицательный/нечисловой домен и fast-варианты проверяются отдельно.',
 'setConstructionProgram','roots','Есть native/GPU путь примитивов;совпадение всех source edge cases пока не подтверждено.')
add('math_rounding','Число и при остатке делитель.','Округлённое/дробное/остаточное значение.',
 'Тип/единица результата определяются операцией;int и float не смешиваются молча.',PURE,'Authored FLOOR и C4 P1 Numeric::Ceil/Trunc/Frac float1..4;Round/Fmod ещё не закрыты.',
 'setConstructionProgram','fraction','Остаток и дробная часть — разные операции,особенно для отрицательных чисел.')
add('math_trigonometry','Угол либо значение для обратной тригонометрии.','Тригонометрическое значение/угол.',
 'GLSL SIN/COS принимают радианы;исходные normalized-angle/degrees варианты требуют явного перевода.',PURE,'SIN/COS/ACOS доступны в узком профиле;tan/asin/atan/atan2 и source unit-варианты отдельно.',
 'setConstructionProgram','trigonometry','Не исправлять визуал произвольным коэффициентом угла:найти declared unit соответствующего входа.')
add('math_vectors','Скалярные компоненты/векторы/нормаль.','Компоненты,вектор либо скалярный результат.',WORLD,PURE,
 'Width1..4,COMPONENT/PACK/NORMALIZE;нормализация нулевого вектора требует отдельного контракта.',
 'setConstructionProgram','vectors','Dot/cross/length могут собираться примитивами,но все source-варианты ещё не приняты как готовые.')
add('interpolation','Начало/конец,коэффициент,тип интерполяции.','Интерполированное значение/ориентация.',
 't обычно безразмерен;значения сохраняют согласованные единицы.',PURE,'Линейная,nlerp,slerp и кратчайший quaternion путь различаются.',
 'setConstructionProgram','interpolation','Native14 linear Lerp смешанных числовых типов и двух Position проверен на GPU/ordinary main,коэффициент не ограничивается0..1;у float4 alpha для Position используются xyz. Это не приёмка всех nlerp/slerp/quaternion source-функций.')
add('geometric_math','Точки/направления/фигуры/радиусы в согласованном пространстве.','Расстояния,площади,объёмы,проекции,пересечения или predicate.',WORLD,PURE,
 'Вырожденные фигуры,параллельность,пограничные точки,тип источника.',
 'setConstructionProgram','typed_motion','Native surface/path math уже есть. Generic stage-пример показывает обновление позиции,не все геометрические функции.')
add('typed_parameters typed_conversion','Явный тип,ширина,имя/значение и схема входа.','Проверенные поля/упаковка/разбор/допустимое преобразование.',
 'float/int32/bool различаются;Position не должен молча становиться обычным vector3. Единицы задаются семантикой поля.',PURE,
 'Тип,ширина,initial/default,номинальная семантика,версия,отсутствующий вход.',
 'setConstructionProgram','pack4','PACK/COMPONENT и storage bitcast существуют. Bit reinterpretation не следует документировать как численное преобразование.')
add('execution_identity','Идентификатор компонента/эмиттера/частицы,поколение и frame/sequence.','Проверенная принадлежность/сопоставление записи.',
 'Целочисленные ID/теги;индекс массива не является постоянным ID.',TICK,'UniqueID,NiagaraID index/acquireTag,epoch,frame,spawn group.',
 '', 'int_storage','Native16 Util::ExecIndex доступен в явном FIXED_POPULATION_ACCEPTED_SEQUENCE_V1;это индекс выполнения,не постоянный particleID. Чтение из функции объявляет EXECUTION_STATE. Импортные GPU/recorded owner/ID остаются отдельными контрактами.')
add('graph_programming execution_targets','Версионный источник,типизированные поля/функции/стадии и объявленный профиль.','Подготовленная программа либо точный отказ.',
 'Stage profile:SOLUM_Y_UP_METRES_SECONDS. Описатель типа не проверяет размерность автоматически.',TICK,
 'SPAWN/INITIALIZE и UPDATE/EVENT/OUTPUT в текущем authored-профиле сводятся к двум kernels;fixed capacity;CPU/GPU admission отдельно.',
 'setConstructionProgram applyPreparedConstruction','typed_motion','Trusted native provider подключён к ordinary main в прототипе;установка/доставка APK отдельно не проверена. Native16 поддерживает функции с effects RANDOM_STREAM/EXECUTION_STATE;без декларации контекстных эффектов вызов отклоняется. Стадии сводятся к двум ядрам,не пяти произвольным dispatch.')

add('system_lifecycle emitter_lifecycle','Текущая система/эмиттер,активация,деактивация и источник состояния.','Новое состояние и разрешённые spawn/update/output.',
 'Время в секундах;state enum дискретен.',TICK,'Active/Inactive/clear/complete,restart,stop/drain,loop,owner revision.',
 'play stop retrigger','typed_motion','Остановить эмиссию не означает мгновенно удалить живущие частицы. Настоящие source state-ветви сверяются отдельно.')
add('particle_lifecycle','Age,lifetime,alive,первый update,политика loop/kill/deactivate.','Новый age/alive/normalized age.',
 'age/lifetime в секундах;normalized age — отношение,не clock.',TICK,'KILL/LOOP/DIE_ON_DEACTIVATE/CLAMP_WHEN_KILL в существующем helper;точная source версия обязательна.',
 'setLayerSpawnParameters','typed_motion','В C2найдены Java clock primitives и native storage/compaction. Typed-motion пример не выполняет полный particle scheduler.')
add('spawn_scheduling spawn_interpolation','Rate/burst/distance,dt,remainder,emitter age,RNG и текущий источник положения.','Число/время рождения и состояние накопителя.',
 'rate — частицы/сек;интервал и смещение рождения — секунды;distance — по объявленному spatial профилю.',TICK,
 'Burst/rate,probability,loop,remainder,group/capacity,InterpStartDt/IntervalDt.',
 'setLayerSpawnParameters addModule','typed_motion','Текущий native authored owner имеет фиксированную инициализированную ёмкость. Source positive-rate helper и coarse spawn transport не закрывают весь scheduler.')
add('spawn_shapes','Форма,центр/размеры,тип распределения,число рождений и RNG.','Исходные позиции/направления частиц.',WORLD,TICK,
 'POINT/LINE/BOX/SPHERE/SHELL/HEMISPHERE/CONE/RING/DISC;mesh/SDF hooks пока отклоняются обычным compiler.',
 'setLayerSpawnShape setLayerSpawnParameters','typed_motion','Есть bounded native particle preparation и legacy формы. Пример движения вершин не является тестом равномерности распределения.')
add('velocity forces integration','Позиция,скорость,ускорение/силы,dt и при необходимости масса/drag.','Обновлённое движение и состояние.',
 'Обычный профиль:m,m/s,m/s²,s. Сила требует отдельно заданной массы и физического соглашения.',TICK,
 'Initial/radial velocity,gravity,drag,attractor/vortex,порядок solve,аналитический или stateful режим.',
 'addModule setModule','typed_motion','В Presenter ещё есть Java stateful вычисления;native аналитические части и GPU arithmetic тоже существуют. Не считать эти профили автоматически эквивалентными.')
add('constraints position_constraints mass_inertia','Положение/скорость,геометрическое ограничение и при необходимости масса/плотность/история.','Ограниченное состояние либо вычисленные масса/инерция.',
 WORLD+' Масса/плотность/инерция имеют отдельно объявленные единицы,не выводятся из visual size автоматически.',TICK,
 'Plane/distance/pendulum,границы,масса/объём,поведение вырожденного случая.',
 'addModule setModule','typed_motion','Есть position offset/surface alignment и низкоуровневая математика. Полные source constraint/mass-модули пока не объявлены исполненными.')
add('state_machines events time_filters','Состояние,триггер,порог,текущее время/данные и правила перехода.','Переход/событие/накопленное или сглаженное значение.',
 'Время — секунды либо явно normalized domain;счётчики целые,порог зависит от вида события.',TICK,
 'Once/reset,слой-источник/получатель,child depth,overflow,порядок до/после update.',
 'configureEvent addModule','typed_motion','Существуют bounded events/once masks и history. В текущем stage-профиле EVENT выполняется внутри UPDATE каждый принятый шаг,не как произвольный внешний event dispatcher.')
add('runtime_time','Текущий owner,sequence,dt,pause/reset и выбранный clock domain.','Принятый шаг/возраст либо backpressure/отказ.',
 'Секунды;game,real,component age и material-local time — разные часы.',TICK,
 'Fixed/variable step,seek,warmup,reset epoch,accepted sequence,backpressure.',
 'play stop retrigger','typed_motion','Непринятый GPU шаг не должен исчезать или молча продвигать clock. Source WorldTime не подменяется накопленным renderer dt.')

add('actor_inputs coordinate_spaces','Явный текущий owner/pose/typed property и объявленное пространство.','Проверенное значение/преобразование либо unavailable.',WORLD,TICK,
 'World/entity/socket/parent/event,owner revision,scale/no-scale,source origin/tile,отсутствующий owner.',
 'setLayerSpace','typed_motion','Обычный stage — canonical LOCAL. Source UE и отдельный constructor Z-up/metres имеют разные адаптеры. Не применять преобразование осей/см→м дважды.')
add('camera_inputs camera_relative','Текущая камера/viewport,позиция/направления и source-facing параметры.','View-dependent basis/offset/query result.',
 'Позиции по объявленному пространству;FOV/углы явно;viewport/размеры в пикселях.',TICK,
 'Forward/up/roll,projection,viewport,alignment,pivot,camera offset/scale.',
 'addModule','typed_motion','Камера влияет на представление,но не переносит world origin частицы к экрану. Нет текущей view authority — отказ,не выдуманная камера.')
add('collision_queries collision_response physics_inputs landscape_inputs','Текущий scene-query provider,отрезок/форма/particle state и capability ID.','Hit/normal/материал/response либо недоступный результат.',WORLD,TICK,
 'Query mode,фильтр,kill/bounce/slide/stick,event,receiver capability.',
 'addModule configureEvent','typed_motion','Production Meadow provider — SHT1 heightfield,не все static/skeletal объекты. VFX world request не изменяет физику/здоровье самостоятельно.')
add('gbuffer_inputs occlusion_queries','Текущие scene textures/view,координаты запроса,frame/phase authority.','Depth/normal/material/visibility data в допустимом профиле.',
 'Depth приводится к согласованной линейной единице;screen UV и размер target не world position.',TICK,
 'View/frame,depth reconstruction,availability,выбор канала/запроса.',
 '', 'material_texture','Материальный scene-depth путь существует. Он не означает наличие всех GBuffer/occlusion DI в particle kernel;occlusion обычного пути пока GAP.')
add('surface_decals','Receiver hit/normal,полный footprint,материал,размер и lifetime.','Поверхностный эффект либо точный отказ.',WORLD,TICK,
 'Receiver-plane certification,normal/depth offset,blend/lifetime,receiver material contract.',
 'setLayerRenderer setLayerMaterial','material_surface','Есть constrained planar lit decal. Это не произвольная deferred volume projection;один удачный ray hit не доказывает плоскость под всем footprint.')
add('audio_input audio_output','Явный аудиопровайдер или запрос звуковому владельцу,frame/instance и тип данных.','Сэмплы/спектр либо lifecycle/параметры звукового экземпляра.',
 'Сэмплы/частоты/время задаёт провайдер;band index не произвольный world scalar.',TICK,
 'Buffer/spectrum size,sample rate,instance identity,play/stop/volume/pitch,availability.',
 '', 'typed_motion',NO_PROVIDER+' AUDIO_REQUEST_HOOK в обычном compiler отклоняется;environment audio отдельно не доказывает этот VFX путь.')
add('skeletal_sampling','Явный current skeletal snapshot,кости/skin/triangles и пространство.','Положение/ориентация/скорость на анимированной поверхности.',WORLD,TICK,
 'Bone/socket/triangle/vertex IDs,skin weights,current/previous frame,resource lifetime.',
 '', 'typed_motion',NO_PROVIDER+' Socket pose и статический mesh vertex stream не равны полной skeletal mesh DI.')
add('particle_export','Выбранные атрибуты/частицы,frame/owner и opt-in export policy.','Bounded batch внешнему получателю.',
 'Единицы и типы сохраняются у каждого поля;ID не индекс массива.',TICK,
 'Fields/layout,capacity,callback thread/lifetime,overflow/availability.',
 '', 'typed_motion',NO_PROVIDER+' Diagnostic GPU mirror не следует превращать в обязательное копирование всех частиц каждый frame.')
add('cross_particle_read cross_particle_spawn','Источник-эмиттер,ID/index с доказанным смыслом,поля и момент чтения/рождения.','Состояние другой частицы/наследуемые spawn данные.',WORLD,TICK,
 'Emitter identity,ID map,current/previous phase,spawn group,срок жизни читаемого буфера.',
 '', 'typed_motion',NO_PROVIDER+' CURRENT_PARTICLE_FIELD читает текущую частицу;layer child-event не равен source spawn-from-other-emitter.')

add('grid_fields neighbor_grid render_target_fields','Версионный resource provider,размерности/каналы,координаты,read/write стадия и история.','Выборка/запись поля либо список соседей.',
 'Cell/texel indices целые;world extent в declared units;значения каналов имеют собственные единицы.',TICK,
 '2D/3D/cube/array extents,format/precision,clear/previous,current stage hazards,atomic/overflow policy.',
 '', 'typed_motion',NO_PROVIDER+' Particle SSBO и scene depth texture — building blocks,не готовые grid/neighbor/render-target DI.')
add('typed_arrays counter','Типизированный общий ресурс,индекс/значение и политика записи/атомарности.','Элемент/длина/предыдущее значение/новое состояние.',
 'Индексы/размеры целые;единица элемента задаётся схемой.',TICK,
 'Element traits,capacity/Get/Set/Add/Pop/resize,atomic availability отдельно для типов.',
 '', 'int_storage',NO_PROVIDER+' int32-атрибут одной частицы и health counter не являются общим SimpleCounter или typed array DI.')
add('volume_cache simulation_cache','Сохранённый resource/cache,frame/time,identity/layout и схема выборки.','Восстановленное состояние/выборка с явными ограничениями.',
 'Время в секундах;пространство и voxel/particle units хранятся в ресурсе.',TICK,
 'Time interpolation,IDs,available fields,component transforms,3Dextent/voxel size для volume.',
 '', 'typed_motion','RecordedSource уже проигрывает finite particle tracks. Он не доказывает произвольный SimCacheReader;VolumeCache пока GAP,2Dflipbook его не заменяет.')
add('noise_fields','Координата/время,тип шума/поля,seed и resource provider.','Шум/векторное воздействие.',
 'Координата,spatial/temporal frequency и amplitude согласуются;source noise domains различаются.',TICK,
 'Noise dimension,permutation/seed,time,field transform/interpolation.',
 'addModule setModule','trigonometry','Native16 Numeric::Noise требует noise_profile=UE51_VECTOR_VM_NOISE:legacy VM1D/2D возвращают0,3D использует исходную Perlin-перестановку. Это не все GPU noise/curl/vector-field функции. SourceNoise1D camera и CoherentFlow — другие профили,не exact fluid solver.')
add('random','Seed/counters/particle invocation identity и вид распределения.','Случайные значения и обновлённый контекст последовательности.',
 'Seed/счётчики целые;выходной диапазон имеет единицы параметра.',TICK,
 'Deterministic/non-deterministic,CPU lane/GPU thread,порядок вызовов,распределение.',
 'addModule','int_storage','Native16 принимает8random/hash имён через существующий native stage provider. Для RNG нужен execution_profile=FIXED_POPULATION_ACCEPTED_SEQUENCE_V1;в функции effects=[RANDOM_STREAM]. Generic integer Rand inclusive,явный Rand Integer exclusive. Unseeded explicit floatN расходуетNвызовов,seeded vector — один. Пример stage source:_work/vfx_vertex_fixture_execution_bundle_01/source.json;он требует штатного source carrier,не rawJSON в setConstructionProgram. RANDOM_RANGE — другой профиль;это не универсальная UE tick/group/CPU parity.')
add('region_masks','Точка/shape/spawn group либо texture/mask и declared space.','Bool/weight маски.',
 'Mask/weight обычно безразмерны;геометрические размеры в declared spatial units.',PURE,
 'Inside/outside,boundary,feather,channel,shape transform,spawn group.',
 'setLayerResources addModule','material_texture','Текстурная маска,пространственный predicate и spawn-group mask — разные механизмы. Не считать ресурс MASK реализацией всех source region-функций.')

add('mesh_sampling mesh_reproduction','Проверенная геометрия/атрибуты/индексы и режим выборки/репродукции.','Положения/UV/нормали/цвет либо частицы поверхности.',WORLD,TICK,
 'Vertex/triangle ID,barycentric coordinates,распределение,current animation/space.',
 'setLayerResources setLayerSpawnShape','typed_motion','Static indexed mesh/native append есть. MESH_SURFACE и MESH_VOLUME_SDF spawn пока отклоняются обычным compiler;рисовать mesh не значит уметь его семплировать.')
add('mesh_selection mesh_flipbook','Набор mesh resources,выбор/индекс/кадр и transforms.','Выбранная геометрия и её renderer bindings.',WORLD,TICK,
 'Mesh index,sequence/frame,pivot/scale/rotation,resource identity/version.',
 'setLayerResources','typed_motion','Сейчас Layer хранит один meshResourceId. Mesh flipbook GAP;texture flipbook — другая возможность.')
add('vertex_animation pivot_painter','Mesh/metadata/texture/cache и declared animation channels.','Обновлённые вершины/ориентации/иерархические offsets.',WORLD,TICK,
 'UV/data encoding,pivot/hierarchy,frame/time,source coordinate convention,weights.',
 'setConstructionProgram','typed_motion','Native vertex output — готовый building block. Он не закрывает VAT/morph/PivotPainter metadata decode;PivotPainter обычного пути пока GAP.')
add('resource_meshes','Hash-гейтированный mesh payload,индексы/UV/normal/color/tangent и basis.','Подготовленный resource для существующего renderer.',WORLD,
 'Загрузка и проверка — cold path;обновление живой геометрии — отдельный контракт.',
 'Payload version2..5,число вершин/индексов,UV convention,source colors/tangents,byte hash.',
 'setLayerResources','typed_motion','Source authored tangents и derived fallback различаются. Не заявлять fallback как MikkTSpace/UE tangent parity.')
add('normal_frames','Геометрия,UV,source/derived normals/tangents и transform.','Согласованный tangent frame/normal.',
 'Нормаль/касательная безразмерны;позиции по пространству профиля.',TICK,
 'Handedness,mirrored seam,source tangent availability,nonuniform scale,degenerate UV.',
 'setLayerMaterial','material_surface','Есть native surface frame math и lit normal-map binding. Совпадение sampled normal в одном тесте не закрывает все geometry coordinate frames.')
add('beam_construction spline_sampling','Control points/start/end/path и текущий временной/пространственный профиль.','Путь/луч или выборка позиции/касательной/ориентации.',WORLD,TICK,
 'Width,tangent,segment/branch budget,interpolation,source endpoints,current owner.',
 'addModule setModule','typed_motion','Native PathGeometry существует. Составной beam/sweep не означает полную внешнюю spline DI.')
add('ribbon_construction render_ribbon','Живые позиции,полные RibbonID,link-order,ширина/цвет и текущий renderer.','Упорядоченные связные сегменты и native геометрия.',
 'Source ribbon helpers принимают см;переход в canonical метры выполняется в существующей обвязке. ID целые,link keys не заменяются array index.',TICK,
 'Group/order,minimum segment,curve tension,twist,width,alive policy.',
 'setLayerRenderer addModule','typed_motion','SourceRibbonBuffers уже вызывает native path/quad. Обычный linked tube и source ribbon — разные профили,не подмена следа вращающейся палкой.')
add('ribbon_geometry','Source path,профиль формы,ширина/twist и current view для tessellation.','Flat/multiplane/tube/custom ribbon geometry в принятом профиле.',
 'Source helper lengths — см;углы/UV отдельно;history принадлежит renderer instance.',TICK,
 'Shape/tessellation mode,maximum factor,screen error,view distance,source frame.',
 'setLayerRenderer addModule','typed_motion','Native flat quad/tessellation есть;current profile отклоняет needsSourceFrame. Все source shapes этим не закрыты.')
add('ribbon_uv','Длины/сегменты/edge ages,distribution mode,tiling/scale/offset.','Согласованные UV сегментов.',
 'UV безразмерные,tiling length в source см для native helper. UV могут выходить за0..1 по sampler policy.',TICK,
 'Uniform/length/tiling,leading/trailing smoothing,UV0/UV1 scope.',
 'setLayerRenderer','material_texture','Native helper имеет4mode,source wrapper принимает0..2. Соответствие выбранному source mode нужно проверить до расширения;не считать native enum автоматически достижимым.')
add('render_mesh render_sprite','Подготовленные частицы/геометрия,материал,атрибуты,space/current view.','Draw geometry существующего Filament renderer.',WORLD,TICK,
 'Renderer type,bounds,material inputs,alignment,visibility,capacity.',
 'setLayerRenderer setLayerMaterial','material_surface','Есть реальные indexed mesh/quad/native vertex routes. Варианты source renderer шире обычного профиля;красивый кадр не закрывает все режимы.')
add('sprite_alignment sprite_coverage','Source sprite state,current camera,basis/pivot/size/cutout параметры.','Ориентированный quad/coverage корректировка.',
 'World size — по профилю,pixel coverage в пикселях/экранном соглашении;UV безразмерные.',TICK,
 'Facing/alignment,velocity/custom axis,pivot,coverage/opacity/cutout channels.',
 'setLayerCoverage addModule','material_texture','Source sprite-facing math ещё на Java. CUTOUT_DIAMOND/AUTO не следует объявлять всеми Niagara cutout/bounding modes.')
add('render_attribute_binding renderer_info','Typed attributes/semantic slots и descriptor конкретного renderer/material.','Проверенная привязка или metadata query result.',
 'Единицы у каждого attribute;metadata dimensions/indices не world coordinates.',TICK,
 'POSITION/UV/COLOR/TANGENTS/CUSTOM slots,type/width,required inputs,atlas dimensions.',
 'setConstructionProgram setLayerMaterial','typed_motion','Native vertex port отвергает незаполненный material attribute. Состояние1..256полей:<=15 прямое vertex view,шире — компактный GPU gather выбранных float-каналов,без CPU particle copy;256полей и3порта проверены. Это не полный renderer-info callable API/не все binding-семейства.')
add('render_component component_identity render_source_mode','Явный тип компонента/renderer source mode,particle/emitter identity и property bindings.','Компонентное представление/reuse policy/выбор источника draw.',WORLD,TICK,
 'ComponentType,properties,reuse-by-ID,activation/source mode,lifetime.',
 '', 'typed_motion',NO_PROVIDER+' SCS imported ComponentTree — иерархия actor resources,не per-particle ComponentRenderer. Budget1 не доказывает source EMITTER mode.')
add('render_light light_photometry','Положение/цвет/интенсивность/радиус,source exposure и текущий световой профиль.','Настоящий Filament light в поддержанном профиле.',
 'World position — метры после адаптера. Фотометрическая калибровка текущего VFX масштаба не доказана;не обещать люмены/канделы по имени value.',TICK,
 'Point/profile,budget,falloff,intensity,color,exposure/translucency/volume interactions.',
 'setLayerRenderer','material_color','Presenter создаёт point light,но это не все source per-particle light controls. Проверять actual lighting отдельно от emissive/bloom.')
add('render_sorting render_visibility render_culling render_history','Текущие particles/IDs/view/bounds/previous state и выбранная render policy.','Draw order/visibility/bounds/history bindings либо консервативный вывод.',WORLD,TICK,
 'Depth/distance/custom sort,visibility tag,frustum/distance,bounds,previous transforms/motion vectors.',
 'setLayerEnabled moveLayer','typed_motion','Неизвестная невидимость не разрешает пропускать эффект. Source alpha sort,порядок RibbonID и motion-vector history — разные задачи;stage native route сейчас culling(false).')

add('material_surface material_selection material_parameters','Версионный material graph/resource,instance overrides,shader-required inputs и textures.','Проверенный material program/instance для действующего renderer.',
 'Рабочий цвет линейный,HDR emission может быть>1,opacity обычно0..1. Роли SRGB_COLOR/LINEAR_DATA задаются явно.',
 'Компиляция/ресурсы — cold;изменяемые данные публикуются перед соответствующим draw.',
 'Schema v1 unlit/v2 lit,blend/shading/depth tuple,scalar uniforms,textures/samplers,resource hashes.',
 'setLayerMaterial','material_surface','Готовый Filament material compiler существует. Полный материал требует texture/resource и всех producer bindings;один graph JSON не создаёт их автоматически.')
add('dynamic_material','Per-particle dynamic0 values и согласованный material input contract.','Shader-visible dynamic channels.',
 'Значения каналов имеют смысл материала;не обязательно цвет/opacity.',TICK,
 'DynamicParameter index/default,CUSTOM2,renderer support,type/width.',
 'addModule setLayerMaterial','material_dynamic','В authored-профиле dynamic0 допускается на sprite/flipbook/mesh. Default — не доказательство наличия producer;нельзя молча подменять динамику константой.')
add('texture_sampling resource_textures','Hash/тип/роль ресурса,UV,dimensions,precision и sampler.','Sampled data либо подготовленный texture resource.',
 'UV безразмерные и могут быть вне0..1;цвет SRGB декодируется,маска/normal/flow — LINEAR_DATA.',
 'Resource decode/upload — cold;выборка — на GPU по material/stage contract.',
 '2D/array/cube/volume/virtual type,wrap/filter/mips,alpha/channel semantics,byte hash.',
 'setLayerTexture setLayerResources','material_texture','Обычный authored binding использует SAMPLER_2D. Логический slot не доказывает загрузку PNG,других dimensional textures или source sampler parity.')
add('subuv','Atlas grid,index,phase/blend и per-particle material bindings.','Выбранные UV/кадры/интерполяция flipbook.',
 'Frame index/grid целые/вещественные по профилю;UV безразмерные;время — отдельно объявлено.',TICK,
 'Columns/rows,SubImageIndex,blend,static/animated/variant policy.',
 'setLayerMaterial setLayerTexture','material_texture','Texture atlas и mesh sequence различаются. Atlas binding допускается не на каждом renderer;проверить producer и shader input вместе.')
add('material_depth material_distortion','Текущие View/depth/scene-color данные,geometry depth и source material параметры.','Intersection fade либо distortion accumulation/resolve.',
 'Source depth в см после reconstruction;screen UV — не world position. Fade distance/bias согласуются.',TICK,
 'Depth reconstruction,mobile depth clamp,refraction mode/bias,current viewport/frame,pass lifetime.',
 '', 'material_texture','Imported lowerer уже поддерживает эти механизмы;обычный authored material frontdoor более узкий. Стандартный material_texture пример проверяет sampler,не наличие scene-depth/distortion provider.')
add('presentation_hdr color_transform','Линейный цвет/emission/opacity,lighting/view exposure и заявленная presentation policy.','Цвет/shader material и итоговая картинка в принятом профиле.',
 'Не смешивать SRGB bytes,линейный HDR и display RGB. Opacity и яркость эмиссии — разные величины.',TICK,
 'Exposure-relative unlit vs linear surface emission,blend,tone/bloom,scene lighting.',
 'setLayerMaterial','material_color','Emissive,реальный свет и bloom различаются. Здесь не обещано совпадение картинки Unreal по одним particle colors.')
add('curve_sampling resource_curves','Source curve/keys/LUT,индекс/домен и идентичность ресурса.','Выборка нужного канала.',
 'Вход — declared CurveIndex:это не всегда normalized age. Выход имеет единицу управляемого параметра.',PURE,
 'Channels,domain,interp/tangents,CPU/GPU lookup,empty alpha,atlas half-open grid,version/hash.',
 'setLayerCurve','curve_linear','Native24: ordinary C++ stage поддерживает NATIVE_CURVE и native_curves с неизменёнными LUT-отсчётами1–4каналов;minimum/inverse/intervals и source-hash/receiver проверяются до публикации. attach_native_curve_snapshots связывает текущий импортный receiver без пересэмплирования.31заданный результат прошёл обычныйGPUmain/2слоя/pause/pending/save-reopen/restore. Снимок неизменяемый:override требует новой canonical publication,не фоновой подмены. GPU-LUT профиль не заменяет CPU RichCurve,weighted tangents или material curve atlas;полная группа ещё не принята. Нет новых per-frame CPU/JNI/SSBO затрат.')
add('size','Параметры размеров/axis scales,particle age/velocity и source renderer profile.','Реальный размер геометрии/спрайта.',
 'Обычный spatial профиль — метры;source sprite size обычно хранится в source units до адаптера. Full width/half extent не взаимозаменяемы.',TICK,
 'Scalar/axis size,size ranges,over-life curve,coverage/velocity coupling.',
 'setLayerSizeSource setLayerSpawnParameters','typed_motion','Не крутить scale на глаз вместо исправления width/halfwidth или повторного source-to-world преобразования.')

add('runtime_assets','Canonical recipe/construction/stage source,revision,ресурсы и expected revision.','Сохранённый asset/immutable compiled recipe либо отказ без публикации.',
 'UTF8/байты/версии/хеши;единицы содержатся в профиле данных.',
 'Cold transaction;не выполняется в particle hot path.',
 'Source/derived cache,resource closure,revision,atomic write,shared undo/redo ownership.',
 'applyIfRevision exportDocument saveToFile loadFromFile undo redo','typed_motion','Использовать существующий AuthoringApi/DocumentCodec/DocumentFile. Новая история/второй источник истины не нужны.')
add('runtime_storage','Capacity,typed field layout,owning thread/native handles и declared resource profile.','Bounded storage/dispatch/release.',
 'Байты/stride/элементы;каждый lane имеет declared type,не любой float4.',TICK,
 'Max fields/capacity,buffer usage,health/readback/vertex-port profile,ownership/lifetime.',
 '', 'typed_motion','Imported GPU renderer mirror имеет readback;authored vertex port другой профиль. Нельзя распространять zero-copy claim одного пути на все VFX.')
add('runtime_diagnostics scalability','Requested/actual state,budget/profile,причина отказа и target conditions.','Causal receipt/counters либо принятый профиль качества.',
 'Counters/байты/время/температура имеют явные единицы;draw/triangles не FPS.',TICK,
 'OWNER/REASON_CODE/INPUT/EXPECTED/ACTUAL/ACTION,capacity/overflow,fallback/recovery,platform availability.',
 'status capabilitySummary','typed_motion','Build/счётчики/схема не доказывают runtime,скорость или AAA. Unsupported input отвергается,не превращается в невидимый упрощённый эффект.')
add('version_migration','Engine/script/schema/ABI версии,redirect/selected version и исходные хеши.','Точное выбранное представление либо несовместимость.',
 'GUID/версии/байты;не физические величины.',
 'Cold import/admission;версионные решения сохраняются с asset.',
 'Saved engine vs selected script version,redirect load flags,packet ABI,source-cache equality.',
 'loadDocument','typed_motion','Неизвестную версию нельзя молча считать5.1. Исторические данные и маршруты остаются provenance,не ещё одной активной очередью.')

# Semantic self-review:related storage/render groups do not have identical
# public contracts. Keep shared notes but narrow these field descriptions.
CONTRACTS['material_depth'].update(
    inputs_ru='Opacity,fade distance,текущая scene depth и depth рисуемой геометрии.',
    outputs_ru='Opacity после затухания пересечения с поверхностью.',
    parameters_ru='Линейная реконструкция depth,fade distance,source mobile65500 clamp,текущий View/frame;не refraction pass.')
CONTRACTS['material_distortion'].update(
    inputs_ru='Source normal/refraction,bias,текущие scene color/depth и View/viewport.',
    outputs_ru='Поле искажения и результат его отдельного accumulation/resolve прохода.',
    parameters_ru='Refraction mode,bias,current projection/viewport,scene-color/depth provider и lifetime прохода.')
CONTRACTS['counter'].update(
    inputs_ru='Общий счётчик,значение/изменение и declared atomic/thread policy.',
    outputs_ru='Текущее/предыдущее значение либо новый результат изменения.',
    parameters_ru='Integer kind,Get/Exchange/Add/increment/decrement,инициализация/reset,переполнение и атомарная доступность;не массив произвольных элементов.',
    notes_ru='Native23/ABI05:stage JSON resources содержит COUNTER,int1,scope SYSTEM/EMITTER,initial/default,capacity=maximum_capacity=1,semantics NATIVE/UE51_GPU,sync NONE. Resource::CounterGet()->int;CounterExchange(Execute,Value)->Previous;CounterAdd(Execute,Amount) и CounterIncrement/Decrement(Execute)->int2(Previous,Current),одна атомарная операция на оба результата. Стандартный C++/GPU factory автоматически делит SYSTEM-ресурс между слоями,EMITTER разделяет по владельцу. Проверены независимые чтения сохранённого значения/overflow через ordinary main. Это частичный GPU-профиль:legacy CPU GetNextValue и CPU↔GPU sync пока отклоняются,вся source-группа не VERIFIED.')
CONTRACTS['typed_arrays'].update(
    notes_ru='Native23/ABI05:resources ARRAY содержит kind/width,scope,capacity/maximum_capacity,initial как список типизированных элементов и explicit default. Поддержаны float1..4,int1,bool1,Position3 с position_frame. Resource::ArrayLength/LastIndex/IsValidIndex/Get;Get ограничивает индекс,пустой массив возвращает default. ArraySet(Skip,Index,Value),ArrayAdd(Skip,Value);int1 AtomicAdd/Min/Max(Skip,Index,Value)->int2(Previous,Current). В pinned UE51_GPU Curr у min/max=Previous+Value,в NATIVE=реальный min/max;профили не смешивать. NATIVE ArrayPop(Skip) плюс OperationValid(тот же SSA-результат) выполняет одно изменение. UE51_GPU Pop с неопределённым запасным слотом отклоняется,не выдаётся за исправленный source. Clear/Resize System/Emitter,CPU/sync и полная приёмка исходных8content-функций остаются открыты. Обычный main/GPU пакет70условий не равен закрытию всей группы.')
CONTRACTS['render_source_mode'].update(
    inputs_ru='Состояние эмиттера либо буфер частиц и явный mode источника renderer.',
    outputs_ru='Выбор emitter-level или per-particle источника draw данных.',
    parameters_ru='EMITTER/PARTICLES mode,число выводимых элементов и атрибуты/default bindings выбранного источника.',
    notes_ru='В обычном layer нет явной source-mode привязки. Это не ComponentRenderer и не создание actor:даже sprite/mesh renderer может различать emitter/particles источник. Budget1 сам по себе не доказывает совпадение режима.')
CONTRACTS['component_identity'].update(
    inputs_ru='ID/поколение частицы,существующие renderer-owned компоненты и reuse policy.',
    outputs_ru='Проверенное сопоставление/переиспользование/удаление компонента по identity.',
    parameters_ru='Particle ID/acquire tag,первый/последний frame,activation/reuse/lifetime;не SCS node GUID.')
CONTRACTS['render_history'].update(
    inputs_ru='Текущее и предыдущее состояние геометрии/атрибутов/transforms с их frame authority.',
    outputs_ru='Корректные previous bindings и при поддержке motion-vector output.',
    parameters_ru='Previous position/transform/attribute,инициализация/reset/разрыв истории;не RibbonID sort и не одна только tessellation history.')
CONTRACTS['resource_curves'].update(
    inputs_ru='Версионный curve asset/keys/LUT и его source/hash/channel/domain metadata.',
    outputs_ru='Проверенный curve resource/NativeLookup descriptor для отдельного sampler.',
    parameters_ru='Source hash,keys/LUT layout,channels,minimum/inverse/intervals,resource lifetime;sample index даётся вызывающим кодом.')
CONTRACTS['resource_textures'].update(
    inputs_ru='Image/payload bytes,hash,тип/размеры/точность,роль color/data и sampler intent.',
    outputs_ru='Проверенный resource descriptor и загруженная текстура соответствующего профиля.',
    parameters_ru='Format/precision/extent,color/alpha/channel semantics,hash,wrap/filter/mips и lifetime;это не сама sample операция.')
CONTRACTS['simulation_cache'].update(
    inputs_ru='Записи состояния/track metadata,time/frame,identity и component/emitter bindings.',
    outputs_ru='Восстановленное particle/component состояние или отдельная cache query.',
    parameters_ru='Доступные поля,stable IDs,frame times,transforms,activation/events,declared interpolation;не voxel volume.')
CONTRACTS['volume_cache'].update(
    inputs_ru='Временной3Dресурс/поля,voxel layout/extents,transform и time sample.',
    outputs_ru='Пространственно-временная выборка объёмных данных.',
    parameters_ru='Format/precision,voxel size,extent,channels,time/spatial interpolation,cache lifetime;не2Dатлас и не particle tracks.')
CONTRACTS['color_transform'].update(
    inputs_ru='Цветовые каналы/градиент/кривые,age/velocity или явный управляющий параметр.',
    outputs_ru='Изменённый RGBA/цветовой параметр до конечного display tone mapping.',
    parameters_ru='Color space,каналы,blend/HSV/over-life/velocity policy;opacity отличается от emission.',
    notes_ru='ColorSource и material-color graph уже существуют. Простое изменение RGB не требует всего View pipeline,но не доказывает все source color функции;финальный HDR/display путь отдельно.')

# One connected external-input seam,not eight independent feature promotions.
for key in ('actor_inputs','camera_inputs','typed_parameters','math_matrices','runtime_time','graph_programming','runtime_storage','runtime_assets'):
    CONTRACTS[key]['notes_ru']+=' Native21: FRAME_INPUT сохраняет старый ABI03 для float1..4/matrix;ABI04 добавляет scalarInt32,bool,Position с явными keys/units/origin. Int32 передаётся двумя точными конечными16bit половинами,неNaNpayload/округлённымfloat. Position-провайдер возвращает абсолютныеUEcm double;origin вычитается до float32. OwnerValues связывает текущую entity pose через существующий BirthProgram transform adapter;матрицы source row-vector,не сыраяFilament matrix. Положительный scale сохранён;nonzeroLWCorigin matrix пока явно отвергается,аPositionLWC проверен. Успешные чтения не создают массивы/строки;кадр немедленно копируется в существующую pendingtick очередь. Missing/invalid provider отвергается с causalreceipt,не заменяется0/identity. JNI проверил точные INT_MIN/MAX/payload,bool,64matrix компонента,две независимые Position snapshots,старыйABI03byteidentical. Ordinarymain GPU проверил7входов,2слоя,модульные siblings по общему входному snapshot,следующиймодуль по предыдущим outputs,13vertexканалов,паузу/pending/save-reopen/reactivation. Это общий seam,не полное actor/socket/camera/grid/audio/physics DI и не доказательство произвольного динамического провайдера при backpressure.'

for key in ('graph_programming','typed_parameters','render_attribute_binding','renderer_info'):
    CONTRACTS[key]['notes_ru']+=' Source module adapter использует реальный terminal ParameterMap путь,nearestwrite/selectedbranch/FName. Все outputs выбранного модуля читают один incoming snapshot;следующий модуль видит завершённые предыдущие записи. Эффектные random/index/frame multioutputs пока явно отвергаются,чтобы не выполнить один effect несколько раз. Список запрошенных outputs не означает всё поведение модуля. Для sourceUV материала flipUV:false обязателен по принятому imported-material контракту;иначеFilament переворачиваетV ещё раз.'

for key in ('graph_programming','typed_parameters','typed_conversion','math_matrices'):
    CONTRACTS[key]['notes_ru']+=' Native22:явный Position::ToSimulationVector читает уже относительную simulationPosition и возвращаетfloat3 без повторного origin/axis/unit преобразования. Толькоfloat3изPosition3 и обязательныйposition_frame;другие формы отвергаются. Source lowerer вставляет его только в существующий связанный default Position->Vector3 (UE5.1.1 HlslTranslator6570-6610/9537). Это не разрешение новых неявных Position связей редактора,не мировой point/directionalias,не общее ослабление арифметики. Три независимыхGPUmainслучая с большимdeclaredorigin и точныеshape-rejects проверены.160повторных sourceprofiles этого класса закрыты,но остальные defaults/матрицы/ветви не приняты автоматически.'

for key in ('graph_programming','actor_inputs','coordinate_spaces','math_matrices','math_rotations'):
    CONTRACTS[key]['notes_ru']+=' Source lane-demand:отсутствующий literal остаётсяcoldUNAVAILABLE,не0. Только доказанныеPACK/COMPONENTпроекции могут исключить нечитанную строку;liveunknown всёещё reject,random/execindexeffect профиль не оптимизируется. Например FastMatrixToQuaternion читает3x3,неRow3. Sentinel никогда не попадает вnativeSSA. Engine.Owner.SystemX/Y/ZAxis берутся из текущего sourceNoScaleTRS как unitaxes поNiagaraSystemInstance1985-1987;scale/translation/LWCoffset не применяются. Identity/rotated/nonuniform/LWC и providerбезorigin провереныJNI;матрица сLWCorigin по-прежнему отвергается даже послеaxisread. ОбычныйMali main проверил10frameinputs+2matrixlaneслучая+13каналов/2слоя и lifecycle. Не полная actor/rotation/library acceptance.'
