"""C1 reviewed functional grouping rules. Not an implementation or parity claim.

Groups are semantic capabilities with retained operations/parameter variants,
not proof that similarly named scripts are equivalent. Root types and actual
redirect chains,not names,decide content identity. Missing mapping fails closed.
"""
import collections,hashlib,json,re,shutil
from pathlib import Path
from vfx_core_readiness import LAB,RUNTIME,read,need

# This is a catalogue taxonomy,not another runtime feature registry/manager.
# Per-member source requirements remain in the existing immutable inventories.
DEFINITIONS={
 'system_lifecycle':'Активация,остановка,повторение и состояния всей системы эффектов',
 'emitter_lifecycle':'Жизненный цикл эмиттера и управление его состоянием',
 'particle_lifecycle':'Инициализация,возраст,время жизни и удаление частиц',
 'spawn_scheduling':'Рождение частиц:burst,rate,по кадрам и пройденному расстоянию',
 'spawn_shapes':'Размещение и распределения в геометрических областях',
 'spawn_interpolation':'Интерполяция рождения между шагами симуляции',
 'velocity':'Начальная скорость,наследование и изменение скорости',
 'forces':'Силы,ускорение,сопротивление,притяжение и вихревое воздействие',
 'integration':'Порядок интегрирования сил,скорости и вращения',
 'constraints':'Связи и ограничения движения,включая расстояние и маятник',
 'collision_queries':'Запросы столкновений и поверхностей через внешний мир',
 'collision_response':'Реакция частиц на столкновения и состояние покоя',
 'cross_particle_read':'Чтение состояния других частиц и эмиттеров',
 'cross_particle_spawn':'Рождение частиц на основе состояния другого эмиттера',
 'events':'Порождение и обработка событий столкновения,положения и смерти',
 'beam_construction':'Составные лучи:начало/конец,траектория и ширина',
 'ribbon_construction':'Построение связного следа,его идентичность,порядок и ширина',
 'scalability':'Управление доступностью и бюджетом эффектов по условиям платформы/сцены',
 'audio_input':'Входные аудиоданные для визуально-звуковых реакций',
 'audio_output':'Порождение звука и управление его параметрами из эффекта',
 'particle_export':'Явный экспорт данных частиц внешнему получателю',
 'region_masks':'Маски принадлежности геометрическим областям',
 'geometric_math':'Геометрические вычисления:проекции,пересечения,площади,объёмы и расстояния',
 'mesh_sampling':'Доступ к данным статического меша,его поверхности,индексам и атрибутам',
 'skeletal_sampling':'Данные анимированного меша,костей,сокетов и деформированной поверхности',
 'mesh_reproduction':'Составное воспроизведение поверхности меша частицами/спрайтами',
 'vertex_animation':'Применение данных вершинной/морф-анимации к эффекту',
 'orientation':'Ориентация мешей/спрайтов,угловая скорость и наведение',
 'camera_relative':'Поведение частиц относительно камеры,её масштаба и проекции',
 'color_transform':'Цвет,его масштабирование,цветовые преобразования и связи со скоростью',
 'mass_inertia':'Масса,размеры,объём,вращательная инерция и их взаимные изменения',
 'dynamic_material':'Передача динамических параметров частиц в материал',
 'position_constraints':'Изменение положения,ограничение плоскостью и наследование перемещения',
 'render_attribute_binding':'Связь атрибутов частиц с входами выбранного renderer',
 'render_source_mode':'Источник представления:отдельные частицы либо состояние эмиттера',
 'size':'Размеры мешей/спрайтов и их изменение по скорости/условиям',
 'spline_sampling':'Положения,касательные и ориентации на кривых/сплайнах',
 'state_machines':'Переходы состояний во времени и однократные действия',
 'subuv':'Выбор и интерполяция кадров атласа/flipbook',
 'texture_sampling':'Выборка текстур2D/array/cube/3D и их размеров',
 'time_filters':'Счётчики,накопление,временная интерполяция и история значений',
 'coordinate_spaces':'Позиции/направления,локальное/мировое пространство,LWC и единицы',
 'typed_parameters':'Типизированные значения,структуры,перечисления и параметры',
 'typed_conversion':'Явные преобразования,упаковка и разбор типов',
 'execution_identity':'Индексы исполнения,ID частиц,spawn group и сопоставление идентичности',
 'typed_arrays':'Типизированные массивы:чтение,запись,размеры и разрешённые атомарные операции',
 'counter':'Счётчики и согласованное изменение целочисленных значений',
 'curve_sampling':'Выборка скалярных,векторных и цветовых кривых',
 'random':'Случайные распределения,seed,типы и воспроизводимость',
 'noise_fields':'Шумовые/векторные поля и их пространственная выборка',
 'math_arithmetic':'Типизированная арифметика,включая составные арифметические выражения',
 'math_logic':'Логические операции над значениями',
 'math_bits':'Побитовые операции и сдвиги',
 'math_comparison':'Сравнение значений и условный выбор',
 'math_ranges':'Минимум/максимум,ограничение и переназначение диапазонов',
 'math_rounding':'Округление,дробная часть и остаток',
 'math_roots':'Корни,обратные величины и их точностные варианты',
 'math_powers':'Степени,экспоненты и логарифмы',
 'math_trigonometry':'Тригонометрия и преобразования единиц углов',
 'math_vectors':'Векторные операции,нормализация,длины и произведения',
 'math_matrices':'Матрицы,их компоненты и преобразование векторов/позиций',
 'math_rotations':'Кватернионы,углы,базисы и преобразования ориентации',
 'interpolation':'Линейная,нормализованная и сферическая интерполяция',
 'actor_inputs':'Параметры,позы и свойства внешних объектов/компонентов',
 'camera_inputs':'Параметры камеры,видовые матрицы и связанные запросы',
 'gbuffer_inputs':'Данные глубины/нормалей/материала сцены через входной контракт',
 'physics_inputs':'Запросы физических форм и движущихся объектов через входной контракт',
 'landscape_inputs':'Высота,нормали,материал и цвет ландшафта через входной контракт',
 'occlusion_queries':'Запросы заслонения эффекта сценой',
 'grid_fields':'Размеры,координаты,чтение/запись и история2D/3D полей',
 'neighbor_grid':'Пространственные соседи,ячейки и счётчики соседей',
 'render_target_fields':'Чтение/запись render-target полей2D/array/cube/volume',
 'simulation_cache':'Выборка сохранённого состояния симуляции',
 'volume_cache':'Временные объёмные данные и их выборка',
 'renderer_info':'Получение параметров,размеров и atlas-информации renderer',
 'render_component':'Представление частиц внешними компонентами с явным контрактом обновления',
 'render_light':'Представление частиц источниками света',
 'render_mesh':'Представление частиц геометрическими мешами',
 'render_ribbon':'Представление связного упорядоченного следа',
 'render_sprite':'Представление частиц спрайтами',
 'material_selection':'Выбор материалов,их экземпляров и привязок ресурсов',
 'material_parameters':'Связь scalar/vector/texture параметров материала с эффектом',
 'render_visibility':'Включение,видимость и теги renderer',
 'render_sorting':'Порядок вывода,сортировка и её точность',
 'render_history':'Предыдущее состояние геометрии и motion-vector данные',
 'render_culling':'Проверяемые границы,дистанционное/frustum отсечение и безопасный fallback',
 'mesh_selection':'Набор мешей,индекс выбора,масштаб,вращение и pivot',
 'mesh_flipbook':'Покадровая последовательность геометрических мешей',
 'sprite_alignment':'Facing/alignment спрайта,его ось,pivot и camera blending',
 'sprite_coverage':'Покрытие пикселей,cutout и выбор opacity-канала спрайта',
 'ribbon_geometry':'Плоская/многоплоскостная/трубчатая/custom геометрия следа и tessellation',
 'ribbon_uv':'UV-распределение,тайлинг,края и per-particle UV следа',
 'component_identity':'Повторное использование внешних компонентов по идентичности частиц',
 'light_photometry':'Яркость,радиус,затухание,экспозиция и участие света в прозрачности/объёме',
 'normal_frames':'Нормали/касательные и их связь с геометрией/материалом',
 'pivot_painter':'Выборка и декодирование данных PivotPainter для деформации',
 'version_migration':'Версионные/устаревшие привязки,redirect и совместимость сериализованных параметров',
 'resource_curves':'Представление и загрузка curve-ресурсов',
 'resource_meshes':'Представление и загрузка статической/кэшированной геометрии',
 'resource_textures':'Представление и загрузка текстур/cube/vector-field ресурсов',
 'graph_programming':'Типизированная композиция стадий,функций и параметров без per-effect правок движка',
 'execution_targets':'Согласованное исполнение заявленного CPU/GPU профиля и диагностика неподдержанного',
 'runtime_time':'Домены времени,порядок шагов,pause/reset/seek/прогрев и backpressure',
 'runtime_storage':'Хранение частиц/атрибутов,ёмкость,allocation и согласованное освобождение',
 'runtime_assets':'Сохранённый редактируемый asset,применение/восстановление через существующий общий owner',
 'runtime_diagnostics':'Причинные ошибки,quarantine,ограниченная диагностика и восстановление',
 'surface_decals':'Проекция эффекта на поверхность,receiver/depth/normal привязки',
 'material_surface':'Исполняемые VFX материалы:каналы,blend/opacity,текстуры/маски/normal/flow и shading',
 'material_depth':'Depth fade,пересечение с геометрией и scene-dependent материал',
 'material_distortion':'Рефракция/искажение с явным scene-color/depth контрактом',
 'presentation_hdr':'Линейный цвет,HDR/emission,экспозиция,bloom и итоговое представление'
}

def operator_group(name):
    if name.startswith('Integer::'):return 'math_bits'
    if name.startswith('Boolean::'):return 'math_logic'
    if name.startswith('Matrix::'):return 'math_matrices'
    if name.startswith('Vector3::'):return 'math_vectors'
    if name=='Util::ExecIndex':return 'execution_identity'
    if name=='Util::SpawnInterpolation':return 'spawn_interpolation'
    n=name.split('::')[-1]
    if n.startswith(('Sine','Cosine','Tangent','Arc','PI','TWO_PI','Degrees','Radians')):return 'math_trigonometry'
    if n.startswith(('Rand','SeededRand','Hash')):return 'random'
    if n.startswith('Cmp'):return 'math_comparison'
    if n in ('Min','Max','Clamp','Step'):return 'math_ranges'
    if n in ('Ceil','Floor','Round','FMod','FModFast','Frac','Trunc'):return 'math_rounding'
    if n in ('Rcp','RcpFast','RSqrt','Sqrt'):return 'math_roots'
    if n in ('Exp','Exp2','Log','Log2','Pow'):return 'math_powers'
    if n in ('Dot','Normalize','Length','DistancePos'):return 'math_vectors'
    if n=='Noise':return 'noise_fields'
    if n=='Lerp':return 'interpolation'
    return 'math_arithmetic'

DI_GROUPS={
 'ArrayProxyImpl':'typed_arrays','ActorComponent':'actor_inputs','AsyncGpuTrace':'collision_queries',
 'EmitterProperties':'render_culling','GBuffer':'gbuffer_inputs','PhysicsAsset':'physics_inputs',
 'SimCacheReader':'simulation_cache','SimpleCounter':'counter','StaticMesh':'mesh_sampling',
 'UObjectPropertyReader':'actor_inputs','VirtualTexture':'texture_sampling','2DArrayTexture':'texture_sampling',
 'AudioOscilloscope':'audio_input','AudioPlayer':'audio_output','AudioSpectrum':'audio_input',
 'Camera':'camera_inputs','CollisionQuery':'collision_queries','ColorCurve':'curve_sampling',
 'CubeTexture':'texture_sampling','CurlNoise':'noise_fields','Curve':'curve_sampling','Export':'particle_export',
 'Grid2DCollection':'grid_fields','Grid3DCollection':'grid_fields','IntRenderTarget2D':'render_target_fields',
 'Landscape':'landscape_inputs','MeshRendererInfo':'renderer_info','NeighborGrid3D':'neighbor_grid',
 'Occlusion':'occlusion_queries','ParticleRead':'cross_particle_read','PlatformSet':'scalability',
 'Grid3D':'grid_fields','Grid2D':'grid_fields','RasterizationGrid3D':'grid_fields',
 'RenderTarget2D':'render_target_fields','RenderTarget2DArray':'render_target_fields',
 'RenderTargetCube':'render_target_fields','RenderTargetVolume':'render_target_fields',
 'RigidMeshCollisionQuery':'physics_inputs','SkeletalMesh':'skeletal_sampling','Spline':'spline_sampling',
 'SpriteRendererInfo':'renderer_info','Texture':'texture_sampling','Vector2DCurve':'curve_sampling',
 'Vector4Curve':'curve_sampling','VectorCurve':'curve_sampling','VectorField':'noise_fields',
 'VolumeCache':'volume_cache','VolumeTexture':'texture_sampling'}

def di_group(owner):
    if owner=='FNDIArrayProxyImpl':return 'typed_arrays'
    if owner=='UNiagaraDataInterfaceDebugDraw':return None
    suffix=owner.removeprefix('UNiagaraDataInterface')
    need(suffix in DI_GROUPS,'UNMAPPED_DATA_INTERFACE:'+owner)
    return DI_GROUPS[suffix]

def property_group(owner,name):
    if name=='bVisualizeComponents':return None
    if name=='SourceMode':return 'render_source_mode'
    if 'DEPRECATED' in name or name=='OuterEmitterVersion':return 'version_migration'
    if owner.startswith('FNiagaraRendererMaterial') or name in ('MaterialParameters','PropertyBindings'):return 'material_parameters' if name!='PropertyBindings' else 'actor_inputs'
    if owner=='FNiagaraComponentPropertyBinding':return 'actor_inputs'
    if owner=='FNiagaraMeshMaterialOverride':return 'material_selection'
    if owner=='FNiagaraMeshRendererMeshProperties':return 'mesh_selection'
    if owner=='FNiagaraRibbonShapeCustomVertex':return 'ribbon_geometry'
    if owner=='FNiagaraRibbonUVSettings' or name.startswith(('UV0','UV1','U0','U1','V0','V1','RibbonUV')):return 'ribbon_uv'
    if name.startswith('Prev') or name=='MotionVectorSetting':return 'render_history'
    if name in ('Platforms','bAllowInCullProxies'):return 'scalability'
    if 'Sort' in name or name=='GpuTranslucentLatency':return 'render_sorting'
    if 'Culling' in name or 'CameraDistance' in name:return 'render_culling'
    if 'Visibility' in name or name in ('bIsEnabled','RendererEnabledBinding','EnabledBinding'):return 'render_visibility'
    if name in ('ComponentType','TemplateComponent','ComponentCountLimit','bAssignComponentsOnParticleID','bCreateComponentFirstParticleFrame','bOnlyActivateNewlyAquiredComponents'):return 'component_identity'
    if owner=='UNiagaraLightRendererProperties' and not name.endswith('Binding'):return 'light_photometry'
    if name in ('Material','MaterialUserParamBinding','bOverrideMaterials','OverrideMaterials'):return 'material_selection'
    if name in ('Meshes','MeshIndexBinding'):return 'mesh_selection'
    if 'Flipbook' in name:return 'mesh_flipbook'
    if name in ('SubImageSize','bSubImageBlend'):return 'subuv'
    if name in ('Alignment','FacingMode','PivotInUVSpace','MacroUVRadius','bRemoveHMDRollInVR',
            'MinFacingCameraBlendDistance','MaxFacingCameraBlendDistance','bLockedAxisEnable','LockedAxis','LockedAxisSpace'):
        return 'sprite_alignment' if 'Sprite' in owner else 'orientation'
    if name in ('PixelCoverageMode','PixelCoverageBlend','bUseMaterialCutoutTexture','CutoutTexture','BoundingMode','OpacitySourceMode','AlphaThreshold'):return 'sprite_coverage'
    if name in ('MaxNumRibbons','bUseGPUInit','DrawDirection','Shape','bEnableAccurateGeometry','WidthSegmentationCount','MultiPlaneCount','TubeSubdivisions','CustomVertices','CurveTension','TessellationMode','TessellationFactor','bUseConstantFactor','TessellationAngle','bScreenSpaceTessellation'):return 'ribbon_geometry'
    if name.endswith('Binding'):return 'render_attribute_binding'
    raise ValueError('UNMAPPED_RENDERER_PROPERTY:'+owner+'::'+name)

def content_group(path):
    p=path.split('/');root=p[0];sub=p[1] if len(p)>2 else '';name=Path(path).stem
    # Reviewed corrections across folder boundaries. Folder names are not
    # behavioral authority; these names identify inventory obligations only.
    if root in ('Functions','DynamicInputs','Modules'):
        if name.startswith(('CalculateRandom','Random')):return 'random'
        if name.startswith(('InterpolateOverTime','SmoothLerpOverTime','TemporalLerp','IncrementOverTime','TrackDistanceTraveled','FrameCounter','EmitterFrameCounter','Timeline')):return 'time_filters'
        if name.startswith(('DoOnce','SetBoolByTimer','FN_FirstFrame')):return 'state_machines'
        if name.startswith(('GetFloatArrayCount','GetVectorArrayCount')):return 'typed_arrays'
        if name.startswith(('FloatAsInt','IntAsFloat')):return 'typed_conversion'
        if name.startswith(('Ceil_','Floor_','Frac_')):return 'math_rounding'
        if name.startswith(('Min_','Max_','Clamp_','Remap','Saturate','NormalizeDistanceRange','ReturnLargest')):return 'math_ranges'
        if name.startswith('CompareFloats'):return 'math_comparison'
        if name.startswith(('Abs_','OneMinus','ScaleAndOffset')):return 'math_arithmetic'
        if name.startswith(('Slerp','Nlerp','LerpMultiple')):return 'interpolation'
        if name.startswith(('NormalizeVector','SafeNormalizeVector','DeriveThirdOrthogonalVector','DirectionAndLength','FindPerpendicular','MakeVectorsOrthogonal','IsolateLongestVectorComponent','ReflectVector')):return 'math_vectors'
        if name.startswith(('GetMatrix','MakeScaleMatrix','MakeTranslationMatrix','MultiplyMatrix','MakeTransform')):return 'math_matrices'
        if name.startswith(('HoudiniQuat','HoudiniVector','CentimeterMeterConversion','TransformPositionByMatrix','TransformVectorByMatrix','Transform2DLocal','SimulationPosition','ApplyOwnerScale')):return 'coordinate_spaces'
        if name.startswith(('MaintainInCameraParticleScale',)):return 'camera_relative'
        if name.startswith(('MatchVelocity','MatchVelocity_','FindTangentialVelocity')):return 'forces'
        if name.startswith(('AdvancePosition',)):return 'integration'
        if name.startswith(('AvoidDistanceField','MoveToNearestDistanceField','RayTraceDistanceField','ReadDistanceField','SphereCast_GlobalDistanceField','PlaceParticlesOnDepthBuffer')):return 'collision_queries'
        if name.startswith(('ConstrainToPlane',)):return 'position_constraints'
        if name.startswith(('ConstrainVectorToCone','ConeConstraint','AvoidCone')):return 'constraints'
        if name.startswith(('Flight_Orientation','PureRoll_Orientation')):return 'orientation'
        if name.startswith(('PlaceParticlesOnA_Rectangle','WedgeLocation')):return 'spawn_shapes'
        if name.startswith(('ConeMask','IsPointInside','IsPointAbove','IsPointBetween','MaskBoolBySpawnGroup','MaskFloatBySpawnGroup','MaskIntBySpawnGroup','MaskLinearColorBySpawnGroup','MaskVector')):return 'region_masks'
        if name.startswith(('CalculateParticleRadius','CalculateMeshRadius','CalculateRadiusFromSpriteSize')):return 'mass_inertia'
        if name.startswith(('SubUV_TextureCoordinates',)):return 'subuv'
        if name.startswith(('ScaleUVsByCenter','FindPixelCenter')):return 'texture_sampling'
        if name.startswith(('IndexToGridLocation',)):return 'grid_fields'
        if name.startswith(('Waveform','CalculateWaveform')):return 'math_trigonometry'
        if name.startswith(('PartitionParticles',)):return 'execution_identity'
        if name.startswith(('LerpParticleAttributes',)):return 'interpolation'
        if name.startswith(('FadeOverTime',)):return 'color_transform'
    if root=='MaterialFunctions':return 'normal_frames' if 'Normal' in name else 'mesh_reproduction' if 'MeshReproduction' in name else 'coordinate_spaces'
    if root=='Modules':
        groups={'AttributeReader':'cross_particle_read','Audio':'audio_output','Beams':'beam_construction',
            'CascadeConversion':'version_migration','Constraints':'constraints','Emitter':'emitter_lifecycle',
            'Events':'events','ExportParticleData':'particle_export','Masks':'region_masks','Math':'geometric_math',
            'Mesh':'skeletal_sampling','PostSolvers':'integration','Ribbons':'ribbon_construction',
            'Scalability':'scalability','Solvers':'integration','System':'system_lifecycle','Debug':'beam_construction'}
        if sub=='AttributeReader' and name.startswith('Spawn'):return 'cross_particle_spawn'
        if sub=='Emitter' and name.startswith('Spawn'):return 'spawn_scheduling'
        if sub=='Collision':return 'collision_queries' if any(s in name for s in ('Query','Trace','Test','DistanceField')) else 'collision_response'
        if sub=='Spawn':
            section=p[2]
            if section=='Initialization':return 'particle_lifecycle'
            if section=='MeshInterface':return 'mesh_reproduction'
            if section=='Orientation':return 'orientation'
            if section=='Velocity':return 'velocity'
            if section=='Location':
                if 'Skeletal' in name:return 'skeletal_sampling'
                if 'StaticMesh' in name:return 'mesh_sampling'
                if 'VertexAnimation' in name:return 'vertex_animation'
                return 'spawn_shapes'
        if sub=='Update':
            sections={'Camera':'camera_relative','Color':'color_transform','Forces':'forces','Lifetime':'particle_lifecycle',
                'Mass':'mass_inertia','Material':'dynamic_material','MeshInterface':'mesh_reproduction','Orientation':'orientation',
                'Position':'position_constraints','Renderers':'render_attribute_binding','Size':'size','Splines':'spline_sampling',
                'StateChange':'state_machines','SubUV':'subuv','Textures':'texture_sampling','Utility':'time_filters','Velocity':'velocity'}
            need(p[2] in sections,'UNMAPPED_UPDATE_GROUP:'+path);return sections[p[2]]
        need(sub in groups,'UNMAPPED_MODULE_GROUP:'+path);return groups[sub]
    if root=='DynamicInputs':
        groups={'Add':'math_arithmetic','Angles':'math_trigonometry','Arrays':'typed_arrays','Bool':'math_logic',
            'CascadeConversion':'typed_conversion','Clamp':'math_ranges','DataInterface':'cross_particle_read',
            'Divide':'math_arithmetic','Execution':'execution_identity','Fmod':'math_rounding','Helpers':'typed_parameters',
            'Integer':'math_rounding','Lerp':'interpolation','LinearColor':'color_transform','Masks':'region_masks',
            'Math':'geometric_math','Meshes':'mesh_sampling','Multiply':'math_arithmetic','NiagaraID':'execution_identity',
            'Power':'math_powers','Random':'random','Rotation':'math_rotations','Scalability':'scalability',
            'ScaleByCurve':'curve_sampling','Subtract':'math_arithmetic','Transforms':'coordinate_spaces',
            'TypeConversions':'typed_conversion','UniformRange':'random','ValueFromCurve':'curve_sampling','Vectors':'math_vectors'}
        need(sub in groups,'UNMAPPED_DYNAMIC_INPUT_GROUP:'+path);return groups[sub]
    if root=='Functions':
        groups={'Blending':'region_masks','CascadeConversion':'version_migration','ChannelMasks':'typed_conversion',
            'Collision':'collision_response','DataPacking':'typed_conversion','Drag':'forces','Emitter':'emitter_lifecycle',
            'Forces':'forces','GBuffer':'gbuffer_inputs','Helpers':'geometric_math','Intersections':'geometric_math',
            'LinearColor':'color_transform','Localspace':'coordinate_spaces','Masks':'region_masks','Math':'geometric_math',
            'PivotPainter':'pivot_painter','Ribbons':'ribbon_construction','Rotation':'math_rotations',
            'SkeletalMesh':'skeletal_sampling','Spline':'spline_sampling','System':'system_lifecycle','Textures':'texture_sampling',
            'Trig':'math_trigonometry','V2':'geometric_math'}
        if len(p)>2:
            need(sub in groups,'UNMAPPED_FUNCTION_GROUP:'+path);return groups[sub]
        if 'Random' in name:return 'random'
        if 'DistanceField' in name:return 'gbuffer_inputs'
        if name=='SimulationStageIterationInfo':return 'graph_programming'
        if name=='NormalizedExecutionIndex':return 'execution_identity'
        if name=='IncrementOverTime':return 'time_filters'
        return 'geometric_math'
    raise ValueError('UNMAPPED_CONTENT_ROOT:'+path)

def main():
    plan,old=read();need(plan['active_stage']=='C1' and plan['baseline']['state']=='NOT_FROZEN','C1_GROUPING_ONLY')
    backup=LAB/'core_capabilities_draft01.jsonl'
    if not backup.exists():shutil.copyfile(Path(plan['canonical_registry']),backup)
    drafts=[json.loads(line) for line in backup.open() if line.strip()]
    raw={r['id']:r for r in map(json.loads,Path(plan['source_inventory']).open())}
    identities={r['path']:r for r in map(json.loads,(LAB/'core_content_identities.jsonl').open())}
    groups={};decisions=[];aliases=[]
    def add(group,member):
        need(group in DEFINITIONS,'UNKNOWN_SEMANTIC_GROUP:'+group)
        if group not in groups:groups[group]=dict(id='VFX_'+group.upper(),identity=group,title=DEFINITIONS[group],
            definition_ru=DEFINITIONS[group],catalogue_state='GROUP_REVIEW_DRAFT_NOT_FROZEN',status='UNASSESSED',
            acceptance='Все перечисленные source-возможности и условные/типовые/временные варианты должны быть доступны через обычный путь;проверяются входы,выходы,пространство,время,ошибки и реальный consumer. Один пример не закрывает группу.',
            origins=[],variants=[],owner_assessment=None,documentation=None,evidence=[])
        g=groups[group];g['origins']+=member['origins'];g['variants'].append(dict(
            candidate_id=member['id'],identity=member['identity'],kind=member['kind'],source_variants=member['variants']))
        decisions.append(dict(candidate=member['id'],action='GROUP_MEMBER_NOT_ALIAS_ASSERTION',capability=g['id']))
    for c in drafts:
        kind,key=c['kind'],c['identity']
        if kind=='CONTENT_FUNCTION':
            info=identities['Engine/Plugins/FX/Niagara/Content/'+key]
            if info['source_class']=='/Script/CoreUObject.ObjectRedirector':
                chain=info.get('redirector_identity_chain');need(chain and chain.get('terminal_object'),'REDIRECT_TARGET_UNKNOWN:'+key)
                aliases.append(dict(candidate=c['id'],source=key,terminal=chain['terminal_object'],
                    condition='Loader flags/expected class/caller-selected script version remain separate compatibility requirements',identity_receipt=chain))
                decisions.append(dict(candidate=c['id'],action='REDIRECT_IDENTITY_ALIAS_NOT_NEW_ABILITY'));continue
            if info['source_class']=='/Script/Engine.UserDefinedEnum':
                decisions.append(dict(candidate=c['id'],action='PARAMETER_ENUM_NOT_EXECUTABLE_FUNCTION',owner='VFX_TYPED_PARAMETERS'));continue
            need(info['source_class'] in ('/Script/Niagara.NiagaraScript','/Script/Engine.MaterialFunction'),'UNEXPECTED_FUNCTION_ASSET_TYPE:'+key)
            add(content_group(key),c)
        elif kind=='OPERATOR':add(operator_group(key),c)
        elif kind=='DATA_CALLABLE':
            group=di_group(key.split('::',1)[0])
            if group:add(group,c)
            else:decisions.append(dict(candidate=c['id'],action='EXCLUDE_DEBUG_DIAGNOSTIC_DRAW_API',reason='Debug visualization,not production VFX output;line/shape production representation retained'))
        elif kind=='RENDERER':
            group={'UNiagaraComponentRendererProperties':'render_component','UNiagaraLightRendererProperties':'render_light',
                'UNiagaraMeshRendererProperties':'render_mesh','UNiagaraRibbonRendererProperties':'render_ribbon','UNiagaraSpriteRendererProperties':'render_sprite'}[key]
            add(group,c)
        elif kind=='RENDERER_PROPERTY':
            source=raw[c['origins'][0]]['declaration'];group=property_group(source['owner'],source['name'])
            if group:add(group,c)
            else:decisions.append(dict(candidate=c['id'],action='EXCLUDE_EDITOR_COMPONENT_VISUALIZATION',reason='Explicit editor visualization does not affect shipped effect'))
        else:raise ValueError('CANDIDATE_KIND_NOT_REVIEWED:'+kind)
    need(len(decisions)==len(drafts),'C1_DRAFT_DECISION_CLOSURE')
    for row in groups.values():row['origins']=sorted(set(row['origins']))
    # Review draft is deliberately separate. No canonical replacement/N freeze
    # until support-source/class/resource/supplemental coverage is reconciled.
    out=LAB/'core_capabilities_group_review.jsonl'
    with out.open('w') as stream:
        for row in sorted(groups.values(),key=lambda x:x['id']):stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    details=dict(owner='CORE5_C1_SEMANTIC_GROUP_REVIEW',status='GROUP_DRAFT_NOT_C1_PASS',
        input_candidates=len(drafts),functional_groups=len(groups),decisions=decisions,
        exact_redirect_aliases=aliases,decision_counts=dict(collections.Counter(x['action'] for x in decisions)),
        group_variant_counts={k:len(v['variants']) for k,v in groups.items()},baseline_N=None,implementation_credit=0,
        meaning='Grouping is not equivalence:all named operations/conditional/type/version facets remain obligations. Groups are unequal in effort.',
        remaining=['Raw support-source/class/enum/resource coverage and inherited/template roles',
            'Mandatory runtime/material/surface/presentation concepts not expressed as one script need explicit source joins',
            'Review broad/residual group membership and parent-vs-leaf counting before freeze'])
    (LAB/'evidence/core_c1_semantic_group_draft.json').write_text(json.dumps(details,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:details[k] for k in ('status','input_candidates','functional_groups','decision_counts','baseline_N')}))
if __name__=='__main__':main()
