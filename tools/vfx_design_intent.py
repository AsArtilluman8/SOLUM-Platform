"""Non-executable authoring command -> ONE canonical construction programme.
ML/MCP choose design parameters; this adapter owns IDs, structural boilerplate
and seconds/normalized clock conversion. No rendering or per-effect templates.
"""
import copy,json
from vfx_semantic_plan import need,number,encode,digest,admit,PlanError
from vfx_visual_observation import unique

def vector(v,limit=10000):
    need(isinstance(v,list) and len(v)==3 and all(number(x,-limit,limit) for x in v),'INTENT_VECTOR')
    return list(v)
def color(v):
    need(isinstance(v,list) and len(v)==3 and all(type(x)is int and 0<=x<=255 for x in v),'INTENT_COLOR_RGB8')
    return list(v)
def scalar_range(value,low,high,reason):
    """Cold units/schema only; seeded sampling remains in C++ preparation."""
    need(number(value,low,high) or (isinstance(value,list) and len(value)==2
         and all(number(x,low,high) for x in value) and value[0]<=value[1]),reason)
    return list(value) if isinstance(value,list) else value
def lifetime_gradient(value,*,rgb):
    """Typed normalized-age keys,not a Python curve evaluator or RGB8 input."""
    need(isinstance(value,list) and len(value)<=8,'INTENT_GRADIENT_KEY_BUDGET')
    result=[];previous=-1
    for row in value:
        need(isinstance(row,list) and len(row)==(3 if rgb else 2),'INTENT_GRADIENT_KEY')
        need(number(row[0],0,1) and row[0]>previous,'INTENT_GRADIENT_AGE_ORDER')
        previous=row[0]
        if rgb:
            need(isinstance(row[1],list) and len(row[1])==3
                 and all(number(x,0,1) for x in row[1]) and number(row[2],0,100),
                 'INTENT_GRADIENT_LINEAR_RGB_INTENSITY')
            result.append([row[0],list(row[1]),row[2]])
        else:
            need(number(row[1],0,1),'INTENT_GRADIENT_ALPHA')
            result.append(list(row))
    return result
def resource_job(resource,ident,material):
    need(isinstance(resource,dict),'INTENT_RESOURCE_REQUIRED')
    if resource.get('kind')=='procedural_field':
        need(set(resource)=={'kind','field'},'INTENT_DENSITY_RESOURCE_FIELDS')
        return dict(id=ident,material=material,kind='DENSITY_FIELD',field=resource['field'])
    if resource.get('kind')=='catalog_rgba':
        need(set(resource)=={'kind','resource_id','sha256'},'INTENT_CATALOG_RESOURCE_FIELDS')
        return dict(id=ident,material=material,kind='CATALOG_RGBA',resource_id=resource['resource_id'],sha256=resource['sha256'])
    if resource.get('kind')=='coherent_rgba':
        need(set(resource)=={'kind','description','temporal'},'INTENT_IMAGE_RESOURCE_FIELDS')
        return dict(id=ident,material=material,kind='COHERENT_RGBA_ML',description=resource['description'],temporal=resource['temporal'])
    need(resource.get('kind')=='procedural_mask','INTENT_RESOURCE_CAPABILITY_REQUIRED')
    need({'kind','color','contours'}<=set(resource)<= {'kind','color','contours','size'},'INTENT_MASK_FIELDS')
    contours=resource['contours'];need(isinstance(contours,list) and 1<=len(contours)<=16,'INTENT_MASK_CONTOURS')
    layers=[]
    for contour in contours:
        need(isinstance(contour,dict) and 'points'in contour and not set(contour)-{'points','operation','feather','opacity'},'INTENT_CONTOUR_FIELDS')
        layers.append(dict(path=dict(points=contour['points'],closed=True),mode=contour.get('operation','ADD'),
            feather=contour.get('feather',0),opacity=contour.get('opacity',1)))
    return dict(id=ident,material=material,kind='MASK_STACK',rgb=color(resource['color']),size=resource.get('size',[128,128]),
        stack=dict(schema='solum.vfx.mask-stack/v2',layers=layers))

def build(raw,*,analysis_sha256,analysis_json=None):
    need(isinstance(raw,str) and len(raw)<=65536,'INTENT_BYTE_BUDGET')
    try:
        need(len(raw.encode())<=65536,'INTENT_BYTE_BUDGET')
        intent=json.loads(raw,object_pairs_hook=unique)
        encode(intent)
    except (ValueError,UnicodeError,RecursionError):raise PlanError('INTENT_FINITE_UTF8_JSON')
    need(isinstance(intent,dict) and {'layers','assumptions','unknowns'}<=set(intent)<= {'duration_s','layers','assumptions','unknowns','seed'},'INTENT_FIELDS')
    seed=intent.get('seed',42);need(type(seed)is int and 0<=seed<=2147483647,'INTENT_SEED')
    layers=intent['layers'];need(isinstance(layers,list) and 1<=len(layers)<=16,'INTENT_NONEMPTY_LAYER_BUDGET')
    # Timeline users may specify an end OR a duration. Guided novice generation
    # uses durations,so a model cannot accidentally choose end before start.
    endings=[]
    for layer in layers:
        need(isinstance(layer,dict) and 'start_s'in layer and ('end_s'in layer)!=('duration_s'in layer),'INTENT_ONE_PHASE_CLOCK')
        need(number(layer['start_s'],0,30),'INTENT_PHASE_SECONDS')
        if 'duration_s'in layer:
            need(number(layer['duration_s'],.001,30),'INTENT_LAYER_DURATION')
            endings.append(layer['start_s']+layer['duration_s'])
        else:
            need(number(layer['end_s'],0,30),'INTENT_PHASE_SECONDS');endings.append(layer['end_s'])
    duration=intent.get('duration_s',max(endings));need(number(duration,.01,30),'INTENT_DURATION_SECONDS')
    assumptions=intent['assumptions'];unknowns=intent['unknowns']
    for values in (assumptions,unknowns):need(isinstance(values,list) and len(values)<=24 and all(isinstance(v,str) and 0<len(v)<=512 for v in values),'INTENT_CLAIMS')
    source=dict(schema='solum.vfx.construction/v1',revision=0,
        scene=dict(schema='vfx.recipe/v0',seed=seed,duration=duration,aspect=1.5,
            camera=dict(position=[4,-7,3],target=[0,0,1],lens=48),materials={},lights=[]),
        anchors=[dict(id='root',position=[0,0,0])],phases=[],layers=[],
        provenance=dict(planner='TYPED_DESIGN_INTENT_ADAPTER',design_intent_sha256=digest(raw.encode()),
            particle_generator='solum.pcg32-plane-sprite/v1',
            policy='Cold authoring defaults are explicit design,never recovered source physics'))
    jobs=[];total=0;defaults=[]
    common={'role','kind','start_s','end_s','duration_s','position_m'}
    particle={'count','spawn_rate_hz','max_particles','size_m','spread_m','velocity_mps','gravity_mps2','drag','birth_window_s','lifetime_s',
        'blend','emission','resource','aspect_xy','fade_in_s','fade_out_s','size_over_life',
        'alignment','plane_normal','plane_up','rotation_rad','angular_velocity_rad_s',
        'distribution','color_over_life_linear','alpha_over_life','tint_linear',
        'velocity_spread_mps','radial_speed_mps','surface_model','roughness','material_functions','material_inputs'}
    light={'color','power','size_m','peak_s'}
    geometry={'path','resource','blend','emission','surface_model','roughness','material_functions','material_inputs','tint_linear',
              'width_over_phase','radius_over_phase','angle_rad_over_phase'}
    sweep={'radius_m','resolution','aspect_xy','profile','noise_m','frequency','speed','closed'}
    curves={'count','segments','width_m','start','length','spread_m','waviness_m','frequency'}
    for index,layer in enumerate(layers):
        need(isinstance(layer,dict) and {'role','kind','start_s'}<=set(layer),'INTENT_LAYER_FIELDS')
        kind=layer['kind'];need(kind in ('particles','light','curves','sweep'),'INTENT_REPRESENTATION_CAPABILITY_REQUIRED')
        fields=particle if kind=='particles' else light if kind=='light' else geometry|(sweep if kind=='sweep' else curves)
        need(not set(layer)-(common|fields),'INTENT_LAYER_UNKNOWN_FIELD')
        if 'material_functions' in layer:
            need(not set(layer)&{'blend','emission','surface_model','roughness'},'INTENT_GRAPH_OWNS_SURFACE_FIELDS')
        need('material_inputs' not in layer or 'material_functions' in layer,'INTENT_INPUTS_REQUIRE_GRAPH')
        need(isinstance(layer['role'],str) and 0<len(layer['role'])<=128,'INTENT_ROLE')
        start,end=layer['start_s'],endings[index];need(number(start,0,duration) and number(end,0,duration) and start<end,'INTENT_PHASE_SECONDS')
        span=end-start;anchor=f'a{index}';phase=f'p{index}';ident=f'layer{index}'
        source['anchors'].append(dict(id=anchor,parent='root',position=vector(layer.get('position_m',[0,0,0]))))
        source['phases'].append(dict(id=phase,start=start,end=end,provenance='Proposed design interval;not recovered emitter state'))
        if kind in ('curves','sweep'):
            material=f'm{index}';jobs.append(resource_job(layer.get('resource'),f'j{index}',material))
            need(isinstance(layer.get('path'),dict) and layer['path'].get('kind') in ('polar','polyline'),'INTENT_PATH_REQUIRED')
            path_fields={'kind','points'} if layer['path']['kind']=='polyline' else {
                'kind','angle','center','depth','depth_frequency','depth_phase','radius','stretch','turns'}
            need(set(layer['path'])<=path_fields,'INTENT_PATH_UNUSED_FIELDS')
            blend=layer.get('blend','additive');surface=layer.get('surface_model','unlit');emission=layer.get('emission',1)
            need(blend in ('alpha','additive') and surface in ('lit','unlit') and (surface!='lit' or blend=='alpha'),'INTENT_SURFACE_BLEND_PROFILE')
            need(number(emission,0,100),'INTENT_EMISSION')
            need('roughness'not in layer or surface=='lit','INTENT_ROUGHNESS_REQUIRES_LIT')
            m=dict(surface_model=surface,emission=emission,sprite=dict(
                fixed_uv=dict(rect=[0,0,1,1],row_origin='top'),over_life={},blend=blend,filter='linear_cell_clamp'))
            if surface=='lit':
                roughness=layer.get('roughness',.9);need(number(roughness,.05,1),'INTENT_ROUGHNESS');m['roughness']=roughness
            source['scene']['materials'][material]=m
            node=dict(op=kind,material=material,path=copy.deepcopy(layer['path']),animation={})
            for authored,channel,default,lo,hi in [
                ('width_over_phase','visibility',[[0,0],[.08,1],[.88,1],[1,0]],0,1),
                ('radius_over_phase','radius',None,0,100),('angle_rad_over_phase','angle',None,-10000,10000)]:
                keys=layer.get(authored,default)
                if keys is None:continue
                need(isinstance(keys,list) and 2<=len(keys)<=32,'INTENT_GEOMETRY_KEYS')
                previous=-1
                for key in keys:
                    need(isinstance(key,list) and len(key)==2 and number(key[0],0,1) and key[0]>previous
                        and number(key[1],lo,hi),'INTENT_GEOMETRY_KEY')
                    previous=key[0]
                need(keys[0][0]==0 and keys[-1][0]==1,'INTENT_GEOMETRY_PHASE_DOMAIN')
                if channel=='visibility':need(keys[0][1]==0 and keys[-1][1]==0,'INTENT_GEOMETRY_FINITE_PHASE')
                node['animation'][channel]=copy.deepcopy(keys)
            if kind=='sweep':
                radius=layer.get('radius_m',.05);need(number(radius,.00001,100),'INTENT_PATH_RADIUS')
                resolution=layer.get('resolution',[64,8]);need(isinstance(resolution,list) and len(resolution)==2
                    and all(type(v)is int for v in resolution) and 3<=resolution[0]<=160 and 3<=resolution[1]<=32,'INTENT_PATH_RESOLUTION')
                node.update(radius=radius,resolution=list(resolution))
                for authored,field,lo,hi in [('noise_m','noise',0,100),('speed','speed',-20,20),('frequency','frequency',0,100)]:
                    if authored in layer:need(number(layer[authored],lo,hi),'INTENT_PATH_PARAMETER');node[field]=layer[authored]
                if 'aspect_xy'in layer:
                    aspect=layer['aspect_xy'];need(isinstance(aspect,list) and len(aspect)==2
                        and all(number(v,.00001,100) for v in aspect),'INTENT_PATH_ASPECT');node['aspect']=list(aspect)
                if 'profile'in layer:node['profile']=copy.deepcopy(layer['profile'])
                if 'closed'in layer:need(type(layer['closed'])is bool,'INTENT_PATH_CLOSED');node['closed']=layer['closed']
            else:
                count=layer.get('count',1);segments=layer.get('segments',64)
                need(type(count)is int and 1<=count<=32 and type(segments)is int and 3<=segments<=160,'INTENT_CURVE_BUDGET')
                node.update(count=count,segments=segments,
                    width=scalar_range(layer.get('width_m',.025),.00001,100,'INTENT_CURVE_WIDTH'),
                    length=scalar_range(layer.get('length',1),.001,1,'INTENT_CURVE_LENGTH'),
                    start=layer.get('start',[0,0]),spread=vector(layer.get('spread_m',[0,0,0])))
                need(all(v>=0 for v in node['spread']),'INTENT_CURVE_SPREAD')
                need(isinstance(node['start'],list) and len(node['start'])==2 and all(number(v,0,1) for v in node['start'])
                    and node['start'][0]<=node['start'][1],'INTENT_CURVE_START')
                for authored,field in [('waviness_m','waviness'),('frequency','frequency')]:
                    if authored in layer:need(number(layer[authored],0,100),'INTENT_CURVE_PARAMETER');node[field]=layer[authored]
            defaults.append(f'layer{index} geometry uses retained transport/tessellation;phase visibility controls width,not opacity')
        elif kind=='particles':
            rate=layer.get('spawn_rate_hz')
            need('spawn_rate_hz'not in layer or number(rate,.00001,1000),'INTENT_RATE_NUMBER')
            if rate is not None:
                need(number(rate,.00001,1000) and 'count'not in layer,'INTENT_RATE_OR_COUNT_NOT_BOTH')
                count=layer.get('max_particles',128)
            else:
                need('max_particles'not in layer,'INTENT_CAPACITY_REQUIRES_RATE');count=layer.get('count',1)
            need(type(count)is int and 1<=count<=128,'INTENT_PARTICLE_COUNT')
            # The native schedule owner computes rate populations. Do not
            # duplicate its integral/rounding in a Python pseudo-simulator.
            if rate is None:total+=count
            need(total<=128,'INTENT_TOTAL_PARTICLE_CAPABILITY_128')
            size=scalar_range(layer.get('size_m',1),.00001,100,'INTENT_PARTICLE_SIZE')
            life=scalar_range(layer.get('lifetime_s',min(span,.5) if rate is not None else span),
                              .001,span,'INTENT_LIFETIME_EXCEEDS_PHASE')
            life_min,life_max=(life[0],life[1]) if isinstance(life,list) else (life,life)
            birth=layer.get('birth_window_s',[0,span-life_max] if rate is not None else [0,0])
            need(isinstance(birth,list) and len(birth)==2 and all(number(t,0,span) for t in birth) and birth==sorted(birth),'INTENT_BIRTH_SECONDS')
            need(birth[1]+life_max<=span+1e-9,'INTENT_LIFETIME_EXCEEDS_PHASE')
            material=f'm{index}';jobs.append(resource_job(layer.get('resource'),f'j{index}',material))
            blend=layer.get('blend','alpha');need(blend in ('alpha','additive'),'INTENT_BLEND')
            spread=vector(layer.get('spread_m',[0,0,0]));need(all(v>=0 for v in spread),'INTENT_SPREAD_NONNEGATIVE')
            emission=layer.get('emission',1);need(number(emission,0,100),'INTENT_EMISSION')
            aspect=layer.get('aspect_xy',[1,1]);need(isinstance(aspect,list) and len(aspect)==2 and all(number(v,.00001,100) for v in aspect),'INTENT_ASPECT')
            fades={}
            for field,maximum,fraction in [('fade_in_s',.04,.15),('fade_out_s',.25,.2)]:
                default=min(maximum,life_min*fraction);default=default if default>=.001 else 0
                value=layer.get(field,default);need(number(value,0,life_min) and (value==0 or value>=.001),'INTENT_FADE_SECONDS')
                fades[field[:-2]]=dict(seconds=value,angles=[0,0])
            surface=layer.get('surface_model','unlit')
            need(surface in ('unlit','lit') and (surface!='lit' or blend=='alpha'),'INTENT_SURFACE_BLEND_PROFILE')
            need('roughness'not in layer or surface=='lit','INTENT_ROUGHNESS_REQUIRES_LIT')
            source['scene']['materials'][material]=dict(surface_model=surface,emission=emission,sprite=dict(
                fixed_uv=dict(rect=[0,0,1,1],row_origin='top'),over_life={},blend=blend,filter='linear_cell_clamp',fade=fades))
            if surface=='lit':
                roughness=layer.get('roughness',.9);need(number(roughness,.05,1),'INTENT_ROUGHNESS')
                source['scene']['materials'][material]['roughness']=roughness
            for authored,field in [('color_over_life_linear','colors'),('alpha_over_life','alphas')]:
                if authored in layer:
                    source['scene']['materials'][material]['sprite']['over_life'][field]=lifetime_gradient(
                        layer[authored],rgb=field=='colors')
            distribution=layer.get('distribution','box')
            need(distribution in ('box','sphere'),'INTENT_DISTRIBUTION_CAPABILITY')
            node=dict(op='scatter',shape='sprite',count=count,materials=[material],distribution=distribution,
                center=[0,0,0],spread=spread,size=size,aspect=aspect+[1],alignment='camera',
                motion=dict(birth=[t/span for t in birth],life=[t/span for t in life] if isinstance(life,list) else life/span,
                    velocity=vector(layer.get('velocity_mps',[0,0,0])),gravity=vector(layer.get('gravity_mps2',[0,0,0])),drag=layer.get('drag',0)))
            if rate is not None:node['motion']['emission']=dict(mode='rate',rate_hz=rate)
            if 'velocity_spread_mps'in layer:
                spreadVelocity=vector(layer['velocity_spread_mps'],1000)
                need(all(x>=0 for x in spreadVelocity),'INTENT_VELOCITY_SPREAD')
                node['motion']['velocity_spread']=spreadVelocity
            if 'radial_speed_mps'in layer:
                node['motion']['radial_speed']=scalar_range(layer['radial_speed_mps'],-1000,1000,'INTENT_RADIAL_SPEED')
            for authored,field in (('rotation_rad','rotation'),('angular_velocity_rad_s','angular_velocity')):
                if authored in layer:
                    value=layer[authored]
                    need(number(value,-10000,10000) or (isinstance(value,list) and len(value)==2
                        and all(number(v,-10000,10000) for v in value) and value[0]<=value[1]),'INTENT_SPRITE_ROTATION_RANGE')
                    node[field]=value
            alignment=layer.get('alignment','camera');need(alignment in ('camera','plane'),'INTENT_ALIGNMENT')
            node['alignment']=alignment
            if alignment=='plane':
                node['plane_normal']=vector(layer.get('plane_normal',[0,-1,0]))
                node['plane_up']=vector(layer.get('plane_up',[0,0,1]))
            else:need('plane_normal'not in layer and 'plane_up'not in layer,'INTENT_PLANE_FIELDS_REQUIRE_PLANE')
            need(number(node['motion']['drag'],0,100),'INTENT_DRAG')
            if 'size_over_life'in layer:node['size_over_life']=layer['size_over_life']
            omitted=sorted(particle-set(layer)-{'size_over_life','distribution','color_over_life_linear','alpha_over_life','tint_linear',
                'velocity_spread_mps','radial_speed_mps','surface_model','roughness','material_functions','material_inputs'})
            if omitted:defaults.append(f'layer{index} default design fields: '+','.join(omitted))
        else:
            rgb=color(layer.get('color',[255,255,255]));power=layer.get('power',10);size=layer.get('size_m',.1);peak=layer.get('peak_s',span*.2)
            need(number(power,0,100000) and number(size,.00001,100) and number(peak,.000001,span) and peak<span,'INTENT_LIGHT_PROFILE')
            node=dict(op='light',kind='POINT',position=[0,0,0],color='#'+''.join(f'{v:02x}' for v in rgb),power=power,size=size,
                envelope=[[0,0],[peak/span,1],[1,0]])
            defaults.append(f'layer{index} point-light triangular envelope is design,not recovered source state')
        if 'material_functions' in layer:
            from vfx_material_program import construction_graph,MaterialProgramError
            inputs=layer.get('material_inputs',{})
            need(isinstance(inputs,dict) and len(inputs)<=7,'INTENT_MATERIAL_INPUT_BUDGET')
            declared={}
            for slot,entry in inputs.items():
                from vfx_semantic_plan import identifier
                need(identifier(slot) and slot!='layer_texture' and isinstance(entry,dict)
                     and set(entry)=={'resource','color_space'},'INTENT_MATERIAL_INPUT_FIELDS')
                need(entry['color_space'] in ('SRGB_COLOR','LINEAR_DATA'),'INTENT_MATERIAL_INPUT_ROLE')
                # Catalog numeric data requires an explicit trusted v2 role,
                # checked during cook;model output cannot reinterpret v1 color.
                need(isinstance(entry['resource'],dict),'INTENT_MATERIAL_INPUT_RESOURCE')
                need(entry['color_space']!='LINEAR_DATA' or entry['resource'].get('kind') in
                     ('procedural_field','procedural_mask','catalog_rgba'),'INTENT_LINEAR_RESOURCE_AUTHORITY')
                job=resource_job(entry['resource'],f'j{index}_'+digest(slot.encode())[:16],material)
                job.update(slot=slot,color_space=entry['color_space']);jobs.append(job)
                declared[slot]=dict(color_space=entry['color_space'])
            try:graph=construction_graph(layer['material_functions'],inputs=declared)
            except MaterialProgramError as error:raise PlanError(str(error)) from error
            need(graph['blend'] in ('transparent','add'),'INTENT_GRAPH_BLEND_PROFILE')
            m=source['scene']['materials'][material]
            m.pop('emission',None);m.pop('roughness',None)
            m['surface_model']='lit' if graph['schema'].endswith('/v2') else 'unlit'
            m['sprite']['blend']='additive' if graph['blend']=='add' else 'alpha'
            m['authored_functions']=graph
            if declared:m['material_inputs']=declared
        source['layers'].append(dict(id=ident,role=layer['role'],anchor=anchor,phase=phase,
            provenance='Authoring intent parameter choice;not measured hidden state',node=node))
        if kind!='light' and 'tint_linear' in layer:
            tint=layer['tint_linear']
            need(isinstance(tint,list) and len(tint)==4 and all(number(v,0,1 if i==3 else 100)
                 for i,v in enumerate(tint)),'INTENT_LINEAR_TINT')
            source['layers'][-1]['instance_tint']=list(tint)
    # Recipe admission currently requires a material table even for only lights;
    # do not smuggle an unused material into a supposedly complete composition.
    need(bool(source['scene']['materials']),'INTENT_LIGHT_ONLY_MATERIAL_PROFILE_UNSUPPORTED')
    proposal=dict(program=source,resource_jobs=jobs,assumptions=assumptions+[
        'Preview camera/units are a declared Z-up metre authoring policy;not recovered camera',
        'Omitted fields use explicit zero-motion/single-birth/unlit/fade design defaults'],unknowns=unknowns)
    source['provenance']['default_design_fields']=defaults
    if any('rotation'in layer['node'] or 'angular_velocity'in layer['node'] or
           any(k in layer['node'].get('motion',{}) for k in ('velocity_spread','radial_speed')) for layer in source['layers']):
        source['provenance']['particle_generator']='solum.pcg32-modifiers/v4'
    elif any('emission'in layer['node'].get('motion',{}) for layer in source['layers']):
        source['provenance']['particle_generator']='solum.pcg32-emitter/v3'
    elif any(layer['node'].get('alignment')=='camera' for layer in source['layers']):
        source['provenance']['particle_generator']='solum.pcg32-sprite/v2'
    return admit(encode(proposal).decode(),analysis_sha256=analysis_sha256,analysis_json=analysis_json)

def guided_schema():
    """Syntax guidance for a novice model,NOT semantic/physics acceptance.
    The existing builder/native admission still owns bounds and relationships.
    Manual/MCP advanced birth/lifetime controls remain in build(),not this view.
    """
    def obj(properties,required):return dict(type='object',properties=properties,required=required,additionalProperties=False)
    def num(low,high):return dict(type='number',minimum=low,maximum=high)
    def array(item,low,high):return dict(type='array',items=item,minItems=low,maxItems=high)
    def vector_schema(low,high):return array(num(low,high),3,3)
    rgb=array(dict(type='integer',minimum=0,maximum=255),3,3)
    text=dict(type='string',minLength=1,maxLength=512)
    contour=obj(dict(points=array(array(num(0,1),2,2),3,32),operation=dict(enum=['ADD','SUBTRACT']),feather=num(0,32)),['points'])
    mask=obj(dict(kind=dict(enum=['procedural_mask']),color=rgb,contours=array(contour,1,8)),['kind','color','contours'])
    image=obj(dict(kind=dict(enum=['coherent_rgba']),description=dict(type='string',minLength=12,maxLength=1024),temporal=dict(type='boolean')),['kind','description','temporal'])
    catalog=obj(dict(kind=dict(enum=['catalog_rgba']),resource_id=dict(type='string',pattern='^[a-zA-Z][a-zA-Z0-9_]{0,63}$'),
        sha256=dict(type='string',pattern='^[0-9a-f]{64}$')),['kind','resource_id','sha256'])
    field_properties=dict(schema=dict(const='solum.vfx.density-field/v1'),
        size=array(dict(type='integer',minimum=8,maximum=512),2,2),seed=dict(type='integer',minimum=0,maximum=2147483647),
        rgb=rgb,frequency=num(1,16),octaves=dict(type='integer',minimum=1,maximum=6),roughness=num(0,1),
        envelope=dict(enum=['radial','ring','none']),radius=num(.05,1),feather=num(.001,.5),threshold=num(0,.95),contrast=num(.1,8))
    field=obj(dict(kind=dict(enum=['procedural_field']),field=obj(field_properties,list(field_properties))),['kind','field'])
    common=dict(role=dict(type='string',minLength=1,maxLength=128),start_s=num(0,30),duration_s=num(.01,30),position_m=vector_schema(-100,100))
    particle=obj(dict(**common,kind=dict(enum=['particles']),count=dict(type='integer',minimum=1,maximum=32),size_m=num(.001,100),
        distribution=dict(enum=['box','sphere']),
        spawn_rate_hz=num(.00001,1000),max_particles=dict(type='integer',minimum=1,maximum=128),
        rotation_rad=dict(anyOf=[num(-10000,10000),array(num(-10000,10000),2,2)]),
        angular_velocity_rad_s=dict(anyOf=[num(-10000,10000),array(num(-10000,10000),2,2)]),
        spread_m=vector_schema(0,100),velocity_mps=vector_schema(-100,100),gravity_mps2=vector_schema(-100,100),
        velocity_spread_mps=vector_schema(0,1000),
        radial_speed_mps=dict(anyOf=[num(-1000,1000),array(num(-1000,1000),2,2)]),
        surface_model=dict(enum=['unlit','lit']),roughness=num(.05,1),material_functions=dict(type='object'),material_inputs=dict(type='object',maxProperties=7),
        drag=num(0,100),blend=dict(enum=['alpha','additive']),emission=num(0,100),aspect_xy=array(num(.001,100),2,2),
        alignment=dict(enum=['camera','plane']),plane_normal=vector_schema(-100,100),plane_up=vector_schema(-100,100),
        resource=dict(anyOf=[mask,image,catalog,field])),['role','kind','start_s','duration_s','resource'])
    light=obj(dict(**common,kind=dict(enum=['light']),color=rgb,power=num(0,10000),size_m=num(.001,100)),['role','kind','start_s','duration_s'])
    polyline=obj(dict(kind=dict(const='polyline'),points=array(vector_schema(-100,100),2,512)),['kind','points'])
    polar=obj(dict(kind=dict(const='polar'),center=vector_schema(-100,100),radius=array(num(0,100),2,2),
        turns=num(-20,20),angle=num(-100,100),stretch=array(num(.001,100),2,2),depth=num(-100,100),
        depth_frequency=num(0,100),depth_phase=num(-100,100)),['kind'])
    geometry_common=dict(**common,path=dict(anyOf=[polyline,polar]),resource=dict(anyOf=[mask,image,catalog,field]),
        blend=dict(enum=['alpha','additive']),emission=num(0,100),surface_model=dict(enum=['unlit','lit']),roughness=num(.05,1),material_functions=dict(type='object'),material_inputs=dict(type='object',maxProperties=7))
    sweep=obj(dict(**geometry_common,kind=dict(enum=['sweep']),radius_m=num(.00001,100),
        resolution=dict(type='array',prefixItems=[dict(type='integer',minimum=3,maximum=160),dict(type='integer',minimum=3,maximum=32)],items=False,minItems=2,maxItems=2),noise_m=num(0,100),frequency=num(0,100),speed=num(-20,20),closed=dict(type='boolean')),
        ['role','kind','start_s','duration_s','path','resource'])
    curves=obj(dict(**geometry_common,kind=dict(enum=['curves']),width_m=num(.00001,100),
        segments=dict(type='integer',minimum=3,maximum=160),count=dict(type='integer',minimum=1,maximum=32),
        waviness_m=num(0,100),frequency=num(0,100),spread_m=vector_schema(0,100)),['role','kind','start_s','duration_s','path','resource'])
    return obj(dict(layers=array(dict(anyOf=[particle,light,sweep,curves]),1,8),assumptions=array(text,0,24),unknowns=array(text,0,24)),['layers','assumptions','unknowns'])
