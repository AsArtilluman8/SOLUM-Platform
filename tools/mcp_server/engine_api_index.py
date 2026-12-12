"""Read-only API navigation, not a registry of runtime state or execution authority.

Existing domain owners and engine.catalog/vfx.catalog remain authoritative. This index links
published entry points, contracts and checks; symbol presence is NOT implementation proof.
"""
import hashlib
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
JAVA = 'apps/engine/src/main/java/com/solum/engine/'
VARIANTS = 'apps/engine/src/main/cpp/creator/SolumVariantDocument.h'
FLUXTER_VARIANTS = 'apps/engine/src/main/cpp/matter/SolumFluxterVariants.h'
VARIANT_CHECK = 'tools/test_variant_mcp.py'
# Explicitly published scope, not a regex census of every helper/private function.
ENTRIES = (
    ('variants.create', VARIANTS, 'create', 'Создать основу с графом или вариант от родителя.',
     'OFFLINE_CPP_MCP', VARIANT_CHECK),
    ('variants.override', VARIANTS, 'overrideValue', 'Задать локальное значение с происхождением или изменить значение основы.',
     'OFFLINE_CPP_MCP', VARIANT_CHECK),
    ('variants.reset', VARIANTS, 'reset', 'Убрать переопределение и восстановить наследование.',
     'OFFLINE_CPP_MCP', VARIANT_CHECK),
    ('variants.list', VARIANTS, 'resolve', 'Прочитать документ и значения с указанием определившей их записи.',
     'OFFLINE_CPP_MCP', VARIANT_CHECK),
    ('variants.load', VARIANTS, 'load', 'Загрузить ограниченный по размеру поток и преобразовать v1 в v2.',
     'DIRECT_CPP_COLD_OWNER', 'tools/creator_core/variant_host_test.cpp'),
    ('variants.save', VARIANTS, 'save', 'Записать документ v2 без временной истории.',
     'DIRECT_CPP_COLD_OWNER', 'tools/creator_core/variant_host_test.cpp'),
    ('variants.undo', VARIANTS, 'undo', 'Отменить правку через общую C++ историю снимков.',
     'DIRECT_CPP_COLD_OWNER', 'tools/creator_core/variant_host_test.cpp'),
    ('variants.redo', VARIANTS, 'redo', 'Повторить отменённую правку.',
     'DIRECT_CPP_COLD_OWNER', 'tools/creator_core/variant_host_test.cpp'),
    ('fluxter.variants_migrate', FLUXTER_VARIANTS, 'migrateLiquidCatalog', 'Перенести kLiquids без изменения известных свойств.',
     'DIRECT_CPP_COLD_OWNER', 'tools/creator_core/variant_host_test.cpp'),
    ('fluxter.variants_resolve', FLUXTER_VARIANTS, 'resolveLiquid', 'Получить существующий LiquidProfile из сохранённого варианта.',
     'DIRECT_CPP_COLD_OWNER', 'tools/creator_core/variant_host_test.cpp'),
    ('asset.import', JAVA + 'runtime/assets/SolumAssetRegistryV1.java', 'importAsset',
     'Импорт/повторный импорт со стабильным AssetID и атомарным сохранением.',
     'DIRECT_JAVA', 'tools/test_solum_node07_asset_registry.py'),
    ('asset.validate', JAVA + 'runtime/assets/SolumAssetRegistryV1.java', 'validate',
     'Проверить наличие, размер и при запросе SHA256 одного ресурса.',
     'DIRECT_JAVA', 'tools/test_solum_node07_asset_registry.py'),
    ('asset.validate_closure', JAVA + 'runtime/assets/SolumAssetRegistryV1.java', 'validateClosure',
     'Проверить корень и вложенные зависимости; бюджет и поколение обязательны.',
     'DIRECT_JAVA', 'tools/test_solum_node07_asset_registry.py'),
    ('asset.list', JAVA + 'runtime/assets/SolumAssetRegistryV1.java', 'list',
     'Найти ресурсы по типу/имени, обходить страницами одного поколения.',
     'ENGINE_CATALOG_REQUIRED', 'tools/test_solum_node09_authoring_contract.py'),
    ('asset.rename', JAVA + 'runtime/assets/SolumAssetRegistryV1.java', 'rename',
     'Переименовать без замены AssetID; операция использует поколение реестра.',
     'ENGINE_CATALOG_REQUIRED', 'tools/test_solum_node09_authoring_contract.py'),
    ('asset.inspect', JAVA + 'runtime/assets/SolumAssetRegistryV1.java', 'find',
     'Прочитать метаданные AssetID; это не проверка корректности файла.',
     'ENGINE_CATALOG_REQUIRED', 'tools/test_solum_node09_authoring_contract.py'),
    ('asset.read_small_payload', JAVA + 'runtime/assets/SolumAssetRegistryV1.java', 'readSmallPayload',
     'Получить неизменяемый снимок точных байтов AssetID с size/SHA256 и проверкой поколения; до8MiB.',
     'DIRECT_JAVA_COLD_OWNER', 'tools/test_solum_node07_asset_registry.py'),
    ('gameplay.asset_open', JAVA + 'creator/SolumGameplayAssets.java', 'open',
     'AssetID/closure через существующий Registry, затем тот же native compiler/runtime; .so пока unavailable.',
     'SOURCE_ADAPTER_NOT_ANDROID_EXECUTED', 'tools/test_solum_node07_asset_registry.py'),
    ('scene.document.inspect', JAVA + 'coliseum/SolumColiseumController.java', 'readback',
     'Прочитать текущий Coliseum-документ и версии его владельца; не полный Project Manager.',
     'ENGINE_CATALOG_REQUIRED', 'tools/test_solum_node09_authoring_contract.py'),
    ('scene.document.save', JAVA + 'coliseum/SolumColiseumController.java', 'save',
     'Сохранить через существующий AtomicFile owner; documentId и ownerRevision обязательны.',
     'ENGINE_CATALOG_REQUIRED', 'tools/test_solum_node09_authoring_contract.py'),
    ('scene.document.reload', JAVA + 'coliseum/SolumColiseumController.java', 'reload',
     'Загрузить тот же документ; явный discardChanges, при неясном отказе повторно inspect.',
     'ENGINE_CATALOG_REQUIRED', 'tools/test_solum_node09_authoring_contract.py'),
    ('scene.document.prepare', JAVA + 'coliseum/SolumColiseumController.java', 'prepareDocument',
     'Неизменяемый снимок того же документа v3; не очищает dirty/историю/saved revision.',
     'DIRECT_JAVA_ART_CHECKED_NOT_PROJECT_BOUND', 'tools/matter_foundation/check_document.py'),
    ('scene.document.write_prepared', JAVA + 'coliseum/SolumColiseumController.java', 'writePreparedDocument',
     'AtomicFile-запись текущего снимка по host-owned File; не подтверждает сохранение проекта.',
     'DIRECT_JAVA_ART_CHECKED_NOT_PROJECT_BOUND', 'tools/matter_foundation/check_document.py'),
    ('scene.document.acknowledge_prepared', JAVA + 'coliseum/SolumColiseumController.java', 'acknowledgePreparedDocument',
     'После enclosing commit: сверить owner/revision/physics identity и точные байты, подтвердить saved revision идемпотентно.',
     'DIRECT_JAVA_ART_CHECKED_NOT_PROJECT_BOUND', 'tools/matter_foundation/check_document.py'),
    ('project.manifest_decode', 'apps/engine/src/main/cpp/creator/SolumProjectManifest.h', 'decode',
     'Проверить metadata v1 или checkpoint v2: роли, ID, SHA256, размеры и ревизию; не открытие сцены и не доверенные пути.',
     'CPP_HOST_TESTED_NOT_ANDROID_LINKED', 'tools/creator_core/check_contract.py'),
    ('project.checkpoint_read', 'tools/ui_qt_probe/UiProjectStore.h', 'read',
     'Прочитать manifest и точные content-addressed bytes через trusted root; не применять live scene/workspace.',
     'CPP_QT_SAVE_HOST_BOUND_NOT_PROJECT_OPEN_OR_INSTALLED', 'tools/ui_qt_probe/check_project_store.py'),
    ('project.list_metadata', 'tools/ui_qt_probe/UiProjectStore.h', 'listProjects',
     'Ограниченный каталог UUID-проектов: manifest metadata, recent order, limit/offset + SHA generation. НЕ проверка содержимого/Scene Open.',
     'CPP_QT_METADATA_HOST_TESTED_NOT_PROJECT_HOME_OR_OPEN', 'tools/ui_qt_probe/check_project_store.py'),
    ('project.list_refresh', 'tools/ui_qt_probe/UiProjectSession.h', 'refreshProjects',
     'Обновить derived QML projects model, отдельно от save state/dirty. Не вызывать при каждом scene snapshot/frame.',
     'CPP_QT_MODEL_HOST_TESTED_NOT_PROJECT_HOME_OR_OPEN', 'tools/ui_qt_probe/check_editor_shell.py'),
    ('project.checkpoint_commit', 'tools/ui_qt_probe/UiProjectStore.h', 'commit',
     'Блокировка writer, expected manifest hash/revision, blobs → атомарная публикация → owner ack; ACK_PENDING отдельно от rollback.',
     'CPP_QT_SAVE_HOST_BOUND_NOT_PROJECT_OPEN_OR_INSTALLED', 'tools/ui_qt_probe/check_project_store.py'),
    ('project.scene_capture', JAVA + 'editor/SolumProjectSceneBridge.java', 'capture',
     'Android owner thread: снять существующий scene snapshot в private SHA blob, выдать bounded epoch/token DTO без dirty clear.',
     'DIRECT_JAVA_ART_TESTED_QT_ACTIVITY_ROUTE_SOURCE_NOT_INSTALLED', 'tools/matter_foundation/check_document.py'),
    ('project.scene_ack', JAVA + 'editor/SolumProjectSceneBridge.java', 'acknowledge',
     'Сверить token/owner/epoch/TTL + реальный опубликованный manifest hash/scene binding, затем существующий owner ack.',
     'DIRECT_JAVA_ART_TESTED_QT_ACTIVITY_ROUTE_SOURCE_NOT_INSTALLED', 'tools/matter_foundation/check_document.py'),
    ('project.scene_open_apply', JAVA + 'editor/SolumProjectSceneBridge.java', 'applyOpen',
     'После native admission: сверить exact manifest/scene blob и загрузить через существующий scene owner; сохранить прежние v3 physics bytes и editor sandbox до confirm/rollback.',
     'ANDROID_OPEN_ADAPTER_NOT_CPP_COORDINATOR_OR_INSTALLED_PROOF', 'tools/matter_foundation/check_document.py'),
    ('project.scene_open_confirm', JAVA + 'editor/SolumProjectSceneBridge.java', 'confirmOpen',
     'Подтвердить совпадающие token/epoch/TTL/manifest и неизменённую загруженную сцену; повтор точного подтверждения возвращает retained receipt без reload.',
     'ANDROID_OPEN_ADAPTER_NOT_CPP_COORDINATOR_OR_INSTALLED_PROOF', 'tools/matter_foundation/check_document.py'),
    ('project.scene_open_rollback', JAVA + 'editor/SolumProjectSceneBridge.java', 'rollbackOpen',
     'При совпадающих token/owner/epoch и отсутствии новых правок восстановить прежние v3 physics bytes + editor history/dirty/selection. При конфликте не перезаписывать пользователя.',
     'ANDROID_OPEN_ADAPTER_NOT_CPP_COORDINATOR_OR_INSTALLED_PROOF', 'tools/matter_foundation/check_document.py'),
    ('project.create_from_scene', 'tools/ui_qt_probe/UiProjectSession.h', 'createFromScene',
     'Начать async save текущей сцены/всех открытых графов в новый UUID-проект; true значит запрос принят, НЕ проект сохранён.',
     'CPP_QT_QML_HOST_ROUNDTRIP_NOT_INSTALLED', 'tools/ui_qt_probe/check_editor_shell.py'),
    ('project.save_request', 'tools/ui_qt_probe/UiProjectSession.h', 'save',
     'Когорта графов → Android scene capture → native commit → async ack → graph ack. Закрытые ресурсы сохраняются из предыдущего checkpoint.',
     'CPP_QT_QML_HOST_ROUNDTRIP_NOT_INSTALLED', 'tools/ui_qt_probe/check_editor_shell.py'),
    ('project.retry_ack', 'tools/ui_qt_probe/UiProjectSession.h', 'retryAcknowledgement',
     'Повторить только owner ack опубликованного checkpoint, без новых blob/manifest writes и без роста revision.',
     'CPP_QT_QML_HOST_ROUNDTRIP_NOT_INSTALLED', 'tools/ui_qt_probe/check_editor_shell.py'),
    ('project.open_request', 'tools/ui_qt_probe/UiProjectSession.h', 'openProject',
     'Проверить checkpoint, подготовить графы/браузер, запросить scene apply, удерживать прежние Qt owners до confirm/rollback. true = запрос принят, не проект открыт.',
     'CPP_QT_HOME_HOST_ROUNDTRIP_ART_PROVIDER_SEPARATE_NOT_INSTALLED', 'tools/ui_qt_probe/check_editor_shell.py'),
    ('project.open_rollback_retry', 'tools/ui_qt_probe/UiProjectSession.h', 'retryOpenRollback',
     'Повторить matched rollback при незавершённом открытии; без токена вернуть false, UI запрашивает повторное наблюдение.',
     'CPP_QT_HOST_COORDINATOR_NOT_INSTALLED', 'tools/ui_qt_probe/check_editor_shell.py'),
    ('gameplay.authoring_prepare_save', 'tools/ui_qt_probe/UiGameplayDocument.h', 'prepareDocument',
     'На owner Qt thread захватить immutable authoring/layout без dirty clear; executable cache лишь по явному запросу.',
     'CPP_QT_HOST_ONLY_NOT_PROJECT_UI_BOUND', 'tools/ui_qt_probe/check_editor_shell.py'),
    ('gameplay.authoring_ack_save', 'tools/ui_qt_probe/UiGameplayDocument.h', 'acknowledgePreparedDocument',
     'После enclosing commit проверить owner/revision/точные файлы и назначить durable reload/discard anchor.',
     'CPP_QT_HOST_ONLY_NOT_PROJECT_UI_BOUND', 'tools/ui_qt_probe/check_editor_shell.py'),
    ('gameplay.workspace_prepare_save', 'tools/ui_qt_probe/UiGameplayWorkspace.h', 'prepareDocuments',
     'Захватить весь bounded open workspace: QObject lifetime, membership и все owner revisions, не только активную вкладку.',
     'CPP_QT_HOST_ONLY_NOT_PROJECT_UI_BOUND', 'tools/ui_qt_probe/check_editor_shell.py'),
    ('gameplay.workspace_ack_save', 'tools/ui_qt_probe/UiGameplayWorkspace.h', 'acknowledgeDocuments',
     'Проверить файлы всех участников перед batch ack, не публикуя промежуточные dirty-состояния UI.',
     'CPP_QT_HOST_ONLY_NOT_PROJECT_UI_BOUND', 'tools/ui_qt_probe/check_editor_shell.py'),
    ('gameplay.document_decode', 'apps/engine/src/main/cpp/creator/SolumGameplayDocument.h', 'decode',
     'Прочитать игровой граф v1/v2 с типами, доступом и независимым instanceEditable в v2.',
     'CPP_HOST_TESTED_NOT_ANDROID_LINKED', 'tools/creator_core/check_gameplay.py'),
    ('gameplay.authoring_decode', 'apps/engine/src/main/cpp/creator/SolumGameplayDocument.h', 'decodeAuthoring',
     'Редактируемый Program с неподключёнными пинами, отдельная schema; НЕ разрешение исполнения.',
     'CPP_QT_OWNER_HOST_TESTED_NOT_WORLD_BOUND', 'tools/ui_qt_probe/check_editor_shell.py'),
    ('gameplay.authoring_encode', 'apps/engine/src/main/cpp/creator/SolumGameplayDocument.h', 'encodeAuthoring',
     'Сохранить ограниченную авторскую структуру тем же codec; Runtime требует строгой validate.',
     'CPP_QT_OWNER_HOST_TESTED_NOT_WORLD_BOUND', 'tools/ui_qt_probe/check_editor_shell.py'),
    ('gameplay.begin_play', 'apps/engine/src/main/cpp/creator/SolumGameplayGraph.h', 'start',
     'BeginPlay один раз для instance; не VFX graph и не загрузка игрового мира.',
     'CPP_HOST_TESTED_NOT_ANDROID_LINKED', 'tools/creator_core/check_gameplay.py'),
    ('gameplay.configure_instance', 'apps/engine/src/main/cpp/creator/SolumGameplayGraph.h', 'configure',
     'Переопределить public initial property только в Created; класс и соседние instances неизменны.',
     'CPP_HOST_TESTED_NOT_ANDROID_LINKED', 'tools/creator_core/check_gameplay.py'),
    ('gameplay.begin_play_group', 'apps/engine/src/main/cpp/creator/SolumGameplayGraph.h', 'startAll',
     'Проверить всю группу, активировать peers и затем BeginPlay; общий budget и fail-closed fault.',
     'CPP_HOST_TESTED_NOT_ANDROID_LINKED', 'tools/creator_core/check_gameplay.py'),
    ('gameplay.inspector_properties', 'apps/engine/src/main/cpp/creator/SolumGameplayGraph.h', 'instanceProperties',
     'Снимок instanceEditable параметров до Play: значение, default и overridden; не public filter.',
     'TRUSTED_EDITOR_CPP_HOST_NOT_ANDROID_LINKED', 'tools/creator_core/check_gameplay.py'),
    ('gameplay.inspector_set', 'apps/engine/src/main/cpp/creator/SolumGameplayGraph.h', 'configureInstance',
     'Настроить отмеченный параметр выбранного экземпляра до Play, независимо от public/private.',
     'TRUSTED_EDITOR_CPP_HOST_NOT_ANDROID_LINKED', 'tools/creator_core/check_gameplay.py'),
    ('gameplay.inspector_reset', 'apps/engine/src/main/cpp/creator/SolumGameplayGraph.h', 'resetInstance',
     'Сбросить отмеченный параметр к значению Blueprint, не меняя класс или соседний объект.',
     'TRUSTED_EDITOR_CPP_HOST_NOT_ANDROID_LINKED', 'tools/creator_core/check_gameplay.py'),
    ('gameplay.tick', 'apps/engine/src/main/cpp/creator/SolumGameplayGraph.h', 'tick',
     'Tick с dt секунд; типы, private Call и budget проверяются тем же C++ исполнителем.',
     'CPP_HOST_TESTED_NOT_ANDROID_LINKED', 'tools/creator_core/check_gameplay.py'),
    ('package.open', JAVA + 'SolumPackageReaderMvp.java', 'open',
     'Прочитать SLPK; проверить таблицу и границы данных до выделения буферов.',
     'DIRECT_JAVA', 'tools/test_solum_package_validation.py'),
    ('package.glb', JAVA + 'SolumPackageReaderMvp.java', 'readValidatedGlb',
     'Получить GLB после проверки контейнера и поддерживаемого DEPS.',
     'DIRECT_JAVA', 'tools/test_solum_package_validation.py'),
    ('glb.container', JAVA + 'SolumPackageReaderMvp.java', 'validateGlbContainer',
     'Проверить GLB2 header/chunks; не заменяет glTF JSON/accessor validator.',
     'DIRECT_JAVA', 'tools/test_solum_package_validation.py'),
    ('physics.spatial', 'apps/engine/src/main/cpp/physics/SolumJoltSpatialQueries.h', 'spatialQuery',
     'Raycast, oriented box sweep/overlap в существующем Jolt World, метры.',
     'DIRECT_CPP_OR_EXISTING_JNI', 'tools/physics_p2/check_spatial_queries.py'),
    ('physics.fluid_surface', JAVA + 'physics/SolumJoltPhysicsBackend.java', 'setFluidSurface',
     'Холодный double[11] профиль ограниченной волновой поверхности в существующем native Matter/Jolt World после setFluidPlane.',
     'DIRECT_JAVA_JNI_ANDROID_JOLT_TESTED_NOT_MCP_OR_PROJECT_PERSISTENCE', 'tools/matter_buoyancy/SurfaceDeviceCheck.java'),
    ('animation.two_bone_ik', JAVA + 'runtime/animation/SolumTwoBoneIkSolver.java', 'solve',
     'Аналитический IK: root/target/pole, длины и ограниченное равномерное растяжение.',
     'EXISTING_JAVA_OWNER', 'tools/test_solum_animation_math.py'),
    ('animation.pose_mix', JAVA + 'runtime/animation/SolumPoseTransformMixer.java', 'mix',
     'TRS смешивание локальных column-major матриц костей; конечные параметры обязательны.',
     'EXISTING_JAVA_OWNER', 'tools/test_solum_animation_math.py'),
    ('animation.retarget_profile', JAVA + 'runtime/character/SolumRetargetProfile.java', 'SolumRetargetProfile',
     'Профиль соответствия костей/масштаба; не самостоятельный retarget executor.',
     'EXISTING_JAVA_OWNER', 'tools/test_solum_animation_math.py'),
)

# Reviewed routing to existing façades; no copied parameter schemas or new runtime dispatch.
FACADES = (
    ('gameplay_native', JAVA+'creator/SolumGameplayCore.java', 'available',
     'Тонкая ABI2 JNI-связка того же C++ gameplay core; сначала проверить available().',
     'Native library/Android world ещё не подключены. Не подменять исполнение Java/HTML VM.',
     'tools/creator_core/NATIVE_BOUNDARY.md'),
    ('render', JAVA+'render/RenderControlApi.java', 'apply',
     'Настройки рендера вызываются через RenderControlApi; реализация — FilamentRenderController.',
     'RenderSettings — запрос, RenderActualState — фактическое применение. Не писать второй renderer.',
     'tools/mcp_server/ENGINE_API_INDEX.md#основные-владельцы'),
    ('environment_uds', JAVA+'environment/p63/SolumEnvironmentController.java', 'selectWeather',
     'Время, погода и вычисленное состояние окружения; искать setTime, transitionTime, selectWeather.',
     'Это значения окружения, не прямой доступ к Filament. Время setTime задано hundredths0..2400.',
     'tools/mcp_server/ENGINE_API_INDEX.md#основные-владельцы'),
    ('environment_apply', JAVA+'environment/p63/SolumFilamentEnvironmentAdapter.java', 'update',
     'Применяет окружение к существующим Filament-объектам и stage, не создаёт второй world.',
     'Соблюдать lifecycle существующего adapter; не вводить параллельного владельца sky/light.',
     'tools/mcp_server/ENGINE_API_INDEX.md#основные-владельцы'),
    ('physics', JAVA+'physics/SolumPhysicsSceneBridge.java', 'advance',
     'Связка registered fixture → существующий native backend → committed transform snapshot.',
     'Для тела нужен BodyRef+generation; scene entity, AssetID и raw Jolt identity различаются.',
     'tools/physics_p2/SPATIAL_QUERIES.md'),
    ('matter', JAVA+'matter/SolumMatterNative.java', 'mass',
     'Тонкий DTO/JNI вход к C++ правилам вещества, массы и валидации.',
     'Не дублировать формулы в Java и не выводить физическое вещество из visual material.',
     'tools/matter_foundation/README_RU.md'),
    ('vfx', 'tools/java/com/solum/engine/vfx/SolumVfxAuthoringCli.java', 'main',
     'Для authoring использовать существующие vfx.catalog/open/edit/save/preview инструменты MCP.',
     'Cold authoring, admission и GPU execution — разные уровни. Сессии требуют persistent stdio.',
     'tools/mcp_server/VFX_AUTHORING.md'),
    ('editor', JAVA+'editor/SolumAuthoringOperationV1.java', 'execute',
     'Typed Dispatcher направляет команду существующему доменному владельцу.',
     'Реальный engine.catalog задаёт операции и права; Dispatcher не является gameplay VM.',
     'tools/mcp_server/AUTHORING_CORE.md'),
)


def catalogue():
    sources, rows, facades = {}, [], []
    ids = set()
    for api_id, owner, symbol, purpose, access, check in ENTRIES:
        if api_id in ids:
            raise ValueError('API_INDEX_DUPLICATE_ID:' + api_id)
        ids.add(api_id)
        path = ROOT / owner
        raw = path.read_bytes()
        if len(raw) > 512 * 1024:
            raise ValueError('API_INDEX_SOURCE_LIMIT:' + owner)
        code = re.sub(r'/\*.*?\*/|//[^\n]*', '', raw.decode('utf-8'), flags=re.S)
        # Navigation-only presence check, not a C++ parser. Empty braced default
        # arguments are legal; do not reject a real published method for `={}`.
        if not re.search(r'\b' + re.escape(symbol)
                         + r'\s*\((?:[^;{}]|\{\})*\)\s*(?:const\s*)?(?:noexcept\s*)?(?:throws[^;{}]+)?\{', code):
            raise ValueError('API_INDEX_SYMBOL_STALE:' + api_id)
        if not (ROOT / check).is_file():
            raise ValueError('API_INDEX_CHECK_MISSING:' + api_id)
        sources[owner] = hashlib.sha256(raw).hexdigest()
        rows.append(dict(id=api_id, owner=owner, symbol=symbol, purpose_ru=purpose,
            access=access, blueprint_binding='NOT_EXPOSED_BY_THIS_INDEX', check=check,
            evidence='SOURCE_SYMBOL_AND_CHECK_EXIST_NOT_RUNTIME_OR_VISUAL_ACCEPTANCE'))
    for module, owner, symbol, purpose, caution, document in FACADES:
        raw=(ROOT/owner).read_bytes()
        code=re.sub(r'/\*.*?\*/|//[^\n]*', '', raw.decode('utf-8'), flags=re.S)
        if not re.search(r'\b'+re.escape(symbol)+r'\s*\([^;{}]*\)\s*(?:throws[^;{}]+)?(?:\{|;)',code):
            raise ValueError('API_FACADE_SYMBOL_STALE:'+module)
        if not (ROOT/document.split('#',1)[0]).is_file():
            raise ValueError('API_FACADE_DOCUMENT_MISSING:'+module)
        sources[owner]=hashlib.sha256(raw).hexdigest()
        facades.append(dict(id=module,subsystem='environment_uds' if module=='environment_apply' else module,
            owner=owner,entry_symbol=symbol,purpose_ru=purpose,
            caution_ru=caution,documentation=document,
            evidence='REVIEWED_ROUTING_NOT_RUNTIME_ACCEPTANCE'))
    try:
        from .engine_source_inventory import describe
    except ImportError:
        from engine_source_inventory import describe
    return dict(schema='solum.engine.api-index/v1', functions=rows, source_sha256=sources,
        facades=facades,
        source_inventory=describe(),
        contract='tools/mcp_server/ENGINE_API_INDEX.md',
        authoritative_catalogues={'engine': 'engine.catalog', 'vfx': 'vfx.catalog'},
        coverage=dict(indexed=len(rows), scope='current_resource_package_spatial_animation_slice',
            whole_engine='NOT_INVENTORIED', animation='BOUNDED_IK_TRS_PROFILE_MATH_CHECKS',
            terrain_navmesh='NOT_ASSESSED_IN_THIS_SLICE'),
        rules=['Lookup owner before adding a new implementation.',
            'Get live permission-filtered operation shapes from engine.catalog.',
            'An index entry does not grant MCP or Blueprint execution.',
            'Implementation evidence and source declarations are separate.'])
