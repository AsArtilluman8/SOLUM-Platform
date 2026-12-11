"""UE 5.1.1 public SimCache capture; raw typed attributes, not simulated substitutes."""

HEADER = '''
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString CaptureRuntime(UNiagaraSystem* System, const FString& OutputDirectory, int32 Frames, float DeltaSeconds, int32 SeedOffset);
'''

OWNER_HEADER = '''
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString CaptureOwnerRuntime(UClass* ActorClass, const FString& OutputDirectory, const FString& ScenarioJson, int32 Frames, float DeltaSeconds);
'''

CPP = r'''
#include "NiagaraSimCache.h"
#include "NiagaraComponent.h"
#include "NiagaraEmitter.h"
#include "NiagaraEmitterHandle.h"
#include "NiagaraSystem.h"
#include "NiagaraScript.h"
#include "NiagaraModule.h"
#include "NiagaraShaderCompilationManager.h"
#include "Modules/ModuleManager.h"
#include "NiagaraRendererProperties.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "GameFramework/Actor.h"
#include "Misc/Base64.h"
#include "Misc/FileHelper.h"
#include "HAL/FileManager.h"
#include "RenderingThread.h"
#include "RHI.h"
#include "DynamicRHI.h"
#include "UObject/SavePackage.h"
#include "Engine/SceneCapture2D.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "TextureResource.h"
#include "ImageUtils.h"
#include "ShaderCompiler.h"
#include "Materials/MaterialInterface.h"
#include "GameFramework/WorldSettings.h"
#include "Misc/App.h"
#include "FXSystem.h"
#include "SceneInterface.h"
#include "NiagaraGpuComputeDispatchInterface.h"
#include "Policies/CondensedJsonPrintPolicy.h"

namespace SolumRuntimeCapture
{
    TSharedRef<FJsonObject> Readiness(UNiagaraSystem* System)
    {
        auto Result = MakeShared<FJsonObject>();
        TArray<TSharedPtr<FJsonValue>> Reasons, Emitters;
        auto Reject = [&](const FString& Reason) { Reasons.Add(MakeShared<FJsonValueString>(Reason)); };
        auto ScriptTruth = [](UNiagaraScript* Script, bool GPU)
        {
            auto Row = MakeShared<FJsonObject>();
            Row->SetStringField(TEXT("script"), GetPathNameSafe(Script));
            Row->SetBoolField(TEXT("present"), Script != nullptr);
            if (Script)
            {
                Row->SetBoolField(TEXT("including_gpu"), GPU);
                Row->SetBoolField(TEXT("pending"), Script->IsScriptCompilationPending(GPU));
                Row->SetBoolField(TEXT("compilation_succeeded"), Script->DidScriptCompilationSucceed(GPU));
            }
            return Row;
        };
        Result->SetBoolField(TEXT("can_render"), FApp::CanEverRender());
        if (!FApp::CanEverRender()) Reject(TEXT("CANNOT_RENDER"));
        UNiagaraScript* Spawn = System->GetSystemSpawnScript();
        UNiagaraScript* Update = System->GetSystemUpdateScript();
        Result->SetObjectField(TEXT("system_spawn"), ScriptTruth(Spawn, false));
        Result->SetObjectField(TEXT("system_update"), ScriptTruth(Update, false));
        if (!Spawn || !Update) Reject(TEXT("SYSTEM_SCRIPT_MISSING"));
        if (System->HasOutstandingCompilationRequests(false)) Reject(TEXT("SYSTEM_VM_COMPILATION_PENDING"));
        Result->SetBoolField(TEXT("including_gpu_pending"), System->HasOutstandingCompilationRequests(true));
        if (System->GetEmitterHandles().Num() != System->GetEmitterCompiledData().Num()) Reject(TEXT("EMITTER_COMPILED_DATA_COUNT_MISMATCH"));
        if ((Spawn && Spawn->IsScriptCompilationPending(false)) || (Update && Update->IsScriptCompilationPending(false))) Reject(TEXT("SYSTEM_SCRIPT_PENDING"));
        if (Spawn && Update && Spawn->GetVMExecutableData().Attributes != Update->GetVMExecutableData().Attributes) Reject(TEXT("SYSTEM_DATASET_ATTRIBUTES_MISMATCH"));
        for (const FNiagaraEmitterHandle& Handle : System->GetEmitterHandles())
        {
            auto Row = MakeShared<FJsonObject>();
            Row->SetStringField(TEXT("handle"), Handle.GetId().ToString());
            Row->SetStringField(TEXT("name"), Handle.GetName().ToString());
            Row->SetBoolField(TEXT("enabled"), Handle.GetIsEnabled());
            if (FVersionedNiagaraEmitterData* Data = Handle.GetEmitterData())
            {
                const bool GPU = Data->SimTarget == ENiagaraSimTarget::GPUComputeSim;
                Row->SetBoolField(TEXT("gpu"), GPU);
                TArray<UNiagaraScript*> Scripts;
                Data->GetScripts(Scripts, false, false);
                TArray<TSharedPtr<FJsonValue>> Truth;
                for (UNiagaraScript* Script : Scripts)
                    Truth.Add(MakeShared<FJsonValueObject>(ScriptTruth(Script, GPU && Script == Data->GetGPUComputeScript())));
                Row->SetArrayField(TEXT("scripts"), Truth);
                const bool Ready = (!GPU || Data->GetGPUComputeScript()) && Data->IsReadyToRun();
                Row->SetBoolField(TEXT("ready"), Ready);
                if (!Ready) Reject(TEXT("EMITTER_NOT_READY:") + Handle.GetId().ToString());
            }
            else Row->SetStringField(TEXT("data"), TEXT("UNAVAILABLE"));
            Emitters.Add(MakeShared<FJsonValueObject>(Row));
        }
        Result->SetArrayField(TEXT("emitters"), Emitters);
        Result->SetArrayField(TEXT("rejects"), Reasons);
        Result->SetBoolField(TEXT("system_ready"), System->IsReadyToRun());
        return Result;
    }
    FString SerializeFrame(const TSharedRef<FJsonObject>& Object)
    {
        FString Result;
        auto Writer = TJsonWriterFactory<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>::Create(&Result);
        FJsonSerializer::Serialize(Object, Writer);
        return Result;
    }
    template<typename T> FString Encode(const TArray<T>& Values)
    {
        return Values.Num() ? FBase64::Encode(reinterpret_cast<const uint8*>(Values.GetData()), Values.Num()*sizeof(T)) : FString();
    }
    // UE5.1 SimCache::ReadAttribute writes all particles of component 0,
    // then component 1, etc. Wire format is explicitly particle-interleaved.
    template<typename T> bool Interleave(TArray<T>& Values, int32 Count, int32 Components)
    {
        if (Count < 0 || Components < 0 || Values.Num() != static_cast<int64>(Count)*Components) return false;
        if (Count <= 1 || Components <= 1) return true;
        TArray<T> Result;
        Result.SetNumUninitialized(Values.Num());
        for (int32 Particle=0; Particle<Count; ++Particle)
            for (int32 C=0; C<Components; ++C)
                Result[Particle*Components+C] = Values[C*Count+Particle];
        Values = MoveTemp(Result);
        return true;
    }
}

FString USolumNiagaraTruthLibrary::CaptureRuntime(UNiagaraSystem* System, const FString& OutputDirectory, int32 Frames, float DeltaSeconds, int32 SeedOffset)
{
    auto Out = MakeShared<FJsonObject>();
    Out->SetStringField(TEXT("schema"), TEXT("SOLUM_UE51_RUNTIME_CAPTURE_V1"));
    Out->SetStringField(TEXT("system"), GetPathNameSafe(System));
    if (!System || Frames < 1 || Frames > 1200 || DeltaSeconds <= 0 || DeltaSeconds > 0.1f || !GDynamicRHI)
    {
        Out->SetStringField(TEXT("status"), TEXT("INVALID_INPUT_OR_RENDER_BACKEND"));
        return SerializeTruth(Out);
    }
    Out->SetStringField(TEXT("rhi"), GDynamicRHI->GetName());
    Out->SetNumberField(TEXT("timestep"), DeltaSeconds);
    Out->SetNumberField(TEXT("seed_offset"), SeedOffset);
    Out->SetStringField(TEXT("seed_contract"), TEXT("Original emitter deterministic flags/seeds preserved; offset recorded, repeatability NOT assumed"));
    Out->SetStringField(TEXT("context"), TEXT("ISOLATED_GAME_WORLD_IDENTITY_TRANSFORM_NO_BLUEPRINT_INPUTS"));
    Out->SetStringField(TEXT("events"), TEXT("Activate at t=0; Deactivate after requested active steps; capture up to 240 additional fade/death steps; post-simulation states, NOT internal operation trace"));
    Out->SetStringField(TEXT("external_inputs"), TEXT("UNAVAILABLE: original parent motion, sockets, scene collision/depth and user/event overrides; this fixture uses serialized defaults"));
    Out->SetStringField(TEXT("units"), TEXT("UE centimetres; stored emitter local/world space unchanged; no artistic scaling/rebasing"));
    IFileManager::Get().MakeDirectory(*OutputDirectory, true);
    // One bounded receipt overwritten at each boundary, not an unbounded trace.
    // It survives native process exit before the final return reaches Python.
    auto Phase = [&](const TCHAR* Name, int32 Step = -1)
    {
        auto Receipt = MakeShared<FJsonObject>();
        Receipt->SetStringField(TEXT("system"), GetPathNameSafe(System));
        Receipt->SetStringField(TEXT("owner"), TEXT("UE_RUNTIME_CAPTURE"));
        Receipt->SetStringField(TEXT("phase"), Name);
        Receipt->SetNumberField(TEXT("step"), Step);
        Receipt->SetStringField(TEXT("meaning"), TEXT("Entered boundary; completion requires subsequent receipt, not assumed"));
        return FFileHelper::SaveStringToFile(SolumRuntimeCapture::SerializeFrame(Receipt),
            *(OutputDirectory / TEXT("capture_phase.json")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
    };
    if (!Phase(TEXT("COMPILATION")))
    {
        Out->SetStringField(TEXT("status"), TEXT("CAPTURE_INITIALIZATION_FAILED"));
        Out->SetStringField(TEXT("reason"), TEXT("DURABLE_PHASE_WRITE_FAILED"));
        return SerializeTruth(Out);
    }
    System->RequestCompile(false);
    System->WaitForCompilationComplete(false, false);
    if (GShaderCompilingManager) GShaderCompilingManager->FinishAllCompilation();
    // UE5.1 collects GPU shader scripts BEFORE draining VM compilation.
    // First finish VM, then wait the now-current GPU scripts explicitly.
    auto ReadinessBeforeGPUWait = SolumRuntimeCapture::Readiness(System);
    Out->SetObjectField(TEXT("readiness_before_gpu_wait"), ReadinessBeforeGPUWait);
    FFileHelper::SaveStringToFile(SerializeTruth(Out), *(OutputDirectory / TEXT("readiness_before_gpu_wait.json")));
    // BeginCompileShaderMap only enqueues HLSL generation. A blocking Python
    // commandlet doesn't tick NiagaraEditor's queue processor automatically.
    // Use its registered public runtime delegate, not an invented ready flag.
    FModuleManager::LoadModuleChecked<IModuleInterface>(TEXT("NiagaraEditor"));
    INiagaraModule& NiagaraModule = FModuleManager::LoadModuleChecked<INiagaraModule>(TEXT("Niagara"));
    NiagaraModule.ProcessShaderCompilationQueue();
    Out->SetBoolField(TEXT("gpu_queue_processed"), true);
    System->WaitForCompilationComplete(true, false);
    if (GShaderCompilingManager) GShaderCompilingManager->FinishAllCompilation();
    GNiagaraShaderCompilationManager.ProcessAsyncResults();
    FlushRenderingCommands();
    auto ReadinessAfterGPUWait = SolumRuntimeCapture::Readiness(System);
    Out->SetObjectField(TEXT("readiness_after_gpu_wait"), ReadinessAfterGPUWait);
    FFileHelper::SaveStringToFile(SerializeTruth(Out), *(OutputDirectory / TEXT("readiness_after_gpu_wait.json")));
    const UWorld::InitializationValues WorldParameters = UWorld::InitializationValues().AllowAudioPlayback(false).RequiresHitProxies(false).CreatePhysicsScene(true).CreateNavigation(false).CreateAISystem(false).ShouldSimulatePhysics(false).SetTransactional(false);
    Phase(TEXT("WORLD_CREATE"));
    UWorld* World = UWorld::CreateWorld(EWorldType::Game, false, FName(TEXT("SolumRuntimeCaptureWorld")), nullptr, true, ERHIFeatureLevel::SM5, &WorldParameters);
    if (!World) { Out->SetStringField(TEXT("status"), TEXT("WORLD_CREATION_FAILED")); return SerializeTruth(Out); }
    World->AddToRoot();
    FWorldContext& Context = GEngine->CreateNewWorldContext(EWorldType::Game);
    Context.SetCurrentWorld(World);
    // UE5.1 World.cpp:8135 intentionally leaves commandlet FXSystem null even
    // with AllowCommandletRendering. Use the same public factory, owned and
    // destroyed by this isolated UWorld; never alter global commandlet flags.
    const bool CreatedCommandletFX = IsRunningCommandlet() && FApp::CanEverRender() && World->Scene && !World->FXSystem;
    Phase(TEXT("WORLD_FX_CREATE"));
    if (CreatedCommandletFX)
        World->FXSystem = FFXSystemInterface::Create(World->Scene->GetFeatureLevel(), World->Scene);
    FlushRenderingCommands();
    auto Initialization = MakeShared<FJsonObject>();
    Initialization->SetBoolField(TEXT("commandlet"), IsRunningCommandlet());
    Initialization->SetBoolField(TEXT("can_render"), FApp::CanEverRender());
    Initialization->SetBoolField(TEXT("fx_created_for_commandlet"), CreatedCommandletFX);
    Initialization->SetBoolField(TEXT("fx_system_present"), World->FXSystem != nullptr);
    Initialization->SetBoolField(TEXT("compute_dispatch_present"), FNiagaraGpuComputeDispatchInterface::Get(World) != nullptr);
    Out->SetObjectField(TEXT("initialization"), Initialization);
    if (!World->FXSystem || !FNiagaraGpuComputeDispatchInterface::Get(World))
    {
        Out->SetStringField(TEXT("status"), TEXT("CAPTURE_INITIALIZATION_FAILED"));
        Out->SetStringField(TEXT("reason"), TEXT("WORLD_FX_COMPUTE_DISPATCH_UNAVAILABLE"));
        World->DestroyWorld(false);
        GEngine->DestroyWorldContext(World);
        World->RemoveFromRoot();
        return SerializeTruth(Out);
    }
    Phase(TEXT("WORLD_BEGIN_PLAY"));
    World->InitializeActorsForPlay(FURL());
    World->BeginPlay();
    World->GetWorldSettings()->NotifyBeginPlay();
    AActor* Actor = World->SpawnActor<AActor>();
    UNiagaraComponent* Component = NewObject<UNiagaraComponent>(Actor);
    Actor->SetRootComponent(Component);
    Actor->AddInstanceComponent(Component);
    Component->SetAutoActivate(false);
    Component->SetForceSolo(true);
    Component->SetAllowScalability(false);
    Component->SetRandomSeedOffset(SeedOffset);
    Component->SetAsset(System);
    Phase(TEXT("COMPONENT_REGISTER"));
    Component->RegisterComponent();
    Phase(TEXT("COMPONENT_ACTIVATE"));
    Component->Activate(true);
    Initialization->SetBoolField(TEXT("system_ready_to_run"), System->IsReadyToRun());
    Initialization->SetBoolField(TEXT("component_registered"), Component->IsRegistered());
    Initialization->SetBoolField(TEXT("component_active"), Component->IsActive());
    Initialization->SetBoolField(TEXT("controller_present"), Component->GetSystemInstanceController().IsValid());
    static int32 CaptureSerial = 0;
    UPackage* CachePackage = CreatePackage(*FString::Printf(TEXT("/Game/SolumCaptured/Cache_%d"), ++CaptureSerial));
    UNiagaraSimCache* Cache = NewObject<UNiagaraSimCache>(CachePackage, TEXT("Cache"), RF_Public|RF_Standalone);
    Cache->AddToRoot();
    Phase(TEXT("CAMERA_CREATE"));
    ASceneCapture2D* Camera = World->SpawnActor<ASceneCapture2D>();
    Camera->SetActorLocation(FVector(800,-800,400));
    Camera->SetActorRotation(FRotator(-19.5f,135,0));
    UTextureRenderTarget2D* Target = NewObject<UTextureRenderTarget2D>(Camera);
    Target->InitAutoFormat(512,512);
    Camera->GetCaptureComponent2D()->TextureTarget = Target;
    Camera->GetCaptureComponent2D()->bCaptureEveryFrame = false;
    Camera->GetCaptureComponent2D()->bCaptureOnMovement = false;
    Camera->GetCaptureComponent2D()->CaptureSource = ESceneCaptureSource::SCS_FinalColorLDR;
    Camera->GetCaptureComponent2D()->FOVAngle = 60;
    Out->SetStringField(TEXT("camera"), TEXT("512x512; UE cm location=(800,-800,400), rotation=(-19.5,135,0),FOV60,FinalColorLDR; empty scene; NOT author's preview lighting"));
    FNiagaraSimCacheCreateParameters Parameters;
    Parameters.AttributeCaptureMode = ENiagaraSimCacheAttributeCaptureMode::All;
    Parameters.bAllowRebasing = false;
    Parameters.bAllowDataInterfaceCaching = true;
    Phase(TEXT("CACHE_BEGIN_WRITE"));
    bool Began = Cache->BeginWrite(Parameters, Component);
    Initialization->SetBoolField(TEXT("cache_begin_write"), Began);
    if (!Began)
    {
        Out->SetStringField(TEXT("status"), TEXT("CAPTURE_INITIALIZATION_FAILED"));
        Out->SetStringField(TEXT("reason"), TEXT("CACHE_BEGINWRITE_FAILED"));
        Component->DestroyComponent();
        Cache->RemoveFromRoot();
        FlushRenderingCommands();
        World->DestroyWorld(false);
        GEngine->DestroyWorldContext(World);
        World->RemoveFromRoot();
        return SerializeTruth(Out);
    }
    int32 Written = 0;
    int64 ParticleSamples = 0;
    TArray<TSharedPtr<FJsonValue>> Failures;
    TArray<TSharedPtr<FJsonValue>> Metadata;
    int32 CacheChunk = 0;
    int32 Images = 0;
    auto SaveChunk = [&]()
    {
        FSavePackageArgs Args;
        Args.TopLevelFlags = RF_Public|RF_Standalone;
        Args.SaveFlags = SAVE_NoError;
        const FString Path = OutputDirectory / FString::Printf(TEXT("cache_%04d.uasset"), CacheChunk++);
        return UPackage::SavePackage(CachePackage, Cache, *Path, Args);
    };
    Phase(TEXT("RENDERER_METADATA"));
    for (const FNiagaraEmitterHandle& Handle : System->GetEmitterHandles())
    {
        if (!Handle.GetIsEnabled()) continue;
        auto Emitter = MakeShared<FJsonObject>();
        Emitter->SetStringField(TEXT("emitter_handle"), Handle.GetId().ToString());
        Emitter->SetStringField(TEXT("emitter_name"), Handle.GetName().ToString());
        Emitter->SetStringField(TEXT("cache_emitter_name"), Handle.GetUniqueInstanceName());
        if (const FVersionedNiagaraEmitterData* Data = Handle.GetEmitterData())
        {
            Emitter->SetNumberField(TEXT("sim_target"), static_cast<int32>(Data->SimTarget));
            Emitter->SetBoolField(TEXT("local_space"), Data->bLocalSpace);
            Emitter->SetBoolField(TEXT("deterministic"), Data->bDeterminism);
            Emitter->SetNumberField(TEXT("authored_seed"), Data->RandomSeed);
            TArray<TSharedPtr<FJsonValue>> Renderers;
            for (UNiagaraRendererProperties* Renderer : Data->GetRenderers())
            {
                auto Row = MakeShared<FJsonObject>();
                Row->SetStringField(TEXT("owner"), GetPathNameSafe(Renderer));
                Row->SetStringField(TEXT("class"), Renderer->GetClass()->GetPathName());
                Row->SetObjectField(TEXT("properties"), SolumProperties(Renderer->GetClass(), Renderer, Renderer));
                Renderers.Add(MakeShared<FJsonValueObject>(Row));
            }
            Emitter->SetArrayField(TEXT("renderers"), Renderers);
        }
        Metadata.Add(MakeShared<FJsonValueObject>(Emitter));
    }
    Out->SetArrayField(TEXT("emitters"), Metadata);
    Phase(TEXT("MATERIAL_METADATA"));
    TArray<UMaterialInterface*> UsedMaterials;
    Component->GetUsedMaterials(UsedMaterials);
    TArray<TSharedPtr<FJsonValue>> MaterialPaths;
    for (UMaterialInterface* Material : UsedMaterials)
        MaterialPaths.Add(MakeShared<FJsonValueString>(GetPathNameSafe(Material)));
    Out->SetArrayField(TEXT("runtime_materials"), MaterialPaths);
    const int32 CaptureSteps = Frames+240;
    for (int32 Step=0; Began && Step<CaptureSteps; ++Step)
    {
        if (Step==Frames) Component->Deactivate();
        ++GFrameCounter;
        FApp::SetDeltaTime(DeltaSeconds);
        FApp::SetCurrentTime((Step+1)*static_cast<double>(DeltaSeconds));
        Phase(TEXT("WORLD_TICK"), Step);
        World->Tick(LEVELTICK_All, DeltaSeconds);
        Phase(TEXT("END_OF_FRAME"), Step);
        World->SendAllEndOfFrameUpdates();
        FlushRenderingCommands();
        // A normal render each simulation step initializes GSystemTextures and
        // executes FX with this real view before any offline fallback/readback.
        // UE's offline flush alone can dereference an uninitialized StencilDummy.
        // This isolated view still is NOT the author's world/depth/Blueprint.
        Phase(TEXT("SCENE_CAPTURE"), Step);
        Camera->GetCaptureComponent2D()->CaptureScene();
        FlushRenderingCommands();
        // ImmediateReadback waits for readback ONLY, not pending simulation.
        // An offline fallback can still execute outside a view context if any
        // pending ticks remain; its scene-dependent parity is not assumed.
        Phase(TEXT("GPU_FLUSH"), Step);
        FNiagaraGpuComputeDispatchInterface::Get(World)->FlushAndWait_GameThread();
        Phase(TEXT("CACHE_WRITE_FRAME"), Step);
        const bool Accepted = Cache->WriteFrame(Component);
        auto Frame = MakeShared<FJsonObject>();
        Frame->SetNumberField(TEXT("step"), Step);
        Frame->SetStringField(TEXT("attribute_layout"), TEXT("PARTICLE_AOS_V2"));
        Frame->SetNumberField(TEXT("world_time"), World->GetTimeSeconds());
        Frame->SetBoolField(TEXT("cache_frame_accepted"), Accepted);
        Frame->SetBoolField(TEXT("component_active"), Component->IsActive());
        Frame->SetBoolField(TEXT("component_complete"), Component->IsComplete());
        Frame->SetStringField(TEXT("component_transform"), Component->GetComponentTransform().ToString());
        if (Accepted)
        {
            const int32 Index = Cache->GetNumFrames()-1;
            Frame->SetNumberField(TEXT("cache_index"), Index);
            Frame->SetNumberField(TEXT("cache_start_age"), Cache->GetStartSeconds());
            Frame->SetNumberField(TEXT("cache_duration"), Cache->GetDurationSeconds());
            TArray<TSharedPtr<FJsonValue>> Emitters;
            Phase(TEXT("ATTRIBUTE_READBACK"), Step);
            for (int32 E=-1; E<Cache->GetNumEmitters(); ++E)
            {
                FName Name = E<0 ? NAME_None : Cache->GetEmitterName(E);
                const int32 Count = Cache->GetEmitterNumInstances(E, Index);
                auto Row = MakeShared<FJsonObject>();
                Row->SetNumberField(TEXT("emitter_index"), E);
                Row->SetStringField(TEXT("emitter_name"), Name.ToString());
                Row->SetNumberField(TEXT("instances"), Count);
                if (E>=0) ParticleSamples += Count;
                TArray<TSharedPtr<FJsonValue>> Attributes;
                Cache->ForEachEmitterAttribute(E, [&](const FNiagaraSimCacheVariable& Variable)
                {
                    TArray<float> Floats; TArray<FFloat16> Halfs; TArray<int32> Ints;
                    Cache->ReadAttribute(Floats, Halfs, Ints, Variable.Variable.GetName(), Name, Index);
                    const bool PackedFloats = SolumRuntimeCapture::Interleave(Floats, Count, Variable.FloatCount);
                    const bool PackedHalfs = SolumRuntimeCapture::Interleave(Halfs, Count, Variable.HalfCount);
                    const bool PackedInts = SolumRuntimeCapture::Interleave(Ints, Count, Variable.Int32Count);
                    auto A = MakeShared<FJsonObject>();
                    A->SetStringField(TEXT("name"), Variable.Variable.GetName().ToString());
                    A->SetNumberField(TEXT("float_components"), Variable.FloatCount);
                    A->SetNumberField(TEXT("half_components"), Variable.HalfCount);
                    A->SetNumberField(TEXT("int_components"), Variable.Int32Count);
                    A->SetStringField(TEXT("float32_le_aos_base64"), SolumRuntimeCapture::Encode(Floats));
                    A->SetStringField(TEXT("float16_le_aos_base64"), SolumRuntimeCapture::Encode(Halfs));
                    A->SetStringField(TEXT("int32_le_aos_base64"), SolumRuntimeCapture::Encode(Ints));
                    const bool ShapeOK = PackedFloats && PackedHalfs && PackedInts;
                    A->SetBoolField(TEXT("shape_valid"), ShapeOK);
                    if (!ShapeOK) Failures.Add(MakeShared<FJsonValueString>(Name.ToString()+TEXT(":")+Variable.Variable.GetName().ToString()+TEXT(":SHAPE_MISMATCH")));
                    Attributes.Add(MakeShared<FJsonValueObject>(A));
                    return true;
                });
                Row->SetArrayField(TEXT("attributes"), Attributes);
                Row->SetStringField(TEXT("identity_rule"), TEXT("Use exported ID/UniqueID ONLY after validation; array index NOT persistent ID. Missing ID/birth/death within a timestep UNAVAILABLE"));
                Emitters.Add(MakeShared<FJsonValueObject>(Row));
            }
            Frame->SetArrayField(TEXT("emitters"), Emitters);
            ++Written;
        }
        const FString Path = OutputDirectory / TEXT("frames.jsonl");
        Phase(TEXT("FRAME_FILE_WRITE"), Step);
        if (!FFileHelper::SaveStringToFile(SolumRuntimeCapture::SerializeFrame(Frame)+TEXT("\n"), *Path, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM, &IFileManager::Get(), FILEWRITE_Append))
        { Failures.Add(MakeShared<FJsonValueString>(TEXT("FRAME_FILE_WRITE_FAILED"))); break; }
        if ((Step%4)==0)
        {
            // Read this step's already rendered target; image output is 15Hz,
            // simulation/render advancement is 60Hz (never advance twice).
            Phase(TEXT("REFERENCE_READBACK"), Step);
            TArray<FColor> Pixels;
            if (Target->GameThread_GetRenderTargetResource()->ReadPixels(Pixels) && Pixels.Num()==512*512)
            {
                TArray<uint8> PNG;
                FImageUtils::CompressImageArray(512,512,Pixels,PNG);
                const FString ImagePath = OutputDirectory / FString::Printf(TEXT("reference_%04d.png"), Images);
                if (FFileHelper::SaveArrayToFile(PNG,*ImagePath)) ++Images;
                else Failures.Add(MakeShared<FJsonValueString>(TEXT("REFERENCE_IMAGE_WRITE_FAILED")));
            }
            else Failures.Add(MakeShared<FJsonValueString>(TEXT("REFERENCE_PIXEL_READBACK_FAILED")));
        }
        // Streamed state retained; bound SimCache memory to 30 steps.
        if (Accepted && (Written%30)==0 && Step+1<CaptureSteps)
        {
            Phase(TEXT("CACHE_CHUNK_SAVE"), Step);
            const bool EndOK = Cache->EndWrite();
            const bool SaveOK = EndOK && SaveChunk();
            Began = SaveOK && Cache->BeginWrite(Parameters, Component);
            if (!Began) Failures.Add(MakeShared<FJsonValueString>(TEXT("CACHE_CHUNK_RESTART_FAILED")));
        }
        if (Component->IsComplete()) break;
    }
    Phase(TEXT("CACHE_END_WRITE"));
    const bool FinalChunkHadFrames = Cache->GetNumFrames()>0;
    const bool FinalChunkValid = Began && Cache->EndWrite();
    if (FinalChunkValid && FinalChunkHadFrames && !SaveChunk()) Failures.Add(MakeShared<FJsonValueString>(TEXT("FINAL_CACHE_SAVE_FAILED")));
    // Source EndWrite invalidates a zero-frame cache. After a saved 30-frame
    // chunk, normal completion on the next tick can leave precisely this empty
    // tail; it does not invalidate the already ended/saved chunks or JSON trace.
    const bool CompletedEmptyTail = Began && !FinalChunkHadFrames && Written>0 &&
        CacheChunk>0 && Component->IsComplete() && Failures.IsEmpty();
    const bool CacheValid = FinalChunkValid || CompletedEmptyTail;
    Out->SetBoolField(TEXT("final_chunk_valid"), FinalChunkValid);
    Out->SetBoolField(TEXT("completed_empty_tail"), CompletedEmptyTail);
    Out->SetBoolField(TEXT("cache_archive_valid"), CacheValid && Failures.IsEmpty());
    Out->SetBoolField(TEXT("completed_before_horizon"), Component->IsComplete());
    Out->SetStringField(TEXT("horizon"), Component->IsComplete() ? TEXT("COMPLETE_OBSERVED") : TEXT("BOUNDED_WINDOW_ONLY_FUTURE_STATE_UNAVAILABLE"));
    Phase(TEXT("SOURCE_RESTORE"));
    Component->Deactivate();
    Component->DestroyComponent();
    FlushRenderingCommands();
    Camera->GetCaptureComponent2D()->CaptureScene();
    FlushRenderingCommands();
    TArray<FColor> RestorePixels;
    if (Target->GameThread_GetRenderTargetResource()->ReadPixels(RestorePixels) && RestorePixels.Num()==512*512)
    {
        TArray<uint8> RestorePNG;
        FImageUtils::CompressImageArray(512,512,RestorePixels,RestorePNG);
        const FString RestorePath=OutputDirectory/TEXT("reference_restore.png");
        FFileHelper::SaveArrayToFile(RestorePNG,*RestorePath);
    }
    Cache->RemoveFromRoot();
    Phase(TEXT("WORLD_DESTROY"));
    World->DestroyWorld(false);
    GEngine->DestroyWorldContext(World);
    World->RemoveFromRoot();
    Out->SetNumberField(TEXT("frames_written"), Written);
    Out->SetNumberField(TEXT("particle_samples"), static_cast<double>(ParticleSamples));
    Out->SetNumberField(TEXT("reference_images"), Images);
    Out->SetNumberField(TEXT("native_cache_chunks"), CacheChunk);
    Out->SetBoolField(TEXT("cache_valid"), CacheValid);
    Out->SetArrayField(TEXT("failures"), Failures);
    Out->SetStringField(TEXT("status"), Written>0 && CacheValid && Failures.IsEmpty() ? TEXT("STATE_CAPTURED_NOT_VISUAL_PARITY") : TEXT("CAPTURE_INCOMPLETE"));
    Out->SetStringField(TEXT("data_interfaces"), TEXT("Native .uasset SimCache chunks preserve cache layout,frames,LWC,ID tables and supported DI cache storage. Arbitrary DI/custom scene providers NOT universally cached; decoding/parity still to verify"));
    Out->SetStringField(TEXT("reference_video"), Images>0 ? TEXT("PNG_SOURCE_FRAMES_CAPTURED_FFMPEG_PENDING") : TEXT("UNAVAILABLE_NO_REFERENCE_IMAGES"));
    Phase(TEXT("COMPLETE"));
    return SerializeTruth(Out);
}
'''

# The original isolated-system function remains unchanged. This second entry
# executes the actual Blueprint in ONE world; it never manually sequences layers.
OWNER_CPP = r'''
#include "EngineUtils.h"
#include "Components/SceneComponent.h"
#include "Components/DecalComponent.h"
#include "Materials/MaterialInstance.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "NiagaraSystemInstanceController.h"

namespace SolumOwnerCapture
{
    TSharedRef<FJsonObject> TransformState(const FTransform& Transform)
    {
        auto Row=MakeShared<FJsonObject>();
        const auto T=Transform.GetTranslation();const auto S=Transform.GetScale3D();const auto Q=Transform.GetRotation();
        TArray<TSharedPtr<FJsonValue>> Translation,Scale,Rotation;
        for (double Value:{double(T.X),double(T.Y),double(T.Z)}) Translation.Add(MakeShared<FJsonValueNumber>(Value));
        for (double Value:{double(S.X),double(S.Y),double(S.Z)}) Scale.Add(MakeShared<FJsonValueNumber>(Value));
        for (double Value:{double(Q.X),double(Q.Y),double(Q.Z),double(Q.W)}) Rotation.Add(MakeShared<FJsonValueNumber>(Value));
        Row->SetArrayField(TEXT("translation_cm"),Translation);Row->SetArrayField(TEXT("scale"),Scale);
        Row->SetArrayField(TEXT("quaternion_xyzw"),Rotation);return Row;
    }
    struct FTrack
    {
        TWeakObjectPtr<UNiagaraComponent> Component;
        UNiagaraSimCache* Cache = nullptr;
        UPackage* Package = nullptr;
        FString Id, Directory;
        bool Writing = false;
        int32 Written = 0, Chunks = 0;
        int64 Particles = 0;
        bool ActiveObserved = false;
        uint64 LastCapturedTick = MAX_uint64;
        TSharedPtr<FJsonObject> Metadata;
    };
    TSharedRef<FJsonObject> ComponentState(UActorComponent* Component)
    {
        auto Row = MakeShared<FJsonObject>();
        Row->SetStringField(TEXT("path"), Component->GetPathName());
        Row->SetStringField(TEXT("name"), Component->GetName());
        Row->SetStringField(TEXT("class"), Component->GetClass()->GetPathName());
        Row->SetBoolField(TEXT("active"), Component->IsActive());
        Row->SetBoolField(TEXT("registered"), Component->IsRegistered());
        if (USceneComponent* Scene = Cast<USceneComponent>(Component))
        {
            Row->SetStringField(TEXT("transform"), Scene->GetComponentTransform().ToString());
            Row->SetStringField(TEXT("relative_transform"), Scene->GetRelativeTransform().ToString());
            Row->SetObjectField(TEXT("relative_pose"),TransformState(Scene->GetRelativeTransform()));
            Row->SetObjectField(TEXT("world_pose"),TransformState(Scene->GetComponentTransform()));
            Row->SetStringField(TEXT("attach_parent"), GetPathNameSafe(Scene->GetAttachParent()));
            Row->SetStringField(TEXT("attach_parent_name"), Scene->GetAttachParent() ? Scene->GetAttachParent()->GetName() : TEXT("None"));
            Row->SetStringField(TEXT("attach_socket"), Scene->GetAttachSocketName().ToString());
            Row->SetBoolField(TEXT("visible"), Scene->IsVisible());
        }
        if (UNiagaraComponent* Niagara = Cast<UNiagaraComponent>(Component))
        {
            Row->SetStringField(TEXT("system"), GetPathNameSafe(Niagara->GetAsset()));
            Row->SetBoolField(TEXT("complete"), Niagara->IsComplete());
            Row->SetBoolField(TEXT("controller_present"), Niagara->GetSystemInstanceController().IsValid());
            TArray<UMaterialInterface*> Materials;Niagara->GetUsedMaterials(Materials);
            TArray<TSharedPtr<FJsonValue>> MaterialStates;
            for (UMaterialInterface* Material:Materials)
            {
                auto M=MakeShared<FJsonObject>();M->SetStringField(TEXT("path"),GetPathNameSafe(Material));
                if (auto* MID=Cast<UMaterialInstanceDynamic>(Material)) M->SetObjectField(TEXT("dynamic_parameters"),SolumProperties(MID->GetClass(),MID,MID));
                MaterialStates.Add(MakeShared<FJsonValueObject>(M));
            }
            Row->SetArrayField(TEXT("runtime_materials"),MaterialStates);
        }
        if (UDecalComponent* Decal = Cast<UDecalComponent>(Component))
        {
            UMaterialInterface* Material = Decal->GetDecalMaterial();
            Row->SetStringField(TEXT("decal_material"), GetPathNameSafe(Material));
            Row->SetObjectField(TEXT("decal_state"), SolumProperties(Decal->GetClass(), Decal, Decal));
            if (UMaterialInstanceDynamic* MID = Cast<UMaterialInstanceDynamic>(Material))
                Row->SetObjectField(TEXT("dynamic_material_state"), SolumProperties(MID->GetClass(), MID, MID));
        }
        else if (!Cast<UNiagaraComponent>(Component))
            Row->SetObjectField(TEXT("source_state"),SolumProperties(Component->GetClass(),Component,Component));
        return Row;
    }
    bool FinishChunk(FTrack& Track)
    {
        if (!Track.Writing) return true;
        const bool HasFrames = Track.Cache->GetNumFrames()>0;
        const bool EndOK = Track.Cache->EndWrite();
        Track.Writing = false;
        // An empty tail after a saved chunk is NOT a new native archive.
        if (!HasFrames) return Track.Written>0;
        if (!EndOK) return false;
        FSavePackageArgs Args;
        Args.TopLevelFlags = RF_Public|RF_Standalone; Args.SaveFlags = SAVE_NoError;
        const FString Path = Track.Directory / FString::Printf(TEXT("cache_%04d.uasset"), Track.Chunks++);
        return UPackage::SavePackage(Track.Package, Track.Cache, *Path, Args);
    }
    TSharedRef<FJsonObject> ReadFrame(FTrack& Track, int32 Step, double WorldTime, TArray<TSharedPtr<FJsonValue>>& Failures)
    {
        auto Frame = MakeShared<FJsonObject>();
        Frame->SetStringField(TEXT("instance_id"), Track.Id);
        Frame->SetNumberField(TEXT("step"), Step);
        Frame->SetNumberField(TEXT("world_time"), WorldTime);
        Frame->SetStringField(TEXT("attribute_layout"), TEXT("PARTICLE_AOS_V2"));
        UNiagaraComponent* Component = Track.Component.Get();
        Frame->SetBoolField(TEXT("component_exists"), Component != nullptr);
        Frame->SetBoolField(TEXT("component_active"), Component && Component->IsActive());
        Frame->SetBoolField(TEXT("component_complete"), !Component || Component->IsComplete());
        if (Component) Frame->SetStringField(TEXT("component_transform"), Component->GetComponentTransform().ToString());
        if (Component) Frame->SetObjectField(TEXT("component_pose"),TransformState(Component->GetComponentTransform()));
        const bool Accepted = Track.Writing && Component && Track.Cache->WriteFrame(Component);
        auto Controller=Component ? Component->GetSystemInstanceController() : FNiagaraSystemInstanceControllerPtr();
        FNiagaraSystemInstance* Instance=Controller.IsValid() ? Controller->GetSystemInstance_Unsafe() : nullptr;
        if (Instance)
        {
            const uint64 Tick=Instance->GetTickCount();
            Frame->SetNumberField(TEXT("source_tick_count"),static_cast<double>(Tick));
            Frame->SetNumberField(TEXT("source_age"),Instance->GetAge());
            Frame->SetNumberField(TEXT("requested_execution_state"),static_cast<int32>(Controller->GetRequestedExecutionState()));
            Frame->SetNumberField(TEXT("actual_execution_state"),static_cast<int32>(Controller->GetActualExecutionState()));
            // UE WriteFrame deliberately rejects unchanged ticks. Distinguish
            // exact same-simulation-state reuse from unknown/rejected readback.
            Frame->SetBoolField(TEXT("same_source_tick_as_last_capture"),!Accepted && Tick==Track.LastCapturedTick);
            if (Accepted) Track.LastCapturedTick=Tick;
            else if (Track.Writing && Track.Written>0 && !Instance->IsComplete() && !Controller->IsPendingSpawn() && Tick!=Track.LastCapturedTick)
                Failures.Add(MakeShared<FJsonValueString>(Track.Id+TEXT(":RUNNING_ADVANCED_FRAME_REJECTED")));
        }
        Frame->SetBoolField(TEXT("cache_frame_accepted"), Accepted);
        TArray<TSharedPtr<FJsonValue>> Emitters;
        if (Accepted)
        {
            ++Track.Written;
            const int32 Index = Track.Cache->GetNumFrames()-1;
            Frame->SetNumberField(TEXT("cache_index"), Index);
            Frame->SetNumberField(TEXT("cache_start_age"), Track.Cache->GetStartSeconds());
            Frame->SetNumberField(TEXT("cache_duration"), Track.Cache->GetDurationSeconds());
            for (int32 E=-1; E<Track.Cache->GetNumEmitters(); ++E)
            {
                const FName Name = E<0 ? NAME_None : Track.Cache->GetEmitterName(E);
                const int32 Count = Track.Cache->GetEmitterNumInstances(E, Index);
                auto Row = MakeShared<FJsonObject>();
                Row->SetNumberField(TEXT("emitter_index"), E);
                Row->SetStringField(TEXT("emitter_name"), Name.ToString());
                Row->SetNumberField(TEXT("instances"), Count);
                if (E>=0) Track.Particles += Count;
                TArray<TSharedPtr<FJsonValue>> Attributes;
                Track.Cache->ForEachEmitterAttribute(E, [&](const FNiagaraSimCacheVariable& Variable)
                {
                    TArray<float> Floats; TArray<FFloat16> Halfs; TArray<int32> Ints;
                    Track.Cache->ReadAttribute(Floats, Halfs, Ints, Variable.Variable.GetName(), Name, Index);
                    const bool ShapeOK = SolumRuntimeCapture::Interleave(Floats,Count,Variable.FloatCount) &&
                        SolumRuntimeCapture::Interleave(Halfs,Count,Variable.HalfCount) &&
                        SolumRuntimeCapture::Interleave(Ints,Count,Variable.Int32Count);
                    auto A = MakeShared<FJsonObject>();
                    A->SetStringField(TEXT("name"), Variable.Variable.GetName().ToString());
                    A->SetNumberField(TEXT("float_components"), Variable.FloatCount);
                    A->SetNumberField(TEXT("half_components"), Variable.HalfCount);
                    A->SetNumberField(TEXT("int_components"), Variable.Int32Count);
                    A->SetStringField(TEXT("float32_le_aos_base64"), SolumRuntimeCapture::Encode(Floats));
                    A->SetStringField(TEXT("float16_le_aos_base64"), SolumRuntimeCapture::Encode(Halfs));
                    A->SetStringField(TEXT("int32_le_aos_base64"), SolumRuntimeCapture::Encode(Ints));
                    A->SetBoolField(TEXT("shape_valid"), ShapeOK);
                    if (!ShapeOK) Failures.Add(MakeShared<FJsonValueString>(Track.Id+TEXT(":ATTRIBUTE_SHAPE_MISMATCH:" )+Variable.Variable.GetName().ToString()));
                    Attributes.Add(MakeShared<FJsonValueObject>(A));
                    return true;
                });
                Row->SetArrayField(TEXT("attributes"), Attributes);
                Emitters.Add(MakeShared<FJsonValueObject>(Row));
            }
        }
        // Inactive/future/dead component steps are retained on the shared clock.
        Frame->SetArrayField(TEXT("emitters"), Emitters);
        return Frame;
    }
}

FString USolumNiagaraTruthLibrary::CaptureOwnerRuntime(UClass* ActorClass, const FString& OutputDirectory, const FString& ScenarioJson, int32 Frames, float DeltaSeconds)
{
    auto Out = MakeShared<FJsonObject>();
    Out->SetStringField(TEXT("schema"), TEXT("SOLUM_UE51_OWNER_RUNTIME_CAPTURE_V1"));
    Out->SetStringField(TEXT("actor_class"), GetPathNameSafe(ActorClass));
    TSharedPtr<FJsonObject> Scenario;
    auto Reader = TJsonReaderFactory<>::Create(ScenarioJson);
    if (!FJsonSerializer::Deserialize(Reader,Scenario) || !ActorClass || !ActorClass->IsChildOf(AActor::StaticClass()) ||
        Frames<1 || Frames>1200 || DeltaSeconds<=0 || DeltaSeconds>0.1f || !GDynamicRHI)
    { Out->SetStringField(TEXT("status"),TEXT("INVALID_OWNER_INPUT")); return SerializeTruth(Out); }
    Out->SetStringField(TEXT("context"), TEXT("SOURCE_BLUEPRINT_BEGINPLAY_SHARED_WORLD_FIXTURE_NOT_AUTHOR_GAMEPLAY"));
    Out->SetStringField(TEXT("rhi"), GDynamicRHI->GetName());
    Out->SetStringField(TEXT("trigger"), TEXT("Original actor BeginPlay; original Blueprint controls activation/delays/stop/destruction"));
    Out->SetStringField(TEXT("external_context"), TEXT("Player camera/shake, original scene depth/character sockets/audio NOT certified; fixed explicit capture view; no author-gameplay parity"));
    Out->SetNumberField(TEXT("timestep"), DeltaSeconds);
    IFileManager::Get().MakeDirectory(*OutputDirectory,true);
    TArray<TSharedPtr<FJsonValue>> Failures;
    auto Phase = [&](const TCHAR* Name, int32 Step=-1)
    {
        auto Receipt = MakeShared<FJsonObject>();
        Receipt->SetStringField(TEXT("owner"), TEXT("UE_OWNER_CAPTURE"));
        Receipt->SetStringField(TEXT("actor_class"), GetPathNameSafe(ActorClass));
        Receipt->SetStringField(TEXT("phase"), Name); Receipt->SetNumberField(TEXT("step"), Step);
        if (!FFileHelper::SaveStringToFile(SolumRuntimeCapture::SerializeFrame(Receipt),*(OutputDirectory/TEXT("capture_phase.json")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
            Failures.Add(MakeShared<FJsonValueString>(TEXT("DURABLE_PHASE_WRITE_FAILED")));
    };
    Phase(TEXT("OWNER_SYSTEM_PRECOMPILE"));
    // Precompile the original SCS assets BEFORE registering/auto-activating them.
    // No forceSolo/seed/scale/scalability overrides are imposed on the source.
    TSet<UNiagaraSystem*> Systems;
    for (const auto& Value : Scenario->GetArrayField(TEXT("components")))
    {
        auto Expected = Value->AsObject();
        if (Expected->GetStringField(TEXT("class"))!=TEXT("NiagaraComponent")) continue;
        UNiagaraSystem* System = LoadObject<UNiagaraSystem>(nullptr,*Expected->GetStringField(TEXT("asset")));
        if (!System) { Failures.Add(MakeShared<FJsonValueString>(TEXT("EXPECTED_SYSTEM_LOAD_FAILED:" )+Expected->GetStringField(TEXT("name")))); continue; }
        Systems.Add(System);
    }
    for (UNiagaraSystem* System : Systems) { System->RequestCompile(false); System->WaitForCompilationComplete(false,false); }
    if (GShaderCompilingManager) GShaderCompilingManager->FinishAllCompilation();
    FModuleManager::LoadModuleChecked<IModuleInterface>(TEXT("NiagaraEditor"));
    auto& NiagaraModule = FModuleManager::LoadModuleChecked<INiagaraModule>(TEXT("Niagara"));
    NiagaraModule.ProcessShaderCompilationQueue();
    for (UNiagaraSystem* System : Systems) System->WaitForCompilationComplete(true,false);
    if (GShaderCompilingManager) GShaderCompilingManager->FinishAllCompilation();
    GNiagaraShaderCompilationManager.ProcessAsyncResults(); FlushRenderingCommands();
    for (UNiagaraSystem* System : Systems)
    {
        auto Ready = SolumRuntimeCapture::Readiness(System);
        if (!Ready->GetBoolField(TEXT("system_ready")) || Ready->GetArrayField(TEXT("rejects")).Num())
            Failures.Add(MakeShared<FJsonValueString>(TEXT("SOURCE_SYSTEM_NOT_READY:" )+System->GetPathName()));
    }
    if (Failures.Num())
    { Out->SetStringField(TEXT("status"),TEXT("OWNER_PRECOMPILE_FAILED"));Out->SetArrayField(TEXT("failures"),Failures);return SerializeTruth(Out); }
    Phase(TEXT("WORLD_CREATE"));
    const auto Init = UWorld::InitializationValues().AllowAudioPlayback(false).RequiresHitProxies(false).CreatePhysicsScene(true).CreateNavigation(false).CreateAISystem(false).ShouldSimulatePhysics(false).SetTransactional(false);
    UWorld* World = UWorld::CreateWorld(EWorldType::Game,false,FName(TEXT("SolumOwnerCaptureWorld")),nullptr,true,ERHIFeatureLevel::SM5,&Init);
    if (!World) {Out->SetStringField(TEXT("status"),TEXT("WORLD_CREATION_FAILED"));return SerializeTruth(Out);}
    World->AddToRoot(); GEngine->CreateNewWorldContext(EWorldType::Game).SetCurrentWorld(World);
    if (IsRunningCommandlet() && FApp::CanEverRender() && World->Scene && !World->FXSystem)
        World->FXSystem = FFXSystemInterface::Create(World->Scene->GetFeatureLevel(),World->Scene);
    FlushRenderingCommands();
    if (!World->FXSystem || !FNiagaraGpuComputeDispatchInterface::Get(World))
    {
        Out->SetStringField(TEXT("status"),TEXT("WORLD_FX_COMPUTE_DISPATCH_UNAVAILABLE"));
        World->DestroyWorld(false);GEngine->DestroyWorldContext(World);World->RemoveFromRoot();return SerializeTruth(Out);
    }
    Phase(TEXT("SOURCE_ACTOR_SPAWN"));
    World->InitializeActorsForPlay(FURL());
    // Spawn into the initialized but NOT begun world. SCS/construction executes;
    // the world then dispatches genuine BeginPlay once to the source actor.
    AActor* Actor = World->SpawnActor<AActor>(ActorClass,FTransform::Identity);
    if (!Actor)
    {
        Out->SetStringField(TEXT("status"),TEXT("SOURCE_ACTOR_SPAWN_FAILED"));
        World->DestroyWorld(false);GEngine->DestroyWorldContext(World);World->RemoveFromRoot();return SerializeTruth(Out);
    }
    TArray<UActorComponent*> OriginalComponents;Actor->GetComponents(OriginalComponents);
    TArray<TSharedPtr<FJsonValue>> Initial;
    for (UActorComponent* Component : OriginalComponents)
        Initial.Add(MakeShared<FJsonValueObject>(SolumOwnerCapture::ComponentState(Component)));
    Out->SetArrayField(TEXT("source_components_before_beginplay"),Initial);
    Phase(TEXT("CAMERA_CREATE"));
    ASceneCapture2D* Camera = World->SpawnActor<ASceneCapture2D>();
    const auto View = Scenario->GetObjectField(TEXT("view"));
    const auto Location = View->GetArrayField(TEXT("location_cm"));
    const auto Rotation = View->GetArrayField(TEXT("rotation_degrees"));
    Camera->SetActorLocation(FVector(Location[0]->AsNumber(),Location[1]->AsNumber(),Location[2]->AsNumber()));
    Camera->SetActorRotation(FRotator(Rotation[0]->AsNumber(),Rotation[1]->AsNumber(),Rotation[2]->AsNumber()));
    UTextureRenderTarget2D* Target = NewObject<UTextureRenderTarget2D>(Camera);
    Target->InitAutoFormat(512,512);
    auto* Capture = Camera->GetCaptureComponent2D();Capture->TextureTarget=Target;
    Capture->bCaptureEveryFrame=false;Capture->bCaptureOnMovement=false;
    Capture->CaptureSource=ESceneCaptureSource::SCS_FinalColorLDR;Capture->FOVAngle=View->GetNumberField(TEXT("fov"));
    Phase(TEXT("WORLD_BEGIN_PLAY"));World->BeginPlay();World->GetWorldSettings()->NotifyBeginPlay();
    FNiagaraSimCacheCreateParameters Parameters;
    Parameters.AttributeCaptureMode=ENiagaraSimCacheAttributeCaptureMode::All;
    Parameters.bAllowRebasing=false;Parameters.bAllowDataInterfaceCaching=true;
    TArray<SolumOwnerCapture::FTrack> Tracks;
    TMap<TWeakObjectPtr<UNiagaraComponent>,int32> TrackIndices;
    static int32 Serial=0;const int32 CaptureSerial=++Serial;
    auto Discover = [&](int32 Step)
    {
        for (TActorIterator<AActor> It(World); It; ++It)
        {
            if (*It==Camera) continue;
            TArray<UNiagaraComponent*> Components;It->GetComponents(Components);
            for (UNiagaraComponent* Component : Components)
            {
                if (TrackIndices.Contains(TWeakObjectPtr<UNiagaraComponent>(Component))) continue;
                SolumOwnerCapture::FTrack Track;Track.Component=Component;
                Track.Id=FString::Printf(TEXT("component_%04d"),Tracks.Num());
                Track.Directory=OutputDirectory/TEXT("components")/Track.Id;
                IFileManager::Get().MakeDirectory(*Track.Directory,true);
                Track.Package=CreatePackage(*FString::Printf(TEXT("/Game/SolumCaptured/Owner_%d_%d"),CaptureSerial,Tracks.Num()));
                Track.Cache=NewObject<UNiagaraSimCache>(Track.Package,TEXT("Cache"),RF_Public|RF_Standalone);Track.Cache->AddToRoot();
                Track.Metadata=SolumOwnerCapture::ComponentState(Component);
                Track.Metadata->SetStringField(TEXT("instance_id"),Track.Id);
                Track.Metadata->SetNumberField(TEXT("first_observed_step"),Step);
                Track.Metadata->SetStringField(TEXT("owner_actor"),Component->GetOwner()->GetPathName());
                Track.Metadata->SetBoolField(TEXT("root_actor_component"),Component->GetOwner()==Actor);
                Track.Metadata->SetObjectField(TEXT("source_component_properties"),SolumProperties(Component->GetClass(),Component,Component));
                TArray<TSharedPtr<FJsonValue>> EmitterRows;
                if (UNiagaraSystem* System=Component->GetAsset())
                    for (const auto& Handle:System->GetEmitterHandles())
                    {
                        if (!Handle.GetIsEnabled()) continue;
                        auto E=MakeShared<FJsonObject>();E->SetStringField(TEXT("emitter_name"),Handle.GetName().ToString());
                        E->SetStringField(TEXT("cache_emitter_name"),Handle.GetUniqueInstanceName());
                        E->SetStringField(TEXT("emitter_handle"),Handle.GetId().ToString());
                        if (const auto* Data=Handle.GetEmitterData())
                        {
                            E->SetNumberField(TEXT("sim_target"),static_cast<int32>(Data->SimTarget));
                            E->SetBoolField(TEXT("local_space"),Data->bLocalSpace);
                            E->SetBoolField(TEXT("deterministic"),Data->bDeterminism);E->SetNumberField(TEXT("authored_seed"),Data->RandomSeed);
                            TArray<TSharedPtr<FJsonValue>> Renderers;
                            for (UNiagaraRendererProperties* Renderer:Data->GetRenderers())
                            {
                                auto R=MakeShared<FJsonObject>();R->SetStringField(TEXT("owner"),Renderer->GetPathName());
                                R->SetStringField(TEXT("class"),Renderer->GetClass()->GetPathName());
                                R->SetObjectField(TEXT("properties"),SolumProperties(Renderer->GetClass(),Renderer,Renderer));
                                Renderers.Add(MakeShared<FJsonValueObject>(R));
                            }
                            E->SetArrayField(TEXT("renderers"),Renderers);
                        }
                        EmitterRows.Add(MakeShared<FJsonValueObject>(E));
                    }
                Track.Metadata->SetArrayField(TEXT("emitters"),EmitterRows);
                TrackIndices.Add(TWeakObjectPtr<UNiagaraComponent>(Component),Tracks.Num());Tracks.Add(MoveTemp(Track));
            }
        }
    };
    int32 Images=0,Steps=0;
    Phase(TEXT("COMPONENT_DISCOVERY"));Discover(0);
    for (int32 Step=0;Step<Frames && Failures.IsEmpty();++Step)
    {
        // BeginWrite is observational. Only SOURCE Blueprint controls Activate,
        // Deactivate, Seed, transform and lifetime. Dormant layers remain dormant.
        for (auto& Track:Tracks)
            if (auto* Component=Track.Component.Get())
                if (Component->IsActive() && !Component->IsComplete() && Component->GetSystemInstanceController().IsValid() && !Track.Writing)
                {
                    Track.Writing=Track.Cache->BeginWrite(Parameters,Component);
                    if (!Track.Writing) Failures.Add(MakeShared<FJsonValueString>(Track.Id+TEXT(":BEGINWRITE_FAILED")));
                }
        ++GFrameCounter;FApp::SetDeltaTime(DeltaSeconds);FApp::SetCurrentTime((Step+1)*static_cast<double>(DeltaSeconds));
        Phase(TEXT("WORLD_TICK"),Step);World->Tick(LEVELTICK_All,DeltaSeconds);
        World->SendAllEndOfFrameUpdates();FlushRenderingCommands();
        Phase(TEXT("SCENE_CAPTURE"),Step);Capture->CaptureScene();FlushRenderingCommands();
        Phase(TEXT("GPU_FLUSH"),Step);FNiagaraGpuComputeDispatchInterface::Get(World)->FlushAndWait_GameThread();
        Discover(Step);
        auto Frame=MakeShared<FJsonObject>();Frame->SetNumberField(TEXT("step"),Step);Frame->SetNumberField(TEXT("world_time"),World->GetTimeSeconds());
        Frame->SetBoolField(TEXT("source_actor_exists"),IsValid(Actor));
        TArray<TSharedPtr<FJsonValue>> Actors;
        for (TActorIterator<AActor> It(World);It;++It)
        {
            if (*It==Camera) continue;
            auto A=MakeShared<FJsonObject>();A->SetStringField(TEXT("path"),It->GetPathName());
            A->SetStringField(TEXT("class"),It->GetClass()->GetPathName());A->SetStringField(TEXT("transform"),It->GetActorTransform().ToString());
            A->SetObjectField(TEXT("pose"),SolumOwnerCapture::TransformState(It->GetActorTransform()));
            A->SetObjectField(TEXT("source_actor_state"),SolumProperties(It->GetClass(),*It,*It));
            TArray<UActorComponent*> Components;It->GetComponents(Components);
            TArray<TSharedPtr<FJsonValue>> States;
            for (UActorComponent* Component:Components)
                States.Add(MakeShared<FJsonValueObject>(SolumOwnerCapture::ComponentState(Component)));
            A->SetArrayField(TEXT("components"),States);Actors.Add(MakeShared<FJsonValueObject>(A));
        }
        Frame->SetArrayField(TEXT("actors"),Actors);
        Phase(TEXT("ATTRIBUTE_READBACK"),Step);
        for (auto& Track:Tracks)
        {
            if (auto* Component=Track.Component.Get())
            {
                Track.ActiveObserved|=Component->IsActive();
                // A Blueprint can activate a dormant component DURING this tick.
                if (!Track.Writing && Component->IsActive() && !Component->IsComplete() && Component->GetSystemInstanceController().IsValid())
                {
                    Track.Writing=Track.Cache->BeginWrite(Parameters,Component);
                    if (!Track.Writing) Failures.Add(MakeShared<FJsonValueString>(Track.Id+TEXT(":LATE_BEGINWRITE_FAILED")));
                }
            }
            auto State=SolumOwnerCapture::ReadFrame(Track,Step,World->GetTimeSeconds(),Failures);
            if (!FFileHelper::SaveStringToFile(SolumRuntimeCapture::SerializeFrame(State)+TEXT("\n"),*(Track.Directory/TEXT("frames.jsonl")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM,&IFileManager::Get(),FILEWRITE_Append))
                Failures.Add(MakeShared<FJsonValueString>(Track.Id+TEXT(":FRAME_WRITE_FAILED")));
            auto* Component=Track.Component.Get();
            if (Track.Writing && ((Track.Cache->GetNumFrames()>0 && (Track.Written%30)==0) || !Component || Component->IsComplete()))
                if (!SolumOwnerCapture::FinishChunk(Track)) Failures.Add(MakeShared<FJsonValueString>(Track.Id+TEXT(":CACHE_CHUNK_FAILED")));
        }
        if (!FFileHelper::SaveStringToFile(SolumRuntimeCapture::SerializeFrame(Frame)+TEXT("\n"),*(OutputDirectory/TEXT("world_frames.jsonl")),FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM,&IFileManager::Get(),FILEWRITE_Append))
            Failures.Add(MakeShared<FJsonValueString>(TEXT("WORLD_FRAME_WRITE_FAILED")));
        ++Steps;
        if ((Step%4)==0)
        {
            Phase(TEXT("REFERENCE_READBACK"),Step);TArray<FColor> Pixels;TArray<uint8> PNG;
            if (!Target->GameThread_GetRenderTargetResource()->ReadPixels(Pixels) || Pixels.Num()!=512*512)
                Failures.Add(MakeShared<FJsonValueString>(TEXT("REFERENCE_READBACK_FAILED")));
            else
            {
                FImageUtils::CompressImageArray(512,512,Pixels,PNG);
                if (FFileHelper::SaveArrayToFile(PNG,*(OutputDirectory/FString::Printf(TEXT("reference_%04d.png"),Images)))) ++Images;
                else Failures.Add(MakeShared<FJsonValueString>(TEXT("REFERENCE_WRITE_FAILED")));
            }
        }
        // Early canary checks actual instance admission BEFORE long capture.
        if (Step==29)
        {
            auto Canary=MakeShared<FJsonObject>();Canary->SetNumberField(TEXT("shared_steps"),Steps);
            Canary->SetNumberField(TEXT("niagara_instances"),Tracks.Num());Canary->SetArrayField(TEXT("source_components"),Initial);
            Canary->SetArrayField(TEXT("failures"),Failures);
            FFileHelper::SaveStringToFile(SerializeTruth(Canary),*(OutputDirectory/TEXT("owner_early_canary.json")));
            for (const auto& V:Scenario->GetArrayField(TEXT("components")))
            {
                const auto Expected=V->AsObject();const FString Name=Expected->GetStringField(TEXT("name"));
                const FString Class=Expected->GetStringField(TEXT("class"));
                bool Found=false;
                for (const auto& Actual:Initial)
                {
                    auto A=Actual->AsObject();
                    if (A->GetStringField(TEXT("name"))==Name && A->GetStringField(TEXT("class")).EndsWith(TEXT(".")+Class))
                    {
                        Found=true;
                        if (Class==TEXT("NiagaraComponent") && A->GetStringField(TEXT("system"))!=Expected->GetStringField(TEXT("asset"))) Found=false;
                    }
                }
                if (!Found) Failures.Add(MakeShared<FJsonValueString>(TEXT("SOURCE_COMPONENT_MISSING_OR_WRONG_ASSET:" )+Name));
            }
            int64 CanaryParticles=0;for (const auto& Track:Tracks) CanaryParticles+=Track.Particles;
            Canary->SetNumberField(TEXT("particle_samples"),static_cast<double>(CanaryParticles));
            if (CanaryParticles<=0) Failures.Add(MakeShared<FJsonValueString>(TEXT("EARLY_OWNER_NO_PARTICLES_OBSERVED")));
            Canary->SetArrayField(TEXT("failures"),Failures);Canary->SetBoolField(TEXT("pass"),Failures.IsEmpty());
            FFileHelper::SaveStringToFile(SerializeTruth(Canary),*(OutputDirectory/TEXT("owner_early_canary.json")));
        }
        if (Tracks.Num()>128) Failures.Add(MakeShared<FJsonValueString>(TEXT("COMPONENT_BUDGET_EXCEEDED")));
    }
    Phase(TEXT("FINAL_CACHE_SAVE"));
    TArray<TSharedPtr<FJsonValue>> TrackRows;int64 TotalParticles=0;
    for (auto& Track:Tracks)
    {
        if (!SolumOwnerCapture::FinishChunk(Track)) Failures.Add(MakeShared<FJsonValueString>(Track.Id+TEXT(":FINAL_CHUNK_FAILED")));
        Track.Metadata->SetNumberField(TEXT("frames_written"),Track.Written);
        Track.Metadata->SetNumberField(TEXT("particle_samples"),static_cast<double>(Track.Particles));
        Track.Metadata->SetNumberField(TEXT("native_cache_chunks"),Track.Chunks);
        Track.Metadata->SetBoolField(TEXT("active_observed"),Track.ActiveObserved);
        TotalParticles+=Track.Particles;TrackRows.Add(MakeShared<FJsonValueObject>(Track.Metadata));Track.Cache->RemoveFromRoot();
    }
    Out->SetArrayField(TEXT("component_tracks"),TrackRows);Out->SetArrayField(TEXT("failures"),Failures);
    Out->SetNumberField(TEXT("shared_steps"),Steps);Out->SetNumberField(TEXT("particle_samples"),static_cast<double>(TotalParticles));
    Out->SetNumberField(TEXT("reference_images"),Images);
    Out->SetStringField(TEXT("horizon"),TEXT("BOUNDED_SOURCE_OWNER_WINDOW; future effects not assumed complete"));
    Out->SetStringField(TEXT("internal_events"),TEXT("Post-tick component state transitions, not Blueprint instruction trace; intra-timestep births/deaths unavailable"));
    Phase(TEXT("SOURCE_RESTORE"));
    for (TActorIterator<AActor> It(World);It;++It) if (*It!=Camera) It->Destroy();
    FlushRenderingCommands();Capture->CaptureScene();FlushRenderingCommands();
    TArray<FColor> Restore;TArray<uint8> RestorePNG;
    if (Target->GameThread_GetRenderTargetResource()->ReadPixels(Restore) && Restore.Num()==512*512)
    {FImageUtils::CompressImageArray(512,512,Restore,RestorePNG);FFileHelper::SaveArrayToFile(RestorePNG,*(OutputDirectory/TEXT("reference_restore.png")));}
    else Failures.Add(MakeShared<FJsonValueString>(TEXT("RESTORE_READBACK_FAILED")));
    Phase(TEXT("WORLD_DESTROY"));World->DestroyWorld(false);GEngine->DestroyWorldContext(World);World->RemoveFromRoot();
    Out->SetStringField(TEXT("status"),Steps==Frames && TotalParticles>0 && Failures.IsEmpty() ? TEXT("OWNER_STATE_CAPTURED_NOT_VISUAL_PARITY") : TEXT("OWNER_CAPTURE_INCOMPLETE"));
    Out->SetArrayField(TEXT("failures"),Failures);
    Phase(TEXT("COMPLETE"));return SerializeTruth(Out);
}
'''
