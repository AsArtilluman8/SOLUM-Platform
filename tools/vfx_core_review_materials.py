"""C2 reviewed existing material/resource paths;no new renderer or simulation."""
import collections,json
from pathlib import Path
from vfx_core_readiness import LAB,read,need
from vfx_core_review_math import location,JAVA
KERNEL='tools/ue_asset_tool/src/ueassettool/material_kernel.py'
FRONT='tools/vfx_material_program.py'
PRESENTER=JAVA+'SolumFilamentHeroVfxPresenter.java'
PROGRAM=JAVA+'SolumVfxMaterialProgram.java'
CATALOG=JAVA+'SolumVfxResourceCatalog.java'
OWNER=JAVA+'SolumFilamentAuthoredMaterialPrograms.java'
PROBE='tools/device_reality_lab/probes/SolumVfxImportedLayerProof.java'
REVIEW={
 'material_surface':('Typed authored lit/unlit material compiler and retained prepared-source kernel already exist. v2 lit outputs base_color/emissive/opacity/roughness/metallic/specular with optional normal/AO. Current profile is NOT every Unreal material expression or blend/shading combination.',
     [(FRONT,'def compile_program(document):'),(KERNEL,'def compile_kernel('),(OWNER,'MaterialInstance create(')]),
 'material_selection':('Presenter selects authored/prepared/legacy material by admitted resource contract. Authored programs cached by programSha,instances per material binding;instance teardown precedes program teardown. Shared material and instance are not duplicate simulators.',
     [(PRESENTER,'boolean authored=SolumVfxResourceCatalog.authoredMaterial(layer.material)!=null;'),(OWNER,'programs.get(binding.programSha)'),(OWNER,'program.createInstance()')]),
 'material_parameters':('Binding schema validates exact shader uniform names/types/count and scalar/texture slots;unbound/mismatched parameters reject. Broad source dynamic UObject properties and arbitrary material parameter types are not automatically covered by the bounded scalar/SAMPLER_2D profile.',
     [(OWNER,'HashMap<String,Material.Parameter.Type> expected='),(OWNER,'program.getParameterCount()!=expected.size()'),(PROGRAM,'boolean matchesMaterial(')]),
 'dynamic_material':('Per-particle CUSTOM2 dynamic0 data and material contract already exist;not merely layer uniform color. Authored material renderer gate permits particleClock/dynamic0 on sprite/flipbook/mesh,atlas on sprite/flipbook. DynamicParameter default is not proof actual producer was bound.',
     [(FRONT,"'DynamicParameter':"),(KERNEL,'material.dynamicValue = getCustom2();'),(OWNER,'CUSTOM2)!=binding.dynamic0'),(PROGRAM,'boolean supportsRenderer(')]),
 'texture_sampling':('Sample/Flipbook/Pan/UV,explicit SRGB_COLOR vs LINEAR_DATA and sampler options feed existing typed kernel/Filament bindings. This does not yet establish all source cube/2D-array/volume/virtual texture sampling and derivatives/mip variants.',
     [(FRONT,"'Sample':"),(FRONT,"'Flipbook':"),(OWNER,'binding.validateTextures(textures);')]),
 'resource_textures':('Resource catalog carries texture/mask/flipbook identities,hashes,alpha/color-space/wrap/channel/mip intent;authored owner uses SAMPLER_2D. Native multidimensional texture resource/provider coverage must not be inferred from resource names.',
     [(CATALOG,'public enum Type'),(CATALOG,'public enum ColorSpace'),(OWNER,'Material.Parameter.Type.SAMPLER_2D')]),
 'material_depth':('Imported kernel already lowers DepthFade with explicit scene/fragment cm depth and mobile65500 clamp. Filament shader samples current structure depth and reconstructs view depth. Ordinary authored frontdoor OPS list does not expose DepthFade;scoped import functionality must be reused,not rewritten.',
     [(KERNEL,'elif kind == "DepthFade":'),(KERNEL,'if required & FILAMENT_SCENE_DEPTH_INPUTS:'),(FRONT,'OPS = {')]),
 'material_distortion':('Imported kernel has source Refraction and separate distortion accumulation/resolution. Presenter publishes current View inputs through a provider;default seam throws. Actual implementation found in ImportedLayerProof,not standard authored material provider. Ordinary recipe distortionHook rejects,so import proof does not mean normal creation path complete.',
     [(KERNEL,"contract.get('RefractionMode')"),(PRESENTER,'default void publishSourceDistortionInputs('),(PROBE,'@Override public void publishSourceDistortionInputs('),(PROBE,'currentView.setSolumSourceDistortion(')]),
 'normal_frames':('Authored lit shader requires TANGENTS and bound sampled normal;F04 retained GPU checks compare sampled vs numeric and negative flat controls. This does not certify every mesh/sprite/ribbon frame,source normal space or imported handedness.',
     [(OWNER,'VertexBuffer.VertexAttribute.TANGENTS'),(FRONT,"optional_outputs={'normal','ambient_occlusion'}")]),
 'subuv':('Authored Flipbook graph,binding atlas dimensions and material subUvGrid already exist. Renderer gates and actual per-particle atlas stream must be checked together;atlas input defaults are not a complete source frame/blend-mode proof.',
     [(FRONT,"'Flipbook':"),(PROGRAM,'material.flipbookColumns==atlasColumns'),(OWNER,'instance.setParameter("subUvGrid"')]),
 'presentation_hdr':('Authored material distinguishes EXPOSURE_RELATIVE unlit from LINEAR_SURFACE_EMISSION_RELATIVE lit contract. Imported emissive/refraction and Filament output are not a complete artistic exposure/bloom acceptance;scene View/render settings are an external owner,not a particle variable.',
     [(FRONT,"COLOR_CONTRACT = 'solum.unlit-exposure-relative/v1'"),(FRONT,"SURFACE_COLOR_CONTRACT = 'solum.lit-linear-emission-relative/v1'"),(FRONT,"document['color_contract']")])
}
def main():
    p,rows=read();need(p['active_stage']=='C2','C2_MATERIAL_REVIEW_ONLY');index={r['identity']:r for r in rows}
    rid='C2_MATERIAL_RESOURCE_REVIEW_01';changed=[]
    for key,(fact,sources) in REVIEW.items():
        row=index[key];old=row.get('owner_assessment');need(old is None or old.get('review_id')==rid,'C2_REVIEW_CONFLICT:'+key)
        refs=[location(path,marker) for path,marker in sources]
        row['owner_assessment']=dict(review_id=rid,review_state='SOURCE_AND_CONSUMER_PROFILE_REVIEWED_NOT_WHOLE_GROUP_PARITY',
            code_status='CODE_ONLY',owner=dict(cold_graph=FRONT,material_kernel=KERNEL,resource_admission=CATALOG,
                binding=PROGRAM,program_instance_lifetime=OWNER,scene_consumer=PRESENTER),
            source_refs=refs,reviewed_finding=fact,
            consumer=dict(ordinary='PRESENTER_PREPARES_AUTHORED_MATERIAL_RESOURCE_WITH_BUILTIN_PROVIDER',
                imported='PREPARED_SOURCE_REQUIRES_EXPLICIT_PROVIDER;DISTORTION_PROVIDER_FOUND_IN_PROOF_HARNESS'),
            retained_evidence=[dict(path='evidence/f04_material_resources_review.json',
                scope='Declared RGBA8 color/mask/normal/flow/sampler resource roles+history+actual GPU controls;not all material/source profiles')],
            remaining=['Check current source/artifact hashes before reusing runtime receipts',
                'Map all retained source members/typed domains/platforms and required resource/producer/render-state combinations',
                'Connect imported capabilities to ordinary authoring/native product boundary where missing;do not invent second material engine',
                'Source-aware depth/distortion/HDR temporal and scene interaction evidence remains distinct from graph compile'],
            all_source_members_implemented=False,acceptance_credit=0,
            duplicate_classification='COLD_COMPILER_BINARY_CONTRACT_PROGRAM_OWNER_AND_RENDER_CONSUMER_ARE_COMPLEMENTARY')
        row['status']='CODE_ONLY';changed.append(row['id'])
    out=Path(p['canonical_registry']);temp=out.with_suffix('.jsonl.tmp')
    with temp.open('w') as stream:
        for row in rows:stream.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
    temp.replace(out)
    receipt=dict(owner=rid,status='C2_PARTIAL_MAPPING_NOT_STAGE_PASS',groups_assessed=changed,group_count=len(changed),
        source_refs=[r for key in changed for r in next(x for x in rows if x['id']==key)['owner_assessment']['source_refs']],
        findings=['DepthFade native shader lowering already exists;ordinary graph admission is different coverage',
            'Distortion prepared-source seam and proof provider already exist;do not call whole renderer missing',
            'Retained F04 closed one bounded material-resource profile,not all11semantic groups'],readiness_credit=0)
    (LAB/'evidence/core_c2_material_resource_review.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    counts=collections.Counter(r['status'] for r in rows)
    print(json.dumps(dict(status=receipt['status'],this_batch=len(changed),assessed=sum(r.get('owner_assessment')is not None for r in rows),total=len(rows),states=dict(counts))))
if __name__=='__main__':main()
