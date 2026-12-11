#!/usr/bin/env python3
"""Exact UE5.1.1 GetSubUVDetails members; no compiled binding/runtime credit."""
import hashlib
import json

import ue_stage2_color_speed_scale_contract as scale
import ue_stage2_curve_member_contract as bridge
from ue_stage2_status_ready import derive,publish_version_proof

shared=scale.shared
VERSION=shared.VERSION
COMMIT=scale.COMMIT
GRAPH='GRAPH_FUNCTION_VERSION::/Niagara/Modules/Update/SubUV/V2/SubUVAnimation.SubUVAnimation@4FEB79C0430C227C7F90B5ADF01C5F7A'
SPECS={GRAPH:('bdf5a5368f95c0086df924a0d5636b0aef4f7ac80986a3d5a5a15809519d1db4',288,9,False)}
PROJECTION='8e5388bba932ff372701c1f97e65afb5e08a4c632f029a6002bf95ae62c53d57'
MEMBERS=((23,'BA9D74E143F70BCAAF93ADAB8C2092C9','GetSubUVDetails','Sprite',30,29,0),
 (82,'CF84638F47B527556F020D90F342F5B5','GetSubUVDetails001','Mesh',31,29,2),
 (218,'F3C861A74949A203928A7EB00AB1D54A','GetSubUVDetails002','Sprite',220,219,0),
 (222,'88333977413627D7B00839B7327ABE46','GetSubUVDetails003','Mesh',221,219,2))
NATIVE={
 'Source/Niagara/Private/NiagaraDataInterfaceSpriteRendererInfo.cpp':'e1888704be78930ae5692c9cc2aba2270b0ae35503fc4b0f14e87675c8dfcd5f',
 'Source/Niagara/Classes/NiagaraDataInterfaceSpriteRendererInfo.h':'c180ae9828350c6c63e9ce9af481fb9e32ad7b01781e9172e411342645bdb35f',
 'Shaders/Private/NiagaraDataInterfaceSpriteRendererInfoTemplate.ush':'4c6ef92cd0c44c1bcfd2449af59340469ef95a1c4753dfe7d2ce1b761965e549',
 'Source/Niagara/Private/NiagaraDataInterfaceMeshRendererInfo.cpp':'28d94b3302e60fe9bd5827716879fbdeb21983a69992637604ee7bb020d9167f',
 'Source/Niagara/Classes/NiagaraDataInterfaceMeshRendererInfo.h':'a9e3e4f03b36e46a64ec9144a9dfbca1463d2eb3a6e4970306feadaa1292700e',
 'Shaders/Private/NiagaraDataInterfaceMeshRendererInfoTemplate.ush':'e8144480fca2d4e4174d10f303efcfd5acede782fb05e32a0bc83de4f56d1e6d'}


def item_key(member):
    return 'REACHABLE_SCRIPTLESS_SIGNATURE::'+GRAPH.split('::',1)[1]+':'+member[1]+':'+member[2]


def signature(kind):
    index=1 if kind=='Sprite' else 46
    version='' if kind=='Sprite' else 'FunctionVersion=1,'
    return '(Name="GetSubUVDetails",Inputs=((Name="'+kind+'RendererInfo",TypeDefHandle=(RegisteredTypeIndex='+str(index)+'))),Outputs=((Name="BlendEnabled",TypeDefHandle=(RegisteredTypeIndex=76)),(Name="SubImageSize",TypeDefHandle=(RegisteredTypeIndex=77))),bMemberFunction=True,'+version+'bSupportsCPU=True,bSupportsGPU=True,ContextStageIndex=-1)'


def verify_source(root):
    sources=scale.verify_source(root)
    paths=dict(NATIVE,**bridge.BRIDGE)
    for p,sha in paths.items():
        if shared.sha_file(root/p)!=sha:raise ValueError('SUBUV_INFO_SOURCE_HASH_CHANGED:'+p)
    translator=(root/'Source/NiagaraEditor/Private/NiagaraHlslTranslator.cpp').read_text()
    if any(n not in translator for n in ('int32 DataInterfaceOwnerIdx = Inputs[0];','Sig.EqualsIgnoringSpecifiers(OutSignature)',
      'OutSignature.OwnerName = Info.Name;','Info.RegisteredFunctions.Add(OutSignature);')):
        raise ValueError('SUBUV_INFO_NATIVE_MEMBER_BINDING_CHANGED')
    for kind in ('Sprite','Mesh'):
        cpp=(root/f'Source/Niagara/Private/NiagaraDataInterface{kind}RendererInfo.cpp').read_text()
        template=(root/f'Shaders/Private/NiagaraDataInterface{kind}RendererInfoTemplate.ush').read_text()
        needles=('GetSubUVDetailsName("GetSubUVDetails")','TEXT("'+kind+'RendererInfo")',
          'GetBoolDef(), TEXT("BlendEnabled")','GetVec2Def(), TEXT("SubImageSize")',
          '&UNiagaraDataInterface'+kind+'RendererInfo::VMGetSubUVDetails',
          kind+'Renderer ? '+kind+'Renderer : GetDefault<UNiagara'+kind+'RendererProperties>()',
          'OutBlendEnabled.SetAndAdvance(Properties->bSubImageBlend != 0);','OutSubImageSize.SetAndAdvance(SubImageSize);')
        if any(n not in cpp for n in needles) or any(n not in template for n in (
          'void GetSubUVDetails_{ParameterName}(out bool bBlendEnabled, out float2 SubImageSize)',
          'bBlendEnabled = {ParameterName}_bSubImageBlend != 0;','SubImageSize = {ParameterName}_SubImageSize;')):
            raise ValueError('SUBUV_INFO_NATIVE_OUTPUT_CHANGED:'+kind)
        if kind=='Mesh' and any(n not in cpp for n in ('InitialVersion = 0,','AddSizeToMeshLocalBounds,',
          'LatestVersion = VersionPlusOne - 1','Signature.FunctionVersion = (uint32)ENDIMeshRendererInfoVersion::LatestVersion;')):
            raise ValueError('SUBUV_INFO_MESH_VERSION_CHANGED')
    return dict(paths,**{p:sha for p,sha in sources.values()})


def verify_graph(data,graph):
    if (graph['script_path']+'@'+graph['requested_version']!=GRAPH.split('::',1)[1] or
        graph['resolved_version']!='4FEB79C0430C227C7F90B5ADF01C5F7A' or
        graph['engine_version']!='5.1.1-23901901+++UE5+Release-5.1'):
        raise ValueError('SUBUV_INFO_GRAPH_VERSION_CHANGED')
    sha=hashlib.sha256(json.dumps(scale.semantic_projection(graph),sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if sha!=PROJECTION:raise ValueError('SUBUV_INFO_GRAPH_SEMANTICS_CHANGED')
    mapsha=None
    for index,guid,display,kind,get,switch,offset in MEMBERS:
        node=graph['nodes'][index];props=shared.properties(node)
        if (node['guid']!=guid or node['class']!='NiagaraNodeFunctionCall' or
            props['Signature']!=signature(kind) or props['FunctionDisplayName']!=display or
            props['FunctionScript']!='None' or props['FunctionSpecifiers']!='()'):
            raise ValueError('SUBUV_INFO_MEMBER_SIGNATURE_CHANGED')
        defaults,mapsha=shared.parameter_map_defaults(data,graph,(get,))
        alias='Module.Sprite Renderer ' if kind=='Sprite' else 'Module.Mesh Renderer'
        if defaults.get(alias)!=('',[]):raise ValueError('SUBUV_INFO_RECEIVER_DEFAULT_CHANGED')
        expected=((kind+'RendererInfo','INPUT',[str(get)+':1']),('BlendEnabled','OUTPUT',[str(switch)+':'+str(offset+1)]),
                  ('SubImageSize','OUTPUT',[str(switch)+':'+str(offset)]))
        for pin,(name,direction,edges) in zip(node['pins'],expected):
            if (pin['name'],pin['direction'],pin['linked_pin_keys'])!=(name,direction,edges):
                raise ValueError('SUBUV_INFO_OUTPUT_ORDER_CHANGED')
        if graph['nodes'][get]['pins'][1]['name']!=alias:
            raise ValueError('SUBUV_INFO_RECEIVER_ALIAS_CHANGED')
    return mapsha


def renderer_reference(selected,class_default):
    """Caller-supplied renderer/CDO property fixture; never assume CDO constants."""
    properties=class_default if selected is None else selected
    return bool(properties['blend']),tuple(properties['subimage_size'])


def rule(member,mapsha):
    index,guid,display,kind,get,switch,offset=member
    result=shared.pure_contract(
      kind+'RendererInfo typed member receiver; outputs bool BlendEnabled and float2 SubImageSize (X,Y) in saved/native order',
      'Fresh PersistentGuid Module.'+kind+'Renderer graph receiver default blank; blank does NOT prove a compiled null DI or selected renderer. Native renderer property pointer when null chooses exact renderer class-default object, not texture dimensions or guessed1x1',
      'Exact FunctionName GetSubUVDetails; Sprite no FunctionVersion, Mesh FunctionVersion1 matches native LatestVersion. CPU name routes VMGetSubUVDetails. Current selected renderer pointer and initialized DI/compiled owner remain external',
      'CPU read selectedRenderer or GetDefault<UNiagara'+kind+'RendererProperties>; for each VM instance emit bSubImageBlend!=0 and float2(Properties.SubImageSize), bool first then XY. Native GPU render command snapshots these properties into DI proxy, shader parameters pass snapshot and template outputs same bool/float2. Property change/dirty/push ordering is authoritative, CPU/current vs stale GPU proxy values not presumed identical',
      'SubImageSize is atlas grid supplied by renderer properties, not pixel dimensions or UV reciprocals. No rounding/clamp/normalization applied by this member',
      'Read-only renderer info; graph node'+str(index)+' feeds source RendererType switch'+str(switch)+' '+kind+' inputs. No Particles.* mapwrite, spawn, RNG or simulation update')
    result.update(pin_map_sha256=mapsha,resource_binding='Exact member graph receiver alias, signature/typed edges, native GetFunctions and registeredOwner translator bridge. Actual DI initialization, selected renderer object/CDO values and per-node compiled receiver/activation NOT_CERTIFIED',
      state='Source CopyTo preserves renderer pointer; renderer change marks renderdata dirty; async render command/proxy owns GPU snapshot lifetime. No per-instance simulation payload invented',
      backend='Exact UE5.1.1 source only; UE5.0/new runtime/physical parity not asserted',execution='NOT_TESTED',per_node_default_binding='NOT_CERTIFIED')
    return result


def build(data,graphs,root):
    if data.get('stage2_native_source_batch',{}).get('ue_commit')!=COMMIT or set(graphs)!=set(SPECS):
        raise ValueError('SUBUV_INFO_SOURCE_SCOPE_CHANGED')
    sources=verify_source(root);mapsha=verify_graph(data,graphs[GRAPH]);items=data['stage2_active_dependency_worklist']['items']
    refs=['UE_SOURCE_COMMIT:'+COMMIT,'UE_EDITOR_GRAPH_SHA256:'+SPECS[GRAPH][0],'CURRENT_PIN_MAP_SHA256:'+mapsha]
    refs += [p+':sha256='+sha for p,sha in sources.items()]
    edges=set(items[GRAPH]['control']['outgoing_graph_edges'])
    for member in MEMBERS:
        key=item_key(member)
        if items[key]['control']['id'] not in edges:raise ValueError('SUBUV_INFO_CHILD_JOIN_CHANGED')
        publish_version_proof(data,key,VERSION,rule(member,mapsha),refs,['test_ue_stage2_subuv_renderer_info_contract.py'],'ue_stage2_subuv_renderer_info_contract_v1')
    return derive(data)


def publish_sprite_class(data,root):
    """Close the class lifecycle only; preserve separate member/receiver proofs."""
    sources=verify_source(root)
    cpp=(root/'Source/Niagara/Private/NiagaraDataInterfaceSpriteRendererInfo.cpp').read_text()
    for needle in ('PerInstanceDataPassedToRenderThreadSize() const override { return 0; }',
                   'Parameters.bIsValid\t\t\t= InProperties != nullptr;',
                   'ShaderParameters_RT = Parameters;',
                   '*ShaderParameters = DIProxy.ShaderParameters_RT;',
                   'DestinationTyped->SpriteRenderer = SpriteRenderer;',
                   'Flags &= ~ENiagaraTypeRegistryFlags::AllowUserVariable;',
                   'Flags &= ~ENiagaraTypeRegistryFlags::AllowSystemVariable;'):
        if needle not in cpp:raise ValueError('SPRITE_INFO_LIFECYCLE_CHANGED')
    inventory=data['stage2_compiled_domain_inventory']
    klass='/Script/Niagara.NiagaraDataInterfaceSpriteRendererInfo'
    if inventory['ue_source_commit']!=COMMIT:raise ValueError('SPRITE_INFO_INVENTORY_VERSION_CHANGED')
    uses=[]
    for effect,row in inventory['per_effect'].items():
        if row.get('pack')!='Warrior':continue
        for program in row['program_bindings']:
            for owner,kind in program['di_owners']:
                if kind==klass:
                    if not program['compiled_code_sha256']:raise ValueError('SPRITE_INFO_COMPILED_IDENTITY_MISSING')
                    uses.append({'effect':effect,'script':program['script'],'owner':owner,
                                 'usage':program['usage'],'code':program['compiled_code_sha256']})
    if len(uses)!=6:raise ValueError('SPRITE_INFO_SELECTED_BINDINGS_CHANGED')
    r=shared.pure_contract('Compiled DI owner/name/class and exact saved shader/program identities below; current selected SpriteRenderer pointer',
        'Null renderer selects the source SpriteRendererProperties CDO for value queries; IsValid remains false. Do not replace CDO values with guessed constants',
        'CPU members dispatch by exact name; GPU template-supported methods require compiler parameter receiver. User/System variable registry flags explicitly excluded',
        'Constructor creates proxy and marks dirty; PostLoad conditional-loads renderer and attaches change handler. Copy detaches old handler, copies renderer pointer, attaches handler, marks dirty. Change snapshots properties into queued render command, then SetShaderParameters copies RT snapshot',
        'SourceMode/alignment/facing enum values and float2 SubImageSize; bool BlendEnabled; no unit conversion',
        'No per-instance payload (size0), simulation tick or world mutation. Pointer-derived IsValid and class-default property values are distinct')
    r.update(state='GPU reads committed proxy snapshot; CPU reads renderer/current CDO. Async render order means no unconditional equality of current CPU and GPU values',
        rng='None',time='Dirty/change/render command ordering, not particle age',
        resource_binding='Typed compiled owner receiver joins below; selected native renderer/CDO and ordered render update are required external ports',
        typed_external_inputs='Current renderer/CDO properties produced by Niagara renderer owner, component registration and render-command revision; consumed by VM/template query. Values not fabricated',
        compiled_uses=uses,execution='NOT_TESTED',proof_scope='UE511_CLASS_HOST_SEMANTICS_NOT_RUNTIME_PARITY')
    refs=['UE_COMMIT:'+COMMIT,'COMPILED_SOURCE_ARCHIVE_SHA256:'+inventory['archive_sha256']]
    refs += [p+':sha256='+h for p,h in sources.items()]
    publish_version_proof(data,'COMPILED_DI_CLASS::'+klass,VERSION,r,refs,
        ['test_ue_stage2_subuv_renderer_info_contract.py'],'ue_stage2_sprite_info_class_v1')
    return derive(data)
