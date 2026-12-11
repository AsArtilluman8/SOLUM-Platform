#!/usr/bin/env python3
"""Bounded source-contract regression; NOT Android UI/runtime acceptance."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
activity=ROOT/'apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java'
overlay=ROOT/'tools/ui_qt_probe/android/SolumQtEditorOverlay.java'
native=ROOT/'tools/ui_qt_probe/android/host_main.cpp'
a=activity.read_text();o=overlay.read_text();n=native.read_text();checks=[]
def check(name,ok):
    checks.append(dict(check=name,status='PASS' if ok else 'FAIL'))
def body(text,start,end):return text[text.index(start):text.index(end,text.index(start))]
opening=body(o,'public void open()', 'private void deliver(')
check('CONTENT_BEFORE_NATIVE_ATTACH',opening.index('view.loadContent(')<opening.index('root.addView('))
check('CONTENT_OWNS_LISTENER_BEFORE_LOAD',opening.index('loadedContent.setStatusChangeListener(statusListener)')<opening.index('view.loadContent(loadedContent)'))
check('STRONG_CONTENT_LIFETIME','private QtQuickViewContent loadedContent;' in o and 'loadedContent.setStatusChangeListener(null)' in o)
check('NO_FALSE_TIMEOUT_WHEN_PUBLIC_STATUS_READY','QtQmlStatus actual=view.getStatus()' in opening and 'QT_CALLBACK_STATE_RECONCILED' in opening)
check('TRANSPARENT_VISIBLE_BOOTSTRAP','view.setAlpha(0f)' in opening and 'view.setVisibility(View.INVISIBLE)' not in opening)
check('INPUT_REQUIRES_READY_REQUEST_AND_RESUME','if(!ready || !requested || !resumed)return false;' in opening)
visibility=body(o,'private void updateVisibility()', 'private void fail(')
check('VISIBLE_NOT_READY_BOOTSTRAP_AND_READY_PRESENTATION','!ready && requested && resumed' in visibility and 'view.setAlpha(visible ? 1f : 0f)' in visibility)
entry=body(a,'private void openQtEditor()', 'private void recordQtEditorStartup(')
check('NO_FAKE_ANDROID_RESUME','if(qtEditorActivityResumed)qtEditorOverlay.onResume()' in entry)
check('EARLY_QT_BOOTSTRAP',body(a,'protected void onCreate(', 'protected void onResume(').rfind('openQtEditor()')>=0)
startup=body(a,'protected void onCreate(', 'protected void onResume(')
check('COLD_QT_START_DEFERS_VIEWER_IBL_LEVEL_AND_SCAN',all(x in startup for x in (
    'qtProjectBootDeferred=BuildConfig.SOLUM_QT_EDITOR',
    'if(!qtProjectBootDeferred)createViewer();','if(!qtProjectBootDeferred)restorePersistedIbl();',
    'if(!qtProjectBootDeferred)loadModel();','if(!qtProjectBootDeferred)scanDownloadForAssets("startup");')))
check('COLD_PICKER_NOT_OBSCURED_BY_LAB_COVER','if(gameplayLabStartupRequested && BuildConfig.SOLUM_QT_EDITOR&&!qtProjectBootDeferred)' in startup)
check('EXPLICIT_SOURCE_REMAINS_USABLE_WITH_NO_AUTO_LEVEL','reloadButton.setOnClickListener(v -> openSourceSceneExplicitly())' in startup
    and 'qtProjectBootDeferred=false;createViewer()' in body(a,'private void openSourceSceneExplicitly()', 'private void startQtProjectBootstrap('))
empty=body(a,'private void createViewer(boolean initializeSceneSystems)', 'private void setupP63EnvironmentRuntime()')
check('EMPTY_VIEWER_RETURNS_BEFORE_SCENE_ENVIRONMENT_SYSTEMS',empty.index('if(!initializeSceneSystems)')<empty.index('createEnvironmentFallback()')<empty.index('setupP63EnvironmentRuntime()'))
cleanup=body(a,'private void releaseProjectBootstrapSurface()', 'private void createViewer()')
check('BOOTSTRAP_CLEANUP_NOT_TERMINAL_ACTIVITY_TEARDOWN','destroyViewerResources()' in cleanup and 'destroyed = true' not in cleanup and 'releaseFilamentResources()' not in cleanup)
check('SELECTED_SOURCE_ADMITTED_BEFORE_BOOTSTRAP_LOAD',a.index('data=qtProjectSceneBridge.admitBootstrap(')<a.index('startQtProjectBootstrap(request);'))
check('FAILED_SELECTED_SOURCE_NO_DEFAULT_MEADOW_SUBSTITUTE','if(qtProjectBootstrapRequest!=null){failQtProjectBootstrap("PROJECT_BOOTSTRAP_MAP_ACTIVATION_FAILED");return;}' in a)
boot=body(a,'private void prepareRenderBackendBoot()', 'private Engine createRequestedFilamentEngine()')
check('ONE_TIME_VULKAN_MIGRATION_NOT_CRASH_GUARD_REMOVAL',boot.index('PREF_EDITOR_VULKAN_BOOT_VERSION')<boot.index('PREVIOUS_PROCESS_EXIT_BEFORE_FIRST_PRESENT') and 'RECOVERING_OPENGL' in boot)
check('HOME_WITHOUT_ENGINE_DOES_NOT_ARM_FALSE_VULKAN_CRASH', '.putString(PREF_RENDER_BACKEND_BOOT_STATE, "IN_PROGRESS")' not in boot
    and 'putString(PREF_RENDER_BACKEND_BOOT_STATE,"IN_PROGRESS")' in body(a,'private Engine createRequestedFilamentEngine()', 'private void verifyRenderBackendAfterPresentedFrame()'))
check('KNOWN_ABORT_BEFORE_FIRST_PRESENT_DISARMS_ONLY_AFTER_CLEANUP',cleanup.index('destroyViewerResources()')<cleanup.index('CANCELLED_BEFORE_FIRST_PRESENT'))
check('LAB_RESIDENCY_AND_PRESENT_BEFORE_REVEAL','if(laboratoryStartupCover!=null && gameplayLabActive' in a and 'modelViewer.getProgress()>=0.9999f' in a and 'finishLaboratoryStartup("LAB_FIRST_PRESENTED_FRAME")' in a)
check('LAB_IS_PRIMARY_STAGE_NOT_MEADOW_FIRST','directLab ? P63_GAMEPLAY_LAB_STAGE_ASSET_PATH' in a and 'sceneRuntimeCore.initializeSceneStage(stageData,stagePath,expectedStageHash)' in a)
check('LAB_SKIPS_MEADOW_VEGETATION','if (!sharedSourceRuntime && !directLab) syncPremiumGrassForScene()' in a)
check('OVERLAY_RELOAD_ONLY_FROM_MEADOW','if(!gameplayLabPrimaryStage)modelViewer.loadGameplayLabOverlayGlb(overlay)' in a)
check('EXPLICIT_STARTUP_TIMEOUT_FALLBACK','STARTUP_TIMEOUT_SOURCE_FALLBACK' in a and 'LAB_DEPENDENCY_TIMEOUT_SOURCE_FALLBACK' in a)
check('EXPORT_QT_STARTUP_AND_LOGS','"qt_editor_startup.json"' in a and '"qt_process_log_tail.txt"' in a)
check('OWN_PID_BOUNDED_LOGGING','"--pid",Integer.toString(android.os.Process.myPid())' in a and 'new byte[32768]' in a and '1500,java.util.concurrent.TimeUnit.MILLISECONDS' in a)
check('NATIVE_STARTUP_MILESTONES',all(x in n for x in ('MAIN_ENTER','APPLICATION_CONSTRUCTED','PRIVATE_STORAGE_UNAVAILABLE','SINGLETONS_READY_ENTER_EVENT_LOOP')))
receipt=dict(owner='QT_STARTUP_SOURCE_CONTRACT',status='PASS_SOURCE_NOT_RUNTIME' if all(x['status']=='PASS' for x in checks) else 'FAIL',
    source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (activity,overlay,native)},
    checks=checks,android_ready='UNAVAILABLE_UNTIL_OWNER_INSTALL',visual='UNAVAILABLE')
out=ROOT/'_work/ui_engine_build/startup_contract_20261115';out.mkdir(exist_ok=True)
(out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(dict(status=receipt['status'],checks=len(checks))))
raise SystemExit(0 if receipt['status']=='PASS_SOURCE_NOT_RUNTIME' else 1)
