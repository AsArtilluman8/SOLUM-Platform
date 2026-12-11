"""Strict source-identity join for imported VFX material execution.

This is an immutable host handoff, not a claim that a renderer ran. A physical
receipt from the existing Filament presenter is required before capture.
"""
from .renderer_plan import _material_identity
from .curve import NIAGARA_NATIVE_CURVE_CHANNELS
from .errors import UEAssetError
import hashlib
import json
import math
import re
import copy


def plan_owner_native_delivery(packet):
    """Bound delivery inventory, not another source audit or an executor.

    This reports the last verified integration boundary of existing handlers.
    Runtime receipts, not this host classification, certify scene execution.
    Every original input survives, including unsupported sibling operations.
    Unknown operations stay UNASSESSED rather than disappearing from the total.
    """
    if packet.get('schema') != 'solum.owner-execution-routes/v1':
        raise ValueError('OWNER_DELIVERY_PACKET_SCHEMA_UNSUPPORTED')
    states={
        'K2Node_ExecutionSequence': ('HOST_IMPLEMENTED_CURRENT_OWNER_BINDING_REQUIRED','CURRENT_OWNER_EXECUTION_REGISTRATION_REQUIRED'),
        'Delay': ('HOST_IMPLEMENTED_CURRENT_WORLD_BINDING_REQUIRED','CURRENT_WORLD_LATENT_REGISTRATION_REQUIRED'),
        'K2Node_Timeline': ('HOST_IMPLEMENTED_CURRENT_COMPONENT_BINDING_REQUIRED','CURRENT_COMPONENT_TIMELINE_REGISTRATION_REQUIRED'),
        'SetScalarParameterValue': ('API_IMPLEMENTED_CURRENT_MID_BINDING_REQUIRED','CURRENT_SOURCE_MID_AND_MEMBER_REGISTRATION_REQUIRED'),
        'CreateDynamicMaterialInstance': ('API_IMPLEMENTED_CURRENT_RESOURCE_BINDING_REQUIRED','CURRENT_SOURCE_PARENT_AND_MID_CREATION_REQUIRED'),
        'SetDecalMaterial': ('PHYSICAL_CONSUMER_REQUIRED','CURRENT_DEFERRED_DECAL_EXECUTOR_REQUIRED'),
        'SpawnDecalAtLocation': ('PHYSICAL_CONSUMER_REQUIRED','CURRENT_DEFERRED_DECAL_EXECUTOR_REQUIRED'),
        'SetFadeIn': ('PHYSICAL_CONSUMER_REQUIRED','CURRENT_DECAL_COMPONENT_LIFETIME_REQUIRED'),
        'SetFadeOut': ('PHYSICAL_CONSUMER_REQUIRED','CURRENT_DECAL_COMPONENT_LIFETIME_REQUIRED'),
        'K2Node_VariableSet': ('PARTIAL_AUTHORED_INSTANCE_SETTERS_IMPLEMENTED','CURRENT_SCENE_OWNER_AND_BUILTIN_PROPERTY_BINDING_REQUIRED'),
        'Activate': ('PHYSICAL_CONSUMER_REQUIRED','CURRENT_COMPONENT_ACTIVATION_REQUIRED'),
        'Deactivate': ('PHYSICAL_CONSUMER_REQUIRED','CURRENT_COMPONENT_DEACTIVATION_REQUIRED'),
        'SetAsset': ('PHYSICAL_CONSUMER_REQUIRED','CURRENT_COMPONENT_RESOURCE_SWAP_REQUIRED'),
        'SetCastShadow': ('PHYSICAL_CONSUMER_REQUIRED','CURRENT_COMPONENT_SHADOW_SETTING_REQUIRED'),
        'K2_DestroyActor': ('CURRENT_INSTANCE_LIFETIME_REQUIRED','CURRENT_OWNER_RELEASE_REQUIRED'),
        'K2Node_SpawnActorFromClass': ('CURRENT_INSTANCE_LIFETIME_REQUIRED','CURRENT_SOURCE_ACTOR_FACTORY_REQUIRED'),
        'PlayWorldCameraShake': ('HOST_CHANNEL_IMPLEMENTED_CURRENT_VIEW_BINDING_REQUIRED','CURRENT_WORLD_CAMERA_SHAKE_REQUIRED'),
        'K2Node_CallFunction': ('CURRENT_FUNCTION_CONTEXT_REQUIRED','CURRENT_SOURCE_HELPER_CALL_REQUIRED'),
    }
    owners=[];groups={};seen=set()
    for binding in packet['bindings']:
        owner=binding['owner'];digest=binding['source_program_sha256']
        if not re.fullmatch('[0-9a-f]{64}',digest):
            raise ValueError('OWNER_DELIVERY_SOURCE_HASH_INVALID')
        calls=[]
        for source in binding['inputs']:
            key=(owner,source['input'])
            if key in seen:
                raise ValueError('OWNER_DELIVERY_INPUT_DUPLICATE')
            seen.add(key);operation=source['operation']
            state,reason=states.get(operation,('UNASSESSED','CURRENT_OPERATION_ASSESSMENT_REQUIRED'))
            calls.append(dict(input=source['input'],node=source['node'],operation=operation,
                              state=state,reason=reason,scene_certified=False))
            group=groups.setdefault(operation,dict(operation=operation,state=state,reason=reason,
                                                    count=0,owners=[]))
            group['count']+=1
            if owner not in group['owners']:group['owners'].append(owner)
        owners.append(dict(owner=owner,source_program_sha256=digest,calls=calls,
                           state='CURRENT_SCENE_REGISTRATION_NOT_CERTIFIED'))
    return dict(schema='solum.owner-native-delivery/v1',owners=owners,
                groups=list(groups.values()),input_count=len(seen),scene_certified_calls=0,
                scope='ORIGINAL_INPUT_BOUNDARIES_NOT_FULL_PARTICLE_OR_MATERIAL_COVERAGE',
                evidence='CURRENT_CODE_AND_HOST_API_BOUNDARY_NOT_MALI_RECEIPTS')


def plan_owner_execution_routes(packet):
    """Saved exec edges into the existing Runtime's instance-local dispatcher.

    Sequence is the only intrinsic control instruction. Native calls, Timeline
    control and latent actions still require current typed owner handlers. In
    particular this neither invents a latent UUID nor synchronously runs Delay.
    Typed data contracts accompany the routes, including pure producers. Their
    handler must resolve current values before a native call; saved defaults are
    not a replacement for linked values. No actor launch is manufactured here.
    """
    if packet.get('schema')!='SOLUM_UE511_OWNER_SOURCE_PROGRAM_V1' or packet.get('gaps'):
        raise ValueError('OWNER_EXECUTION_SOURCE_PROGRAM_UNPROVEN')
    bindings=[]
    for owner,program in packet['programs'].items():
        payload={k:v for k,v in program.items() if k!='source_program_sha256'}
        digest=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,
            separators=(',',':')).encode()).hexdigest()
        if digest!=program['source_program_sha256']:
            raise ValueError('OWNER_EXECUTION_SOURCE_PROGRAM_HASH_CHANGED:'+owner)
        nodes={n['path']:n for n in program['execution_bindings']['nodes']}
        operations={n['node']:n for n in program['operations']}
        if (len(nodes)!=len(program['execution_bindings']['nodes'])
                or not set(operations).issubset(nodes)):
            raise ValueError('OWNER_EXECUTION_NODE_BINDING_CHANGED')
        # Original editor topology includes inactive nodes. Only the already
        # source-certified reachable operations enter this execution packet.
        nodes={path:node for path,node in nodes.items() if path in operations}
        routes=[dict(output=p['identity'],targets=list(p['consumers']))
            for n in nodes.values() for p in n['exec_outputs']]
        targets={t for r in routes for t in r['targets']}
        outputs={r['output'] for r in routes}
        if len(outputs)!=len(routes):raise ValueError('OWNER_EXECUTION_OUTPUT_DUPLICATE')
        inputs=[]
        for path,node in nodes.items():
            op=operations[path];sequence=op['node_class'].endswith('K2Node_ExecutionSequence')
            # Original saved pin order, not lexical then_N order.
            branches=[p['identity'] for p in node['exec_outputs']
                if p['name'].startswith('then') and p['consumers']] if sequence else []
            for pin in op['pins']:
                if pin['identity'] not in targets:continue
                if (pin['direction']!='INPUT'
                        or pin['type']['PinCategory']['value_ue_text']!='exec'):
                    raise ValueError('OWNER_EXECUTION_TARGET_NOT_EXEC_INPUT')
                inputs.append(dict(input=pin['identity'],node=path,
                    operation=op.get('native_operation',op['node_class'].rsplit('.',1)[-1]),
                    mode='SEQUENCE' if sequence else 'CURRENT_OWNER_HANDLER',outputs=branches))
        identities={r['input'] for r in inputs}
        if len(identities)!=len(inputs) or identities!=targets:
            raise ValueError('OWNER_EXECUTION_TARGET_UNBOUND')
        if len(inputs)>512 or len(routes)>512:raise ValueError('OWNER_EXECUTION_ROUTE_BUDGET')
        delays=[];timeline_controls=[];real_members={}
        control_names={'Play':'PLAY','PlayFromStart':'PLAY_FROM_START','Stop':'STOP',
                       'Reverse':'REVERSE','ReverseFromEnd':'REVERSE_FROM_END'}
        for path,op in operations.items():
            if not op['node_class'].endswith('K2Node_Timeline'):continue
            for pin in op['pins']:
                if pin['identity'] not in targets:continue
                if pin['name'] not in control_names:
                    raise ValueError('OWNER_TIMELINE_CURRENT_CONTROL_UNSUPPORTED:'+pin['name'])
                timeline_controls.append(dict(node=path,exec_input=pin['identity'],
                    control=control_names[pin['name']]))
        for path,op in operations.items():
            if op.get('native_operation')!='Delay':continue
            pins={p['name']:p for p in op['pins']}
            node_guid=op['source_properties'].get('NodeGuid',{}).get('value_ue_text','')
            duration=pins.get('Duration',{})
            if (not re.fullmatch('[0-9A-Fa-f]{32}',node_guid)
                    or not duration or duration['direction']!='INPUT'
                    or duration['type']['PinCategory']['value_ue_text']!='real'
                    or duration['type']['PinSubCategory']['value_ue_text']!='float'
                    or pins.get('execute',{}).get('identity') not in identities
                    or pins.get('then',{}).get('identity') not in outputs):
                raise ValueError('OWNER_DELAY_BINDING_UNSUPPORTED:'+path)
            producers=duration['linked_owner_pin_guids']
            if producers:
                if len(producers)!=1:raise ValueError('OWNER_DELAY_DURATION_AMBIGUOUS')
                source_node=producers[0].rsplit(':',1)[0]
                if source_node not in operations:
                    raise ValueError('OWNER_DELAY_DURATION_PRODUCER_UNBOUND')
                source_op=operations[source_node]
                source_pins=[p for p in source_op['pins'] if p['identity']==producers[0]]
                if len(source_pins)!=1 or source_pins[0]['direction']!='OUTPUT':
                    raise ValueError('OWNER_DELAY_DURATION_OUTPUT_UNBOUND')
                source_type=source_pins[0]['type']
                scalar_type=source_type['PinSubCategory']['value_ue_text']
                if (source_type['PinCategory']['value_ue_text']!='real'
                        or scalar_type not in ('float','double')):
                    raise ValueError('OWNER_DELAY_DURATION_TYPE_UNSUPPORTED')
                conversion='DOUBLE_TO_FLOAT' if scalar_type=='double' else 'IDENTITY_FLOAT'
                value=dict(mode='CURRENT_OUTPUT',output=producers[0],source_type=scalar_type,
                           conversion=conversion)
                if source_op['node_class'].endswith('K2Node_VariableGet'):
                    member=source_op.get('member_binding',{})
                    decl=member.get('declaration',{})
                    guid=decl.get('VarGuid','');name=decl.get('VarName','').strip('"')
                    if (member.get('kind')!='CURRENT_AUTHORED_MEMBER' or not name
                            or not re.fullmatch('[0-9A-Fa-f]{32}',guid)
                            or decl.get('VarType')!='(PinCategory="real",PinSubCategory="'+scalar_type+'")'):
                        raise ValueError('OWNER_DELAY_CURRENT_MEMBER_UNPROVEN')
                    real_members[producers[0]]=dict(output=producers[0],member_guid=guid,
                        member_name=name,source_type=scalar_type,conversion=conversion)
            else:
                number=float(duration['default_value'])
                if not math.isfinite(number):raise ValueError('OWNER_DELAY_DURATION_NONFINITE')
                value=dict(mode='LITERAL',value=number)
            delays.append(dict(node=path,source_node_guid=node_guid,
                exec_input=pins['execute']['identity'],completed_output=pins['then']['identity'],
                duration=value))
        scalar_calls=[]
        for path,op in operations.items():
            if op.get('native_operation')!='SetScalarParameterValue':continue
            pins={p['name']:p for p in op['pins']}
            receiver=pins['self']['linked_owner_pin_guids']
            if (len(receiver)!=1 or pins['execute']['identity'] not in identities
                    or pins['then']['identity'] not in outputs):
                raise ValueError('OWNER_NATIVE_SCALAR_RECEIVER_OR_ROUTE_UNBOUND:'+path)
            producer=operations.get(receiver[0].rsplit(':',1)[0],{})
            member=producer.get('member_binding',{});declaration=member.get('declaration',{})
            guid=declaration.get('VarGuid','');name=declaration.get('VarName','').strip('"')
            if (not producer.get('node_class','').endswith('K2Node_VariableGet')
                    or member.get('kind')!='CURRENT_AUTHORED_MEMBER'
                    or not re.fullmatch('[0-9A-Fa-f]{32}',guid) or not name
                    or '/Script/Engine.MaterialInstanceDynamic' not in declaration.get('VarType','')):
                raise ValueError('OWNER_NATIVE_SCALAR_CURRENT_MEMBER_UNPROVEN:'+path)
            scalar_calls.append(dict(node=path,exec_input=pins['execute']['identity'],
                receiver_pin=pins['self']['identity'],parameter_pin=pins['ParameterName']['identity'],
                value_pin=pins['Value']['identity'],then_output=pins['then']['identity'],
                member_guid=guid,member_name=name))
        data_contracts=[]
        for path,op in operations.items():
            # Preserve the complete admitted pin contract, not a lossy scalar
            # projection. In particular object receivers, resource defaults,
            # reference/container types and ignored defaults remain explicit.
            pins=[p for p in op['pins']
                if p['type']['PinCategory']['value_ue_text']!='exec']
            if len({p['identity'] for p in pins})!=len(pins):
                raise ValueError('OWNER_DATA_PIN_IDENTITY_DUPLICATE:'+path)
            data_contracts.append(dict(node=path,node_class=op['node_class'],
                operation=op.get('native_operation'),pins=copy.deepcopy(pins),
                source_properties=copy.deepcopy(op.get('source_properties',{})),
                member_binding=copy.deepcopy(op.get('member_binding')),
                execution='CURRENT_OWNER_HANDLER_REQUIRED'))
        bindings.append(dict(owner=owner,source_program_sha256=digest,inputs=inputs,routes=routes,
            data_contracts=data_contracts,
            native_scalar_calls=scalar_calls,
            delay_actions=delays,timeline_controls=timeline_controls,real_members=list(real_members.values()),
            required_current_inputs=['current_owner_instance','source_native_data_and_action_handlers',
                'source_world_latent_uuid_callback_elapsed','source_component_timeline_controls'],
            execution='NOT_RUN'))
    result=dict(schema='solum.owner-execution-routes/v1',bindings=bindings,count=len(bindings),
        runtime='NOT_RUN',visual='NOT_TESTED')
    result['native_delivery']=plan_owner_native_delivery(result)
    return result


def _owner_timeline_scalar_actions(program, tracks, update):
    """Lower only the proven MID scalar calls at Update's immediate edges.

    Keep each call's then-output for the original continuation dispatcher;
    notably a following camera-shake call must not disappear or run twice.
    Values are actual track outputs, never the sink pin's editor default zero.
    """
    nodes={n['path']:n for n in program['execution_bindings']['nodes']}
    ops={n['node']:n for n in program['operations']}
    outputs={t['output'] for t in tracks};actions=[]
    for link in update['linked_owner_pin_guids']:
        path=link.rsplit(':',1)[0];node=nodes[path];op=ops[path]
        if op.get('native_operation')!='SetScalarParameterValue':
            raise ValueError('OWNER_TIMELINE_UPDATE_ACTION_UNSUPPORTED:'+path)
        fields={r['name']:r for r in node['data_inputs']}
        receiver=fields['self']['producers'];value=fields['Value']['producers']
        name=fields['ParameterName']
        if (len(receiver)!=1 or len(value)!=1 or value[0] not in outputs
                or name['producers'] or not name['default_value']):
            raise ValueError('OWNER_TIMELINE_SCALAR_INPUT_UNBOUND')
        member=ops[receiver[0].rsplit(':',1)[0]].get('member_binding',{})
        declaration=member.get('declaration',{})
        guid=declaration.get('VarGuid','');member_name=declaration.get('VarName','').strip('"')
        if (member.get('kind')!='CURRENT_AUTHORED_MEMBER' or not member_name
                or not re.fullmatch('[0-9A-Fa-f]{32}',guid)
                or '/Script/Engine.MaterialInstanceDynamic' not in declaration.get('VarType','')):
            raise ValueError('OWNER_TIMELINE_SCALAR_RECEIVER_UNBOUND')
        # Bind the original authored assignment and its factory's Parent input;
        # matching a material filename or borrowing a sibling MID is not allowed.
        setters=[o for o in ops.values() if o['node_class'].endswith('K2Node_VariableSet')
            and o.get('member_binding',{}).get('declaration',{}).get('VarGuid')==guid]
        if len(setters)!=1:raise ValueError('OWNER_TIMELINE_MID_ASSIGNMENT_AMBIGUOUS')
        assigned=[r for r in nodes[setters[0]['node']]['data_inputs'] if r['name']==member_name]
        if len(assigned)!=1 or len(assigned[0]['producers'])!=1:
            raise ValueError('OWNER_TIMELINE_MID_ASSIGNMENT_UNBOUND')
        creation=assigned[0]['producers'][0].rsplit(':',1)[0]
        factory=ops[creation];factory_inputs={r['name']:r for r in nodes[creation]['data_inputs']}
        parent=factory_inputs.get('Parent',{})
        if (factory.get('native_operation')!='CreateDynamicMaterialInstance'
                or factory_inputs.get('self',{}).get('default_object_path')!='/Script/Engine.Default__KismetMaterialLibrary'
                or parent.get('producers') or not parent.get('default_object_path','').startswith('/')
                or '.' not in parent.get('default_object_path','')):
            raise ValueError('OWNER_TIMELINE_MID_FACTORY_PARENT_UNBOUND')
        continuations=node['exec_outputs']
        if len(continuations)!=1 or continuations[0]['name']!='then':
            raise ValueError('OWNER_TIMELINE_SCALAR_CONTINUATION_UNBOUND')
        actions.append(dict(call=path,exec_input=link,member_guid=guid,member_name=member_name,
            material_creation_node=creation,material_assignment_node=setters[0]['node'],
            material_parent=parent['default_object_path'],
            parameter=name['default_value'],value_output=value[0],
            continuation_output=continuations[0]['identity'],
            continuation_targets=list(continuations[0]['consumers'])))
    return actions


def plan_owner_timeline_bindings(packet):
    """Accepted original owner -> canonical tracks and exact continuation ports.

    No actor launch, time dilation, material receiver or continuation is invented.
    The existing runtime must supply those current ports before execution.
    """
    if packet.get('schema')!='SOLUM_UE511_OWNER_SOURCE_PROGRAM_V1' or packet.get('gaps'):
        raise ValueError('OWNER_TIMELINE_SOURCE_PROGRAM_UNPROVEN')
    result=[];seen=set()
    for owner,program in packet['programs'].items():
        payload={k:v for k,v in program.items() if k!='source_program_sha256'}
        digest=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,
            separators=(',',':')).encode()).hexdigest()
        if digest!=program['source_program_sha256']:
            raise ValueError('OWNER_TIMELINE_SOURCE_PROGRAM_HASH_CHANGED:'+owner)
        for timeline in program['timelines']:
            identity=timeline['node']
            if identity in seen:raise ValueError('OWNER_TIMELINE_DUPLICATE_NODE')
            seen.add(identity)
            props={k:v['value_ue_text'] for k,v in timeline['template_properties'].items()}
            if (props['LengthMode']!='TL_TimelineLength' or props['bLoop']!='False'
                    or props['bReplicated']!='False' or props['bIgnoreTimeDilation']!='False'
                    or props['bAutoPlay'] not in ('False','True')):
                raise ValueError('OWNER_TIMELINE_POLICY_UNSUPPORTED')
            length=float(props['TimelineLength'])
            if not math.isfinite(length) or length<0:
                raise ValueError('OWNER_TIMELINE_LENGTH_INVALID')
            tracks=[]
            for track in timeline['tracks']:
                curve=track['curve_source_rule'];keys=curve['keys']
                if (track['kind']!='CurveFloat' or curve['pre']!='Constant'
                        or curve['post']!='Constant' or not keys
                        or any(k['mode']!='Linear' or not math.isfinite(k['time'])
                            or not math.isfinite(k['value']) for k in keys)
                        or any(a['time']>=b['time'] for a,b in zip(keys,keys[1:]))):
                    raise ValueError('OWNER_TIMELINE_CURVE_UNSUPPORTED')
                property_name=track['property_name'].strip('"')
                if not property_name:raise ValueError('OWNER_TIMELINE_PROPERTY_UNBOUND')
                tracks.append(dict(output=track['output_pin']['identity'],
                    targets=list(track['output_pin']['linked_owner_pin_guids']),
                    property_name=property_name,curve=track['curve'],
                    keys=[dict(time=k['time'],value=k['value']) for k in keys]))
            callbacks={p['name']:p for p in timeline['callbacks']}
            if set(callbacks)!= {'Update','Finished'}:
                raise ValueError('OWNER_TIMELINE_CALLBACK_BINDING_INVALID')
            actions=_owner_timeline_scalar_actions(program,tracks,callbacks['Update'])
            result.append(dict(owner=owner,node=identity,template=timeline['template'],
                source_program_sha256=digest,length=length,autoplay=props['bAutoPlay']=='True',
                tick_group=props['TimelineTickGroup'],direction_property=props['DirectionPropertyName'],
                tracks=tracks,update_output=callbacks['Update']['identity'],
                update_scalar_actions=actions,
                update_targets=list(callbacks['Update']['linked_owner_pin_guids']),
                finished_output=callbacks['Finished']['identity'],
                finished_targets=list(callbacks['Finished']['linked_owner_pin_guids']),
                controls=[dict(operation=p['name'],input=p['identity'],
                    producers=list(p['linked_owner_pin_guids'])) for p in timeline['controls']],
                execution='NOT_RUN'))
    return dict(schema='solum.owner-timeline-bindings/v1',bindings=result,count=len(result),
        required_current_inputs=['owner_instance','source_component_delta','property_receiver',
            'original_owner_continuation_dispatch'],runtime='NOT_RUN',visual='NOT_TESTED')


def plan_owner_material_scalar_bindings(owner_packet, material_kernels, mount_roots=None):
    """Join already admitted owner member factories to their own live kernel.

    The current actor/resource owner still must instantiate the exact source
    material, initialize these defaults and close its receiver before release.
    No material instance or render admission is manufactured by this data join.
    """
    if (owner_packet.get('schema')!='solum.owner-timeline-bindings/v1'
            or len(owner_packet.get('bindings',[]))>64 or len(material_kernels)>64):
        raise ValueError('OWNER_MATERIAL_BINDING_PACKET_INVALID')
    parents={action['material_parent'] for row in owner_packet['bindings']
        for action in row['update_scalar_actions']}
    kernels={}
    for row in material_kernels:
        identity=_material_identity(row,parents,mount_roots)
        if identity:
            if identity in kernels:raise ValueError('OWNER_MATERIAL_PROGRAM_DUPLICATE')
            kernels[identity]=row['kernel']
    result=[]
    for owner in owner_packet['bindings']:
        for action in owner['update_scalar_actions']:
            parent=action['material_parent'];kernel=kernels.get(parent)
            if kernel is None:raise ValueError('OWNER_MATERIAL_PROGRAM_MISSING:'+parent)
            if kernel.get('status')!='LOWERED_HOST_ONLY':
                raise ValueError('OWNER_MATERIAL_KERNEL_NOT_LOWERED:'+parent)
            matches=[r for r in kernel.get('runtime_scalar_parameters',[])
                if r.get('name')==action['parameter']]
            if len(matches)!=1:raise ValueError('OWNER_MATERIAL_SCALAR_NOT_LIVE:'+parent)
            scalar=matches[0];default=scalar.get('default')
            uniform='ueScalar_'+hashlib.sha256(action['parameter'].encode()).hexdigest()[:16]
            if (scalar.get('uniform')!=uniform or type(default) not in (int,float)
                    or not math.isfinite(default) or scalar.get('requires_initialization') is not True):
                raise ValueError('OWNER_MATERIAL_SCALAR_METADATA_CHANGED:'+parent)
            result.append(dict(owner=owner['owner'],source_program_sha256=owner['source_program_sha256'],
                member_guid=action['member_guid'],member_name=action['member_name'],material_parent=parent,
                material_creation_node=action['material_creation_node'],
                material_assignment_node=action['material_assignment_node'],
                material_domain=(kernel.get('material_contract') or {}).get('domain'),
                kernel_input_sha256=kernel['input_sha256'],scalar=dict(scalar),
                required_current_inputs=list(kernel.get('required_inputs',[])),
                physical_executed=False,source_removed=False,duplicate_execution=None,
                required_owner_action='CREATE_SOURCE_MID_BIND_INITIALIZE_CLOSE_BEFORE_DESTROY'))
    return dict(schema='solum.owner-material-scalar-bindings/v1',bindings=result,count=len(result),
        runtime='NOT_RUN',visual='NOT_RUN')


def plan_emitter_current_curve_ports(source_document, native_bindings,*,source_script=None):
    """Join serialized handle -> emitter UniqueEmitterName -> compiled DI.

    No name suffix guessing or live-component claim. UE5.1
    EmitterHandle::GetUniqueInstanceName delegates to emitter UniqueEmitterName.
    """
    source = source_document.get('source', {})
    roots = source_document.get('systems', [])
    if source.get('engine') != '5.1.1-23901901 ++UE5+Release-5.1' or len(roots) != 1 \
            or not re.fullmatch('[0-9a-f]{64}', str(source.get('sha256'))) \
            or native_bindings.get('source_version') != source.get('engine') \
            or native_bindings.get('status') != 'SOURCE_DEFAULT_DATA_TRANSPORT_READY_NOT_EXECUTION':
        raise ValueError('EMITTER_CURVE_SOURCE_IDENTITY_UNVERIFIED')
    root = roots[0]['object']
    emitters = {row['object']: row for row in source_document.get('emitters', [])}
    if len(emitters) != len(source_document.get('emitters', [])):
        raise ValueError('EMITTER_CURVE_SOURCE_EMITTER_DUPLICATE')
    script_prefix=root+':SystemUpdateScript@';selected_owner=None
    if source_script is not None:
        scripts=[r for r in source_document.get('scripts',[]) if r.get('object')==source_script]
        if len(scripts)!=1 or not isinstance(source_script,str) or not source_script.startswith(root+'.') \
                or scripts[0].get('status') not in ('VERIFIED','RAW_VERIFIED') \
                or scripts[0].get('usage') not in ('ENiagaraScriptUsage::EmitterUpdateScript',
                    'ENiagaraScriptUsage::ParticleSpawnScript','ENiagaraScriptUsage::ParticleSpawnScriptInterpolated',
                    'ENiagaraScriptUsage::ParticleUpdateScript'):
            raise ValueError('EMITTER_CURVE_SOURCE_SCRIPT_UNVERIFIED')
        selected_owner=source_script.rsplit('.',1)[0]
        if selected_owner not in emitters:
            raise ValueError('EMITTER_CURVE_SOURCE_SCRIPT_OWNER_UNVERIFIED')
        script_prefix=root+':'+source_script[len(root)+1:]+'@'
    aliases = set(); handles = set(); result = {}
    for handle in roots[0].get('emitters', []):
        identity = (handle.get('emitter') or {}).get('object')
        guid = str(handle.get('id', '')).replace('-', '').lower()
        if not re.fullmatch('[0-9a-f]{32}', guid) or guid in handles \
                or type(handle.get('enabled')) is not bool:
            raise ValueError('EMITTER_CURVE_SOURCE_HANDLE_INVALID')
        handles.add(guid)
        if not handle['enabled']:
            continue
        if selected_owner is not None and identity!=selected_owner:
            continue
        emitter = emitters.get(identity, {})
        alias = emitter.get('unique_emitter_name')
        if not isinstance(alias, str) or not alias or '.' in alias or alias in aliases \
                or not isinstance(identity,str) or not identity.startswith(root+'.') \
                or emitter.get('truth_status') not in ('VERIFIED', 'RAW_VERIFIED'):
            raise ValueError('EMITTER_CURVE_UNIQUE_NAMESPACE_UNVERIFIED:' + str(identity))
        aliases.add(alias); ports = {}
        for row in native_bindings.get('bindings', []):
            # Saved emitter/particle native stores use the generic Emitter
            # namespace; System stores use the serialized unique alias. The
            # exact selected script owns this join, never a display name.
            prefix = 'Emitter.' if selected_owner is not None else alias + '.'
            if row.get('effect') != root or not row.get('script', '').startswith(script_prefix) \
                    or not row.get('compiled_owner', '').startswith(prefix):
                continue
            if selected_owner is not None and not re.fullmatch('[0-9a-fA-F]{32}',row['script'][len(script_prefix):]):
                raise ValueError('EMITTER_CURVE_COMPILED_SCRIPT_ID_UNVERIFIED')
            name = row['compiled_owner'][len(prefix):]
            if name in ports:
                raise ValueError('EMITTER_CURVE_COMPILED_RECEIVER_AMBIGUOUS:' + name)
            resource = native_bindings['lookup_resources'][row['lookup_ref']]
            if hashlib.sha256(json.dumps(resource,sort_keys=True,separators=(',',':')).encode()).hexdigest() \
                    != row['lookup_ref'] or resource['source_sha256'] != row['source_sha256']:
                raise ValueError('EMITTER_CURVE_PREPARED_LOOKUP_REVISION_MISMATCH')
            ports[name] = dict(schema='solum.native-curve-current-receiver/v1',
                receiver=row['receiver'], **{k: resource[k] for k in
                    ('channels', 'minimum', 'inverse', 'intervals', 'source_sha256')})
        result[identity] = {'handle_id': guid, 'unique_emitter_name': alias, 'curve_ports': ports}
    return {'source_root_sha256': source['sha256'], 'source_system': root,
            'scope': 'SOURCE_HANDLE_NAMESPACE_DI_JOIN_NOT_LIVE_SCS', 'emitters': result}


def plan_native_curve_bindings(source_ledger, observed_di, *, pack, source_version):
    """Transfer actual accepted Editor default LUTs, never regenerate four keys.

    The accepted Stage2 positional/class/owner join remains authority. Current
    CurveIndex/override/storage/dispatch are required ports, not invented here.
    Decimal ExportText precision is retained explicitly, not labelled float bits.
    """
    if source_version!='5.1.1-23901901 ++UE5+Release-5.1':
        raise ValueError('NATIVE_CURVE_EXACT_SOURCE_VERSION_REQUIRED')
    source=source_ledger['stage2_curve_default_store_binding_v1']
    if source['status']!='SOURCE_INITIAL_DEFAULT_STORE_BINDING_PROVEN':
        raise ValueError('NATIVE_CURVE_SOURCE_DEFAULT_JOIN_UNPROVEN')
    effects={e['asset_path'] for e in source_ledger['effects']
        if e['pack']==pack and e['saved_engine']==source_version}
    if not effects:raise ValueError('NATIVE_CURVE_SOURCE_SCOPE_EMPTY')
    classes=NIAGARA_NATIVE_CURVE_CHANNELS
    required={(r['effect'],r['script']) for r in source['records'] if r['effect'] in effects}
    lookup={}
    for effect in effects:
        observed=observed_di[effect]
        if observed['status']!='OBSERVED':raise ValueError('NATIVE_CURVE_OBSERVATION_INVALID:'+effect)
        for stage in observed['stages']:
            key=(effect,stage['script']+'@'+stage['version'])
            if key not in required:continue
            if not stage['source_synchronized'] or key in lookup:
                raise ValueError('NATIVE_CURVE_OBSERVED_SCRIPT_STALE_OR_DUPLICATE')
            lookup[key]=stage['cached_default_data_interfaces']
    result=[];seen=set();resources={}
    for row in source['records']:
        effect=row['effect']
        if effect not in effects:continue
        key=(effect,row['script'],row['index'])
        if key in seen:raise ValueError('NATIVE_CURVE_BINDING_DUPLICATE')
        seen.add(key)
        entries=lookup[(effect,row['script'])]
        if row['index']<0 or row['index']>=len(entries):
            raise ValueError('NATIVE_CURVE_POSITIONAL_RECEIVER_MISSING')
        receiver=entries[row['index']]
        if any(receiver[k]!=row[field] for k,field in (
                ('class','class'),('object','object'),('name','default_name'))):
            raise ValueError('NATIVE_CURVE_SOURCE_RECEIVER_IDENTITY_CHANGED')
        props={p['name']:p['value_ue_text'] for p in receiver['properties']['properties']}
        if hashlib.sha256(json.dumps(props,sort_keys=True).encode()).hexdigest()!=row['property_text_sha256']:
            raise ValueError('NATIVE_CURVE_SOURCE_RECEIVER_PROPERTIES_CHANGED')
        raw=props['ShaderLUT']
        if hashlib.sha256(raw.encode()).hexdigest()!=row['lut_export_text_sha256']:
            raise ValueError('NATIVE_CURVE_SOURCE_LUT_CHANGED')
        if not raw.startswith('(') or not raw.endswith(')'):
            raise ValueError('NATIVE_CURVE_LUT_LAYOUT_INVALID')
        values=[float(v) for v in raw[1:-1].split(',') if v.strip()]
        domain={k:float(v) for k,v in row['lut_domain_export_text'].items()}
        n=domain['LUTNumSamplesMinusOne'];channels=classes[row['class']]
        if (props.get('bUseLUT')!='True' or n!=int(n) or not 0<=n<=4096
                or len(values)!=row['lut_value_count'] or len(values)!=channels*(int(n)+1)
                or not all(math.isfinite(v) for v in [*values,*domain.values()])):
            raise ValueError('NATIVE_CURVE_SOURCE_LUT_DOMAIN_INVALID')
        resource=dict(channels=channels,intervals=int(n),minimum=domain['LUTMinTime'],
            inverse=domain['LUTInvTimeRange'],values=values,source_sha256=row['lut_export_text_sha256'])
        resource_id=hashlib.sha256(json.dumps(resource,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        resources.setdefault(resource_id,resource)
        result.append(dict(effect=effect,script=row['script'],slot=row['index'],
            compiled_owner=row['compiled_owner'],receiver=row['object'],source_class=row['class'],
            source_sha256=row['lut_export_text_sha256'],source_version=source_version,
            lookup_ref=resource_id,
            required_current_inputs=['CurveIndex','selected_receiver_override_or_proven_default',
                'CPU_or_GPU_execution_context','GPU_storage_and_dispatch_if_selected'],
            execution='NOT_RUN',precision='EDITOR_EXPORT_TEXT_DECIMAL_NOT_FLOAT_BITS'))
    return dict(schema='solum.native-curve-bindings/v1',pack=pack,source_version=source_version,
        source_di_archive_sha256=source_ledger['stage2_di_default_binding_closure']['di_archive_sha256'],
        source_scope=source['scope'],status='SOURCE_DEFAULT_DATA_TRANSPORT_READY_NOT_EXECUTION',
        bindings=result,count=len(result),lookup_resources=resources,
        unique_lookup_count=len(resources),runtime='NOT_RUN',visual='NOT_TESTED')


def resolve_material_curve_rows(kernel, textures):
    """Source-selected atlas index/instance override -> normalized uniform.

    Pure import-time binding. A resolved number is not a current renderer
    publication, nor evidence that the GPU sampled the intended texture.
    """
    rows=[]
    for request in kernel.get('curve_atlas_rows',[]):
        row=dict(request,state='BLOCKED',physical_published=False)
        texture=textures.get(request.get('atlas')) or {}
        packet=texture.get('curve_atlas_source') or {}
        height=texture.get('height');curves=packet.get('gradient_curves')
        if (texture.get('state')!='VERIFIED_EXPORTED' or texture.get('source_format')!='TSF_RGBA16F'
                or packet.get('source_order_verified') is not True
                or not texture.get('source_sha256')
                or packet.get('source_sha256')!=texture['source_sha256']
                or type(height) is not int or height<1 or packet.get('texture_height')!=height
                or not isinstance(curves,list) or request.get('curve') not in curves):
            row['reason_code']='SOURCE_CURVE_ATLAS_IDENTITY_ORDER_OR_HEIGHT_UNVERIFIED'
        else:
            # UE GetCurveIndex uses Find (first match). ScalarParameter can be
            # overridden by a fractional value; never round it to a curve ID.
            index=curves.index(request['curve'])
            selected=request.get('scalar_override')
            selected=index if selected is None else selected
            if type(selected) not in (int,float) or not math.isfinite(selected):
                row['reason_code']='SOURCE_CURVE_ATLAS_OVERRIDE_NONFINITE'
            else:
                row.update(state='SOURCE_ROW_RESOLVED_PHYSICAL_UNVERIFIED',reason_code=None,
                    resolved_curve_index=index,selected_scalar=selected,uniform_value=(selected+.5)/height,
                    texture_height=height,source_sha256=texture['source_sha256'])
        rows.append(row)
    return rows


def assess_binding_requirements(renderer, item, textures, programs):
    """Independent retained-closure assessment BEFORE first-error admission.

    No execution or inference of absent runtime implementations. Inspect every
    supplied resource/curve/host port even when its program cannot be admitted.
    These metadata checks do not replace hash freshness, physical receipts or
    particle/parent behavior closure outside this bounded material boundary.
    """
    rows=[]
    def add(key, classification, reason, owner, evidence=None):
        rows.append({'requirement':key,'classification':classification,'reason_code':reason,
                     'owner':owner,'evidence':evidence,'physical_executed':False})
    for reject in renderer.get('blockers') or []:
        add('renderer:'+reject,'CONFIRMED_GAP',reject,renderer.get('owner'))
    for port in sorted(set(renderer.get('input_obligations') or [])):
        add('input:'+port,'UNASSESSED','CURRENT_INPUT_PUBLICATION_REQUIRED',renderer.get('owner'))
    if item is None:
        add('material','UNASSESSED','MATERIAL_KERNEL_IDENTITY_NOT_JOINED',renderer.get('owner'))
        return rows
    source=item.get('instance') or item.get('material')
    kernel=item.get('kernel') or {}
    for label, packet in [('ordinary',programs),
            ('paired_color',programs.get('source_distortion_color_preparation',{})),
            ('auxiliary',programs.get('source_distortion_preparation',{}))]:
        matches=[r for r in packet.get('programs',[]) if r.get('source_material')==source]
        if label!='ordinary' and 'Refraction' not in kernel.get('outputs',{}):
            continue
        if len(matches)!=1:
            add('program:'+label,'UNASSESSED','PROGRAM_NOT_UNIQUELY_JOINED',source)
        else:
            row=matches[0]
            prepared=row.get('status')=='COMPILED_HOST_ONLY'
            add('program:'+label,'RETAINED_PREPARED' if prepared else 'CONFIRMED_GAP',
                'COMPILE_NOT_EXECUTION' if prepared else ','.join(row.get('reason_codes') or ['PROGRAM_NOT_COMPILED']),
                source,{'id':row.get('id'),'binary_sha256':row.get('binary_sha256')})
    for need in kernel.get('resources',[]):
        parameter=need.get('parameter'); texture=textures.get(need.get('object'))
        if not texture or texture.get('state')!='VERIFIED_EXPORTED':
            add('texture:'+str(parameter),'CONFIRMED_GAP','TEXTURE_NOT_VERIFIED_OR_JOINED',need.get('object'))
            continue
        sampling=texture.get('sampling') or {}
        known=all(sampling.get(k) for k in ('color_space','address_u','address_v'))
        add('texture:'+str(parameter),'RETAINED_PREPARED' if known else 'UNASSESSED',
            'EXPORTED_NOT_CURRENT_BINDING' if known else 'TEXTURE_SAMPLING_UNKNOWN',need.get('object'),
            {'sampling':sampling,'source_format':texture.get('source_format'),
             'output_sha256':texture.get('output_sha256'),'transport_state':texture.get('runtime_upload_state')})
        if sampling.get('filter_state') in ('UNVERIFIED_DEVICE_PROFILE','SOURCE_BILINEAR_PHYSICAL_UNVERIFIED'):
            add('filter:'+str(parameter),'UNASSESSED',sampling['filter_state'],need.get('object'))
    for curve in kernel.get('curve_atlas_rows',[]):
        add('curve:'+str(curve.get('parameter')),'UNASSESSED',
            'CURRENT_CURVE_ATLAS_PUBLICATION_UNVERIFIED',curve.get('atlas'),dict(curve))
    return rows


def plan_runtime_bindings(renderers, kernels, resources, programs, mount_roots=None):
    if renderers.get("schema") != "solum.vfx-active-renderer-plan/v1":
        raise ValueError("BINDING_RENDERER_SCHEMA")
    rows = renderers.get("renderers") or []
    if renderers.get("active_renderer_count") != len(rows):
        raise ValueError("BINDING_ACTIVE_RENDERER_COUNT")
    references = [row.get("material") for row in rows if row.get("material")]
    by_identity = {}
    for item in kernels:
        identity = _material_identity(item, references, mount_roots)
        if identity:
            if identity in by_identity:
                raise ValueError("BINDING_DUPLICATE_MATERIAL_IDENTITY")
            by_identity[identity] = item
    by_source = {}
    for row in programs.get("programs", []):
        source = row.get("source_material")
        if source in by_source:
            raise ValueError("BINDING_DUPLICATE_PROGRAM_SOURCE")
        by_source[source] = row
    by_texture = {}
    for row in resources.get("textures", []):
        identity = row.get("object")
        if identity in by_texture:
            raise ValueError("BINDING_DUPLICATE_TEXTURE_IDENTITY")
        by_texture[identity] = row

    bindings = []
    for renderer in rows:
        binding = {"owner": renderer.get("owner"), "consumer": renderer.get("kind"),
                   "material": renderer.get("material"), "state": "BLOCKED",
                   "reason_code": None, "program": None, "textures": [],
                   "sub_image_size": renderer.get("sub_image_size"),
                   "sub_image_blend": renderer.get("sub_image_blend"),
                   "source_renderer_material": copy.deepcopy(renderer.get("source_renderer_material")),
                   "runtime_input_obligations": renderer.get("input_obligations", []),
                   "quality_obligations": [], "physical_executed": False,
                   "source_removed": False, "duplicate_execution": None}
        blocked = renderer.get("blockers") or []
        item = by_identity.get(binding["material"])
        binding['requirement_assessments']=assess_binding_requirements(renderer,item,by_texture,programs)
        binding['curve_atlas_rows']=resolve_material_curve_rows(item.get('kernel',{}),by_texture) if item else []
        binding['assessment_scope']='RETAINED_MATERIAL_PROGRAM_RESOURCE_HOST_PORTS_ONLY'
        binding['unvisited_scope']=['CURRENT_PARTICLE_STATE','PARENT_ACTIVATION_AND_TRANSFORMS',
                                    'NATIVE_COMMANDS','TEMPORAL_IMAGE_PARITY']
        if blocked:
            binding["reason_code"] = blocked[0]
        if item is None:
            if binding["reason_code"]:
                bindings.append(binding)
                continue
            binding["reason_code"] = "MATERIAL_KERNEL_IDENTITY_NOT_JOINED"
        elif item.get("kernel", {}).get("status") != "LOWERED_HOST_ONLY":
            binding["reason_code"] = binding["reason_code"] or "MATERIAL_KERNEL_NOT_LOWERED"
        else:
            source = item.get("instance") or item.get("material")
            program = by_source.get(source)
            if (not program or program.get("status") != "COMPILED_HOST_ONLY"
                    or not program.get("binary_path") or not program.get("binary_sha256")):
                binding["reason_code"] = binding["reason_code"] or "PROGRAM_NOT_COMPILED_OR_JOINED"
            elif binding['source_renderer_material'] and program.get('material_stream_contract') \
                    != binding['source_renderer_material']['stream_contract']:
                binding['reason_code']='SOURCE_MATERIAL_PROGRAM_STREAM_CONTRACT_MISMATCH'
            elif program.get('material_stream_contract') is not None and not binding['source_renderer_material']:
                binding['reason_code']='SOURCE_MATERIAL_PROGRAM_WITHOUT_RENDERER_BINDING'
            else:
                binding["program"] = {"path": program["binary_path"],
                                      "sha256": program["binary_sha256"]}
                if program.get('decal_render_contract') is not None:
                    binding['decal_render_contract']=copy.deepcopy(program['decal_render_contract'])
                if program.get('source_world_contract') is not None:
                    binding['source_world_contract'] = program['source_world_contract']
                for need in item["kernel"].get("resources", []):
                    texture = by_texture.get(need.get("object"))
                    if not texture or texture.get("state") != "VERIFIED_EXPORTED":
                        binding["reason_code"] = "TEXTURE_NOT_VERIFIED_OR_JOINED"
                        break
                    sampling = texture.get("sampling") or {}
                    if (not sampling.get("color_space") or not sampling.get("address_u")
                            or not sampling.get("address_v")):
                        binding["reason_code"] = "TEXTURE_SAMPLING_UNKNOWN"
                        break
                    if (sampling["address_u"] not in ("REPEAT", "CLAMP")
                            or sampling["address_v"] not in ("REPEAT", "CLAMP")):
                        binding["reason_code"] = "SAMPLER_WRAP_UNSUPPORTED"
                        break
                    if texture.get("source_format") == "TSF_G16":
                        if (texture.get('runtime_upload_state') !=
                                'FLOAT32_RED_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED'
                                or sampling['color_space']!='LINEAR_DATA'):
                            binding['reason_code']='FLOAT32_RED_TRANSPORT_UNAVAILABLE'
                            break
                        path,digest=texture.get('runtime_float_path'),texture.get('runtime_float_sha256')
                    elif texture.get("source_format") == "TSF_RGBA16":
                        if (texture.get("runtime_upload_state") !=
                                "HALF_TRANSPORT_PREPARED_PHYSICAL_UNVERIFIED"):
                            binding["reason_code"] = "HALF_TRANSPORT_UNAVAILABLE"
                            break
                        path, digest = texture.get("runtime_half_path"), texture.get("runtime_half_sha256")
                    else:
                        path, digest = texture.get("output_path"), texture.get("output_sha256")
                    if not path or not digest:
                        binding["reason_code"] = "TEXTURE_TRANSPORT_IDENTITY_MISSING"
                        break
                    binding["textures"].append({"parameter": need.get("parameter"),
                                                "object": need["object"], "path": path,
                                                "sha256": digest,
                                                "width": texture.get("width"),
                                                "height": texture.get("height"),
                                                "source_format": texture.get("source_format"),
                                                "color_space": sampling["color_space"],
                                                "wrap": sampling["address_u"],
                                                "wrap_u": sampling["address_u"],
                                                "wrap_v": sampling["address_v"]})
                    if texture.get('source_format')=='TSF_G16':
                        binding['textures'][-1]['transport_format']='R32F_NPY'
                        from .resource_plan import source_g16_sample_channels
                        try:
                            binding['textures'][-1]['sample_channels']=source_g16_sample_channels(texture)
                        except (UEAssetError,KeyError,OSError) as error:
                            binding['reason_code']='SOURCE_TEXTURE_SAMPLE_CHANNELS_UNASSESSED:'+str(error)
                            break
                    if sampling.get("filter_state") == "UNVERIFIED_DEVICE_PROFILE":
                        binding["quality_obligations"].append("FILTER_UNVERIFIED_DEVICE_PROFILE")
                if not binding["reason_code"]:
                    live_scalars=item["kernel"].get("runtime_scalar_parameters",[])
                    if live_scalars:
                        binding["runtime_scalar_parameters"]=live_scalars
                        binding["reason_code"]="CURRENT_NAMED_MATERIAL_PARAMETER_EXECUTOR_REQUIRED"
                    else:
                        binding["state"] = "HOST_BINDABLE_PHYSICAL_UNVERIFIED"
        bindings.append(binding)
    return {"schema": "solum.vfx-runtime-binding-plan/v1", "status": "BLOCKED",
            "binding_count": len(bindings),
            "host_bindable_count": sum(row["state"] == "HOST_BINDABLE_PHYSICAL_UNVERIFIED"
                                       for row in bindings),
            "bindings": bindings, "physical_executed": False,
            "ready_for_capture": False}
