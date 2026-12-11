"""Offline typed SSA lowering. Generated expressions are compiled by Filament, never interpreted per frame.

This initial subset deliberately rejects implicit class defaults and operations without a
verified implementation. A blocked graph produces no shader suitable for publication.
"""
import hashlib
import json
import math
import re
import struct
from .errors import UEAssetError
from . import material_lwc as lwc


def compile_kernel(plan, *, runtime_scalar_parameters=(), normal_texture_encodings=None,
                   shader_stage='fragment', texture_address_modes=None,
                   target_feature_level=None, source_face_contract=None, authored_particle_inputs=False):
    """Optional source-selected live scalars; default imports stay unchanged.

    The caller must bind/initialize every emitted named uniform on the actual
    material instance. This opt-in is not material receiver or GPU admission.
    """
    if plan.get("schema") != "solum.material-execution-plan/v1":
        raise UEAssetError("KERNEL_REQUIRES_EXECUTION_PLAN")
    if shader_stage not in ('fragment', 'vertex'):
        raise UEAssetError('KERNEL_SHADER_STAGE_UNSUPPORTED')
    if target_feature_level not in (None, 'ES3_1', 'SM5'):
        raise UEAssetError('KERNEL_TARGET_FEATURE_LEVEL_UNSUPPORTED')
    if source_face_contract not in (None, 'ue5.1.standard-view-positive-primitive-frontface/v1'):
        raise UEAssetError('KERNEL_SOURCE_FACE_CONTRACT_UNSUPPORTED')
    # Source texture payload / platform selection owns this, not the material's
    # name or a guess based on the displayed picture. UE5.1 Common.ush selects
    # .ag for DXT5_NORMALMAPS and .rg otherwise before reconstructing positive Z.
    normal_encodings = {} if normal_texture_encodings is None else normal_texture_encodings
    address_modes = {} if texture_address_modes is None else texture_address_modes
    if (not isinstance(address_modes, dict) or len(address_modes) > 32
            or any(not isinstance(k, str) or not k or not isinstance(v, (list, tuple))
                   or len(v) != 2 or any(m not in ('REPEAT', 'MIRROR', 'CLAMP') for m in v)
                   for k, v in address_modes.items())):
        raise UEAssetError('TEXTURE_ADDRESS_MODE_SELECTION_INVALID')
    if (not isinstance(normal_encodings, dict) or len(normal_encodings) > 8
            or any(not isinstance(k, str) or not k or v not in ('RG', 'AG')
                   for k, v in normal_encodings.items())):
        raise UEAssetError('NORMAL_TEXTURE_ENCODING_SELECTION_INVALID')
    nodes = plan.get("nodes", [])
    if len(nodes) > 512:
        raise UEAssetError("KERNEL_NODE_BUDGET")
    if (not isinstance(runtime_scalar_parameters,(list,tuple)) or len(runtime_scalar_parameters)>64
            or any(not isinstance(n,str) or not n for n in runtime_scalar_parameters)
            or len(set(runtime_scalar_parameters))!=len(runtime_scalar_parameters)):
        raise UEAssetError("KERNEL_RUNTIME_SCALAR_SELECTION_INVALID")
    live_names=set(runtime_scalar_parameters);live_scalars={}
    constant_scalars={}
    nonconstant_uniform=set()
    values, lines, blockers, lowered, required = {}, [], [], [], set()
    resources, dynamic_inputs, multi_outputs, adapters, atlas_rows = [], {}, {}, [], []
    overrides = {(p["kind"], p["name"]): p["value"] for p in plan.get("parameter_overrides", [])}
    decisions = {d["object"]: d["selected"] for d in plan.get("switch_decisions", [])}
    ue51 = plan.get("source_engine", "").startswith("5.1.")
    ue50 = plan.get("source_engine", "").startswith("5.0.")
    fragment_varying = set()
    # Checked against Epic UE 5.1 commit 9bd9c8450210e0785ab2f53e71a6f5e4dd880df4,
    # MaterialExpressions.cpp constructors/Compile and HLSLMaterialTranslator.cpp::If.
    defaults = {"Constant": {"R": 0.0},
                "Constant2Vector": {"R": 0.0, "G": 0.0},
                "Constant3Vector": {"Constant": {"r": 0.0, "g": 0.0, "b": 0.0, "a": 0.0}},
                "ScalarParameter": {"DefaultValue": 0.0},
                "Clamp": {"ClampMode": "CMODE_Clamp", "MinDefault": 0.0, "MaxDefault": 1.0},
                "TextureCoordinate": {"CoordinateIndex": 0, "UTiling": 1.0, "VTiling": 1.0,
                                      "UnMirrorU": False, "UnMirrorV": False},
                "Time": {"bIgnorePause": False, "bOverride_Period": False, "Period": 0.0},
                "Panner": {"ConstCoordinate": 0, "SpeedX": 0.0, "SpeedY": 0.0, "bFractionalPart": False},
                "If": {"EqualsThreshold": 0.00001, "ConstB": 0.0},
                "DynamicParameter": {"ParameterIndex": 0, "DefaultValue": {"r": 1., "g": 1., "b": 1., "a": 1.}},
                "WorldPosition": {"WorldPositionShaderOffset": "WPT_Default"},
                "Power": {"ConstExponent": 2.0},
                "Fresnel": {"Exponent": 5.0, "BaseReflectFraction": 0.04},
                "SphereMask": {"AttenuationRadius": 256.0, "HardnessPercent": 100.0},
                "SmoothStep": {"ConstMin": 0.0, "ConstMax": 1.0, "ConstValue": 0.0},
                "BumpOffset": {"HeightRatio": 0.05, "ReferencePlane": 0.5, "ConstCoordinate": 0},
                "Remap": {"InputLowDefault": 0.0, "InputHighDefault": 1.0,
                          "TargetLowDefault": 0.0, "TargetHighDefault": 1.0},
                "DepthFade": {"OpacityDefault": 1.0, "FadeDistanceDefault": 100.0},
                "TextureSampleParameterSubUV": {"bBlend": True, "MipValueMode": "TMVM_None"},
                "Desaturation": {"LuminanceFactors": {"r": .3, "g": .59, "b": .11, "a": 0.0}}}
    # UE 5.0.0-release MaterialExpressions.cpp constructors establish only these
    # defaults for this version. ScalarParameter::DefaultValue is UObject zero-init.
    # Other UE 5.1 defaults stay gated until individually verified for 5.0.
    # UE5.1.1 bd14f12b MaterialExpressions.cpp:4738-4775,6020-6051;
    # HLSLMaterialTranslator.cpp:4447,7572. Same sine-period and Step(Y,X)
    # defaults/operand order; this is an operator-specific version proof.
    defaults.update({"Sine": {"Period": 1.0},"Step": {"ConstX": 1.0,"ConstY": 0.0}})
    ue50_defaults = {"ScalarParameter": {"DefaultValue": 0.0},
                     "TextureCoordinate": defaults["TextureCoordinate"],
                     "DynamicParameter": defaults["DynamicParameter"],
                     "DepthFade": defaults["DepthFade"],
                     "Power": {"ConstExponent": 2.0},
                     "Sine": {"Period": 1.0},
                     "Step": {"ConstX": 1.0, "ConstY": 0.0}}

    def literal(value):
        if isinstance(value, dict):
            if not all(c in value for c in "rgba"):
                raise UEAssetError("CONSTANT_VECTOR_ENCODING")
            parts = [literal(value[c])[0] for c in "rgba"]
            return "vec4(" + ",".join(parts) + ")", 4
        if type(value) not in (int, float) or not math.isfinite(value):
            raise UEAssetError("CONSTANT_NOT_FINITE")
        return format(float(value), ".17g") + (".0" if float(value).is_integer() and abs(value) < 1e16 else ""), 1

    def edge(link):
        target = link.get("expression", {}).get("object")
        if target not in values:
            raise UEAssetError("DEPENDENCY_NOT_LOWERED:" + str(target))
        if target in multi_outputs:
            output_index = link.get("output_index", 0)
            if output_index not in multi_outputs[target]:
                raise UEAssetError("FUNCTION_OUTPUT_INDEX_INVALID")
            expression, width = multi_outputs[target][output_index]
        else:
            expression, width = values[target]
        mask = link.get("mask", {})
        if mask.get("enabled"):
            components = [i for i, c in enumerate("rgba") if mask.get(c)]
            if not components or max(components) >= width:
                raise UEAssetError("EDGE_COMPONENT_MASK_INVALID")
            if width > 1:
                channels = "".join("xyzw"[i] for i in components)
                expression = (lwc.mask(expression, channels) if isinstance(expression, lwc.LwcValue)
                              else "(" + expression + ")." + channels)
            width = len(components)
        elif link.get("output_index", 0) != 0 and target not in multi_outputs:
            raise UEAssetError("UNMASKED_NONZERO_OUTPUT_REQUIRES_SEMANTICS")
        return expression, width

    def widen(value, width):
        expression, size = value
        if isinstance(expression, lwc.LwcValue):
            return lwc.widen(expression, size, width)
        if size == width:
            return expression
        if size == 1:
            return f"vec{width}({expression})"
        raise UEAssetError("VECTOR_WIDTH_MISMATCH")

    def texture_binding(attributes):
        resource = overrides.get(("texture", attributes.get("ParameterName")), attributes.get("Texture"))
        if not isinstance(resource,dict) or not isinstance(resource.get("object"),str):
            raise UEAssetError("TEXTURE_RESOURCE_ID_MISSING")
        descriptor = {"object": resource["object"], "sampler_type": attributes.get("SamplerType", "SOURCE_DEFAULT_PENDING"),
                      "binding_verified": False}
        if descriptor['sampler_type'] == 'SAMPLERTYPE_Normal':
            encoding = normal_encodings.get(resource['object'])
            if encoding is None:
                # An unresolved consumer must not hide its independently
                # extractable source dependency from prepare_resources.
                if descriptor not in resources:
                    if len(resources) >= 8:
                        raise UEAssetError('TEXTURE_RESOURCE_BUDGET')
                    resources.append(descriptor)
                raise UEAssetError('NORMAL_TEXTURE_ENCODING_UNVERIFIED:' + resource['object'])
            descriptor['normal_encoding'] = encoding
        for i, existing in enumerate(resources):
            if all(existing[k] == v for k,v in descriptor.items()):
                return "tex"+str(i), 0
        if len(resources) >= 8:
            raise UEAssetError("TEXTURE_RESOURCE_BUDGET")
        resources.append({**descriptor,"parameter":"tex"+str(len(resources))})
        return resources[-1]["parameter"],0

    for index, node in enumerate(nodes):
        identity, kind = node["object"], node["class"].removeprefix("MaterialExpression")
        version_defaults = defaults if ue51 else ue50_defaults if ue50 else {}
        attributes = {**version_defaults.get(kind, {}), **node.get("attributes", {})}
        if identity in values or any(b["object"] == identity for b in blockers):
            raise UEAssetError("KERNEL_DUPLICATE_NODE")
        links = {i["slot"]: i for i in node.get("inputs", [])}
        # Track fragment expressions, not just linked-vs-constant divisors.
        # UE5.1 HLSLMaterialTranslator::Div (pinned bd14f12b,7321-7356)
        # emits raw division for non-uniform operands. The signed small-number
        # clamp belongs to uniform preshader folding, NOT this pixel operation.
        varying = kind in ('VertexColor', 'ParticleColor', 'WorldPosition',
            'ParticlePositionWS', 'ScreenPosition', 'PixelDepth', 'SceneDepth',
            'TextureCoordinate', 'TextureSample', 'TextureSampleParameter2D',
            'TextureSampleParameterSubUV', 'DynamicParameter', 'ParticleRandom',
            'Fresnel', 'CameraVectorWS', 'PixelNormalWS', 'VertexNormalWS', 'BumpOffset')
        varying = varying or kind in ('SolumParticleAgeSeconds','SolumParticleNormalizedAge')
        varying = varying or any(i.get('expression', {}).get('object') in fragment_varying
                                 for i in links.values())
        if varying:
            fragment_varying.add(identity)
        elif (kind=='Time' or (kind=='ScalarParameter' and attributes.get('ParameterName') in live_names)
                or any(i.get('expression',{}).get('object') in nonconstant_uniform for i in links.values())):
            nonconstant_uniform.add(identity)

        def input_value(slot, fallback=None):
            if slot in links:
                value = edge(links[slot])
                if (isinstance(value[0], lwc.LwcValue) and kind not in (
                        'ComponentMask', 'Add', 'Subtract', 'Multiply', 'Divide',
                        'Panner', 'TextureSample', 'TextureSampleParameter2D',
                        'Reroute', 'StaticSwitch', 'StaticSwitchParameter', 'Frac', 'TransformPosition','Transform')):
                    raise UEAssetError('LWC_OPERATION_SEMANTICS_REQUIRED:' + kind)
                return value
            if fallback is not None and fallback in attributes:
                return literal(attributes[fallback])
            raise UEAssetError("INPUT_OR_VERIFIED_DEFAULT_MISSING:" + slot)

        try:
            if shader_stage == 'vertex' and kind in ('DepthFade', 'DecalLifetimeOpacity',
                                                     'Fresnel', 'CameraVectorWS', 'PixelNormalWS', 'BumpOffset'):
                raise UEAssetError('PIXEL_STAGE_REQUIRED:' + kind)
            if kind == "MaterialFunctionCall":
                # Explicit standard engine adapters. These are component operations, not
                # extracted uasset bodies; record the distinction in every kernel receipt.
                base = "/Engine/Functions/Engine_MaterialFunctions02/Utility/"
                function = attributes.get("MaterialFunction", {}).get("object", "")
                name = function[len(base):] if function.startswith(base) else ""
                shapes = {"MakeFloat2.MakeFloat2": (["X", "Y"], ["Result"]),
                          "MakeFloat3.MakeFloat3": (["X", "Y", "Z"], ["Result"]),
                          "BreakOutFloat2Components.BreakOutFloat2Components": (["Float2"], ["R", "G"])}
                if not ue51 or name not in shapes:
                    raise UEAssetError("FUNCTION_BODY_OR_ADAPTER_UNAVAILABLE:" + function)
                input_names, output_names = shapes[name]
                records = attributes.get("FunctionInputs", {}).get("items", [])
                actual_inputs = [r.get("fields", {}).get("Input", {}).get("input_name") for r in records]
                actual_outputs = [r.get("fields", {}).get("Output", {}).get("fields", {}).get("OutputName")
                                  for r in attributes.get("FunctionOutputs", {}).get("items", [])]
                if actual_inputs != input_names or actual_outputs != output_names:
                    raise UEAssetError("ENGINE_FUNCTION_ADAPTER_SIGNATURE_MISMATCH")
                args = [input_value(f"FunctionInputs[{i}].Input") for i in range(len(input_names))]
                if name.startswith("MakeFloat"):
                    if any(width != 1 for _, width in args):
                        raise UEAssetError("MAKE_FLOAT_SCALAR_INPUT_REQUIRED")
                    result = f"vec{len(args)}(" + ",".join(x for x, _ in args) + ")", len(args)
                else:
                    if args[0][1] != 2:
                        raise UEAssetError("BREAK_FLOAT2_VECTOR_INPUT_REQUIRED")
                    multi_outputs[identity] = {}
                    for channel in range(2):
                        variable = f"n{index}_{channel}"
                        lines.append(f"    float {variable} = ({args[0][0]}).{'xy'[channel]};")
                        multi_outputs[identity][channel] = variable, 1
                    values[identity] = multi_outputs[identity][0]
                    lowered.append(identity)
                adapters.append({"object": identity, "function": function,
                                 "strategy": "STANDARD_COMPONENT_ADAPTER_NOT_EXTRACTED_BODY",
                                 "semantic": "component construction" if len(args) > 1 else "component projection",
                                 "physical_verified": False})
                if identity in multi_outputs:
                    continue
            elif kind == "WorldPosition":
                if not ue51:
                    raise UEAssetError("WORLD_POSITION_SOURCE_VERSION_UNSUPPORTED")
                mode = attributes.get("WorldPositionShaderOffset")
                if mode in ("WPT_Default", "WPT_ExcludeAllShaderOffsets"):
                    prefix = ('sourceAbsoluteWorld' if mode == 'WPT_Default'
                              else 'sourceAbsoluteWorldNoOffsets')
                    required.update((prefix + 'Tile', prefix + 'Offset', 'sourceLwcTileSize'))
                    result = lwc.LwcValue(prefix + 'Tile', prefix + 'Offset'), 3
                    # The renderer must bind these exact source producers.
                    # Recognizing LWC never makes an unbound shader publishable.
                    variable = 'n' + str(index)
                    lines += [f'    highp vec3 {variable}Tile = {result[0].tile};',
                              f'    highp vec3 {variable}Offset = {result[0].offset};']
                    values[identity] = lwc.LwcValue(variable+'Tile', variable+'Offset'), 3
                    lowered.append(identity)
                    continue
                inputs = {
                    "WPT_CameraRelative": "sourceTranslatedWorldPosition",
                    "WPT_CameraRelativeNoOffsets": "sourceTranslatedWorldPositionNoOffsets",
                }
                name = inputs.get(mode)
                if name is None:
                    raise UEAssetError("WORLD_POSITION_MODE_UNSUPPORTED:" + str(mode))
                # Separate current fragment inputs. WPO execution must supply
                # the right offset/stage value; no implicit camera subtraction.
                required.add(name)
                result = name, 3
            elif kind == "ParticleRandom":
                if not ue51:
                    raise UEAssetError("PARTICLE_RANDOM_SOURCE_VERSION_UNSUPPORTED")
                # Source input from the selected VF; not a new shader RNG.
                required.add("materialRandom")
                result = "materialRandom", 1
            elif kind in ('CameraPositionWS','ParticlePositionWS'):
                if not ue51 or shader_stage!='fragment':raise UEAssetError('CURRENT_WORLD_POSITION_VERSION_STAGE_REQUIRED')
                name='sourceCameraWorld' if kind=='CameraPositionWS' else 'sourceParticleWorld'
                required.update((name+'Tile',name+'Offset','sourceLwcTileSize'))
                result=lwc.LwcValue(name+'Tile',name+'Offset'),3
            elif kind=='Transform':
                if not ue51 or shader_stage!='fragment':raise UEAssetError('CURRENT_TRANSFORM_VERSION_STAGE_REQUIRED')
                source=attributes.get('TransformSourceType','TRANSFORMSOURCE_Tangent')
                destination=attributes.get('TransformType','TRANSFORM_World')
                value,width=input_value('Input')
                if width!=3:raise UEAssetError('CURRENT_TRANSFORM_VECTOR3_REQUIRED')
                if isinstance(value,lwc.LwcValue):value=lwc.to_float(value)
                if source=='TRANSFORMSOURCE_World' and destination=='TRANSFORM_Instance':
                    required.add('sourceWorldToInstance');result=f'sourceWorldToInstance * ({value})',3
                elif source=='TRANSFORMSOURCE_View' and destination=='TRANSFORM_World':
                    required.add('sourceViewToWorld');result=f'sourceViewToWorld * ({value})',3
                else:raise UEAssetError('CURRENT_TRANSFORM_BASIS_UNSUPPORTED')
            elif kind in ('PixelDepth','SceneDepth'):
                if not ue51 or shader_stage!='fragment' or any(i.get('connected') for i in node.get('inputs',[])):
                    raise UEAssetError('CURRENT_DEPTH_INPUT_FOOTPRINT_UNSUPPORTED')
                const=attributes.get('ConstInput',{'x':0.,'y':0.})
                if kind=='SceneDepth' and (attributes.get('InputMode') not in (None,'Coordinates','OffsetFraction')
                        or not isinstance(const,dict) or const.get('x')!=0 or const.get('y')!=0):
                    raise UEAssetError('CURRENT_DEPTH_OFFSET_UNSUPPORTED')
                required.update(('linearSceneDepthCm','linearFragmentDepthCm','ueMobileDepthClamp'))
                result='linearSceneDepthCm' if kind=='SceneDepth' else 'linearFragmentDepthCm',1
            elif kind=='ScreenPosition':
                if not ue51 or shader_stage!='fragment':raise UEAssetError('CURRENT_SCREEN_POSITION_STAGE_REQUIRED')
                required.update(('sourceViewportUV','sourcePixelPosition'))
                multi_outputs[identity]={0:('sourceViewportUV',2),1:('sourcePixelPosition',2)}
                values[identity]=multi_outputs[identity][0];lowered.append(identity);continue
            elif kind=='ViewProperty':
                if not ue51 or shader_stage!='fragment' or attributes.get('Property')!='MEVP_TemporalSampleIndex':
                    raise UEAssetError('CURRENT_VIEW_PROPERTY_UNSUPPORTED')
                required.add('sourceTemporalSampleIndex');result='sourceTemporalSampleIndex',1
            elif kind=='TransformPosition':
                # Exact WorldPosition(no shader offsets)->particle Instance
                # composition: current intrinsic mesh vertex is its inverse.
                # Arbitrary world positions/depth cannot use this producer.
                link=links.get('Input',{});producer=next((p for p in nodes if p['object']==link.get('expression',{}).get('object')),None)
                if (not ue51 or shader_stage!='fragment' or producer is None
                        or producer['class']!='MaterialExpressionWorldPosition'
                        or producer.get('attributes',{}).get('WorldPositionShaderOffset')!='WPT_ExcludeAllShaderOffsets'
                        or attributes.get('TransformSourceType')!='TRANSFORMPOSSOURCE_World'
                        or attributes.get('TransformType')!='TRANSFORMPOSSOURCE_Instance'):
                    raise UEAssetError('INSTANCE_POSITION_PRODUCER_SEMANTICS_REQUIRED')
                required.add('sourceInstanceLocalPositionCm');result='sourceInstanceLocalPositionCm',3
            elif kind=='Custom':
                # Not arbitrary HLSL execution. These exact stock function
                # bodies were independently captured from the pinned Editor.
                code=attributes.get('Code','')
                if not ue51 or shader_stage!='fragment':raise UEAssetError('CUSTOM_SOURCE_VERSION_STAGE_REQUIRED')
                if code in ('GetPrimitiveData(Parameters).LocalObjectBoundsMin.xyz','GetPrimitiveData(Parameters).LocalObjectBoundsMax.xyz'):
                    name='sourceInstanceBounds'+('Min' if 'BoundsMin' in code else 'Max')+'Cm'
                    required.add(name);result=name,3
                elif code=='Mod( ((uint)(p.x) + 2 * (uint)(p.y)) , 5 )':
                    entries=attributes.get('Inputs',{}).get('items',[])
                    if len(entries)!=1 or entries[0].get('fields',{}).get('InputName')!='p' or attributes.get('OutputType')!='CMOT_Float1':
                        raise UEAssetError('CUSTOM_EXACT_UINT_MOD_SIGNATURE_REQUIRED')
                    value,width=input_value('Inputs[0].Input')
                    if width!=2:raise UEAssetError('CUSTOM_EXACT_UINT_MOD_WIDTH_REQUIRED')
                    result=f'float((uint(({value}).x) + 2u * uint(({value}).y)) % 5u)',1
                elif code == 'return (atan2(y,x));':
                    # Exact loaded stock graph body, not function-name dispatch.
                    # HLSL atan2(y,x) maps to GLSL atan(y,x); argument order
                    # matters for radial portal coordinates in all quadrants.
                    entries=attributes.get('Inputs',{}).get('items',[])
                    if (attributes.get('OutputType') != 'CMOT_Float1' or len(entries) != 2
                            or [e.get('fields',{}).get('InputName') for e in entries] != ['x','y']
                            or any(attributes.get(k) not in (None, '', {}, {'items':[]})
                                   for k in ('AdditionalOutputs','AdditionalDefines','IncludeFilePaths'))):
                        raise UEAssetError('CUSTOM_EXACT_ATAN2_SIGNATURE_REQUIRED')
                    x,xw=input_value('Inputs[0].Input');y,yw=input_value('Inputs[1].Input')
                    if xw != 1 or yw != 1:
                        raise UEAssetError('CUSTOM_EXACT_ATAN2_SCALARS_REQUIRED')
                    result=f'atan({y},{x})',1
                else:raise UEAssetError('CUSTOM_BODY_SEMANTICS_REQUIRED')
            elif kind in ('SolumParticleAgeSeconds','SolumParticleNormalizedAge'):
                # SOLUM authored inputs, NOT claimed UE expressions. Opt-in is
                # deliberately unavailable to default source import lowering.
                if authored_particle_inputs is not True or shader_stage != 'fragment':
                    raise UEAssetError('AUTHORED_PARTICLE_INPUT_CONTRACT_REQUIRED')
                name='solumParticleAgeSeconds' if kind=='SolumParticleAgeSeconds' else 'solumParticleNormalizedAge'
                required.add(name);result=name,1
            elif kind in ("VertexColor", "ParticleColor"):
                name = "meshColor" if kind == "VertexColor" else "particleColor"
                required.add(name)
                result = name, 4
            elif kind in ("ScalarParameter", "VectorParameter"):
                key = ("scalar" if kind == "ScalarParameter" else "vector", attributes.get("ParameterName"))
                value = overrides.get(key, attributes.get("DefaultValue"))
                result = literal(value)
                if kind=="ScalarParameter" and key[1] in live_names:
                    if result[1]!=1:raise UEAssetError("KERNEL_RUNTIME_SCALAR_WIDTH_INVALID")
                    uniform="ueScalar_"+hashlib.sha256(key[1].encode()).hexdigest()[:16]
                    binding=dict(name=key[1],uniform=uniform,default=float(value),
                        requires_initialization=True,physical_executed=False)
                    if key[1] in live_scalars and live_scalars[key[1]]!=binding:
                        raise UEAssetError("KERNEL_RUNTIME_SCALAR_DEFAULT_CONFLICT")
                    live_scalars[key[1]]=binding
                    result="materialParams."+uniform,1
            elif kind == "Constant":
                result = literal(attributes.get("R"))
            elif kind == "Constant2Vector":
                result = "vec2(" + literal(attributes.get("R"))[0] + "," + literal(attributes.get("G"))[0] + ")", 2
            elif kind == "Constant3Vector":
                constant = attributes.get("Constant")
                if not isinstance(constant, dict):
                    raise UEAssetError("CONSTANT_VECTOR_ENCODING")
                result = "vec3(" + ",".join(literal(constant.get(c))[0] for c in "rgb") + ")", 3
            elif kind == "DynamicParameter":
                channel = attributes.get("ParameterIndex")
                if type(channel) is not int or channel < 0 or channel > 3 or (channel != 0 and not ue51):
                    raise UEAssetError("DYNAMIC_PARAMETER_CHANNEL_UNSUPPORTED")
                default = literal(attributes.get("DefaultValue"))
                if default[1] != 4:
                    raise UEAssetError("DYNAMIC_PARAMETER_DEFAULT_WIDTH")
                # Each node retains its own default; only the bound per-particle input is shared.
                name = f"dynamic{channel}"
                required.add(name)
                dynamic_inputs[identity] = {"channel": channel, "default": attributes["DefaultValue"], "binding_verified": False}
                result = f"({name}Bound ? {name} : {default[0]})",4
            elif kind == "CurveAtlasRowParameter":
                if not ue51 or attributes.get("bUseCustomPrimitiveData", False):
                    raise UEAssetError("CURVE_ATLAS_SOURCE_SEMANTICS_UNSUPPORTED")
                atlas, curve = attributes.get("Atlas"), attributes.get("Curve")
                if not isinstance(atlas, dict) or not isinstance(curve, dict) or not curve.get("object"):
                    raise UEAssetError("CURVE_ATLAS_RESOURCE_ID_MISSING")
                parameter, _ = texture_binding({"Texture": atlas, "SamplerType": "SAMPLERTYPE_LinearColor"})
                time = input_value("InputTime") if "InputTime" in links else ("0.0", 1)
                if time[1] != 1:
                    raise UEAssetError("CURVE_ATLAS_TIME_NOT_SCALAR")
                row = "curveRow" + str(len(atlas_rows))
                atlas_rows.append({"parameter": row, "atlas": atlas["object"], "curve": curve["object"],
                                   "scalar_override": overrides.get(("scalar", attributes.get("ParameterName"))),
                                   "sampler": parameter, "binding_verified": False,
                                   "required_format": "RGBA16F", "filter": "LINEAR", "address": "CLAMP",
                                   "coordinate": "(resolvedCurveIndex+0.5)/actualAtlasHeight"})
                required.add("validatedCurveAtlasRows")
                required.add("validatedSamplers")
                # UE5.1 ignores serialized DefaultValue: resolve Curve in the actual Atlas.
                result = f"texture(materialParams_{parameter},vec2({time[0]},materialParams.{row}))", 4
            elif kind in ("TextureObjectParameter", "TextureObject"):
                values[identity] = texture_binding(attributes)
                lowered.append(identity)
                continue
            elif kind == "TextureSampleParameterSubUV":
                if not ue51 or attributes.get("MipValueMode") != "TMVM_None" or links:
                    raise UEAssetError("SUBUV_MIP_OR_INPUT_UNSUPPORTED")
                if type(attributes.get("bBlend")) is not bool:
                    raise UEAssetError("SUBUV_BLEND_DEFAULT_UNKNOWN")
                tex, _ = texture_binding(attributes)
                required.update(("particleSubUv0", "validatedSamplers"))
                first = f"texture(materialParams_{tex},particleSubUv0)"
                if attributes["bBlend"]:
                    required.update(("particleSubUv1", "particleSubUvBlend"))
                    result = f"mix({first},texture(materialParams_{tex},particleSubUv1),particleSubUvBlend)", 4
                else:
                    result = first, 4
            elif kind == "SceneTexture":
                # The current source shader has linear depth, not UE's GBuffer
                # world-normal/color producer. Do not replace that request with
                # the VFX object's own normal or an invented flat ground normal.
                request=attributes.get('SceneTextureId')
                raise UEAssetError('SCENE_TEXTURE_PRODUCER_UNAVAILABLE:'+str(request))
            elif kind == "DepthFade":
                if not (ue51 or ue50):
                    raise UEAssetError("DEPTH_FADE_SOURCE_VERSION_UNSUPPORTED")
                opacity = input_value("InOpacity", "OpacityDefault")
                distance = input_value("FadeDistance", "FadeDistanceDefault")
                if distance[1] != 1:
                    raise UEAssetError("DEPTH_FADE_DISTANCE_NOT_SCALAR")
                required.update(("linearSceneDepthCm", "linearFragmentDepthCm", "ueMobileDepthClamp"))
                fade = f"max({distance[0]},0.00001)"
                depth = f"(ueMobileDepthClamp ? min(linearFragmentDepthCm,65500.0-{fade}) : linearFragmentDepthCm)"
                result = f"({opacity[0]}*clamp((linearSceneDepthCm-{depth})/{fade},0.0,1.0))", opacity[1]
            elif kind in ("TextureSample", "TextureSampleParameter2D"):
                mip_mode=attributes.get("MipValueMode", "TMVM_None" if ue51 else None)
                if any(slot not in ("Coordinates", "TextureObject", "MipValue") for slot in links):
                    raise UEAssetError("TEXTURE_DERIVATIVE_OR_MIP_INPUT_UNSUPPORTED")
                if mip_mode not in ('TMVM_None','TMVM_MipLevel','TMVM_MipBias'):
                    raise UEAssetError("TEXTURE_MIP_MODE_UNSUPPORTED")
                if 'MipValue' in links and mip_mode not in ('TMVM_MipLevel','TMVM_MipBias'):
                    raise UEAssetError('TEXTURE_DERIVATIVE_OR_MIP_INPUT_UNSUPPORTED')
                mip='0.0'
                if mip_mode in ('TMVM_MipLevel','TMVM_MipBias'):
                    if not ue51:
                        raise UEAssetError('TEXTURE_LEVEL_SOURCE_VERSION_UNSUPPORTED')
                    # bd14f12b CompileMipValue0 2804; translator 5871-5900:
                    # mobile explicitly disables AutomaticViewMipBias. Never
                    # fabricate the desktop view's bias when it is unavailable.
                    if (shader_stage=='fragment' and target_feature_level!='ES3_1'
                            and attributes.get('AutomaticViewMipBias',True) is not False):
                        raise UEAssetError('TEXTURE_LEVEL_CURRENT_VIEW_BIAS_REQUIRED')
                    mip,mw=input_value('MipValue','ConstMipValue') if ('MipValue' in links or 'ConstMipValue' in attributes) else ('-1.0',1)
                    if mw != 1:
                        raise UEAssetError('TEXTURE_LEVEL_SCALAR_REQUIRED')
                    if mip_mode=='TMVM_MipBias' and shader_stage!='fragment':
                        raise UEAssetError('TEXTURE_BIAS_FRAGMENT_STAGE_REQUIRED')
                uv = input_value("Coordinates") if "Coordinates" in links else ("sourceUv0",2)
                if "Coordinates" not in links:
                    if attributes.get("ConstCoordinate",0 if ue51 else None) != 0:
                        raise UEAssetError("TEXTURE_UV_CHANNEL_UNSUPPORTED")
                    required.add("sourceUv0")
                tex = input_value("TextureObject") if "TextureObject" in links else texture_binding(attributes)
                if tex[1] != 0 or uv[1] != 2:
                    raise UEAssetError("TEXTURE_INPUT_TYPE_MISMATCH")
                required.add("validatedSamplers")
                if isinstance(uv[0], lwc.LwcValue):
                    descriptor = resources[int(tex[0][3:])]
                    modes = address_modes.get(descriptor['object'])
                    uv = lwc.address_uv(uv[0], modes), 2
                    descriptor['lwc_address_modes'] = list(modes)
                # UE5.1 TextureSample forces TMVM_MipLevel outside SF_Pixel;
                # an unconnected MipValue0 becomes exactly Constant(0.f).
                sample = (f"textureLod(materialParams_{tex[0]}, {uv[0]}, {mip})"
                          if shader_stage == 'vertex' or mip_mode=='TMVM_MipLevel' else
                          f"texture(materialParams_{tex[0]}, {uv[0]}, {mip})" if mip_mode=='TMVM_MipBias' else
                          f"texture(materialParams_{tex[0]}, {uv[0]})")
                descriptor = resources[int(tex[0][3:])]
                if descriptor['sampler_type'] == 'SAMPLERTYPE_Normal':
                    # Sample once. This transformation belongs to TextureSample,
                    # so other uses of the same output see the unpacked normal,
                    # not only the final Material.Normal consumer.
                    raw, xy = f'normalRaw{index}', f'normalXY{index}'
                    lines += [f'    vec4 {raw} = {sample};',
                              f"    vec2 {xy} = {raw}.{descriptor['normal_encoding'].lower()} * 2.0 - 1.0;"]
                    result = (f'vec4({xy}, sqrt(clamp(1.0 - dot({xy}, {xy}), 0.0, 1.0)), 1.0)', 4)
                else:
                    result = sample,4
            elif kind == "Power":
                base = input_value("Base")
                exponent = input_value("Exponent","ConstExponent")
                exp = exponent[0] if exponent[1] == 1 else f"({exponent[0]}).x"
                parts = []
                for c in range(base[1]):
                    b = base[0] if base[1] == 1 else f"({base[0]}).{'xyzw'[c]}"
                    parts.append(f"(({b}) <= 0.0 ? 0.0 : pow({b},{exp}))")
                result = (parts[0] if base[1] == 1 else f"vec{base[1]}("+",".join(parts)+")"),base[1]
            elif kind == "Sine":
                if not (ue50 or ue51):
                    raise UEAssetError("SINE_SOURCE_VERSION_UNSUPPORTED")
                value = input_value("Input")
                period = attributes.get("Period")
                literal(period)
                argument = (f"({value[0]}*{literal(2.0 * math.pi / period)[0]})"
                            if period > 0 else value[0])
                result = f"sin({argument})", value[1]
            elif kind == "SmoothStep":
                # UE5.1.1 constructor/Compile4702 and HLSLTranslator7652:
                # verified scalar constant edges, arithmetic-width value.
                # Reject dynamic/reversed edges rather than rely on undefined
                # GLSL smoothstep behavior or invent denominator clamps.
                if not ue51:raise UEAssetError('SMOOTHSTEP_SOURCE_VERSION_UNSUPPORTED')
                low=input_value('Min','ConstMin');high=input_value('Max','ConstMax')
                value=input_value('Value','ConstValue')
                try:
                    lo=constant_scalars[low[0]] if low[0] in constant_scalars else float(low[0])
                    hi=constant_scalars[high[0]] if high[0] in constant_scalars else float(high[0])
                except (ValueError,TypeError):
                    raise UEAssetError('SMOOTHSTEP_DYNAMIC_EDGE_CONTRACT_REQUIRED')
                if low[1]!=1 or high[1]!=1 or not math.isfinite(lo) or not math.isfinite(hi) or lo>=hi:
                    raise UEAssetError('SMOOTHSTEP_ORDERED_SCALAR_EDGE_REQUIRED')
                result=f'smoothstep({widen(low,value[1])},{widen(high,value[1])},{value[0]})',value[1]
            elif kind == "Normalize":
                # UE5.1 translator7546, Preshader.cpp NormalizeInPlace499:
                # uniform vectors use max(dot, UE_DELTA squared); varying
                # shader values use normalize without that safety clamp.
                if not ue51:
                    raise UEAssetError('NORMALIZE_SOURCE_VERSION_UNSUPPORTED')
                value=input_value('VectorInput')
                if not 1<=value[1]<=4:
                    raise UEAssetError('NORMALIZE_FLOAT_VECTOR_REQUIRED')
                if varying:
                    result=f'normalize({value[0]})',value[1]
                else:
                    magnitude=(f'({value[0]}*{value[0]})' if value[1]==1
                               else f'dot({value[0]},{value[0]})')
                    result=f'({value[0]}*inversesqrt(max({magnitude},1.0e-10)))',value[1]
            elif kind == "RotateAboutAxis":
                # UE5.1.1 Compile17911 and MaterialTemplate1344: angle in
                # periods, normalized axis supplied by source; output is an
                # OFFSET, not a rotated absolute position. No implicit axis
                # normalization or guessed period/coordinate conversion.
                if not ue51:
                    raise UEAssetError('ROTATE_AXIS_SOURCE_VERSION_UNSUPPORTED')
                axis=input_value('NormalizedRotationAxis')
                angle=input_value('RotationAngle')
                pivot=input_value('PivotPoint');position=input_value('Position')
                period=attributes.get('Period')
                if type(period) not in (int,float) or not math.isfinite(period) or period<=0:
                    raise UEAssetError('ROTATE_AXIS_PERIOD_REQUIRED')
                if (axis[1],angle[1],pivot[1],position[1])!=(3,1,3,3):
                    raise UEAssetError('ROTATE_AXIS_TYPED_INPUT_REQUIRED')
                closest=f'rotationClosest{index}';u=f'rotationU{index}';v=f'rotationV{index}'
                radians=f'({angle[0]}*{literal(2.0*math.pi/period)[0]})'
                lines += [f'    vec3 {closest} = {pivot[0]} + {axis[0]} * dot({axis[0]}, {position[0]} - {pivot[0]});',
                          f'    vec3 {u} = {position[0]} - {closest};',
                          f'    vec3 {v} = cross({axis[0]}, {u});']
                result=f'({closest}+{u}*cos({radians})+{v}*sin({radians})-{position[0]})',3
            elif kind == "DotProduct":
                # UE5.1.1 MaterialExpressions.cpp5491: required A/B -> Dot.
                # Same scalar broadcast/type rejection as other arithmetic.
                if not ue51:raise UEAssetError('DOT_SOURCE_VERSION_UNSUPPORTED')
                a,b=input_value('A'),input_value('B');width=max(a[1],b[1])
                result=(f'({a[0]}*{b[0]})' if width==1
                        else f'dot({widen(a,width)},{widen(b,width)})'),1
            elif kind == "Distance":
                # Pinned UE5.1.1 MaterialExpressions.cpp18713/17932:
                # required A/B -> Sub -> scalar Abs or vector Length.
                # LWC inputs remain rejected by the existing input gate.
                if not ue51:
                    raise UEAssetError('DISTANCE_SOURCE_VERSION_UNSUPPORTED')
                a,b=input_value('A'),input_value('B')
                width=max(a[1],b[1])
                delta=f'({widen(a,width)}-{widen(b,width)})'
                result=f'{"abs" if width==1 else "length"}({delta})',1
            elif kind == "Step":
                if not (ue50 or ue51):
                    raise UEAssetError("STEP_SOURCE_VERSION_UNSUPPORTED")
                y = input_value("Y", "ConstY")
                x = input_value("X", "ConstX")
                width = max(y[1], x[1])
                # UE5.0/5.1 Compile calls Compiler->Step(Y, X): Y is the edge.
                result = f"step({widen(y,width)},{widen(x,width)})", width
            elif kind == "Remap":
                # UE5.1 Interchange/Import/Private/MaterialX/MaterialExpressionRemap.cpp.
                # Only a known nonzero scalar source range is certified here; dynamic division
                # retains its own blocker until UE's denominator semantics are implemented.
                if "InputLow" in links or "InputHigh" in links:
                    raise UEAssetError("REMAP_DYNAMIC_SOURCE_RANGE_UNSUPPORTED")
                low = attributes.get("InputLowDefault")
                high = attributes.get("InputHighDefault")
                literal(low); literal(high)
                delta = high - low
                if not math.isfinite(delta) or abs(delta) < 1e-8:
                    raise UEAssetError("REMAP_DEGENERATE_SOURCE_RANGE")
                value = input_value("Input")
                target_low = input_value("TargetLow", "TargetLowDefault")
                target_high = input_value("TargetHigh", "TargetHighDefault")
                width = max(value[1], target_low[1], target_high[1])
                lo = widen(target_low, width)
                hi = widen(target_high, width)
                result = f"({lo}+({widen(value,width)}-({literal(low)[0]}))*(({hi}-{lo})/{literal(delta)[0]}))", width
            elif kind == "Clamp":
                if not ue51 or attributes.get("ClampMode") != "CMODE_Clamp":
                    raise UEAssetError("CLAMP_MODE_UNSUPPORTED")
                value = input_value("Input")
                minimum = input_value("Min", "MinDefault")
                maximum = input_value("Max", "MaxDefault")
                width = max(value[1], minimum[1], maximum[1])
                result = f"clamp({widen(value,width)},{widen(minimum,width)},{widen(maximum,width)})", width
            elif kind == "DecalLifetimeOpacity":
                # UE5.1 translator accepts the decal pixel stage only. Its
                # MaterialTemplate reads current DecalParams.y, not particle age.
                if not ue51 or (plan.get("material_contract") or {}).get("domain") != "MD_DeferredDecal":
                    raise UEAssetError("DECAL_DOMAIN_REQUIRED")
                required.add("decalLifetimeOpacity")
                result = "decalLifetimeOpacity", 1
            elif kind == "TextureCoordinate":
                if attributes.get("CoordinateIndex") != 0 or attributes.get("UnMirrorU") is not False or attributes.get("UnMirrorV") is not False:
                    raise UEAssetError("UV_CHANNEL_OR_UNMIRROR_UNSUPPORTED")
                u, v = literal(attributes.get("UTiling"))[0], literal(attributes.get("VTiling"))[0]
                required.add("sourceUv0")
                result = f"(sourceUv0 * vec2({u},{v}))", 2
            elif kind == "Time":
                if type(attributes.get("bIgnorePause")) is not bool or type(attributes.get("bOverride_Period")) is not bool:
                    raise UEAssetError("TIME_DEFAULTS_UNKNOWN")
                name = "realTime" if attributes["bIgnorePause"] else "gameTime"
                required.add(name)
                if attributes["bOverride_Period"]:
                    period = attributes.get("Period")
                    if type(period) not in (int,float) or not math.isfinite(period) or period < 0:
                        raise UEAssetError("TIME_PERIOD_UNSUPPORTED")
                    result = ("0.0" if period == 0 else f"mod({name},{literal(period)[0]})"), 1
                else:
                    result = name, 1
            elif kind == "Panner":
                uv = input_value("Coordinate") if "Coordinate" in links else ("sourceUv0", 2)
                if "Coordinate" not in links:
                    if attributes.get("ConstCoordinate") != 0:
                        raise UEAssetError("PANNER_UV_CHANNEL_UNSUPPORTED")
                    required.add("sourceUv0")
                time = input_value("Time") if "Time" in links else ("gameTime", 1)
                if "Time" not in links:
                    required.add("gameTime")
                speed = input_value("Speed") if "Speed" in links else (
                    f"vec2({literal(attributes.get('SpeedX'))[0]},{literal(attributes.get('SpeedY'))[0]})",2)
                if isinstance(speed[0], lwc.LwcValue) or isinstance(time[0], lwc.LwcValue):
                    raise UEAssetError('LWC_PANNER_TIME_SPEED_SEMANTICS_REQUIRED')
                if uv[1] != 2 or speed[1] != 2 or time[1] != 1 or type(attributes.get("bFractionalPart")) is not bool:
                    raise UEAssetError("PANNER_INPUT_CONTRACT")
                offset = f"({speed[0]}*{time[0]})"
                if attributes["bFractionalPart"]:
                    offset = f"fract({offset})"
                result = (lwc.binary('Add', uv[0], offset, 2)
                          if isinstance(uv[0], lwc.LwcValue) else f"({uv[0]}+{offset})"), 2
            elif kind == "Desaturation":
                color = input_value("Input")
                factors = literal(attributes.get("LuminanceFactors"))[0]
                c = f"({color[0]}).xyz" if color[1] == 4 else widen(color,3)
                grey = f"dot({c},({factors}).xyz)"
                if "Fraction" in links:
                    t = input_value("Fraction")
                    result = f"mix({c},vec3({grey}),{widen(t,3)})", 3
                else:
                    result = grey, 1
            elif kind == "If":
                a, b = input_value("A"), input_value("B","ConstB")
                greater, less = input_value("AGreaterThanB"), input_value("ALessThanB")
                if a[1] != 1 or b[1] != 1:
                    raise UEAssetError("IF_VECTOR_COMPARISON_UNSUPPORTED")
                equal = input_value("AEqualsB") if "AEqualsB" in links else None
                width = max(greater[1],less[1],equal[1] if equal else 1)
                compare = f"({a[0]}>={b[0]} ? {widen(greater,width)} : {widen(less,width)})"
                if equal:
                    threshold = literal(attributes.get("EqualsThreshold"))[0]
                    compare = f"(abs({a[0]}-{b[0]})>{threshold} ? {compare} : {widen(equal,width)})"
                result = compare,width
            elif kind in ("Add", "Subtract", "Multiply", "Divide"):
                a, b = input_value("A", "ConstA"), input_value("B", "ConstB")
                width = max(a[1], b[1])
                if kind == "Divide":
                    fragment_divide = ue51 and shader_stage == 'fragment' and varying and 'B' in links
                    uniform_float_divide = ue51 and not varying and not (
                        isinstance(a[0],lwc.LwcValue) or isinstance(b[0],lwc.LwcValue))
                    uniform_reciprocal = (ue51 and varying and 'B' in links
                        and links['B'].get('expression',{}).get('object') in nonconstant_uniform
                        and not isinstance(b[0],lwc.LwcValue))
                    if not fragment_divide and not uniform_float_divide and not uniform_reciprocal:
                        divisor=(constant_scalars.get(b[0]) if 'B' in links else attributes.get('ConstB'))
                        if type(divisor) not in (int,float):
                            raise UEAssetError("DIVIDE_ZERO_SEMANTICS_REQUIRED")
                        if not math.isfinite(divisor) or abs(divisor) < 0.00001:
                            raise UEAssetError("DIVIDE_ZERO_SEMANTICS_REQUIRED")
                    lhs, rhs = widen(a,width), widen(b,width)
                    if uniform_float_divide or uniform_reciprocal:
                        # ShaderValue.cpp GetSafeDivisor932/FOpDiv998:
                        # float preshader signed UE_DELTA clamp, not pixel/LWC.
                        parts=[]
                        for component in range(width):
                            denominator=rhs if width==1 else f'({rhs}).{"xyzw"[component]}'
                            parts.append(f'(abs({denominator})<0.00001 ? ({denominator}<0.0 ? -0.00001 : 0.00001) : {denominator})')
                        rhs=parts[0] if width==1 else f'vec{width}('+','.join(parts)+')'
                    result = (lwc.binary(kind, lhs, rhs, width)
                              if isinstance(lhs, lwc.LwcValue) or isinstance(rhs, lwc.LwcValue)
                              else f"({lhs} * (1.0 / {rhs}))" if uniform_reciprocal
                              else f"({lhs} / {rhs})"), width
                else:
                    op = {"Add": "+", "Subtract": "-", "Multiply": "*"}[kind]
                    lhs, rhs = widen(a,width), widen(b,width)
                    result = (lwc.binary(kind, lhs, rhs, width)
                              if isinstance(lhs, lwc.LwcValue) or isinstance(rhs, lwc.LwcValue)
                              else f"({lhs} {op} {rhs})"), width
            elif kind == "LinearInterpolate":
                a, b, t = input_value("A", "ConstA"), input_value("B", "ConstB"), input_value("Alpha", "ConstAlpha")
                width = max(a[1], b[1], t[1])
                result = f"mix({widen(a,width)},{widen(b,width)},{widen(t,width)})", width
            elif kind in ("Min", "Max"):
                a, b = input_value("A", "ConstA"), input_value("B", "ConstB")
                width = max(a[1], b[1])
                result = f"{kind.lower()}({widen(a,width)},{widen(b,width)})", width
            elif kind in ("Reroute", "Saturate", "OneMinus", "Abs", "Floor", "Ceil", "Frac", "Round", "SquareRoot"):
                if kind=='Reroute' and attributes.get('SolumFunctionInputType')=='FunctionInput_StaticBool':
                    # Compile-time only. Its exact selected branch was
                    # resolved by the planner; never cast it into a float.
                    lowered.append(identity)
                    continue
                a, width = input_value("Input")
                if attributes.get('SolumFunctionInputType') == 'FunctionInput_Texture2D':
                    # FunctionInput::Compile16264 maps this to MCT_Texture2D,
                    # not Float1..4. Preserve the existing sampler token; its
                    # resource class/bytes/sampling still require admission.
                    if not ue51 or width != 0 or not isinstance(a,str) or not re.fullmatch(r'tex[0-9]+',a):
                        raise UEAssetError('FUNCTION_TEXTURE_INPUT_TYPE_MISMATCH')
                    values[identity]=a,0;lowered.append(identity);continue
                if isinstance(a, lwc.LwcValue):
                    if 'SolumFunctionInputType' in attributes:
                        # UE FunctionInput::Compile ValidCast to selected
                        # non-LWC Float1..4, at this explicit boundary only.
                        expected={"FunctionInput_Scalar":1,"FunctionInput_Vector2":2,
                                  "FunctionInput_Vector3":3,"FunctionInput_Vector4":4}.get(attributes['SolumFunctionInputType'])
                        if not ue51 or expected is None or width<expected and width!=1:
                            raise UEAssetError('LWC_FUNCTION_INPUT_CAST_SEMANTICS_REQUIRED')
                        expression=lwc.to_float(a)
                        if width==1 and expected>1:expression=f'vec{expected}({expression})'
                        elif width>expected:expression=f'({expression}).'+ 'xyzw'[:expected]
                        variable='n'+str(index);lines.append(f'    highp {lwc.scalar_type(expected)} {variable} = {expression};')
                        values[identity]=variable,expected;lowered.append(identity);continue
                    if kind == 'Frac':
                        result = f'fract(fract(({a.tile}) * sourceLwcTileSize) + ({a.offset}))', width
                    else:
                        result = a, width
                    variable = 'n' + str(index)
                    if isinstance(result[0], lwc.LwcValue):
                        lines += [f'    highp {lwc.scalar_type(width)} {variable}Tile = {a.tile};',
                                  f'    highp {lwc.scalar_type(width)} {variable}Offset = {a.offset};']
                        values[identity] = lwc.LwcValue(variable+'Tile', variable+'Offset'), width
                    else:
                        lines.append(f'    highp {lwc.scalar_type(width)} {variable} = {result[0]};')
                        values[identity] = variable, width
                    lowered.append(identity)
                    continue
                if kind == "Round" and not (ue50 or ue51):
                    raise UEAssetError("ROUND_SOURCE_VERSION_UNSUPPORTED")
                if kind == 'SquareRoot' and not ue51:
                    raise UEAssetError('SQUARE_ROOT_SOURCE_VERSION_UNSUPPORTED')
                if "SolumFunctionInputType" in attributes:
                    expected = {"FunctionInput_Scalar": 1, "FunctionInput_Vector2": 2,
                                "FunctionInput_Vector3": 3, "FunctionInput_Vector4": 4}.get(
                                    attributes["SolumFunctionInputType"])
                    if not ue51 or expected is None or width == 0:
                        raise UEAssetError("FUNCTION_INPUT_TYPE_REQUIRES_EXPLICIT_CAST")
                    if width == 1 and expected > 1:
                        a = f"vec{expected}({a})"
                    elif width > expected:
                        a = f"({a}).{'xyzw'[:expected]}"
                    elif width < expected:
                        raise UEAssetError("FUNCTION_INPUT_TYPE_REQUIRES_EXPLICIT_CAST")
                    width = expected
                expression = {"Reroute": a, "Saturate": f"clamp({a},0.0,1.0)",
                              "OneMinus": f"(1.0-({a}))", "Abs": f"abs({a})",
                              "Floor": f"floor({a})", "Ceil": f"ceil({a})", "Frac": f"fract({a})",
                              "Round": f"roundEven({a})",
                              # UE5.1.1 MaterialExpressions.cpp10694 /
                              # HLSLMaterialTranslator.cpp7498: raw sqrt(X),
                              # not sqrt(abs(X)) or an invented clamp.
                              "SquareRoot": f"sqrt({a})"}[kind]
                result = expression, width
            elif kind == 'BumpOffset':
                # UE5.1.1 bd14f12b MaterialExpressions.cpp6496-6540.
                # This is the source's linear tangent-view UV offset, NOT
                # invented parallax occlusion or division by view Z.
                if not ue51:
                    raise UEAssetError('BUMP_OFFSET_SOURCE_VERSION_UNSUPPORTED')
                height, hw = input_value('Height')
                ratio, rw = input_value('HeightRatioInput', 'HeightRatio')
                plane, pw = literal(attributes['ReferencePlane'])
                # UE ForceCast Float1 truncates a connected vector to X.
                if hw > 1: height=f'({height}).x'
                if rw > 1: ratio=f'({ratio}).x'
                uv = input_value('Coordinate') if 'Coordinate' in links else ('sourceUv0',2)
                if uv[1] != 2 or hw < 1 or rw < 1 or pw != 1:
                    raise UEAssetError('BUMP_OFFSET_INPUT_WIDTH_UNSUPPORTED')
                if 'Coordinate' not in links:
                    if attributes['ConstCoordinate'] != 0:
                        raise UEAssetError('TEXTURE_UV_CHANNEL_UNSUPPORTED')
                    required.add('sourceUv0')
                required.add('sourceTangentCameraVector')
                result=(f'({uv[0]}+sourceTangentCameraVector.xy*'
                        f'(({height})*({ratio})-({plane})*({ratio})))',2)
            elif kind == 'SphereMask':
                # UE5.1.1 bd14f12b MaterialExpressions.cpp17932-18020:
                # scalar distance uses abs, vectors use length; connected
                # hardness is a fraction but the property is a percentage.
                if not ue51:
                    raise UEAssetError('SPHERE_MASK_SOURCE_VERSION_UNSUPPORTED')
                a, b = input_value('A'), input_value('B')
                width = max(a[1], b[1])
                delta = f'({widen(a,width)}-({widen(b,width)}))'
                distance = f'{"abs" if width == 1 else "length"}({delta})'
                radius, rw = input_value('Radius', 'AttenuationRadius')
                if 'Hardness' in links:
                    hardness, hw = input_value('Hardness')
                else:
                    hardness, hw = literal(attributes['HardnessPercent'])
                    hardness = f'(({hardness})*0.01)'
                if rw != 1 or hw != 1:
                    raise UEAssetError('SPHERE_MASK_SCALAR_INPUT_REQUIRED')
                result = (f'clamp((1.0-({distance}/max(0.00001,{radius})))'
                          f'/max(1.0-({hardness}),0.00001),0.0,1.0)', 1)
            elif kind == 'TwoSidedSign':
                # UE5.1.1 bd14f12b HLSLMaterialTranslator8853;
                # MaterialTemplate3371-3394; VertexFactory.h474 sets primitiveUB.
                # Standard view CullingSign+1 and positive source determinant
                # are EXPLICIT admission requirements, never guessed defaults.
                if shader_stage != 'fragment' or not ue51:
                    raise UEAssetError('TWO_SIDED_SIGN_SOURCE_STAGE_VERSION_UNSUPPORTED')
                if source_face_contract is None:
                    raise UEAssetError('TWO_SIDED_SIGN_PRIMITIVE_VIEW_CONTRACT_REQUIRED')
                if (plan.get('material_contract') or {}).get('two_sided') is not True:
                    raise UEAssetError('TWO_SIDED_SIGN_MATERIAL_SELECTION_REQUIRED')
                required.add('sourceTwoSidedSign')
                result = 'sourceTwoSidedSign', 1
            elif kind == 'VertexNormalWS':
                # UE5.1.1 translator8862 returns TangentToWorld[2], not
                # the normal-mapped PixelNormalWS or the receiver GBuffer.
                if not ue51 or shader_stage!='fragment' or source_face_contract is None:
                    raise UEAssetError('VERTEX_NORMAL_SOURCE_FRAGMENT_FACE_CONTRACT_REQUIRED')
                required.add('sourceVertexNormalWS');result='sourceVertexNormalWS',3
            elif kind in ('Fresnel', 'CameraVectorWS', 'PixelNormalWS'):
                # UE5.1.1 bd14f12b MaterialExpressions.cpp12103/12126;
                # HLSLMaterialTranslator.cpp4961/7438/8880;
                # Common.ush651 and UnrealMathUtility.h131. Fresnel retains
                # ClampedPow compatibility for unnormalized connected normals:
                # NO normalize(normal), NO upper clamp of the dot product.
                if not ue51:
                    raise UEAssetError('PIXEL_VIEW_SOURCE_VERSION_UNSUPPORTED:' + kind)
                if kind == 'PixelNormalWS':
                    required.add('sourcePixelNormalWS')
                    result = 'sourcePixelNormalWS', 3
                else:
                    required.add('sourceCameraVectorWS')
                    if kind == 'CameraVectorWS':
                        result = 'sourceCameraVectorWS', 3
                    else:
                        if 'Normal' in links:
                            normal, normal_width = input_value('Normal')
                        else:
                            required.add('sourcePixelNormalWS')
                            normal, normal_width = 'sourcePixelNormalWS', 3
                        exponent, ew = input_value('ExponentIn', 'Exponent')
                        reflectance, rw = input_value('BaseReflectFractionIn', 'BaseReflectFraction')
                        if normal_width != 3 or ew != 1 or rw != 1:
                            raise UEAssetError('FRESNEL_INPUT_WIDTH_UNSUPPORTED')
                        base = f'max(abs(1.0-max(0.0,dot({normal},sourceCameraVectorWS))),0.0001)'
                        result = f'(pow({base},{exponent})*(1.0-({reflectance}))+({reflectance}))', 1
            elif kind == "AppendVector":
                a, b = input_value("A"), input_value("B")
                width = a[1] + b[1]
                if width > 4:
                    raise UEAssetError("APPEND_WIDTH_EXCEEDED")
                result = f"vec{width}({a[0]},{b[0]})", width
            elif kind == "ComponentMask":
                a, width = input_value("Input")
                components = [i for i, c in enumerate("RGBA") if attributes.get(c)]
                if not components or max(components) >= width:
                    raise UEAssetError("COMPONENT_MASK_INVALID")
                channels = "".join("xyzw"[i] for i in components)
                result = (a if width == 1 else lwc.mask(a, channels)
                          if isinstance(a, lwc.LwcValue) else f"({a})." + channels), len(components)
            elif kind in ("StaticSwitch", "StaticSwitchParameter"):
                if identity not in decisions:
                    raise UEAssetError("STATIC_DECISION_MISSING")
                result = input_value(decisions[identity])
            elif kind in ("StaticBoolParameter","StaticBool"):
                # Static control is consumed by verified decisions; it must never be read as a float.
                lowered.append(identity)
                continue
            else:
                raise UEAssetError("OPERATION_NOT_IMPLEMENTED:" + kind)
            expression, width = result
            if width==0:
                # Static texture selection preserves sampler identity, not a
                # vec0 numeric SSA. TextureSample owns the actual sample.
                if (kind not in ('Reroute','StaticSwitch','StaticSwitchParameter')
                        or not isinstance(expression,str) or not re.fullmatch(r'tex\d+',expression)
                        or int(expression[3:])>=len(resources)):
                    raise UEAssetError('SAMPLER_ALIAS_IDENTITY_INVALID')
                values[identity]=expression,0
                lowered.append(identity)
                continue
            variable = "n" + str(index)
            if isinstance(expression, lwc.LwcValue):
                lines += [f'    highp {lwc.scalar_type(width)} {variable}Tile = {expression.tile};',
                          f'    highp {lwc.scalar_type(width)} {variable}Offset = {expression.offset};']
                values[identity] = lwc.LwcValue(variable+'Tile', variable+'Offset'), width
            else:
                lines.append(f"    {'float' if width == 1 else 'vec'+str(width)} {variable} = {expression};")
                values[identity] = variable, width
                # SSA naming does not turn an original scalar constant into
                # an unknown divisor. Preserve only proven literal/pass-through
                # constants; live uniforms and computed expressions stay unknown.
                if width==1:
                    known=constant_scalars.get(expression)
                    if known is None:
                        try:known=float(expression)
                        except (ValueError,TypeError):known=None
                    if known is None and kind in ('Add','Subtract','Multiply','Divide'):
                        def proven_scalar(value):
                            if value[1]!=1:return None
                            if value[0] in constant_scalars:return constant_scalars[value[0]]
                            try:return float(value[0])
                            except (ValueError,TypeError):return None
                        left,right=proven_scalar(a),proven_scalar(b)
                        if left is not None and right is not None:
                            if kind=='Add':known=left+right
                            elif kind=='Subtract':known=left-right
                            elif kind=='Multiply':known=left*right
                            elif right!=0:known=left/right
                    if known is not None and math.isfinite(known) and abs(known)<=3.402823466e38:
                        constant_scalars[variable]=struct.unpack('f',struct.pack('f',known))[0]
            lowered.append(identity)
        except UEAssetError as exc:
            blockers.append({"object": identity, "class": node["class"], "owner": "ueassettool.material_kernel",
                             "reason_code": str(exc), "input_state": identity,
                             "expected": "verified typed GLSL operation", "actual": "not lowered",
                             "action_taken": "BLOCK_SHADER_PUBLICATION"})

    outputs = {}
    for output in plan.get("outputs", []):
        if not output.get("connected"):
            continue
        try:
            value, width = edge(output)
            outputs[output["slot"]] = (lwc.to_float(value) if isinstance(value, lwc.LwcValue)
                                       else value), width
        except UEAssetError as exc:
            blockers.append({"object": "output:" + output["slot"], "owner": "ueassettool.material_kernel",
                             "reason_code": str(exc), "input_state": output["slot"],
                             "expected": "compiled output", "actual": "dependency blocked",
                             "action_taken": "BLOCK_SHADER_PUBLICATION"})
    if not outputs and not blockers:
        raise UEAssetError("KERNEL_NO_OUTPUTS")
    if live_names-set(live_scalars):
        raise UEAssetError("KERNEL_RUNTIME_SCALAR_NOT_ACTIVE:"+','.join(sorted(live_names-set(live_scalars))))
    identity = (plan if not live_names and not normal_encodings and not address_modes and shader_stage == 'fragment' and target_feature_level is None and source_face_contract is None else
                dict(source_plan=plan, runtime_scalar_parameters=sorted(live_names),
                     normal_texture_encodings=normal_encodings, shader_stage=shader_stage,
                     texture_address_modes=address_modes, target_feature_level=target_feature_level,
                     source_face_contract=source_face_contract))
    if authored_particle_inputs:
        identity=dict(authored_particle_inputs=True,source_identity=identity)
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"schema": "solum.material-kernel/v1", "status": "BLOCKED" if blockers else "LOWERED_HOST_ONLY",
            "shader_stage": shader_stage,
            "source_engine": plan.get('source_engine'),
            "source_instance_loaded_execution": plan.get('source_instance_loaded_execution'),
            "target_feature_level": target_feature_level,
            "source_face_contract": source_face_contract,
            "material_contract": plan.get("material_contract"),
            "input_sha256": digest, "active_ops": len(nodes), "lowered_ops": len(lowered),
            "lowered_nodes": lowered, "blockers": blockers, "required_inputs": sorted(required),
            "resources": resources, "dynamic_inputs": dynamic_inputs,
            "standard_function_adapters": adapters,
            "curve_atlas_rows": atlas_rows,
            "runtime_scalar_parameters": [live_scalars[n] for n in sorted(live_scalars)],
            # Keep downstream requirements even if an independent producer
            # cannot lower. A WorldPosition failure must not hide Normal/WPO
            # consumption gaps until another expensive import iteration.
            "active_output_slots": sorted({row["slot"] for row in plan.get("outputs", [])
                                            if row.get("connected")}),
            "glsl_body": None if blockers else "\n".join(lines),
            "outputs": outputs if not blockers else {}, "physical_executed": False,
            "ready_for_capture": False}


def compile_material_stages(plan, **options):
    """Compile separate source-selected output closures, not WPO in the pixel body.

    Shared resources are remapped once into a single material namespace. Unknown
    vertex producers block publication of the whole material, not just its WPO.
    """
    outputs = plan.get('outputs', [])
    vertex_outputs = [r for r in outputs if r.get('connected') and r['slot'] == 'WorldPositionOffset']
    if not vertex_outputs:
        return compile_kernel(plan, **options)
    if 'shader_stage' in options:
        raise UEAssetError('MATERIAL_STAGE_SELECTION_OWNED_BY_OUTPUT')
    nodes = {n['object']: n for n in plan.get('nodes', [])}
    def closure(selected):
        pending = [r.get('expression', {}).get('object') for r in selected if r.get('connected')]
        visited = set()
        while pending:
            identity = pending.pop()
            if identity in visited or identity not in nodes:
                continue
            visited.add(identity)
            pending += [r.get('expression', {}).get('object')
                        for r in nodes[identity].get('inputs', []) if r.get('connected')]
        return dict(plan, outputs=selected,
                    nodes=[n for n in plan.get('nodes', []) if n['object'] in visited])
    fragment_outputs = [r for r in outputs if r['slot'] != 'WorldPositionOffset']
    kernel = compile_kernel(closure(fragment_outputs), **options)
    vertex = compile_kernel(closure(vertex_outputs), shader_stage='vertex', **options)
    resources = kernel['resources']
    aliases = {}
    for index, resource in enumerate(vertex['resources']):
        key = {k: v for k, v in resource.items() if k != 'parameter'}
        match = next((i for i, r in enumerate(resources)
                      if {k: v for k, v in r.items() if k != 'parameter'} == key), None)
        if match is None:
            match = len(resources)
            resources.append(dict(key, parameter='tex' + str(match)))
        aliases[str(index)] = str(match)
    if len(resources) > 8:
        raise UEAssetError('MATERIAL_STAGE_SHARED_TEXTURE_BUDGET')
    if vertex.get('glsl_body'):
        vertex['glsl_body'] = re.sub(r'materialParams_tex(\d+)\b',
            lambda match: 'materialParams_tex' + aliases[match[1]], vertex['glsl_body'])
    kernel['vertex_kernel'] = vertex
    kernel['required_inputs'] = sorted(set(kernel['required_inputs']) | set(vertex['required_inputs']))
    kernel['active_output_slots'] = sorted(set(kernel['active_output_slots']) | {'WorldPositionOffset'})
    if vertex['status'] != 'LOWERED_HOST_ONLY':
        kernel['status'] = 'BLOCKED'
        kernel['blockers'] += [dict(r, shader_stage='vertex') for r in vertex['blockers']]
        kernel['glsl_body'] = None
    kernel['input_sha256'] = hashlib.sha256((kernel['input_sha256'] + '\0'
                                             + vertex['input_sha256']).encode()).hexdigest()
    return kernel


FILAMENT_BOUND_INPUTS = frozenset({
    "meshColor", "particleColor", "sourceUv0", "gameTime", "realTime",
    "validatedSamplers", "validatedCurveAtlasRows", "dynamic0",
    "particleSubUv0", "particleSubUv1", "particleSubUvBlend",
    "sourcePixelNormalWS", "sourceCameraVectorWS", "sourceTangentCameraVector", "sourceVertexNormalWS",
})

FILAMENT_SCENE_DEPTH_INPUTS = frozenset({
    "linearSceneDepthCm", "linearFragmentDepthCm", "ueMobileDepthClamp",
})

FILAMENT_LIT_SCALAR_OUTPUTS = frozenset({"Roughness", "Metallic", "Specular", "AmbientOcclusion"})
SOURCE_WORLD_LWC_CONTRACT = 'ue5.1.absolute-world-lwc-from-filament-user-frame/v1'
SOURCE_WORLD_LWC_INPUTS = frozenset({'sourceAbsoluteWorldTile', 'sourceAbsoluteWorldOffset',
                                    'sourceLwcTileSize'})
SOURCE_CURRENT_INSTANCE_CONTRACT = 'ue5.1.recorded-current-instance-material/v1'
SOURCE_CURRENT_INSTANCE_INPUTS = frozenset({
    'sourceAbsoluteWorldNoOffsetsTile', 'sourceAbsoluteWorldNoOffsetsOffset',
    'sourceCameraWorldTile', 'sourceCameraWorldOffset',
    'sourceParticleWorldTile', 'sourceParticleWorldOffset', 'sourceWorldToInstance',
    'sourceInstanceLocalPositionCm', 'sourceInstanceBoundsMinCm', 'sourceInstanceBoundsMaxCm',
    'sourceViewportUV', 'sourcePixelPosition', 'sourceTemporalSampleIndex'})


def _scene_depth_contract_valid(contract):
    return (isinstance(contract, dict)
            and contract.get("source") in (
                "FULL_RES_CURRENT_STRUCTURE", "FULL_RES_CURRENT_OPAQUE_COLOR_COPY")
            and type(contract.get("ue_mobile_depth_clamp")) is bool)


def filament_mobile_decal_source(kernel, *, render_contract):
    """Explicit UE5.1.1 non-Strata mobile-forward consumer, NOT DBuffer parity.

    Uses the accepted full-resolution opaque-depth copy. The native caller must
    enable that hook, bind current world-to-unit-decal rows (world in metres),
    source screen/lifetime fade and pre-exposure, and rasterize one exit face of
    the volume. No plane certificate, surface UV or particle state substitution.
    Source authority: pinned DeferredDecal.usf MainPS and DecalCommon.ush MOBILE.
    This offline adapter does not certify current scene registration/execution.
    """
    if (not isinstance(render_contract, dict)
            or render_contract.get('source_engine') != '5.1.1'
            or render_contract.get('stage') != 'MOBILE_NON_STRATA'
            or render_contract.get('depth_source') != 'FULL_RES_CURRENT_OPAQUE_COLOR_COPY'):
        raise UEAssetError('DECAL_CURRENT_RENDER_CONTRACT_REQUIRED')
    contract=kernel.get('material_contract') or {}
    if contract.get('domain') != 'MD_DeferredDecal' or contract.get('blend') != 'transparent':
        raise UEAssetError('DECAL_DOMAIN_OR_BLEND_UNSUPPORTED')
    if kernel.get('status') != 'LOWERED_HOST_ONLY' or not kernel.get('glsl_body'):
        raise UEAssetError('DECAL_KERNEL_NOT_LOWERED')
    allowed_inputs={'sourceUv0','decalLifetimeOpacity','validatedSamplers'}
    unknown=set(kernel.get('required_inputs',[]))-allowed_inputs
    if unknown or kernel.get('curve_atlas_rows'):
        raise UEAssetError('DECAL_INPUT_CONSUMPTION_UNSUPPORTED:'+','.join(sorted(unknown)))
    outputs=kernel.get('outputs') or {}
    if (set(outputs)-{'BaseColor','EmissiveColor','Opacity','Roughness','Metallic','Specular'}
            or set(kernel.get('active_output_slots',[]))-set(outputs)
            or not {'BaseColor','EmissiveColor'} & set(outputs)):
        raise UEAssetError('DECAL_OUTPUT_CONSUMPTION_UNSUPPORTED')
    # Roughness/Metallic/Specular are not consumed by UE's MOBILE branch;
    # admitting that explicitly is not a substitute for a desktop GBuffer.
    opacity,width=outputs.get('Opacity',('1.0',1))
    if width not in (1,2,3,4):
        raise UEAssetError('DECAL_OPACITY_WIDTH_UNSUPPORTED')
    if width != 1:
        # UE5.1.1 GetSharedInputsMaterialCode emits float Opacity then assigns
        # the translated expression; HLSL truncates a numeric vector to x.
        # Independently characterized with the existing HLSL->SPIR-V compiler.
        # This is final property storage, NOT an alteration of source nodes.
        opacity='('+opacity+').x'
    def color(slot):
        expression,size=outputs.get(slot,('vec3(0.0)',3))
        if size not in (1,3):raise UEAssetError('DECAL_COLOR_WIDTH_UNSUPPORTED:'+slot)
        return 'vec3('+expression+')' if size==1 else expression
    base=color('BaseColor');emissive=color('EmissiveColor')
    projection=render_contract.get('projection_inputs','MATERIAL_ROWS')
    if projection not in ('MATERIAL_ROWS','CURRENT_RENDERABLE_TRANSFORM','CURRENT_SOURCE_COMPONENT_VOLUME'):
        raise UEAssetError('DECAL_PROJECTION_INPUT_CONTRACT_UNSUPPORTED')
    per_renderable=projection!='MATERIAL_ROWS'
    source_volume=projection=='CURRENT_SOURCE_COMPONENT_VOLUME'
    parameters=[] if per_renderable else [
        '{ type : float4, name : decalFromWorld0 }',
        '{ type : float4, name : decalFromWorld1 }',
        '{ type : float4, name : decalFromWorld2 }']
    parameters += [
        '{ type : float, name : decalScreenFade }',
        '{ type : float, name : decalLifetimeOpacity }',
        '{ type : float, name : sceneColorPreExposure }']
    parameters += ['{ type : sampler2d, name : '+row['parameter']+' }'
                   for row in kernel.get('resources',[])]
    parameters += ['{ type : float, name : '+row['uniform']+' }'
                   for row in kernel.get('runtime_scalar_parameters',[])]
    variables='    variables : [decalRow0, decalRow1, decalRow2],\n' if per_renderable else ''
    if source_volume: variables+='    requires : [custom0],\n'
    vertex='''vertex {
    void materialVertex(inout MaterialVertexInputs material) {
        // Native per-renderable transform, including Filament's current world
        // origin. Never write component projection into a shared source MID.
        highp mat4 rows = transpose(inverse(getWorldFromModelMatrix()));
'''+('''        // Geometry owner supplies constant positive local half extents in
        // metres. Undo source C basis and size; never change component TRS.
        highp vec3 extent = getCustom0().xyz;
        material.decalRow0 = -rows[2] / extent.z;
        material.decalRow1 = rows[0] / extent.x;
        material.decalRow2 = rows[1] / extent.y;
''' if source_volume else '''        material.decalRow0 = rows[0];
        material.decalRow1 = rows[1];
        material.decalRow2 = rows[2];
''')+'''
    }
}
''' if per_renderable else ''
    world_expression=('vec4(worldHom.xyz / worldHom.w, 1.0)' if per_renderable else
        'getUserWorldFromWorldMatrix() * vec4(worldHom.xyz / worldHom.w, 1.0)')
    rows=('variable_decalRow' if per_renderable else 'materialParams.decalFromWorld')
    return '''material {
    name : SolumImportedMobileProjectedDecal,
    parameters : ['''+', '.join(parameters)+'''],
'''+variables+'''    shadingModel : unlit,
    blending : transparent,
    depthWrite : false,
    depthCulling : false,
    culling : front
}
'''+vertex+'''fragment {
    void material(inout MaterialInputs material) {
        prepareMaterial(material);
#if !defined(VARIANT_DEPTH)
        highp vec2 screenUv = getNormalizedPhysicalViewportCoord().xy;
        highp float rawDepth = textureLod(sampler0_structure, uvToRenderTargetUV(screenUv), 0.0).r;
        if (rawDepth <= 0.0) { discard; }
        highp vec4 worldHom = getWorldFromClipMatrix() * vec4(screenUv * 2.0 - 1.0, rawDepth, 1.0);
        if (abs(worldHom.w) < 1e-8) { discard; }
        highp vec4 world = '''+world_expression+''';
        highp vec3 decalLocal = vec3(dot('''+rows+'''0, world),
            dot('''+rows+'''1, world), dot('''+rows+'''2, world));
        if (any(greaterThan(abs(decalLocal), vec3(1.0)))) { discard; }
        highp vec2 sourceUv0 = decalLocal.zy * 0.5 + 0.5;
        highp float decalLifetimeOpacity = materialParams.decalLifetimeOpacity;
'''+kernel['glsl_body']+'''
        highp float spatialFade = clamp(4.0 - 4.0 * abs(decalLocal.x), 0.0, 1.0);
        highp float alpha = clamp('''+opacity+''', 0.0, 1.0) * spatialFade * materialParams.decalScreenFade;
        // Filament transparent blending consumes premultiplied RGB.
        material.baseColor = vec4(('''+base+' + '+emissive+''') * materialParams.sceneColorPreExposure * alpha, alpha);
#else
        // No scene-depth feedback in depth/shadow variants. Native decal
        // consumers must not cast shadows or enter the opaque depth pass.
        material.baseColor = vec4(0.0);
#endif
    }
}
'''


SOURCE_INDEXED_MATERIAL_STREAM = "SOLUM_INDEXED39_BANKS0123_RANDOM_MASK_V1"


def _source_material_varyings_fit(required):
    count=sum(f'dynamic{bank}' in required for bank in range(4)) \
          +int('meshColor' in required)+int('particleSubUvBlend' in required) \
          +int('sourceInstanceLocalPositionCm' in required)
    return count <= (4 if 'particleColor' in required else 5)


def _filament_normal_error(kernel):
    normal = (kernel.get('outputs') or {}).get('Normal')
    if normal is None:
        return None
    if type((kernel.get('material_contract') or {}).get('bTangentSpaceNormal')) is not bool:
        return 'FILAMENT_NORMAL_SOURCE_BASIS_UNVERIFIED'
    if len(normal) != 2 or normal[1] != 3:
        return 'FILAMENT_NORMAL_WIDTH_UNSUPPORTED'
    return None


def _filament_pixel_view_error(kernel):
    # A material-normal output must execute BEFORE PixelNormalWS consumers.
    # The existing single SSA body cannot yet split this dependency boundary.
    # Never substitute geometric normal for an authored normal-map output.
    if ('sourcePixelNormalWS' in kernel.get('required_inputs', [])
            and 'Normal' in set(kernel.get('outputs') or {}) | set(kernel.get('active_output_slots', []))):
        return 'FILAMENT_PIXEL_NORMAL_OUTPUT_ORDER_UNSUPPORTED'
    return None


def _filament_vertex_error(kernel, source_world_contract=None):
    vertex = kernel.get('vertex_kernel')
    if vertex is None:
        return None
    if (vertex.get('status') != 'LOWERED_HOST_ONLY' or vertex.get('shader_stage') != 'vertex'
            or not vertex.get('glsl_body')):
        return 'FILAMENT_WPO_VERTEX_KERNEL_NOT_LOWERED'
    outputs = vertex.get('outputs') or {}
    if set(outputs) != {'WorldPositionOffset'} or outputs['WorldPositionOffset'][1] != 3:
        return 'FILAMENT_WPO_VERTEX_OUTPUT_INVALID'
    supported = {'meshColor', 'particleColor', 'sourceUv0', 'gameTime', 'realTime',
                 'validatedSamplers', 'dynamic0', 'dynamic1', 'dynamic2', 'dynamic3',
                 'materialRandom'}
    if source_world_contract == SOURCE_WORLD_LWC_CONTRACT:
        supported |= SOURCE_WORLD_LWC_INPUTS
    unknown = sorted(set(vertex.get('required_inputs', [])) - supported)
    if unknown:
        return 'FILAMENT_WPO_VERTEX_INPUT_UNSUPPORTED:' + ','.join(unknown)
    return None


def filament_adaptation_blockers(kernel, *, scene_depth_contract=None, material_stream_contract=None,
                                 source_world_contract=None):
    """Report independent obligations together, before trying first-error shader generation.

    This is a conservative output adapter audit, not a claim that compilation or
    resource/runtime binding succeeded. Lit BaseColor remains current-lit; it is
    never silently treated as emissive.
    """
    lowered = kernel.get("status") == "LOWERED_HOST_ONLY" and bool(kernel.get("glsl_body"))
    if not lowered:
        reasons = [row.get("reason_code") for row in kernel.get("blockers", [])
                   if row.get("reason_code") and not row["reason_code"].startswith("DEPENDENCY_NOT_LOWERED")]
        blocked_reasons = ["MATERIAL_KERNEL_NOT_LOWERED"] + list(dict.fromkeys(reasons))
    else:
        blocked_reasons = []
    required = set(kernel.get("required_inputs", []))
    output_slots = set(kernel.get("outputs") or {}) | set(kernel.get("active_output_slots", []))
    contract = kernel.get("material_contract")
    blockers = blocked_reasons
    if contract and contract.get("domain", "MD_Surface") != "MD_Surface":
        blockers.append("CURRENT_DEFERRED_DECAL_EXECUTOR_REQUIRED"
                        if contract["domain"] == "MD_DeferredDecal" else
                        "FILAMENT_MATERIAL_DOMAIN_UNSUPPORTED:" + str(contract["domain"]))
    if contract is None:
        blockers.append("FILAMENT_MATERIAL_CONTRACT_UNVERIFIED")
    elif contract.get("blend") not in ("masked", "transparent", "add", "opaque") or contract.get("shading") not in ("unlit", "lit"):
        blockers.append("FILAMENT_MATERIAL_CONTRACT_UNSUPPORTED")
    if contract is not None and type(contract.get("two_sided")) is not bool:
        blockers.append("FILAMENT_CULLING_CONTRACT_UNVERIFIED")
    if contract is not None and contract.get("blend") == "masked" and (
            type(contract.get("mask_threshold")) not in (int, float)
            or not 0.0 < contract["mask_threshold"] < 1.0):
        blockers.append("FILAMENT_MASK_THRESHOLD_UNVERIFIED")
    bound_inputs = FILAMENT_BOUND_INPUTS
    if source_world_contract == SOURCE_WORLD_LWC_CONTRACT:
        bound_inputs = bound_inputs | SOURCE_WORLD_LWC_INPUTS
    elif source_world_contract is not None:
        blockers.append('FILAMENT_SOURCE_WORLD_CONTRACT_UNSUPPORTED')
    if material_stream_contract == SOURCE_INDEXED_MATERIAL_STREAM:
        bound_inputs = bound_inputs | {"dynamic1", "dynamic2", "dynamic3", "materialRandom"}
        # Filament 1.71.4 MaterialBuilder: five user vec4 varyings, only four
        # with COLOR. Native custom vertex attributes are a separate budget.
        if not _source_material_varyings_fit(required):
            blockers.append('FILAMENT_SOURCE_MATERIAL_VARYING_BUDGET_EXCEEDED')
    elif material_stream_contract is not None:
        blockers.append("FILAMENT_MATERIAL_STREAM_CONTRACT_UNSUPPORTED")
    if _scene_depth_contract_valid(scene_depth_contract):
        bound_inputs = bound_inputs | FILAMENT_SCENE_DEPTH_INPUTS
    missing_inputs = sorted(required - bound_inputs)
    if kernel.get('source_face_contract') == 'ue5.1.standard-view-positive-primitive-frontface/v1':
        missing_inputs = [i for i in missing_inputs if i != 'sourceTwoSidedSign']
    pixel_view_error = _filament_pixel_view_error(kernel)
    if pixel_view_error:
        blockers.append(pixel_view_error)
    if missing_inputs:
        blockers.append("FILAMENT_INPUT_BINDING_UNSUPPORTED:" + ",".join(missing_inputs))
    if "BaseColor" in output_slots and not (contract and contract.get("shading") == "lit"):
        blockers.append("FILAMENT_LIT_BASE_COLOR_OUTPUT_UNSUPPORTED")
    allowed = {"EmissiveColor", "Opacity", "OpacityMask", "BaseColor"}
    if kernel.get('vertex_kernel') is not None:
        error = _filament_vertex_error(kernel, source_world_contract)
        if error:
            blockers.append(error)
        else:
            allowed.add('WorldPositionOffset')
    if contract and contract.get("shading") == "lit":
        allowed |= FILAMENT_LIT_SCALAR_OUTPUTS
        if 'Normal' in (kernel.get('outputs') or {}):
            allowed.add('Normal')
            normal_error = _filament_normal_error(kernel)
            if normal_error:
                blockers.append(normal_error)
        for slot in sorted(FILAMENT_LIT_SCALAR_OUTPUTS):
            value = (kernel.get("outputs") or {}).get(slot)
            if value is not None and value[1] != 1:
                blockers.append("FILAMENT_LIT_SCALAR_WIDTH_UNSUPPORTED:" + slot)
    unknown_outputs = sorted(output_slots - allowed)
    if unknown_outputs and unknown_outputs != ["BaseColor"]:
        blockers.append("FILAMENT_OUTPUT_CONSUMPTION_UNSUPPORTED:" + ",".join(unknown_outputs))
    if "EmissiveColor" not in output_slots and "BaseColor" not in output_slots:
        blockers.append("FILAMENT_VISIBLE_COLOR_OUTPUT_MISSING")
    if contract and contract.get("blend") == "masked" and "OpacityMask" not in output_slots:
        blockers.append("FILAMENT_MASK_OUTPUT_MISSING")
    if ("particleSubUv1" in required or "particleSubUvBlend" in required) and "particleSubUv0" not in required:
        blockers.append("FILAMENT_SUBUV_FIRST_FRAME_REQUIRED")
    return blockers


def filament_source(kernel, *, blend, mask_threshold=None, two_sided=None, shading="unlit",
                    scene_depth_contract=None, material_stream_contract=None, source_world_contract=None,
                    source_current_instance_contract=None,
                    authored_color_contract=None,
                    _source_distortion_pass=False, _source_distortion_color_pass=False):
    """Bounded current-lit/unlit output adapter; no physical parity claim."""
    contract = kernel.get("material_contract") or {}
    authored_shading={'solum.unlit-exposure-relative/v1':'unlit',
                      'solum.lit-linear-emission-relative/v1':'lit',
                      'solum.lit-linear-emission-independent/v1':'lit'}
    if authored_color_contract is not None and (
            authored_shading.get(authored_color_contract)!=shading
            or kernel.get('origin') != 'SOLUM_AUTHORED'
            or _source_distortion_pass or _source_distortion_color_pass):
        raise UEAssetError('FILAMENT_AUTHORED_COLOR_CONTRACT_INVALID')
    if contract.get("domain", "MD_Surface") != "MD_Surface":
        raise UEAssetError("CURRENT_DEFERRED_DECAL_EXECUTOR_REQUIRED"
                           if contract["domain"] == "MD_DeferredDecal" else
                           "FILAMENT_MATERIAL_DOMAIN_UNSUPPORTED:" + str(contract["domain"]))
    if kernel.get("status") != "LOWERED_HOST_ONLY" or not kernel.get("glsl_body"):
        raise UEAssetError("FILAMENT_KERNEL_NOT_LOWERED")
    pixel_view_error = _filament_pixel_view_error(kernel)
    if pixel_view_error:
        raise UEAssetError(pixel_view_error)
    vertex_error = _filament_vertex_error(kernel, source_world_contract)
    if vertex_error:
        raise UEAssetError(vertex_error)
    if blend not in ("add", "transparent", "opaque", "masked"):
        raise UEAssetError("FILAMENT_BLEND_UNSUPPORTED")
    if shading not in ("unlit", "lit"):
        raise UEAssetError("FILAMENT_SHADING_UNSUPPORTED")
    if _source_distortion_color_pass and (_source_distortion_pass or shading != 'unlit'
            or blend not in ('transparent','add') or type(contract.get('bDisableDepthTest')) is not bool):
        raise UEAssetError('SOURCE_DISTORTION_COLOR_PASS_CONTRACT_INVALID')
    if blend == "masked":
        if (type(mask_threshold) not in (float, int) or not 0.0 < mask_threshold < 1.0):
            raise UEAssetError("FILAMENT_MASK_THRESHOLD_UNVERIFIED")
    elif mask_threshold is not None:
        raise UEAssetError("FILAMENT_MASK_THRESHOLD_UNEXPECTED")
    if two_sided is not None and type(two_sided) is not bool:
        raise UEAssetError("FILAMENT_CULLING_CONTRACT_INVALID")
    required = set(kernel.get("required_inputs", []))
    bound_inputs = FILAMENT_BOUND_INPUTS
    if authored_color_contract is not None:
        bound_inputs = bound_inputs | {'solumParticleAgeSeconds','solumParticleNormalizedAge'}
    if source_world_contract == SOURCE_WORLD_LWC_CONTRACT:
        bound_inputs = bound_inputs | SOURCE_WORLD_LWC_INPUTS
    elif source_world_contract is not None:
        raise UEAssetError('FILAMENT_SOURCE_WORLD_CONTRACT_UNSUPPORTED')
    source_stream = material_stream_contract == SOURCE_INDEXED_MATERIAL_STREAM
    if material_stream_contract is not None and not source_stream:
        raise UEAssetError("FILAMENT_MATERIAL_STREAM_CONTRACT_UNSUPPORTED")
    if source_stream:
        bound_inputs = bound_inputs | {"dynamic1", "dynamic2", "dynamic3", "materialRandom"}
        if not _source_material_varyings_fit(required):
            raise UEAssetError('FILAMENT_SOURCE_MATERIAL_VARYING_BUDGET_EXCEEDED')
    if source_current_instance_contract is not None:
        if (source_current_instance_contract != SOURCE_CURRENT_INSTANCE_CONTRACT
                or not source_stream or source_world_contract != SOURCE_WORLD_LWC_CONTRACT
                or kernel.get('vertex_kernel') is not None or 'WorldPositionOffset' in kernel.get('outputs', {})):
            raise UEAssetError('FILAMENT_CURRENT_INSTANCE_CONTRACT_UNSUPPORTED')
        bound_inputs = bound_inputs | SOURCE_CURRENT_INSTANCE_INPUTS
    if _scene_depth_contract_valid(scene_depth_contract):
        bound_inputs = bound_inputs | FILAMENT_SCENE_DEPTH_INPUTS
    unsupported = sorted(required - bound_inputs)
    if kernel.get('source_face_contract') == 'ue5.1.standard-view-positive-primitive-frontface/v1':
        unsupported = [i for i in unsupported if i != 'sourceTwoSidedSign']
    if unsupported:
        raise UEAssetError("FILAMENT_INPUT_BINDING_UNSUPPORTED:" + ",".join(unsupported))
    if ("particleSubUv1" in required or "particleSubUvBlend" in required) and "particleSubUv0" not in required:
        raise UEAssetError("FILAMENT_SUBUV_FIRST_FRAME_REQUIRED")
    outputs = kernel["outputs"]
    if _source_distortion_pass:
        engine=kernel.get('source_engine') or ''
        if engine != '5.1.1' and not engine.startswith('5.1.1-23901901'):
            raise UEAssetError('SOURCE_DISTORTION_VERSION_PROFILE_UNVERIFIED')
        if (shading != 'unlit' or blend != 'opaque' or contract.get('blend') not in ('transparent','add')
                or not _scene_depth_contract_valid(scene_depth_contract)):
            raise UEAssetError('SOURCE_DISTORTION_PASS_CONTRACT_INVALID')
        if contract.get('RefractionMode') not in ('RM_IndexOfRefraction', 'RM_PixelNormalOffset'):
            raise UEAssetError('SOURCE_DISTORTION_MODE_UNVERIFIED')
        if type(contract.get('bTangentSpaceNormal')) is not bool or type(contract.get('RefractionDepthBias')) not in (int,float):
            raise UEAssetError('SOURCE_DISTORTION_NORMAL_BIAS_UNVERIFIED')
        if type(contract.get('bDisableDepthTest')) is not bool:
            raise UEAssetError('SOURCE_DISTORTION_DEPTH_POLICY_UNVERIFIED')
        if 'Refraction' not in outputs or outputs['Refraction'][1] != 1:
            raise UEAssetError('SOURCE_DISTORTION_IOR_WIDTH_UNSUPPORTED')
        if 'Normal' in outputs and outputs['Normal'][1] != 3:
            raise UEAssetError('SOURCE_DISTORTION_NORMAL_WIDTH_UNSUPPORTED')
        if contract['RefractionMode'] == 'RM_PixelNormalOffset' and not contract['bTangentSpaceNormal']:
            raise UEAssetError('SOURCE_DISTORTION_PIXEL_NORMAL_REQUIRES_TANGENT_SPACE')
    color_output = "BaseColor" if shading == "lit" else "EmissiveColor"
    allowed_outputs = {color_output, "Opacity", "OpacityMask"} if blend == "masked" else {color_output, "Opacity"}
    engine=kernel.get('source_engine') or ''
    if ((engine=='5.1.1' or engine.startswith('5.1.1-23901901'))
            and contract.get('blend') in ('transparent','add') and not _source_distortion_pass):
        # MaterialTemplate3195/3222: OpacityMask clipping is MASKED-only;
        # nonmasked source connections are not a missing output consumer.
        # Retain the graph but do not silently use its mask as opacity.
        allowed_outputs.add('OpacityMask')
    if _source_distortion_pass:
        allowed_outputs |= {'Normal', 'Refraction'}
        allowed_outputs.add('OpacityMask')
    if shading == "lit":
        allowed_outputs.add("EmissiveColor")
        allowed_outputs |= FILAMENT_LIT_SCALAR_OUTPUTS
        allowed_outputs.add('Normal')
        normal_error = _filament_normal_error(kernel)
        if normal_error:
            raise UEAssetError(normal_error)
    if set(outputs) - allowed_outputs or not ({color_output, "EmissiveColor"} & set(outputs)) or (blend == "masked" and "OpacityMask" not in outputs):
        raise UEAssetError("FILAMENT_OUTPUT_CONSUMPTION_UNSUPPORTED")
    # UE 5.1.1 MaterialShared.cpp InitializeAttributeMap: unconnected
    # BaseColor=(0,0,0), Roughness=.5, Metallic=0, Specular=.5. An emissive
    # connection does NOT turn a default-lit source material into unlit.
    color, width = outputs.get(color_output, ("vec3(0.0)", 3))
    if width not in (1, 3):
        raise UEAssetError("FILAMENT_COLOR_WIDTH_UNSUPPORTED")
    if width == 1:
        color = f"vec3({color})"
    lit_outputs = ""
    if shading == "lit":
        emissive, emissive_width = outputs.get("EmissiveColor", ("vec3(0.0)", 3))
        if emissive_width not in (1, 3):
            raise UEAssetError("FILAMENT_COLOR_WIDTH_UNSUPPORTED")
        if emissive_width == 1:
            emissive = f"vec3({emissive})"
        scalars = {}
        for slot, default in (("Roughness", "0.5"), ("Metallic", "0.0"), ("Specular", "0.5")):
            expression, size = outputs.get(slot, (default, 1))
            if size != 1:
                raise UEAssetError("FILAMENT_LIT_SCALAR_WIDTH_UNSUPPORTED:" + slot)
            scalars[slot] = expression
        # UE 5.1 ShadingCommon.ush: dielectric F0 = 0.08 * Specular.
        # Filament surface_material.fs: F0 = 0.16 * reflectance^2.
        # Match the physical F0, not the similarly named input value. This
        # does not assert equality of the engines' complete lighting models.
        roughness = ("0.5" if "Roughness" not in outputs else
                     f"clamp({scalars['Roughness']}, 0.0, 1.0)")
        metallic = ("0.0" if "Metallic" not in outputs else
                    f"clamp({scalars['Metallic']}, 0.0, 1.0)")
        reflectance = ("0.5" if "Specular" not in outputs else
                       f"sqrt(0.5 * clamp({scalars['Specular']}, 0.0, 1.0))")
        # Explicit authored option only:scene lighting/base color stay physical.
        # Legacy authored materials and imported UE materials keep w=1 exactly.
        emission_exposure = '0.0' if authored_color_contract=='solum.lit-linear-emission-independent/v1' else '1.0'
        lit_outputs = (f"material.emissive = vec4({emissive}, {emission_exposure});\n"
                       f"material.roughness = {roughness};\nmaterial.metallic = {metallic};\n"
                       f"material.reflectance = {reflectance};")
        if 'AmbientOcclusion' in outputs:
            ao,ao_width=outputs['AmbientOcclusion']
            if ao_width!=1:raise UEAssetError('FILAMENT_LIT_SCALAR_WIDTH_UNSUPPORTED:AmbientOcclusion')
            # UE5.1 MaterialTemplate.ush GetMaterialAmbientOcclusion saturate;
            # Filament MaterialInputs owns the same scalar intrinsic input.
            lit_outputs += f'\nmaterial.ambientOcclusion = clamp({ao},0.0,1.0);'
    # UE masked material uses OpacityMask for coverage; Opacity is not its coverage output.
    opacity = outputs["OpacityMask"] if blend == "masked" else outputs.get("Opacity", ("1.0", 1))
    if opacity[1] != 1:
        if kernel.get('source_engine','').startswith('5.1.') and opacity[1] in (2,3,4):
            # Source shared pixel property is float Opacity/OpacityMask. The
            # HLSL assignment truncates vectors to x at this property boundary,
            # NOT inside the source graph (same proven mobile-decal boundary).
            opacity=('('+opacity[0]+').x',1)
        else:raise UEAssetError("FILAMENT_OPACITY_WIDTH_UNSUPPORTED")
    if shading == 'lit' and blend == 'transparent':
        # UE translucent SRC_ALPHA scales the complete lit output. Filament
        # transparent expects premultiplied diffuse but keeps specular alive;
        # fade unpremultiplies the input, then attenuates ALL lighting once.
        # surface_shading_lit.fs:getCommonPixelParams/evaluateLights is the
        # backend authority. Emissive already receives alpha there; do not
        # multiply emissive here a second time.
        alpha = f'clamp({opacity[0]}, 0.0, 1.0)'
        color = f'({color}) * ({alpha})'
        opacity = (alpha, 1)
    if shading == 'unlit' and blend in ('transparent', 'add'):
        # UE5.1.1 BasePassRendering.cpp SetTranslucentRenderState:
        # translucent SRC_ALPHA/INV_SRC_ALPHA; additive ONE/ONE with Color
        # already weighted by Opacity in BasePassPixelShader.usf:1888.
        # Filament MaterialDefinition.cpp uses ONE as source for BOTH modes,
        # and unlit evaluateMaterial/fixupAlpha does not premultiply baseColor.
        # GetMaterialOpacity in UE clamps its raw graph output to [0,1].
        alpha = f'clamp({opacity[0]}, 0.0, 1.0)'
        color = f'({color}) * ({alpha})'
        # Additive UE does not change scene opacity; matching its RGB weight
        # must not increment the Filament framebuffer alpha channel.
        opacity = ('0.0' if blend == 'add' else alpha), 1
    if shading == 'unlit' and not _source_distortion_pass and authored_color_contract is None:
        # UE5.1 BasePassPixelShader.usf applies ViewPreExposure to the complete
        # color output, including UNLIT. Filament exposes lit emissive but its
        # unlit baseColor bypasses exposure. Apply the SAME current-view factor
        # here; never fit an emitter-specific gain. Alpha was premultiplied
        # above exactly once and is not exposed. Absolute UE capture exposure
        # is a separate view-input/parity obligation, not inferred here.
        color = f'({color}) * getExposure()'
    parameters = []
    uses_world_lwc = bool(required & SOURCE_WORLD_LWC_INPUTS)
    if uses_world_lwc:
        if source_world_contract != SOURCE_WORLD_LWC_CONTRACT or 'sourceLwcTileSize' not in required:
            raise UEAssetError('FILAMENT_SOURCE_WORLD_CONTRACT_INCOMPLETE')
        # These uniforms must be initialized from the CURRENT source/world
        # frame before submission; zero is never an implicit world origin.
        parameters += ['{ type : float3, name : sourceWorldOriginTile }',
                       '{ type : float3, name : sourceWorldOriginOffsetCm }']
    for scalar in kernel.get("runtime_scalar_parameters",[]):
        parameters.append("{ type : float, name : "+scalar["uniform"]+" }")
    declarations = []
    if 'sourceTwoSidedSign' in required:
        declarations.append('highp float sourceTwoSidedSign = gl_FrontFacing ? 1.0 : -1.0;')
    if 'sourceTangentCameraVector' in required:
        declarations.append('highp vec3 sourceTangentCameraVector = transpose(getWorldTangentFrame()) * getWorldViewVector();')
    if uses_world_lwc:
        declarations += ['const highp float sourceLwcTileSize = 2097152.0;',
            'highp vec3 sourceAbsoluteWorldTile = materialParams.sourceWorldOriginTile;',
            'highp vec3 solumUserWorld = getUserWorldPosition();',
            'highp vec3 sourceAbsoluteWorldOffset = materialParams.sourceWorldOriginOffsetCm'
            ' + vec3(-solumUserWorld.z, solumUserWorld.x, solumUserWorld.y) * 100.0;']
    if 'sourceCameraVectorWS' in required:
        # Both engines use normalized surface-to-eye vectors, including the
        # constant backward view direction for orthographic cameras. Rotate
        # the existing current Filament vector back to the UE basis (X,Y,Z).
        declarations += ['highp vec3 solumCameraVector = getWorldViewVector();',
            'highp vec3 sourceCameraVectorWS = vec3(-solumCameraVector.z, solumCameraVector.x, solumCameraVector.y);']
    if 'sourcePixelNormalWS' in required:
        declarations += ['highp vec3 solumPixelNormal = getWorldGeometricNormalVector();',
            'highp vec3 sourcePixelNormalWS = vec3(-solumPixelNormal.z, solumPixelNormal.x, solumPixelNormal.y);']
    if 'sourceVertexNormalWS' in required:
        if kernel.get('source_face_contract')!='ue5.1.standard-view-positive-primitive-frontface/v1':
            raise UEAssetError('VERTEX_NORMAL_SOURCE_FRAGMENT_FACE_CONTRACT_REQUIRED')
        if type(two_sided) is not bool or contract.get('two_sided') != two_sided:
            raise UEAssetError('VERTEX_NORMAL_EFFECTIVE_CULLING_CONTRACT_REQUIRED')
        # Filament public getWorldTangentFrame preserves interpolated TBN.
        # It flips TBN for double-sided back faces; undo that geometric flip
        # for UE's pre-material-normal, unflipped TangentToWorld[2] request.
        flip=' * (gl_FrontFacing ? 1.0 : -1.0)' if two_sided else ''
        declarations += ['highp vec3 solumVertexNormal = getWorldTangentFrame()[2]'+flip+';',
            'highp vec3 sourceVertexNormalWS = vec3(-solumVertexNormal.z, solumVertexNormal.x, solumVertexNormal.y);']
    needs_color = not source_stream or "particleColor" in required
    requirements = ["color"] if needs_color else []
    if required & {'sourcePixelNormalWS', 'sourceTangentCameraVector', 'sourceVertexNormalWS'}:
        requirements.append('tangents')
    normal_binding = ''
    # Filament ShaderGenerator.cpp: MATERIAL_NEEDS_TBN is driven by material
    # properties, NOT merely requires:tangents. Request the flat default
    # normal feature for raw TBN consumers; unlit output remains unlit.
    # An actual lit source Normal binding already requests the feature below.
    tbn_feature = (bool(required & {'sourceVertexNormalWS','sourceTangentCameraVector'})
                   or _source_distortion_pass) and not (shading == 'lit' and 'Normal' in outputs)
    tbn_initialization = '        material.normal = vec3(0.0,0.0,1.0);\n' if tbn_feature else ''
    if _source_distortion_pass:
        requirements.append('tangents')
    if shading == 'lit' and 'Normal' in outputs:
        requirements.append('tangents')
        normal = outputs['Normal'][0]
        if contract['bTangentSpaceNormal']:
            normal_binding = f'        material.normal = {normal};\n'
        else:
            # UE world basis (X,Y,Z) -> SOLUM (Y,Z,-X); then the inverse
            # orthonormal Filament TBN. prepareMaterial transforms it back.
            normal_binding = ('        material.normal = transpose(getWorldTangentFrame()) * '
                              f'vec3(({normal}).y, ({normal}).z, -({normal}).x);\n')
    variables = []
    vertex_assignments = []
    if required & {'solumParticleAgeSeconds','solumParticleNormalizedAge'}:
        if authored_color_contract is None or source_stream:
            raise UEAssetError('FILAMENT_AUTHORED_PARTICLE_CLOCK_REQUIRED')
        requirements.append('custom0')
        variables.append('solumParticleClock')
        vertex_assignments.append('material.solumParticleClock = getCustom0();')
        # Explicit v2 authored ABI: z=normalized particle age, w=seconds.
        # Legacy atlas/dissolve/softness and source streams keep their ABI.
        declarations += ['highp float solumParticleNormalizedAge = variable_solumParticleClock.z;',
                         'highp float solumParticleAgeSeconds = variable_solumParticleClock.w;']
    if required & SOURCE_CURRENT_INSTANCE_INPUTS:
        if source_current_instance_contract != SOURCE_CURRENT_INSTANCE_CONTRACT:
            raise UEAssetError('FILAMENT_CURRENT_INSTANCE_PRODUCER_REQUIRED')
        if required & {'sourceAbsoluteWorldNoOffsetsTile', 'sourceAbsoluteWorldNoOffsetsOffset'}:
            # Admission above excludes WPO: original and current world positions
            # are the same, not a guessed alias for a displaced material.
            declarations += ['highp vec3 sourceAbsoluteWorldNoOffsetsTile = sourceAbsoluteWorldTile;',
                             'highp vec3 sourceAbsoluteWorldNoOffsetsOffset = sourceAbsoluteWorldOffset;']
        for name in ('sourceCameraWorldOffset', 'sourceParticleWorldOffset'):
            if name in required:
                parameters.append('{ type : float3, name : '+name+'Cm }')
                declarations.append('highp vec3 '+name+' = materialParams.sourceWorldOriginOffsetCm + materialParams.'+name+'Cm;')
                declarations.append('highp vec3 '+name.replace('Offset', 'Tile')+' = materialParams.sourceWorldOriginTile;')
        for name in ('sourceWorldToInstance', 'sourceInstanceBoundsMinCm', 'sourceInstanceBoundsMaxCm'):
            if name in required:
                parameters.append('{ type : '+('mat3' if name == 'sourceWorldToInstance' else 'float3')+', name : '+name+' }')
                declarations.append('highp '+('mat3' if name == 'sourceWorldToInstance' else 'vec3')+' '+name+' = materialParams.'+name+';')
        if 'sourceInstanceLocalPositionCm' in required:
            requirements.append('custom7')
            variables.append('sourceLocalPosition')
            vertex_assignments.append('material.sourceLocalPosition = vec4(getCustom7().xyz, 0.0);')
            declarations.append('highp vec3 sourceInstanceLocalPositionCm = vec3(-variable_sourceLocalPosition.z,variable_sourceLocalPosition.x,variable_sourceLocalPosition.y) * 100.0;')
        if required & {'sourceViewportUV', 'sourcePixelPosition'}:
            parameters.append('{ type : float2, name : sourceViewportSize }')
            declarations += ['highp vec2 sourceViewportUV = vec2(getNormalizedPhysicalViewportCoord().x,1.0-getNormalizedPhysicalViewportCoord().y);',
                             'highp vec2 sourcePixelPosition = sourceViewportUV * materialParams.sourceViewportSize;']
        if 'sourceTemporalSampleIndex' in required:
            parameters.append('{ type : float, name : sourceTemporalSampleIndex }')
            declarations.append('highp float sourceTemporalSampleIndex = materialParams.sourceTemporalSampleIndex;')
    if "meshColor" in required:
        requirements.append("custom1")
        variables.append("sourceColor")
        vertex_assignments.append("material.sourceColor = getCustom1();")
        declarations.append("highp vec4 meshColor = variable_sourceColor;")
    for resource in kernel.get("resources",[]):
        parameters.append("{ type : sampler2d, name : "+resource["parameter"]+" }")
    for row in kernel.get("curve_atlas_rows", []):
        parameters.append("{ type : float, name : "+row["parameter"]+" }")
    if source_stream:
        # Per-particle source mask, not a global material-instance Boolean.
        # CUSTOM6 is mandatory even for bank0-only materials: presenter rejects
        # a legacy program under this stream contract before command submission.
        # This source stream reserves UV1 for metadata (source material UV1 is
        # not an admitted input). Built-in highp UV1 avoids consuming a fifth
        # custom varying alongside COLOR and four full vec4 dynamic banks.
        # Native input remains CUSTOM6; do not read the legacy UV1 payload.
        requirements += ["custom6", "uv1"]
        vertex_assignments.append("material.uv1 = getCustom6().xy;")
        declarations.append("highp vec2 sourceMaterialMeta = getUV1();")
        declarations.append("highp float sourceMaterialMask = sourceMaterialMeta.y;")
        for bank in range(4):
            if f"dynamic{bank}" not in required:
                continue
            requirements.append(f"custom{bank + 2}")
            variables.append(f"sourceDynamic{bank}")
            vertex_assignments.append(f"material.sourceDynamic{bank} = getCustom{bank + 2}();")
            declarations += [f"highp vec4 dynamic{bank} = variable_sourceDynamic{bank};",
                             f"bool dynamic{bank}Bound = mod(floor(sourceMaterialMask / {float(1 << bank):.1f}), 2.0) >= 1.0;"]
        if "materialRandom" in required:
            declarations.append("highp float materialRandom = sourceMaterialMeta.x;")
    elif "dynamic0" in required:
        requirements.append("custom2")
        variables.append("dynamicValue")
        vertex_assignments.append("material.dynamicValue = getCustom2();")
        parameters.append("{ type : bool, name : dynamic0Bound }")
        declarations += ["highp vec4 dynamic0 = variable_dynamicValue;", "bool dynamic0Bound = materialParams.dynamic0Bound;"]
    if "sourceUv0" in required:
        parameters.append("{ type : float, name : uvFlipV }")
        requirements.append("uv0")
        declarations.append("highp vec2 sourceUv0 = vec2(getUV0().x, mix(getUV0().y, 1.0-getUV0().y, materialParams.uvFlipV));")
    if required & FILAMENT_SCENE_DEPTH_INPUTS:
        if not FILAMENT_SCENE_DEPTH_INPUTS <= required or not _scene_depth_contract_valid(scene_depth_contract):
            raise UEAssetError("FILAMENT_SCENE_DEPTH_CONTRACT_INCOMPLETE")
        declarations += [
            "highp vec2 solumDepthUv = uvToRenderTargetUV(getNormalizedPhysicalViewportCoord().xy);",
            "highp float solumRawSceneDepth = textureLod(sampler0_structure, solumDepthUv, 0.0).r;",
            "highp mat4 solumViewFromClip = getViewFromClipMatrix();",
            "const highp float solumDepthPreventDiv0 = 1.0 / 16777216.0;",
            "highp float solumSceneViewZ = (solumRawSceneDepth * solumViewFromClip[2].z"
            " + solumViewFromClip[3].z) / max(solumRawSceneDepth * solumViewFromClip[2].w"
            " + solumViewFromClip[3].w, solumDepthPreventDiv0);",
            "highp float linearSceneDepthCm = max(-solumSceneViewZ * 100.0, 0.0);",
            # Same inverse-projection math for both depths avoids mixing a camera-relative
            # material world position with the depth-buffer coordinate convention.
            "highp float solumRawFragmentDepth = getNormalizedPhysicalViewportCoord().z;",
            "highp float solumFragmentViewZ = (solumRawFragmentDepth * solumViewFromClip[2].z"
            " + solumViewFromClip[3].z) / max(solumRawFragmentDepth * solumViewFromClip[2].w"
            " + solumViewFromClip[3].w, solumDepthPreventDiv0);",
            "highp float linearFragmentDepthCm = max(-solumFragmentViewZ * 100.0, 0.0);",
            "bool ueMobileDepthClamp = "
            + ("true;" if scene_depth_contract["ue_mobile_depth_clamp"] else "false;"),
        ]
    source_sub_uv=source_stream and bool(required & {"particleSubUv0","particleSubUv1"})
    if source_sub_uv:
        # Source VF owns the cell number. floor(interpolatedUV*grid) changes
        # cells at edges and repeats unrelated mesh UV islands. Preserve full
        # sprite corners; mesh UVs are intrinsic and need source A/B assembly.
        requirements += ["uv0","custom0"]
        variables.append("sourceSubUvControls")
        vertex_assignments.append("material.sourceSubUvControls = getCustom0();")
        parameters += ["{ type : float2, name : subUvGrid }", "{ type : bool, name : sourceSubUvMesh }"]
        if "sourceUv0" not in required:parameters.append("{ type : float, name : uvFlipV }")
        declarations += [
            "highp vec2 subUvGrid = max(materialParams.subUvGrid, vec2(1.0));",
            "highp float subUvIndex = floor(variable_sourceSubUvControls.x);",
            "highp vec2 subUvCell = vec2(mod(subUvIndex, subUvGrid.x), floor(subUvIndex / subUvGrid.x));",
            "highp vec2 sourceMeshSubUv = vec2(getUV0().x, mix(getUV0().y,1.0-getUV0().y,materialParams.uvFlipV));",
            "highp vec2 particleSubUv0 = materialParams.sourceSubUvMesh ? (subUvCell + sourceMeshSubUv) / subUvGrid : getUV0();",
        ]
    elif "particleSubUv0" in required:
        requirements.append("uv0")
        declarations.append("highp vec2 particleSubUv0 = " +
            ("vec2(getUV0().x,1.0-getUV0().y);" if authored_color_contract is not None else "getUV0();"))
    if source_sub_uv and "particleSubUv1" in required:
        declarations += [
            "highp float subUvNext = subUvIndex + 1.0;",
            "highp vec2 subUvNextCell = vec2(mod(subUvNext, subUvGrid.x), floor(subUvNext / subUvGrid.x));",
            "highp vec2 particleSubUv1 = particleSubUv0 + (subUvNextCell - subUvCell) / subUvGrid;",
        ]
    elif "particleSubUv1" in required:
        parameters.append("{ type : float2, name : subUvGrid }")
        declarations += [
            "highp vec2 subUvGrid = max(materialParams.subUvGrid, vec2(1.0));",
            "highp vec2 subUvCell = floor(particleSubUv0 * subUvGrid);",
            "highp float subUvIndex = subUvCell.y * subUvGrid.x + subUvCell.x;",
            # Source Niagara advances B beyond the last row; the original
            # texture sampler/address mode owns the result, not a last-cell clamp.
            ("highp float subUvNext = min(subUvIndex + 1.0,subUvGrid.x*subUvGrid.y-1.0);"
             if authored_color_contract is not None else "highp float subUvNext = subUvIndex + 1.0;"),
            "highp vec2 particleSubUv1 = (vec2(mod(subUvNext, subUvGrid.x), floor(subUvNext / subUvGrid.x))"
            " + fract(particleSubUv0 * subUvGrid)) / subUvGrid;",
        ]
    if "particleSubUvBlend" in required:
        if "custom0" not in requirements: requirements.append("custom0")
        if source_sub_uv:
            declarations.append("highp float particleSubUvBlend = clamp(variable_sourceSubUvControls.y, 0.0, 1.0);")
        elif authored_color_contract is not None and required & {'solumParticleAgeSeconds','solumParticleNormalizedAge'}:
            declarations.append("highp float particleSubUvBlend = clamp(variable_solumParticleClock.y, 0.0, 1.0);")
        else:
            variables.append("subUvControls")
            vertex_assignments.append("material.subUvControls = getCustom0();")
            declarations.append("highp float particleSubUvBlend = clamp(variable_subUvControls.y, 0.0, 1.0);")
    for name in ("gameTime", "realTime"):
        if name in required:
            parameters.append("{ type : float, name : " + name + " }")
            declarations.append("highp float " + name + " = materialParams." + name + ";")
    distortion_tail = ''
    if _source_distortion_pass:
        # Current UE projection/view inputs must be supplied by the pass owner.
        # These are not artist controls or fabricated camera constants.
        parameters += ['{ type : float4, name : sourceDistortionParams }',
                       '{ type : float2, name : sourceViewportToBuffer }',
                       '{ type : float4, name : sourceClipWFromSolumWorld }',
                       '{ type : mat3, name : sourceViewFromSolumWorld }']
        normal = outputs.get('Normal', ('vec3(0.0,0.0,1.0)',3))[0]
        world_normal = (f'getWorldTangentFrame() * ({normal})' if contract['bTangentSpaceNormal'] else
                        f'vec3(({normal}).y,({normal}).z,-({normal}).x)')
        normal_offset = ('(solumViewVertexNormal.xy-solumViewNormal.xy)' if
                         contract['RefractionMode']=='RM_PixelNormalOffset' else 'solumViewNormal.xy')
        bias = format(float(contract['RefractionDepthBias']), '.9g')
        if not any(c in bias for c in '.eE'):
            bias += '.0'
        distortion_tail = f'''
        // UE5.1.1 DistortionCommon.ush / DistortAccumulatePS.usf.
        highp vec2 solumCurrentUv = uvToRenderTargetUV(getNormalizedPhysicalViewportCoord().xy);
''' + ('''        // UE mobile ClipOccludedPixel, reversed-Z. No depth attachment
        // is written or sampled as an attachment in this accumulation pass.
        if (getNormalizedPhysicalViewportCoord().z < textureLod(sampler0_structure,solumCurrentUv,0.0).r) discard;
''' if not contract['bDisableDepthTest'] else '') + f'''
        highp vec3 solumViewNormal = normalize(materialParams.sourceViewFromSolumWorld * ({world_normal}));
        highp vec3 solumViewVertexNormal = materialParams.sourceViewFromSolumWorld * getWorldTangentFrame()[2];
        highp vec2 solumDistortion = {normal_offset} * ({outputs['Refraction'][0]}-1.0);
        solumDistortion *= materialParams.sourceViewportToBuffer;
        if (dot(solumDistortion,solumDistortion) < 0.00001) discard;
        solumDistortion *= materialParams.sourceDistortionParams.zw * vec2(0.00023,-0.00023)
            * vec2(materialParams.sourceDistortionParams.x,
                   materialParams.sourceDistortionParams.y * materialParams.sourceDistortionParams.x);
        highp vec2 solumDistortUv = solumCurrentUv + solumDistortion;
        highp float solumDistortZ = textureLod(sampler0_structure,solumDistortUv,0.0).r;
        highp mat4 solumDistortInverseProjection = getViewFromClipMatrix();
        highp float solumDistortViewZ = (solumDistortZ * solumDistortInverseProjection[2].z + solumDistortInverseProjection[3].z)
            / max(solumDistortZ * solumDistortInverseProjection[2].w + solumDistortInverseProjection[3].w, 1.0/16777216.0);
        // Source ScreenPosition.w, not an inferred perspective depth. The
        // current clip row also preserves orthographic source W semantics.
        highp float solumCurrentPixelDepthCm = dot(materialParams.sourceClipWFromSolumWorld,vec4(getWorldPosition(),1.0));
        highp float solumDistortSceneDepthCm = max(-solumDistortViewZ * 100.0,0.0);
        highp float solumBias = -({bias});
        highp float solumInvWidth = 1.0 / max(1.0,clamp(abs(solumBias * 0.5),0.0,50.0));
        solumDistortion *= clamp((solumDistortSceneDepthCm-solumCurrentPixelDepthCm)*solumInvWidth+solumBias,0.0,1.0) * 4.0;
        // No opacity multiplication: source distortion pass consumes IOR,
        // normal and depth. RG positive / BA negative accumulate with ONE/ONE.
        material.sourceDistortion = vec4(max(solumDistortion,vec2(0.0)),abs(min(solumDistortion,vec2(0.0))));
'''
    parameter_block = "parameters : [" + ",".join(parameters) + "],\n" if parameters else ""
    vertex_body = ''
    vertex = kernel.get('vertex_kernel')
    if vertex is not None:
        # Re-evaluate only the source WPO closure in materialVertex. Its inputs
        # come from original vertex attributes, never interpolated pixel varyings.
        vr = set(vertex['required_inputs'])
        vd = []
        if vr & SOURCE_WORLD_LWC_INPUTS:
            vd += ['const highp float sourceLwcTileSize = 2097152.0;',
                'highp vec3 sourceAbsoluteWorldTile = materialParams.sourceWorldOriginTile;',
                'highp vec3 solumUserWorld = (getUserWorldFromWorldMatrix() * material.worldPosition).xyz;',
                'highp vec3 sourceAbsoluteWorldOffset = materialParams.sourceWorldOriginOffsetCm'
                ' + vec3(-solumUserWorld.z, solumUserWorld.x, solumUserWorld.y) * 100.0;']
        if 'particleColor' in vr:
            vd.append('highp vec4 particleColor = material.color;')
        if 'meshColor' in vr:
            vd.append('highp vec4 meshColor = getCustom1();')
        if 'sourceUv0' in vr:
            vd.append('highp vec2 sourceUv0 = vec2(material.uv0.x, mix(material.uv0.y, 1.0-material.uv0.y, materialParams.uvFlipV));')
        if source_stream and (any(f'dynamic{bank}' in vr for bank in range(4)) or 'materialRandom' in vr):
            vd += ['highp vec2 sourceMaterialMeta = getCustom6().xy;',
                   'highp float sourceMaterialMask = sourceMaterialMeta.y;']
        for bank in range(4):
            if f'dynamic{bank}' not in vr:
                continue
            vd.append(f'highp vec4 dynamic{bank} = getCustom{bank + 2}();')
            vd.append((f'bool dynamic{bank}Bound = mod(floor(sourceMaterialMask / {float(1 << bank):.1f}), 2.0) >= 1.0;'
                       if source_stream else 'bool dynamic0Bound = materialParams.dynamic0Bound;'))
        if 'materialRandom' in vr:
            vd.append('highp float materialRandom = sourceMaterialMeta.x;')
        for name in ('gameTime', 'realTime'):
            if name in vr:
                vd.append(f'highp float {name} = materialParams.{name};')
        vertex_body = ('\n'.join(vd) + '\n' + vertex['glsl_body'] + '\n'
                       + f"vec3 sourceWpo = {vertex['outputs']['WorldPositionOffset'][0]};\n"
                       + 'material.worldPosition.xyz += vec3(sourceWpo.y, sourceWpo.z, -sourceWpo.x) * 0.01;')
    # The source stream owns UV convention explicitly: UE mesh export flips V
    # once, and uvFlipV restores it; recorded sprites already carry source UVs.
    # Filamat defaults flipUV=true, which otherwise flips both again BEFORE
    # materialVertex and silently reverses radial masks and vertex texture WPO.
    return '''material {
    name : SolumImportedMaterial,
    flipUV : false,
    ''' + ('outputs : [{ name : sourceDistortion, target : color, type : float4 }],\n' if _source_distortion_pass else '') + parameter_block + "requires : [" + ",".join(requirements) + '''],
    variables : [ ''' + ",".join(variables) + ''' ],
    shadingModel : ''' + shading + ''',
    blending : ''' + ('fade' if shading == 'lit' and blend == 'transparent' else blend) + ''',
    ''' + ("maskThreshold : " + format(float(mask_threshold), ".8g") + ",\n" if blend == "masked" else "") + '''
    depthWrite : ''' + ("true" if blend in ("masked", "opaque") and not _source_distortion_pass else "false") + ''',
    ''' + ('depthCulling : false,\n' if _source_distortion_pass or
            (blend in ('transparent', 'add') and contract.get('bDisableDepthTest') is True) else '') + '''
    ''' + ("doubleSided : true,\n" if two_sided is True else "") + '''
    culling : ''' + (("none" if two_sided else "back") if two_sided is not None
                     else ("back" if blend == "masked" else "none")) + '''
}
vertex {
    void materialVertex(inout MaterialVertexInputs material) {
        ''' + "\n".join(vertex_assignments) + '\n' + vertex_body + '''
    }
}
fragment {
    void material(inout MaterialInputs material) {
''' + tbn_initialization + ("" if normal_binding else "        prepareMaterial(material);\n") + ('#if !defined(VARIANT_DEPTH)\n' if _source_distortion_pass else '') + ("        highp vec4 particleColor = getColor();\n" if needs_color else "") + "\n".join(declarations) + "\n" + kernel["glsl_body"] + "\n" + (normal_binding + "        prepareMaterial(material);\n" if normal_binding else "") + f'''
        material.baseColor = vec4({color}, {opacity[0]});
        {lit_outputs}
        {distortion_tail}
''' + ('#else\n        discard;\n#endif\n' if _source_distortion_pass else '') + '''    }
}
'''


def filament_distortion_source(kernel, *, scene_depth_contract, material_stream_contract=None,
                               source_world_contract=None, source_current_instance_contract=None):
    """Source non-Strata, mono distortion accumulation material, not admission.

    The existing FrameGraph owner must draw this to a separate linear RGBA
    accumulator, ONE/ONE, then resolve (RG-BA)/4 against preserved current HDR.
    Compiling this shader never removes the ordinary renderer's missing-pass
    blocker. Current projection/view uniforms and opaque depth are mandatory.
    """
    # Filamat custom outputs must declare OPAQUE. The scoped native pass
    # executor, not ordinary color submission, must override ONE/ONE on ALL
    # four channels. Do not publish this package as a SOURCE color material.
    refraction=kernel.get('outputs',{}).get('Refraction')
    if refraction and refraction[1] in (2,3,4):
        # UE5.1.1 HLSLMaterialTranslator889 ForceCast(MP_Refraction,Float1)
        # before appending the independent depth bias. Do not normalize the
        # vector or mutate the retained graph's output expression.
        engine=kernel.get('source_engine') or ''
        if engine=='5.1.1' or engine.startswith('5.1.1-23901901'):
            outputs=dict(kernel['outputs'],Refraction=[f'({refraction[0]}).x',1])
            kernel=dict(kernel,outputs=outputs)
    return filament_source(kernel, blend='opaque', shading='unlit',
        two_sided=(kernel.get('material_contract') or {}).get('two_sided'),
        scene_depth_contract=scene_depth_contract, material_stream_contract=material_stream_contract,
        source_world_contract=source_world_contract,
        source_current_instance_contract=source_current_instance_contract, _source_distortion_pass=True)


def filament_distortion_material_pair(kernel, *, scene_depth_contract,
                                      material_stream_contract=None, source_world_contract=None,
                                      source_current_instance_contract=None):
    """Explicit UE5.1.1 unlit color + distortion output ownership, not admission.

    BasePassPixelShader.usf excludes lighting for MATERIAL_SHADINGMODEL_UNLIT;
    its translucent/additive color is emissive/opacity. Normal and Refraction
    are consumed by DistortAccumulatePS, not an alternative RGB shading model.
    Keep the full kernel/inputs in BOTH programs: graph values can feed color
    and refraction simultaneously. A caller must bind both to identical current
    geometry/state and the native exclusive passes before declaring ready.
    """
    auxiliary=filament_distortion_source(kernel,scene_depth_contract=scene_depth_contract,
        material_stream_contract=material_stream_contract,source_world_contract=source_world_contract,
        source_current_instance_contract=source_current_instance_contract)
    contract=kernel['material_contract']
    if contract.get('shading') != 'unlit':
        raise UEAssetError('SOURCE_DISTORTION_COLOR_SHADING_UNSUPPORTED')
    # Explicit output partition, never mutate a retained source kernel or make
    # the default single-pass adapter pretend it consumes refraction.
    projected=dict(kernel,outputs={name:value for name,value in kernel['outputs'].items()
                                  if name not in ('Normal','Refraction')})
    color=filament_source(projected,blend=contract['blend'],shading=contract['shading'],
        two_sided=contract.get('two_sided'),scene_depth_contract=scene_depth_contract,
        material_stream_contract=material_stream_contract,source_world_contract=source_world_contract,
        source_current_instance_contract=source_current_instance_contract,
        _source_distortion_color_pass=True)
    return {'schema':'solum.source-distortion-material-pair/v1',
        'color_shader':color,'accumulation_shader':auxiliary,
        'output_owners':{name:('SOURCE_INACTIVE_NON_MASKED_OUTPUT' if name=='OpacityMask' else
                             'SOURCE_DISTORTION_ACCUMULATION' if name in ('Normal','Refraction')
                             else 'SOURCE_TRANSLUCENT_COLOR') for name in kernel['outputs']},
        'geometry_contract':'SAME_CURRENT_VERTEX_INDEX_MATERIAL_STREAM',
        'runtime_bound':False,'source_material_parity':False,
        'execution_obligations':['BOTH_PROGRAMS_BOUND','EXCLUSIVE_NATIVE_PASS_ROLES',
            'IDENTICAL_CURRENT_GEOMETRY_AND_HOST_INPUTS','CURRENT_DEPTH_CAMERA_HDR_RESOLVE']}


def filament_distortion_resolve_source():
    """UE5.1.1 non-Strata / non-MSAA DistortApplyScreenPS current HDR resolve.

    Pass owner supplies actual bilinear-valid UV bounds and DISTINCT input/
    output textures. This is not an in-place color attachment sample or bloom.
    """
    return '''material {
    name : SolumSourceDistortionResolve,
    domain : postprocess,
    parameters : [
        { type : sampler2d, name : sourceHdr, precision : high },
        { type : sampler2d, name : sourceAccumulation, precision : high },
        { type : float4, name : sourceBufferBilinearUvMinMax }
    ],
    outputs : [{ type : float4, name : color, precision : high }],
    variables : [sourceUv],
    depthWrite : false,
    depthCulling : false
}
vertex {
    void postProcessVertex(inout PostProcessVertexInputs vertex) {
        vertex.sourceUv = vec4(uvToRenderTargetUV(vertex.normalizedUV),0.0,0.0);
    }
}
fragment {
    void postProcess(inout PostProcessInputs postProcess) {
        highp vec2 sourceUv = variable_sourceUv.xy;
        highp vec4 accumulated = texture(materialParams_sourceAccumulation,sourceUv);
        highp vec2 resolvedUv = sourceUv + (accumulated.rg-accumulated.ba) * 0.25;
        if (any(lessThan(resolvedUv,materialParams.sourceBufferBilinearUvMinMax.xy))
                || any(greaterThan(resolvedUv,materialParams.sourceBufferBilinearUvMinMax.zw))) {
            resolvedUv = sourceUv;
        }
        postProcess.color = texture(materialParams_sourceHdr,resolvedUv);
    }
}
'''
