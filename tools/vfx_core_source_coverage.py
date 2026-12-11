"""C1 source-closure review, not implementation/behavior certification.

Join retained declarations, content identities and support paths to functional
groups. Preserve unclassified sources as review work, never silently exclude.
"""
import collections,json,re
from pathlib import Path
from vfx_core_readiness import LAB,RUNTIME,read,need
from vfx_core_semantic_groups import DEFINITIONS,DI_GROUPS

# Explicit architecture obligations beyond named module/function callables.
SOURCE_RULES=[
 ('runtime_time',r'Niagara(?:Component|SystemInstance|SystemSimulation|GPUSystemTick|SystemInstanceController|SimulationStageBase|SimStageData)'),
 ('runtime_storage',r'Niagara(?:DataSet|EmptyUAV|ResourceArray|GPUInstanceCount|GpuReadback|GpuScratch|ClearCounts|FillIntBuffer)'),
 ('runtime_assets',r'Niagara(?:System$|Emitter$|EmitterHandle|VersionedObject|ComponentPool|ParameterCollection|ParameterDefinitions|Variant|CustomVersion|Mergeable)'),
 ('runtime_diagnostics',r'Niagara(?:CrashReporter|Trace$|ValidationRule|Debug|GpuComputeDebug|Stats|GPUProfiler|PerfBaseline|MessageDataBase|VisualizeTexture)'),
 ('graph_programming',r'Niagara(?:Node|Compiler|HlslTranslator|ParameterMapHistory|Script|AsyncCompile|Precompile|ScratchPad)'),
 ('typed_parameters',r'Niagara(?:Constants|Types|Parameters|ParameterStore|UserRedirectionParameterStore)'),
 ('coordinate_spaces',r'NiagaraCommon|NiagaraPhysicsCommon'),
 ('execution_targets',r'Niagara(?:ComputeExecutionContext|GpuCompute|Shader|Shared|RenderGraph|Module|Core$|CoreModule|BatchedElements|DeferredMethodQueue|GPUSceneUtils|VertexFactoriesModule|SystemGpuComputeProxy)'),
 ('runtime_storage',r'NiagaraSystemStaticBuffers'),
 ('graph_programming',r'Niagara(?:CompileHash|SimulationStageCompileData)'),
 ('render_component',r'NiagaraRendererComponents'),
 ('render_light',r'Niagara(?:RendererLights|LightRendererProperties)'),
 ('render_mesh',r'NiagaraRendererMeshes'),
 ('render_ribbon',r'NiagaraRendererRibbons'),
 ('render_sprite',r'NiagaraRendererSprites'),
 ('render_attribute_binding',r'NiagaraRenderer'),
 ('runtime_time',r'MovieSceneNiagara'),
 ('typed_conversion',r'NiagaraConvertInPlaceUtilityBase'),
 ('events',r'NiagaraEvents'),
 ('emitter_lifecycle',r'NiagaraEmitterInstance'),
 ('system_lifecycle',r'Niagara(?:Actor|FunctionLibrary|WorldManager|LensEffect)'),
 ('scalability',r'Niagara(?:Scalability|PlatformSet|EffectType|CullProxy|ComponentSettings|Settings)'),
 ('render_culling',r'NiagaraBoundsCalculator'),
 ('render_sorting',r'Niagara(?:GPUSort|SortingGPU|SortKey)'),
 ('execution_identity',r'Niagara(?:ShaderParticleID|InitFreeID|ComputeFreeID)'),
 ('simulation_cache',r'NiagaraSimCache'),
 ('volume_cache',r'VolumeCache|NiagaraOpenVDB|NiagaraBakerOutputVolume'),
 ('resource_textures',r'Niagara(?:GenerateMips|BakerOutputTexture)'),
 ('runtime_assets',r'NiagaraBaker'),
 ('render_ribbon',r'NiagaraRibbon'),
 ('render_sprite',r'Niagara(?:Sprite|Cutout)'),
 ('render_mesh',r'Niagara(?:Mesh|UpdateMeshGPUScene|GPURayTracingTransforms)'),
 ('render_attribute_binding',r'Niagara(?:VertexFactory|VFCommon|VFParticleAccess|SystemRenderData|RenderViewData)'),
 ('runtime_storage',r'NiagaraParticleAccess|NiagaraDrawIndirect'),
 ('collision_queries',r'Niagara(?:AsyncGpuTrace|Collision|DistanceField|RayTraceCollision|RayMarching|RayTracing)'),
 ('skeletal_sampling',r'NDISkeletalMesh'),
 ('mesh_sampling',r'Niagara(?:UvMapping|UvQuadTree|BaryCentric)'),
 ('math_rotations',r'NiagaraQuaternion'),
]

def data_family(name):
    suffix=name.removeprefix('UNiagaraDataInterface')
    if suffix in ('Audio','AudioSubmix'):return 'audio_input'
    if suffix in ('MeshCommon','StaticMeshUvMapping'):return 'mesh_sampling'
    if suffix in ('SkeletalMeshConnectivity','SkeletalMeshUvMapping'):return 'skeletal_sampling'
    if suffix=='RenderTargetCommon':return 'render_target_fields'
    if suffix=='Texture2DArray':return 'texture_sampling'
    if suffix in ('RW','Utilities','BindingInstance','EmitterBinding'):return 'execution_targets'
    if suffix.startswith('Array'):return 'typed_arrays'
    if suffix.endswith('Reader') and suffix.startswith(('Grid2DCollection','Grid3DCollection')):return 'grid_fields'
    if suffix=='CurveBase':return 'curve_sampling'
    if suffix in ('','Base','RWBase'):return 'execution_targets'
    if suffix=='DebugDraw':return 'runtime_diagnostics'
    return DI_GROUPS.get(suffix)

def main():
    plan,_=read();need(plan['active_stage']=='C1','C1_SOURCE_REVIEW_ONLY')
    rows=list(map(json.loads,Path(plan['source_inventory']).open()))
    groups={g['identity']:g for g in map(json.loads,(LAB/'core_capabilities_group_review.jsonl').open())}
    identities={r['path']:r for r in map(json.loads,(LAB/'core_content_identities.jsonl').open())}
    joins=collections.defaultdict(set)
    for key,g in groups.items():
        for origin in g['origins']:joins[origin].add(key)
    coverage=[];unknown=[]
    def join(row,key,reason):
        need(key in DEFINITIONS,'UNKNOWN_SUPPLEMENTAL_GROUP:'+key)
        if key not in groups:
            groups[key]=dict(id='VFX_'+key.upper(),identity=key,title=DEFINITIONS[key],definition_ru=DEFINITIONS[key],
                catalogue_state='GROUP_REVIEW_DRAFT_NOT_FROZEN',status='UNASSESSED',
                acceptance='Обычный authoring/runtime путь,входы/выходы,единицы/пространство/время,ресурсы,ошибки и реальный consumer должны быть подтверждены. Список источников не является доказательством реализации.',
                origins=[],variants=[],owner_assessment=None,documentation=None,evidence=[])
        groups[key]['origins'].append(row['id']);joins[row['id']].add(key)
        return dict(source=row['id'],key=row['key'],classification='FUNCTIONAL_OR_SUPPORT_JOIN',capabilities=sorted(joins[row['id']]),reason=reason,evidence_scope='IDENTITY_DECLARATION_OR_PATH_REVIEW_NOT_BEHAVIOR')
    resource_classes={
        'NiagaraScript':'graph_programming','UserDefinedEnum':'typed_parameters','UserDefinedStruct':'typed_parameters',
        'NiagaraParameterDefinitions':'typed_parameters','NiagaraEmitter':'emitter_lifecycle','NiagaraSystem':'system_lifecycle',
        'Material':'material_surface','MaterialFunction':'material_surface','CurveFloat':'resource_curves',
        'GeometryCache':'resource_meshes','StaticMesh':'resource_meshes','Texture2D':'resource_textures',
        'TextureCube':'resource_textures','VectorFieldStatic':'noise_fields','Blueprint':'actor_inputs'}
    for row in rows:
        if joins[row['id']]:
            coverage.append(dict(source=row['id'],key=row['key'],classification='NAMED_CAPABILITY_OR_VARIANT',capabilities=sorted(joins[row['id']])));continue
        kind=row['kind'];key=row['key'];result=None
        if kind=='CONTENT_PATH':
            obj=identities[row['path']];typ=obj['source_class'].rsplit('.',1)[-1]
            if typ=='ObjectRedirector':
                need(obj.get('redirector_identity_chain'),'UNRESOLVED_REDIRECT:'+key)
                result=join(row,'version_migration','Exact redirect identity,not an extra feature;caller version/load rules remain obligations')
            elif typ in resource_classes:result=join(row,resource_classes[typ],'Actual serialized object type,not filename heuristic')
        elif kind=='DECLARED_CLASS':
            d=row['declaration'];owner=d['class']
            if d['role']=='DATA_INTERFACE':
                family=data_family(owner)
                if family:result=join(row,family,'Declared class/inheritance support;concrete callable provider reviewed separately')
            elif d['role']=='RENDERER_PROPERTIES':result=join(row,'render_attribute_binding','Renderer declarations;concrete renderers have their own identities')
            elif d['role']=='BLUEPRINT_HELPER':result=join(row,'actor_inputs','External call/parameter helper,not a new visual primitive')
        elif kind=='RENDERER_CLASS':result=join(row,'render_attribute_binding','Abstract renderer infrastructure,not sixth concrete renderer')
        elif kind=='CALLABLE' and not row.get('resolved_name'):result=join(row,'typed_parameters','Retained table-expansion receipt resolves generated names;not a fourth implicit callable')
        elif kind=='SOURCE_PATH':
            path=row['path'];stem=Path(path).stem
            if row['role']=='TREE_STRUCTURE_NOT_CAPABILITY':result=dict(source=row['id'],key=key,classification='EXCLUDE_DIRECTORY_NOT_ABILITY',capabilities=[])
            elif path.endswith('.Build.cs'):result=dict(source=row['id'],key=key,classification='EXCLUDE_BUILD_RULE_NOT_ABILITY',capabilities=[])
            elif stem in ('INiagaraEditorOnlyDataUtlities','NiagaraEditorDataBase','NiagaraPreviewGrid','NiagaraStackSection','NiagaraToolkitCommon','INiagaraMergeManager') or path.startswith('NiagaraEditorWidgets/') or any('/'+s+'/' in '/'+path for s in ('Widgets','Customizations','ViewModels','Sections','Sequencer')):
                result=dict(source=row['id'],key=key,classification='EDITOR_UI_OUTSIDE_CORE',capabilities=[],reason='Only this presentation is excluded;semantic compiler/runtime behavior retained')
            else:
                match=re.search(r'NiagaraDataInterface([A-Za-z0-9]*)',stem)
                if match:
                    suffix=match[1]
                    for tail in ('RWTemplate','Template','Impl','Proxy'):
                        if suffix.endswith(tail):suffix=suffix[:-len(tail)]
                    family=data_family('UNiagaraDataInterface'+suffix)
                    if family:result=join(row,family,'Data interface host/shader/helper support;does not add independent callable count')
                if not result:
                    for family,pattern in SOURCE_RULES:
                        if re.search(pattern,stem):result=join(row,family,'Reviewed architecture role from pinned source identity;not a per-file capability');break
                if not result and path.startswith('NiagaraEditor/'):
                    result=join(row,'graph_programming','Editor authoring/import/validation support retained as composition obligation,not one feature per editor implementation file')
                if not result and path.startswith('NiagaraAnimNotifies/'):
                    result=join(row,'actor_inputs','External animation trigger/attachment contract,not animation engine rewrite')
        elif kind=='CALLABLE' and row.get('owner')=='UNiagaraDataInterfaceDebugDraw':result=join(row,'runtime_diagnostics','Diagnostic-only drawing excluded from production primitive count')
        elif kind=='RENDERER_PROPERTY' and row['declaration']['name']=='bVisualizeComponents':result=join(row,'runtime_diagnostics','Editor visualization,not production output')
        if result:coverage.append(result)
        else:unknown.append(dict(id=row['id'],kind=kind,key=key))
    # Do not replace canonical registry or freeze baseline: manual review remains.
    for group in groups.values():group['origins']=sorted(set(group['origins']))
    output=LAB/'core_capabilities_source_review.jsonl'
    with output.open('w') as stream:
        for g in sorted(groups.values(),key=lambda g:g['id']):stream.write(json.dumps(g,ensure_ascii=False,sort_keys=True)+'\n')
    with (LAB/'core_source_coverage_review.jsonl').open('w') as stream:
        for r in coverage:stream.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')
    receipt=dict(owner='CORE5_C1_SOURCE_CLOSURE_REVIEW',status='REVIEW_DRAFT_NOT_C1_PASS',raw_rows=len(rows),
        joined_or_excluded=len(coverage),unclassified=unknown,group_count=len(groups),baseline_N=None,
        classifications=dict(collections.Counter(r['classification'] for r in coverage)),
        limitations=['Path-role joins prove index coverage,not that all source semantics were read or implemented',
            'External material/depth/distortion/HDR/decal requirements still require explicit source-boundary references',
            'Review residual paths,conditional/inherited/template APIs and independent taxonomy before freeze'])
    (LAB/'evidence/core_c1_source_closure_review.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:receipt[k] for k in ('status','raw_rows','joined_or_excluded','group_count','baseline_N')}|{'unclassified_count':len(unknown)},ensure_ascii=False))
if __name__=='__main__':main()
