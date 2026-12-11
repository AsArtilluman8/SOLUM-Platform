"""C3 reference closure and C4 shared work routing. No runtime readiness credit."""
import hashlib,json
from pathlib import Path
from vfx_core_readiness import LAB,DOWNLOAD,read,need

# Primary ownership only. Cross-package prerequisites are explicit below;
# no member/source obligation is dropped and N remains111.
PACKAGES={
 'P1_PROGRAMME':('Общий typed programme/compiler и обычный native путь',
    'graph_programming execution_targets typed_parameters typed_conversion math_arithmetic math_bits math_comparison math_logic math_matrices math_powers math_ranges math_roots math_rotations math_rounding math_trigonometry math_vectors interpolation geometric_math',[],
    'Reuse current typed source/compiler,StageProgramme admission,GpuProgramme/SourceGpuBodyResources and native cold tools. Inspect existing trusted compiler deployment and operator/source contract indices;finish generic current-source compiler/provider+function/attribute closure without second VM or per-effect shader.'),
 'P2_SIMULATION':('Время,рождение,состояния и движение',
    'system_lifecycle emitter_lifecycle particle_lifecycle execution_identity runtime_time spawn_scheduling spawn_interpolation spawn_shapes velocity forces integration constraints position_constraints mass_inertia events state_machines time_filters random noise_fields',['P1_PROGRAMME'],
    'Reuse existing source clock/spawn/RNG/native finite particle proofs. Move missing ordinary simulation/hot operations into same native executor;preserve accepted tick/backpressure/identity/reset and source versions. Do not start from visual smoke fixture.'),
 'P3_REPRESENTATION':('Геометрия,следы,renderer и пространство',
    'beam_construction orientation mesh_flipbook mesh_reproduction mesh_selection render_attribute_binding render_component component_identity render_source_mode render_culling render_history render_light light_photometry render_mesh render_ribbon render_sorting render_sprite render_visibility resource_meshes ribbon_construction ribbon_geometry ribbon_uv spline_sampling sprite_alignment sprite_coverage vertex_animation pivot_painter coordinate_spaces camera_relative size',['P1_PROGRAMME','P2_SIMULATION'],
    'Reuse native ribbon/path/UV/tessellation/surface/facing/vertex-port owners. Close ordinary representation and source-space/material producer profiles;keep source renderer mode distinct from SCS actor hierarchy. Generic source effects,not asset-name fixes.'),
 'P4_MATERIAL':('Материалы,ресурсы и представление цвета',
    'material_surface material_selection material_parameters dynamic_material texture_sampling resource_textures material_depth material_distortion normal_frames subuv presentation_hdr color_transform curve_sampling resource_curves region_masks surface_decals',['P1_PROGRAMME','P3_REPRESENTATION'],
    'Reuse F04material resources and current source DepthFade/distortion. Extend ordinary material/resource/binding profiles over existing Filament;actual required particle/view/resource producers,normal/color-space/UV/depth/lighting inputs must be supplied,not constants.'),
 'P5_EXTERNAL':('Текущие входы мира и внешние получатели',
    'actor_inputs audio_input audio_output camera_inputs collision_queries collision_response gbuffer_inputs landscape_inputs occlusion_queries particle_export physics_inputs cross_particle_read cross_particle_spawn skeletal_sampling mesh_sampling renderer_info',['P1_PROGRAMME','P2_SIMULATION','P3_REPRESENTATION','P6_FIELDS'],
    'Use existing current owner/frame/scene/event interfaces and typed native resource providers;do not implement whole physics/audio/animation engine. Make provider capabilities/absence/space/thread/lifetime explicit;do not equate heightfield query or renderer mirror to all DIs.'),
 'P6_FIELDS':('Массивы,поля,соседи,render targets и cache',
    'counter typed_arrays grid_fields neighbor_grid render_target_fields volume_cache simulation_cache',['P1_PROGRAMME','P2_SIMULATION','P4_MATERIAL'],
    'Extend same native resource/dispatch owner with explicit typed/extents/format/atomic/hazard/cache contracts. Existing particle SSBOs are building blocks,not already these APIs;source conditional type/platform support preserved,2Dclip not substituted for volume.'),
 'P7_CLOSURE':('Общая публикация,сохранение,бюджеты и восстановление',
    'runtime_assets runtime_storage runtime_diagnostics scalability version_migration',['P1_PROGRAMME','P2_SIMULATION','P3_REPRESENTATION','P4_MATERIAL','P5_EXTERNAL','P6_FIELDS'],
    'Reuse current AuthoringApi/history/codec/resource/lifetime owners;finish new shared profiles serialization/reopen/recovery/budget/version behavior and mixed target regression. No second history/manager;unproved current-source evidence cannot close a group.')
}
def main():
    p,rows=read();need(p['active_stage']=='C3','C3_FINALIZE_ONLY')
    checks=json.loads((LAB/'evidence/core_c3_reference_checks.json').read_text());need(checks['cards']==len(rows)==111,'C3_CARD_COVERAGE')
    need(len(checks['negative_controls'])==4,'C3_NEGATIVE_CHECKS_REQUIRED')
    examples=json.loads((LAB/'evidence/core_c3_examples.json').read_text());need(examples['count']==18,'C3_EXAMPLE_COVERAGE')
    index={r['identity']:r for r in rows};assigned={};packages=[]
    for key,(name,identities,dependencies,next_action)in PACKAGES.items():
        ids=[]
        for identity in identities.split():
            need(identity in index and identity not in assigned,'C4_PRIMARY_ASSIGNMENT:'+identity)
            assigned[identity]=key;ids.append(index[identity]['id'])
        packages.append(dict(id=key,name_ru=name,primary_capabilities=ids,requires=dependencies,state='QUEUED',
            next_action=next_action,closure='All applicable retained source members/conditional facets,current ordinary native consumer,resource/lifetime/docs and independent scoped target evidence for each primary group. Code/compile/draft receipt alone is not VERIFIED.',
            progress_interpretation='Unequal implementation routing packages,not new user stage count or time percentage'))
    need(set(assigned)==set(index),'C4_UNASSIGNED_GROUPS:'+','.join(sorted(set(index)-set(assigned))))
    for row in rows:
        doc=row['documentation'];need(doc['state']=='DRAFT_REVIEW_REQUIRED','C3_DOCUMENT_STATE_CHANGED')
        need(hashlib.sha256(Path(doc['path']).read_bytes()).hexdigest()==doc['sha256'],'C3_CARD_DRIFT')
        doc['state']='REVIEWED_CURRENT_SOURCE_REFERENCE_NOT_FEATURE_ACCEPTANCE'
        doc['review_receipt']='evidence/core_c3_reference_closure.json'
        row['implementation_package']=assigned[row['identity']]
    out=Path(p['canonical_registry']);temp=out.with_suffix('.jsonl.tmp')
    with temp.open('w')as stream:
        for row in rows:stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    temp.replace(out)
    receipt=dict(owner='CORE5_C3_REFERENCE',status='REFERENCE_STAGE_PASS_NOT_IMPLEMENTATION_OR_VISUAL_PASS',cards=111,
        source_api_checks='evidence/core_c3_reference_checks.json',examples='evidence/core_c3_examples.json',
        example_count=18,renderer_started=False,shader_binaries_compiled=False,
        semantic_self_review=['Explicit target-group contract vs available partial profile;GAP has no invented available API/full example',
            'Ordinary facade setters are parent recipe operations,not direct generic feature calls;stage JSON is not ConstructionProgram object',
            'UE cm/Zup vs external constructor Zup metres vs canonical stage LOCAL/metres/Yup are separately documented',
            'SIN example radians;source normalized/degree variants not silently equated;UV tiling/opacity/emission/data color roles distinct',
            'DepthFade vs refraction,counter vs array,emitter source mode vs component identity,previous-render data vs tessellation history split',
            'Native/Java transport/real legacy evaluator/import/proof paths and retained evidence scope made explicit',
            'Cold examples do not prove native/GPU image/performance/AAA;whole effect and user verdict remain C5'],
        human_readable_reference=str(DOWNLOAD/'CORE_REFERENCE_RU/INDEX_RU.txt'),
        current_readiness='93CODE_ONLY/partial,18GAP,0whole groups VERIFIED;documentation grants no implementation credit',
        next='C4 P1_PROGRAMME first;seven shared packages route all111groups with original source variants. Do not restart C1/C2or leave core scope for UI/ML')
    (LAB/'evidence/core_c3_reference_closure.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    ledger_path=LAB/'ledger.json';ledger=json.loads(ledger_path.read_text());plan=ledger['core_readiness_v1']
    plan['stages'][2].update(state='COMPLETE',result_ru='Справочник для всех111групп готов:назначение,данные,единицы,время,параметры,реальные места кода и вызовы,ограничения и примеры. Для отсутствующих возможностей прямо написано,что рабочего вызова пока нет.18небольшихпримеров проверены действующими функциями подготовки;это не18готовыхэффектов. Теперь перехожу к общим доработкам ядра по найденным пробелам.')
    plan['stages'][3]['state']='IN_PROGRESS';plan['active_stage']='C4';plan['completed_stages']=3
    plan['implementation_packages']=dict(version=1,primary_owner_by_capability={index[k]['id']:v for k,v in assigned.items()},
        order=['P1_PROGRAMME','P2_SIMULATION','P3_REPRESENTATION','P4_MATERIAL','P6_FIELDS','P5_EXTERNAL','P7_CLOSURE'],
        active_package='P1_PROGRAMME',packages=packages,
        progress='User core progress is VERIFIED X/111,not docs/package time estimate. Each package retains actual original source member/facet obligations. No silent denominator change.')
    plan['next_action']='C4 P1_PROGRAMME:inspect current trusted stage compiler deployment/source and retained operator/type contracts,then coherent shared native ordinary-programme/compiler/provider closure using existing sourceGPU/Filament/asset/history owners. Reuse all old proofs in exact scope;do not re-inventory111groups or polish one VFX. First establish actual local compiler/backend/artifact availability under existing resource guards;no APK/cloud/packages. Keep all111capability/docs/source variants and track VERIFIED X/111 only on real matching proof.'
    ledger_path.write_text(json.dumps(ledger,ensure_ascii=False,indent=2)+'\n')
    index_path=DOWNLOAD/'CORE_REFERENCE_RU/INDEX_RU.txt';text=index_path.read_text()
    text=text.replace('C3 документация проходит проверку.','C3 документация проверена; доработка ядра C4 в работе.')
    index_path.write_text(text)
    print(json.dumps(dict(status=receipt['status'],completed_stages='3/5',cards=111,implementation_routing_packages=len(packages),readiness_credit=0)))
if __name__=='__main__':main()
