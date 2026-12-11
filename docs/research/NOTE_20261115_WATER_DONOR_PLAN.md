# Вода: подготовка следующей задачи, не реализованный AAA renderer

## Scope и существующие владельцы

Сначала закончить COMMON_EDITOR_UI_ROUTE_FIX. После него — изолированный PROBE воды,
не незаметное расширение текущей сборки UI. Vulkan основной backend Filament; OpenGL
штатный резерв. Изучение OpenGL-донора не разрешает менять renderer/backend.

- `docs/research/REPOSITORY_REFERENCE_CATALOG.md`, раздел11: исходный список доноров.
- `docs/SOLUM_PLATFORM_PRINCIPLES.md`,805–835: вода реагирует рябью/следом/брызгами,
  не сухой пылью; материал имеет отдельную роль, не общий огромный shader.
- Download/SOLUM_MASTER_SPEC1.zip → DOMAIN_CONTRACTS: surface/volume/depth/flow query
  независим от shader. Наличие синего polygon не подтверждает воду/плавание.
- `runtime/water/SolumWaterSurfaceProfile`, `SolumWaveWaterBody`, `SolumWaterRuntime`
  уже существуют в Java. Их нельзя дублировать новым несогласованным semantic owner.
  Native wave/query owner вводить с постепенным переключением и parity старого контракта.
- Matter/Jolt buoyancy уже существует. WATER_README_RU.txt в Download/SOLUM_MATTER
  фиксирует прежние реальные проверки и ограничения. `solum_physics_water_v1.mat`
  — unlit диагностический marker, НЕ AAA water. Coliseum содержит сухую чашу LAB_WATER.

## Сверенные первичные источники,2026-11-15

1. [ARM Ocean FFT](https://arm-software.github.io/opengl-es-sdk-for-android/ocean_f_f_t.html):
   спектральные волны и GPU FFT для ES3.1, с опциональными расширениями. REFERENCE_ONLY:
   не переносить GL context/tessellation/демо целиком, не выдавать старые Mali-замеры за
   результат нашего телефона. Покрывает движение поверхности, не всю воду/физику/берег.
2. [GLFFT](https://github.com/Themaister/GLFFT): MIT, C++/OpenGL. REFERENCE_ONLY до доказанного
   compute boundary Filament и pin/transitive audit. Не прямая Vulkan-зависимость SOLUM.
3. [WaterSurfaceRendering](https://github.com/kentril0/WaterSurfaceRendering): MIT, C++/Vulkan.
   README указывает CPU FFT с AVX/OpenMP — это НЕ готовый ARM/mobile compute renderer.
   Старое описание в каталоге слишком широкое; не копировать desktop backend/AVX.
4. Принятый локальный Filament: `samples/materials/sandboxLitThinRefractionSsr.mat`,
   public Material/View refraction API. Кандидат ADAPTER/SMALL_SLICE: существующая PBR,
   IOR/absorption/refraction инфраструктура, не новый renderer. Source наличие не есть
   доказательство визуала или совместимости конкретного material package.

Новый donor code/ресурсы ещё НЕ скопированы и dependency НЕ установлена. Перед копированием:
точный commit/hash, лицензии текстур отдельно от кода, NOTICE и транзитивные зависимости.

## Предлагаемая последовательность после UI

1. Зафиксировать один lake/basin fixture, SOURCE/TEST одинаковые камера/свет/качество;
   выбрать проверяемый реалистичный водный референс. Затем read-only review плана/нагрузки
   субагентом. После двух aborted запусков read-only review состоялся (forknone,
   water_review). Его результаты ниже; реализации/build/download со стороны агента не было.
2. Донорский material/normal/foam ресурс с доказанной лицензией → адаптер существующего
   Filament. Не рисовать произвольный голубой marker и называть его улучшением.
3. Один wave/query контракт для CPU-физики и GPU-визуала, согласованные units/time/seed,
   bounded mesh/texture память, без readback/GPU wait/JNI на каждую вершину/частицу.
4. Reflections/refraction/IBL через текущих владельцев. Не обновлять6 faces куба каждый
   кадр и не добавлять вторую полноценную сцену без измерения. Dynamic IBL — отдельный
   измеряемый boundary, не синоним движущейся normal map. SOURCE fallback явный.
5. Волны/поглощение/блики/берег/пена, пробный Vulkan кадр+короткое видео, затем замеры
   CPU/GPU/RSS/frame pacing/температуры с одинаковой сценой. Качество принимает пользователь.
6. Только принятый PROBE переводить в ENGINEERING, подключать чашу/сохранение/controls,
   затем APK. Ocean/river/puddle расширять профилями/геометрией/flow того же water owner,
   не четырьмя независимыми системами. Полную fluid simulation не планировать.

## Не подтверждено

Нет ещё выбранного финального donor material/texture pack, target perf/AAA verdict,
water-native parity или готового океана/реки/лужи. Не обещать универсальную воду по этому плану.

## Уточнение владельца и передача следующему агенту

Пользователь не принимает Unity/Godot как визуальный AAA-ориентир. Из них НИЧЕГО не перенесено.
Основной дальнейший поиск: Epic UE Water/Single Layer Water и первичные AAA production talks.
Не выбирать библиотеку по громкому имени и не называть наличие waves красивой готовой водой.

- [UE Single Layer Water](https://dev.epicgames.com/documentation/en-us/unreal-engine/single-layer-water-shading-model-in-unreal-engine):
  точную версию при чтении фиксировать; страница latest НЕ authority для UE5.1 автоматически.
- [Hugh Malan / Guerrilla, Rendering Water in Horizon Forbidden West, SIGGRAPH2022](https://advances.realtimerendering.com/s2022/SIGGRAPH2022-Advances-Water-Malan.pdf).
  PDF уже локально: `_work/water_research_20261115/Horizon_Water_Malan_2022.pdf`,3791958bytes,
  SHA256`aba12c12f68f85db93c5a8fa84e3ec5c0a0e92c84d5df3b92d20e708213fb915`.
  Ещё НЕ прочитан: web PDF timeout, локально pdftotext/pypdf/fitz не найдены. Повторно не
  скачивать. Технический доклад — reference, не лицензия на отсутствующий production-код.

## Результат независимого read-only review

1. `tools/physics_p2/solum_jolt_physics_jni.cpp:169–178`: Jolt использует GLOBAL flat plane,
   normal вверх, flow0 для opted-in bodies. Это НЕ тот же контракт, что bounded Java waves/swim.
   Перенос формулы сам по себе не подключает её к fixed-step физике. Проверить сухие тела
   вне чаши и переход берега, не подменять физику заранее записанным движением.
2. Activity water presentation использует4 morph weights — уже дешёвый механизм, не
   JNI на каждую вершину. Не переписывать без измеренного ограничения. Между вершинами
   реальная треугольная поверхность может отличаться от аналитики: определить tolerance.
3. FilamentRenderController документирует SSR как gameplay-unsafe на Mali до доказательства.
   Не включать SSR по умолчанию ради слова AAA. IBL baseline и optional reflection PROBE
   должны иметь реальные backend/resource identity и fallback. Фактический Filament pin
   брать из принятого APK/build receipt; default строка Gradle не доказывает packaged version.
4. Общий simulation epoch вместо float абсолютных nanoseconds; проверить long run/resume,
   согласование времени визуала и physics. Данные высоты/нормали/глубины/flow имеют одного owner.
5. WaterRuntime.register сначала заменяет duplicate, потом отклоняет; overlap выбирает первого.
   Отдельные подтверждённые риски перед multi-body, не исправлены этим UI-проходом.
6. Полная память: форматы+mips+mesh/morph+RT+transient peak, не вес PNG; реальные timing,
   frame pacing/thermal SOURCE/TEST parity. Берег не пересчитывать обходом мира каждый кадр.

Первый рекомендуемый PROBE: конечное озеро/чаша с дном, берегом, плавающим телом и выходом
на сушу, donor-backed material/resources, затем Vulkan кадр/видео и замеры. Не начинать
с бесконечного FFT-океана или полной жидкости. После одобрения — production и остальные профили.
Текущий пользовательский приоритет: исправить Qt UI и APK; воду в этом проходе НЕ реализовывать.
