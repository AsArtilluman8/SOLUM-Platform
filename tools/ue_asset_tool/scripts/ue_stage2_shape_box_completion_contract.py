#!/usr/bin/env python3
"""Pinned UE5.1.1 Box/inline/TransformPosition source contracts; dry-only.

ShapeLocation's 771-node parent is audited, deliberately not certified by a
fingerprint or by its child proofs. This diagnostic does not execute Niagara.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

import ue_stage2_random_wrappers_contract as wrapper
from ue_stage2_status_ready import derive, publish_version_proof, version_rule_proven

shared = wrapper.shared
VERSION = wrapper.VERSION
COMMIT = wrapper.COMMIT
BOX = "NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/RandomPointInBox.RandomPointInBox@7C8F2D734327D1E9C44A9A84E265AF5E"
INLINE = "INLINE_CUSTOM_HLSL::" + BOX.split("::", 1)[1] + ":A24FF50C4214849E291B53B0BDAAC983"
POSITION = "NESTED_GRAPH_FUNCTION_VERSION::/Niagara/Functions/Localspace/TransformPosition.TransformPosition@DEFB239040459867E846A4A9D85E0AC1"
SHAPE = "GRAPH_FUNCTION_VERSION::/Niagara/Modules/Spawn/Location/V2/ShapeLocation.ShapeLocation@0040A4B841E5CEFBA015C5A07275C2DA"
SPECS = {
    BOX: ("ef0c6df1113c8a249cca6abdb22685aa07051680bab73277265780f0e5412335", 68, 5, True),
    POSITION: ("b76b15606f7039a64191b5ac7b55aa2aff3c4438faba9f85a53a8b3cf22d1715", 11, 1, False),
}
SHAPE_SPEC = ("ac9b67923f5989c04afdbf13bb554449a6366b0b3c2e40092f9771800fa6efb9", 771, 59, False)
PROJECTIONS = {
    BOX: "632e7150336c723b3d7febda1c75f4ba119db9d633ece4ec49a2a3a7736dbbde",
    POSITION: "a402f70caac61a33ff033ea8ad27bfd8ba6b6555dc6154c86b80772a00f7b69c",
    SHAPE: "f5fa03333ae3af59b53cf2bfe37e0d9290616cdc9c05cdb3bf8a68423a9092b6",
}
CODE_SHA = "8a1d82a5d92559d59249aece361b0944a6a785777d261a8da85d066fae431e9c"
PIN_MAP_SHA = "403dd4a01384e95b961933ca0dc2852e8043b17239703f01f3e4c0594d8581ae"
CHILDREN = {BOX: (shared.V2_RANDOM_GENERIC, shared.V2_RANDOM_FLOAT, shared.LONGEST, INLINE),
            POSITION: (shared.TRANSFORM_BASE,)}
SOURCE_NAMES = ("NiagaraEditorCommon.cpp", "NiagaraHlslTranslator.cpp", "NiagaraNodeIf.cpp",
                "NiagaraNodeStaticSwitch.cpp", "NiagaraNodeParameterMapGet.cpp", "NiagaraTypes.h",
                "EdGraphSchema_Niagara.cpp", "NiagaraEditorUtilities.cpp", "NiagaraEditorModule.cpp",
                "INiagaraEditorTypeUtilities.h")


def verify_graph(key, graph):
    if key not in PROJECTIONS:
        raise ValueError("SHAPE_BOX_UNKNOWN_GRAPH")
    requested = key.split("::", 1)[1]
    if graph.get("script_path", "") + "@" + graph.get("requested_version", "") != requested:
        raise ValueError("SHAPE_BOX_GRAPH_VERSION_CHANGED")
    if (graph.get("engine_version") != "5.1.1-23901901+++UE5+Release-5.1" or
            graph.get("resolved_version") != requested.rsplit("@", 1)[1] or graph.get("status") != "OK"):
        raise ValueError("SHAPE_BOX_ENGINE_OR_RESOLVED_VERSION_CHANGED")
    digest = hashlib.sha256(json.dumps(wrapper.projection(graph), sort_keys=True,
                                      separators=(",", ":")).encode()).hexdigest()
    spec = SHAPE_SPEC if key == SHAPE else SPECS[key]
    if len(graph["nodes"]) != spec[1] or digest != PROJECTIONS[key]:
        raise ValueError("SHAPE_BOX_GRAPH_SEMANTICS_CHANGED:" + key)


def verify_source(directory):
    sources = {name: shared.SOURCE[name] for name in SOURCE_NAMES}
    sources.update(shared.ARITHMETIC_SOURCE)
    sources.update(shared.MATRIX_DEFAULT_SOURCE)
    sources["NiagaraNodeFunctionCall.cpp"] = wrapper.CALL_SOURCE
    for name, (relative, digest) in sources.items():
        if shared.sha_file(directory / relative) != digest:
            raise ValueError("SHAPE_BOX_SOURCE_CHANGED:" + name)
    checks = {
        "NiagaraEditorCommon.cpp": ('TEXT("round({0})")', 'TEXT("{0} / {1}")',
                                     'TEXT("{0} * {1} + {2}")',
                                     'TEXT("mul(float4({1},1.0),{0}).xyz")'),
        "NiagaraNodeIf.cpp": ("PathTrue.Add(Translator->CompilePin(InputTruePin));",
                              "PathFalse.Add(Translator->CompilePin(InputFalsePin));",
                              "Translator->If(this, OutputVars, Condition, PathTrue, PathFalse, Outputs);"),
        "NiagaraNodeSelect.cpp": ("SelectorValues = { 1, 0 };", "SelectorValues.Add(Index);",
                                  "OptionValues[SelectorValues[SelectorValueIndex]].Add(CodeChunkIndex);"),
        "NiagaraNodeStaticSwitch.cpp": ("VarIndexOut = Value ? 0 : InputPinCount / 2;",),
        "NiagaraNodeParameterMapGet.cpp": ("PinOutputToPinDefaultPersistentId.Find(OutputPin->PersistentGuid)",),
        "NiagaraHlslTranslator.cpp": ("const FNiagaraVariable DefaultVar(Variable.GetType(), Variable.GetName());",
                                      'ReplaceDest.Append(TEXT("In_"));', 'ReplaceDest.Append(TEXT("Out_"));',
                                      "UNiagaraNodeCustomHlsl::ReplaceExactMatchTokens(Tokens, ReplaceSrc, ReplaceDest, true);",
                                      'OutCustomHlsl = FString::Join(Tokens, TEXT(""));',
                                      "OutputHlsl = IOInfo.HlslSnippet;"),
        "NiagaraEditorUtilities.cpp": ("ValuePin->DefaultValue = FString();",
                                       "InputPin->PinType == ValuePin->PinType",
                                       "ValuePin->DefaultValue = InputPin->DefaultValue;"),
        "EdGraphSchema_Niagara.cpp": ("FNiagaraEditorUtilities::ResetVariableToDefaultValue(Var);",),
        "NiagaraMatrixTypeEditorUtilities.h": ("CanProvideDefaultValue() const override { return true; }",),
        "NiagaraMatrixTypeEditorUtilities.cpp": ("FMatrix44f DefaultMatrix(FMatrix44f::Identity);",
                                                "Variable.SetData((uint8*)&DefaultMatrix);"),
        "NiagaraEditorModule.cpp": ("RegisterTypeUtilities(FNiagaraTypeDefinition::GetMatrix4Def(), MakeShareable(new FNiagaraEditorMatrixTypeUtilities()));",),
    }
    for name, needles in checks.items():
        body = (directory / sources[name][0]).read_text()
        if any(needle not in body for needle in needles):
            raise ValueError("SHAPE_BOX_SOURCE_RULE_CHANGED:" + name)
    shared.verify_arithmetic_source(directory)
    return sources


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def slab_reference(size, thickness, rounded_side):
    """Exact inline arithmetic. Caller supplies actual HLSL round result."""
    x, y, z = size
    t, r = thickness, rounded_side
    return ((x*y, x*(z-2*t), (y-2*t)*(z-2*t)),
            ((0, 0, r*(z-t)), (0, r*(y-t), t), (r*(x-t), t, t)),
            ((x, y, t), (x, t, z-2*t), (t, y-2*t, z-2*t)))


def region_reference(areas, sample):
    """Strict source comparisons, not <=; no abs/clamp of weights."""
    return 0 if sample < areas[0] else (1 if sample < areas[0]+areas[1] else 2)


def box_reference(size, midpoint, surface, *, volume_draw=None, slab_draw=None,
                  rounded_side=None, area_draw=None, thickness=None):
    """Finite nonexceptional formula fixtures; supplied draws, no RNG emulator.

    HLSL round tie/nonfinite behavior and zero-divisor backend behavior are not
    approximated by Python. Strict booleans avoid invented static selectors.
    """
    if type(surface) is not bool:
        raise ValueError("SHAPE_BOX_SURFACE_BINDING_REQUIRED")
    if surface:
        if any(value is None for value in (slab_draw, rounded_side, area_draw, thickness)):
            raise ValueError("SHAPE_BOX_SURFACE_SAMPLE_BINDING_REQUIRED")
        areas, origins, dimensions = slab_reference(size, thickness, rounded_side)
        region = region_reference(areas, area_draw)
        point = tuple(dimensions[region][i]*slab_draw[i]+origins[region][i] for i in range(3))
        axis = (2, 1, 0)[region]
        normal = tuple((1 if size[i]*.5 < point[i] else -1) if i == axis else 0 for i in range(3))
        tangent = cross(normal, (0, 1, 0) if region == 0 else (0, 0, 1))
    else:
        if volume_draw is None:
            raise ValueError("SHAPE_BOX_VOLUME_SAMPLE_BINDING_REQUIRED")
        point = tuple(volume_draw)
        candidate = tuple(2*point[i]/size[i]-1 for i in range(3))
        # Accepted IsolateLongest child retains signed magnitude and all ties.
        magnitudes = [abs(v) for v in candidate]
        winners = [i for i in range(3) if all(i == j or magnitudes[i] > magnitudes[j] for j in range(3))]
        normal = tuple(candidate[i] if not winners or i == winners[0] else 0 for i in range(3))
        tangent = cross(normal, (0, 1, 0) if abs(normal[2]) < .999 else (0, 0, 1))
    return (tuple(point[i]-size[i]*midpoint[i] for i in range(3)), normal, tangent)


def position_reference(position, source_space, destination_space, emitter_local,
                       apply_scale, full_pair, no_scale_pair):
    """Exact child case selection + row-vector w1; no perspective divide."""
    if type(emitter_local) is not bool or type(apply_scale) is not bool:
        raise ValueError("SHAPE_BOX_POSITION_BOOLEAN_BINDING_REQUIRED")
    bypass, direction, _ = shared.transform_base_reference(source_space, destination_space, emitter_local)
    if bypass:
        return tuple(position)
    matrix = (full_pair if apply_scale else no_scale_pair)[0 if direction == "LocalToWorldTransform" else 1]
    return tuple(sum(position[i]*matrix[i][j] for i in range(3))+matrix[3][j] for j in range(3))


def inline_contract():
    rule = shared.pure_contract(
        "Thicknessfloat,Sizefloat3,Randomfloat; typed authored signature, no parameter map",
        "Inline signature VarData inputs zero; actual connected Thickness/Size/round child result are supplied by Box. No source body defaults, include files or hidden globals",
        "No conditional; all nine outputs assigned by exact661-byte body",
        "A1=x*y;A2=x*(z-2*t);A3=(y-2*t)*(z-2*t);P1=(0,0,r*(z-t));P2=(0,r*(y-t),t);P3=(r*(x-t),t,t);S1=(x,y,t);S2=(x,t,z-2*t);S3=(t,y-2*t,z-2*t)",
        "Size/Thickness retain caller length units; A values are area weights. Random is supplied roundedside, not generated here",
        "A1/A2/A3float;P1/S1/P2/S2/P3/S3float3 in exact signature order")
    rule.update(domain_limits="No abs/min/max/clamp/valid-size guard; excessive or negative Thickness/Size produce raw signed weights/dimensions. Exceptional values retain backend arithmetic",
                resource_binding="Exact code SHA, zero absolute/virtual includes, exact typed signature/output edges. Translator renames tokens In_/Out_ and rejoins; no algorithm replacement",
                precision_limit="EXPORTED_DECIMAL_INPUTS_NOT_FLOAT_BIT_PARITY", execution="NOT_TESTED")
    return rule


def box_contract(graph):
    rule = shared.pure_contract(
        "Sizefloat3,SurfaceThicknessfloat,Seedint32,Midpointfloat3; caller static SurfaceOnly,EvaluationType,FixedRandomSeed,OverrideSeed,RandomnessMode",
        "Stored Size(100,100,100),Thickness50,Seed0,Midpoint(.5,.5,.5). Genericcall28 RangeMin blankfloat4zero/Maxones;call29 RangeMin blankfloat3zero/MaxSize;call30 FloatMin0/Max(A1+A2+A3). Node6 empty CmpEQ.B is typedfloat0 via schemareset, NOT opcatalogue1. Childseed-1 pins are connected to inputSeed0; four static RNG controls propagate nameANDtype,clear-before-search,NOT savedpin defaults",
        "SurfaceOnly selects point26(surface21 vsvolume29) AND normal/tangent45. Surface q=float4 draw28; convert q.x→side, q.yzw→slab coords; r=HLSLround(q.x). Region=areaDraw30<A1?0:(areaDraw30<A1+A2?1:2). Node8/9 Ifs select slaborigin/dimensions; source If compiles both path expressions, no RNG scheduling claim",
        "Surface: inline(t,Size,r)→A/P/S; point=Pregion+Sregion*q.yzw. Normal uses selectedaxis Z/Y/X for region0/1/2, component=(Size.axis*.5<point.axis?+1:-1); Tangent=cross(Normal,region0?+Y:+Z). Volume: point=draw29; v=2*point/Size-1; Normal=provenIsolateLongest(v),retaining signedmagnitude and ALLcomponents onmaxabs ties; Tangent=cross(Normal,abs(dot(Normal,+Z))<.999?+Y:+Z). Output=point-Size*Midpoint, AFTER normal/tangent computation",
        "Caller length units; Midpointdimensionless componentwise pivot. SurfaceNormal unitaxis; VolumeNormal deliberately NOT normalized. Tangent is literal cross,NOT normalized and mayzero",
        "Output,Normal,Tangentfloat3 only; no positionattribute/mapwrite,spawn,event,lifecycle,renderer command")
    rule.update(rng="Three authored calls: float4surfaceDraw28,float3volumeDraw29,floatareaDraw30,all with same incomingSeed. Static/output pruning and actual compiledcall ordering decide executed draws; no count/order guessed and no CPU/GPU stream parity. Alreadyproven V2 child seed/context/counters/history remain required",
                state="No own stored sample or lifecycle; selected child's RNG state is external. Even SurfaceOnlytrue, demanding VolumeNormal/VolumeTangent is compilepruned by45; no inferred cachedbirth result",
                time="Caller invocation and RNG child EvaluationType/ScriptUsage/context only; no age/delta/timer read in this graph",
                space="Box expressed in caller's axis-aligned coordinate frame; Midpoint only movesOutput,not Normal/Tangent. No world/local transformation inserted",
                resource_binding="Four exact outgoing childowners; five authored calls includinginline. Generic RNG specializedfloat4 andfloat3 retained,not three scalarRangeFloat substitutions",
                typed_external_inputs="Actual callerSurfaceOnly,typedpropagated RNGcontrols,Size/Thickness/Midpoint/Seed plus compiledcontext andRNGhistory. Missing matchingpropagation cannot inheritserialized selection",
                domain_limits="No size/thicknessclamp,rangeordering,weightabs,epsilon,normalrepair or tangentfallback. Thickness>halfextent creates negativeslabs/weights. VolumeSize0 retains actual backenddivision exceptionalbehavior,not PythonZeroDivisionError asUE claim. Strictweights and size*.5<point tie retained; HLSLround tie/backendprecision not established here",
                child_static_propagation={str(i): shared.properties(graph["nodes"][i])["PropagatedStaticSwitchParameters"] for i in (28, 29, 30)},
                execution="NOT_TESTED", precision_limit="EXPORTED_DECIMAL_INPUTS_NOT_FLOAT_BIT_PARITY")
    return rule


def position_contract(data, graph):
    defaults, digest = shared.parameter_map_defaults(data, graph, (8,))
    expected = {"Engine.Owner.System" + name: ("", []) for name in
                ("LocalToWorld", "WorldToLocal", "LocalToWorldNoScale", "WorldToLocalNoScale")}
    expected["Emitter.LocalSpace"] = ("false", [])
    if defaults != expected or digest != PIN_MAP_SHA:
        raise ValueError("SHAPE_BOX_POSITION_MAP_DEFAULTS_CHANGED")
    rule = shared.pure_contract(
        "InputMap;InPositionfloat3,Source/DestinationENiagaraCoordinateSpace,ApplyScalebool;current fourOwnerSystem full/noScale matrices and Emitter.LocalSpace",
        "Stored InPositionzero,SourceWorld1,DestinationSimulation0,ApplyScalefalse; currentPersistentGuidjoined ownerMatricesblank→registeredmatrixutilityidentity,EmitterLocalSpacefalse. Current mapbindings override fallback; TransformBase's unusual explicitdefaultmatrix does NOT replace caller pair",
        "DynamicIf10 ApplyScale picks fullmatrices when true,noScale pairwhenfalse. TransformBase resolves all18 definedSource/Destination/localcases; If6 uses InPosition iff bUseOriginal,else MatrixTransformPosition7",
        "pair=ApplyScale?full:noScale; base=provenTransformBase(src,dst,pair,local); OutPosition=base.bUseOriginal?InPosition:mul(float4(InPosition,1),base.OutTransform).xyz",
        "Row-vector w1 INCLUDINGtranslation; no homogeneous perspective divide,normalization,vector-w0 substitution or implicit LWCtileconversion",
        "OutPositionfloat3 only; readsInputMap without writes or outwardOutputMap")
    rule.update(space="SimulationaliasesLocal iff emitterlocal,elseWorld. NoScale uses separately supplied owner noScale matrix,not stripping scale ad hoc; exact provenTransformBase direction rules retained",
                resource_binding="ExactCurrentPersistentGuid defaults,selectedTransformBase child,typed MatrixTransformPosition catalogue HLSL and emitter flag. Actual host matrixproduction/binding remains external",
                domain_limits="Supplied matrix coefficients retained; w1 outputxyz does not divide by resultingw. Both dynamicIf path expressions compile; bypass is outputselection,not guaranteed skipped arithmetic",
                pin_map_sha256=digest, execution="NOT_TESTED",
                typed_external_inputs="Current owner full/noScale matrices,emitterlocal and source/destination enum bindings,callerposition. Source rule only; no SOLUMruntime or backendbitwiseparity")
    return rule


def shape_audit(data, graph):
    """Exact remaining branch inventory; no source credit for this parent."""
    verify_graph(SHAPE, graph)
    items = data["stage2_active_dependency_worklist"]["items"]
    ids = {item["control"]["id"]: key for key, item in items.items()}
    switches = []
    for i, node in enumerate(graph["nodes"]):
        if node["class"] == "NiagaraNodeStaticSwitch":
            props = shared.properties(node)
            switches.append({"node": i, "parameter": props["InputParameterName"],
                             "switch_type": props["SwitchTypeData"], "state": "UNASSESSED",
                             "candidates": [{"pin": p["key"], "name": p["name"],
                                             "default": p["default_value"], "sources": p["linked_pin_keys"]}
                                            for p in node["pins"] if p["direction"] == "INPUT" and p["name"] != "Add"]})
    children = [{"key": ids[child], "proven": version_rule_proven(
        items[ids[child]]["control"]["version_proofs"].get(VERSION, {}))}
        for child in items[SHAPE]["control"]["outgoing_graph_edges"]]
    return {"owner": SHAPE, "proof_credit": 0, "state": "UNASSESSED",
            "reason": "FULL_PARENT_BRANCH_DEFAULT_TIME_SPACE_WRITE_SEMANTICS_NOT_CERTIFIED",
            "graph_sha256": SHAPE_SPEC[0], "projection_sha256": PROJECTIONS[SHAPE],
            "node_count": 771, "authored_calls": 59, "children": children,
            "static_switches": switches,
            "remaining_required": ["All shape branches and per-branch transforms/pivots/scaling/normal-tangent construction",
                                   "PersistentGuid-joined map reads/defaults and selected output write ordering",
                                   "Spawn versus nonspawn stored shape state, reevaluation, usage/mode selectors",
                                   "Actual caller enum/static binding; no branch activation from node labels"]}


def shape_operator_source_packet(source_dir, graph):
    """Join all parent operators to native code in one pass, no parent credit.

    Retain the native added-input reduction and static resolver body as well
    as HLSL: copying a two-input expression onto a variadic node is incorrect.
    Node defaults still come from actual typed source pins, not the catalogue.
    """
    verify_graph(SHAPE, graph)
    source = verify_source(source_dir)
    body=(source_dir/source['NiagaraEditorCommon.cpp'][0]).read_text()
    categories=dict(re.findall(r'FString\s+(\w+)\(TEXT\("([^"\\]*)"\)\);',body))
    blocks=re.split(r'\bIdx\s*=\s*OpInfos\.AddDefaulted\(\);',body)[1:]
    catalogue={}
    for block in blocks:
        name=re.search(r'Op->BuildName\(TEXT\("([^"\\]*)"\),\s*(\w+)\);',block)
        if not name:continue
        if name[2] not in categories:
            raise ValueError('SHAPE_NATIVE_OPERATOR_CATEGORY_UNASSESSED')
        key=categories[name[2]]+'::'+name[1]
        if key in catalogue:
            raise ValueError('SHAPE_NATIVE_OPERATOR_DUPLICATE')
        outputs=re.findall(r'Op->Outputs.Add\(FNiagaraOpInOutInfo\((.*?)\)\);',block,re.S)
        expressions=[]
        for output in outputs:
            literals=re.findall(r'TEXT\("((?:[^"\\]|\\.)*)"\)',output)
            if not literals:
                raise ValueError('SHAPE_NATIVE_OPERATOR_OUTPUT_UNASSESSED:'+key)
            expressions.append(literals[-1])
        added=re.search(r'Op->AddedInputFormatting\s*=\s*TEXT\("((?:[^"\\]|\\.)*)"\);',block)
        catalogue[key]=dict(expressions=expressions,
            added_input_format=added[1] if added else None,
            supports_added_inputs='Op->bSupportsAddedInputs = true;' in block,
            source_block=block,source_block_sha256=hashlib.sha256(block.encode()).hexdigest())
    used={};instances=[];gaps=[]
    for index,node in enumerate(graph['nodes']):
        if node['class']!='NiagaraNodeOp':continue
        props=shared.properties(node);name=props['OpName'];entry=catalogue.get(name)
        if not entry or not entry['expressions']:
            gaps.append(dict(node=index,reason='SHAPE_NATIVE_OPERATOR_NOT_BOUND',actual=name))
            continue
        inputs=[p for p in node['pins'] if p['direction']=='INPUT' and p['name']!='Add']
        outputs=[p for p in node['pins'] if p['direction']=='OUTPUT' and p['name']!='Add']
        if len(outputs)!=len(entry['expressions']):
            gaps.append(dict(node=index,reason='SHAPE_NATIVE_OPERATOR_OUTPUT_ARITY_CHANGED',actual=name))
        if entry['supports_added_inputs']:
            if not entry['added_input_format'] or len(inputs)<2:
                gaps.append(dict(node=index,reason='SHAPE_NATIVE_VARIADIC_REDUCTION_UNASSESSED',actual=name))
        used[name]=entry
        instances.append(dict(node=index,operation=name,inputs=inputs,outputs=outputs,
            all_static=props['bAllStatic'],source_rule='NiagaraNodeOp compiles actual nonAdd input pins in saved order; schema numeric restrictions and translator static resolver/casts apply. Typed blank defaults are not catalogue defaults'))
    return dict(owner=SHAPE,operators=used,instances=instances,gaps=gaps,proof_credit=0,
        source='NiagaraEditorCommon.cpp:'+source['NiagaraEditorCommon.cpp'][1],
        remaining='Bind complete parent defaults/selector/space/state/write and RNG scheduling semantics; native opcode inventory alone is not parent proof')


PARENT_SOURCE = {
    'NiagaraNodeStaticSwitch.h':'b76379dd93f4299e98f68ffa0cad1a718dbe9ac2b564d4af41c4c252f0b32619',
    'NiagaraNodeInput.cpp':'b31c548af95e20c11e35615ed7396a361b1020f1a8059b233a370d2e71758930',
    'NiagaraNodeOutput.cpp':'da16289310a10d6de7241767c1ea35a4dfbe525c2c60bb4ed7762f0a619d951a',
    'NiagaraNodeReroute.cpp':'220e41b3dfbd6ab61feb0e8522a1fe0a989c21ab3c2e4813a2e92e9c0a2cd100',
    'NiagaraNodeConvert.cpp':'6836a72d9a6b345174ef10d8109b267cd97654fb6e93afab9708ed20724ac6de',
    'NiagaraNodeParameterMapSet.cpp':'3783b03250147d885969d95bb60c363390f44890c8dbe2dd4586144bb39d36c3',
}


def shape_parent_source_program(data, graph, source_dir):
    """Compose a typed, conditional source program, not a node-name inventory.

    Branches, persistent default associations, component conversions, calls and
    ordered state writes remain explicit. Native compilation and runtime
    evaluation are different: pin chunk caching is not a particle RNG cache.
    The result describes source behavior, not an implemented SOLUM interpreter.
    """
    from ue_stage2_current_pin_map import load_graph_pin_map
    from ue_stage2_material_instance_chain import array_entries, struct_fields
    from ue_stage2_status_ready import digest
    from ue_source_resource_inventory import references
    if data['stage2_native_source_batch']['ue_commit'] != COMMIT:
        raise ValueError('SHAPE_PARENT_ENGINE_SOURCE_VERSION_CHANGED')
    verify_graph(SHAPE, graph)
    sources = verify_source(source_dir)
    for name, expected in PARENT_SOURCE.items():
        relative = 'Source/NiagaraEditor/Private/'+name
        if shared.sha_file(source_dir/relative) != expected:
            raise ValueError('SHAPE_PARENT_NATIVE_SOURCE_CHANGED:'+name)
        sources[name] = (relative, expected)
    operators = shape_operator_source_packet(source_dir, graph)
    if operators['gaps']:
        raise ValueError('SHAPE_PARENT_OPERATOR_SOURCE_UNASSESSED')
    supplement = data['stage2_editor_supplement']
    directory = Path(supplement['archive_path']).parent
    index = json.loads((directory/'current_pin_map_index.json').read_bytes())
    if (index['source_archive_sha256'] != supplement['archive_sha256'] or
            index['map_sha256'] != PIN_MAP_SHA or
            shared.sha_file(directory/'current_pin_map.jsonl') != PIN_MAP_SHA):
        raise ValueError('SHAPE_PARENT_CURRENT_PIN_AUTHORITY_CHANGED')
    with (directory/'current_pin_map.jsonl').open('rb') as stream:
        persistent = load_graph_pin_map(index, stream,
            graph['script_path']+'@'+graph['requested_version'], graph)
    nodes = graph['nodes']
    pins = {p['key']: p for n in nodes for p in n['pins']}
    items = data['stage2_active_dependency_worklist']['items']
    by_id = {row['control']['id']: key for key,row in items.items()}
    children = {}
    for child in items[SHAPE]['control']['outgoing_graph_edges']:
        key = by_id[child]
        proof = items[key]['control']['version_proofs'].get(VERSION,{})
        if not version_rule_proven(proof):
            raise ValueError('SHAPE_PARENT_CHILD_SOURCE_UNPROVEN:'+key)
        children[key] = dict(id=proof['id'],generation=proof['generation'],rule_sha256=digest(proof))
    dependencies = {d['node_guid']:d for d in graph['function_dependencies']}
    op_by_node = {r['node']:r for r in operators['instances']}
    program, defaults, writes, calls = [], [], [], []
    for ordinal,n in enumerate(nodes):
        if n['index'] != ordinal:
            raise ValueError('SHAPE_PARENT_NODE_INDEX_CHANGED')
        cls, properties = n['class'], shared.properties(n)
        if cls == 'EdGraphNode_Comment':
            continue
        inputs = [p for p in n['pins'] if p['direction']=='INPUT' and p['name']!='Add']
        outputs = [p for p in n['pins'] if p['direction']=='OUTPUT' and p['name']!='Add']
        if properties['EnabledState'] != 'Enabled':
            raise ValueError('SHAPE_PARENT_NODE_ENABLE_RULE_REQUIRED')
        for pin in inputs:
            if len(pin['linked_pin_keys']) > 1 or any(
                    link not in pins or pins[link]['direction']!='OUTPUT'
                    for link in pin['linked_pin_keys']):
                raise ValueError('SHAPE_PARENT_TYPED_SOURCE_EDGE_INVALID')
        row = dict(node=n['index'],class_name=cls,inputs=inputs,outputs=outputs)
        if cls == 'NiagaraNodeOp':
            op = op_by_node[n['index']]; native = operators['operators'][op['operation']]
            row.update(operation=op['operation'],all_static=op['all_static'],
                hlsl=native['expressions'],added_input_format=native['added_input_format'],
                source_block_sha256=native['source_block_sha256'],
                rule='Source pin-order operands and native typed/static resolver; variadic operations use CreateHlslForAddedInputs left fold. Normalize/divide/negative/NaN behavior is not artistically repaired')
        elif cls == 'NiagaraNodeParameterMapGet':
            association = dict(re.findall(r'\(([A-F0-9]{32}), ([A-F0-9]{32})\)',properties['PinOutputToPinDefaultPersistentId']))
            by_guid = {persistent[p['key']]:p for p in n['pins'] if p['key'] in persistent}
            row['reads'] = []
            for output in outputs:
                default = by_guid.get(association.get(persistent.get(output['key'])))
                if default is None or default['direction']!='INPUT':
                    raise ValueError('SHAPE_PARENT_PERSISTENT_DEFAULT_MISSING')
                bound = dict(output=output['key'],name=output['name'],default=default['key'])
                row['reads'].append(bound);defaults.append(bound)
            row['rule']='Compile source map first; aliased variable reads use prior source write/history or connected PersistentGuid fallback. RI override wins when native compile policy supplies it. Lazy default traversal follows BeginDefaults, not arbitrary SourceMap or adjacency; blank typed values use registered schema defaults'
        elif cls == 'NiagaraNodeParameterMapSet':
            if not inputs or not inputs[0]['linked_pin_keys']:
                raise ValueError('SHAPE_PARENT_STATE_MAP_SOURCE_MISSING')
            row['writes'] = [dict(name=p['name'],value=p['key']) for p in inputs[1:]]
            writes.append(dict(node=n['index'],writes=row['writes']))
            row['rule']='Native culling recorded before predecessor compilation; source map then nonculled enabled values compile in saved order. Aliased writes update same map history/chunks; external constants/engine-managed attributes reject. No transactional simultaneous-write or eager disconnected-call execution inferred'
        elif cls == 'NiagaraNodeConvert':
            by_guid = {p['guid']:p for p in n['pins']};connections = []
            for entry in array_entries(properties['Connections']):
                fields = struct_fields(entry)
                source = by_guid.get(fields.get('SourcePinId'));target = by_guid.get(fields.get('DestinationPinId'))
                if not source or not target or source['direction']!='INPUT' or target['direction']!='OUTPUT':
                    raise ValueError('SHAPE_PARENT_COMPONENT_CONVERSION_BINDING_CHANGED')
                connections.append(dict(source=source['key'],source_path=fields['SourcePath'],
                    destination=target['key'],destination_path=fields['DestinationPath']))
            if not connections:
                raise ValueError('SHAPE_PARENT_COMPONENT_CONVERSION_EMPTY')
            row.update(connections=connections,
                rule='Exact PinId/SourcePath/DestinationPath; native ConditionPropertyPath and GenerateAssignment apply source/destination types. Create each connected output and assign components; no guessed broadcast/swizzle or normalization')
        elif cls == 'NiagaraNodeReroute':
            if len(inputs)!=len(outputs):
                raise ValueError('SHAPE_PARENT_REROUTE_ARITY_CHANGED')
            row['rule']='Output i is native CompilePin(input i); identity only, no state or sample'
        elif cls == 'NiagaraNodeInput':
            row.update(declaration={k:properties[k] for k in ('Input','Usage','ExposureOptions','DataInterface')},
                rule='Actual exposed function argument when available; missing argument uses connected local default then DI registration or typed constant. Otherwise native Parameter/SystemConstant/Attribute/TranslatorConstant/RI dispatch; BeginDefaults is a separate incoming state namespace')
        elif cls == 'NiagaraNodeOutput':
            row['rule']='Compile actual output input pins in source order and native Translator.Output; graph root is not a fabricated final particle attribute write'
        elif cls == 'NiagaraNodeFunctionCall':
            dependency = dependencies.get(n['guid'])
            if dependency is None:
                raise ValueError('SHAPE_PARENT_CALL_SOURCE_IDENTITY_MISSING')
            actual_scripts = references(properties['FunctionScript'])
            if (actual_scripts != ([dependency['script_path']] if dependency['script_path'] else []) or
                    properties['SelectedScriptVersion'] != dependency['selected_version']):
                raise ValueError('SHAPE_PARENT_CALL_DEPENDENCY_SOURCE_CHANGED')
            if dependency['script_path']:
                suffix = dependency['script_path']+'@'+dependency['selected_version']
                matches = [k for k in children if k.split('::',1)[1]==suffix]
            else:
                matches = [k for k in children if ':'+n['guid']+':' in k]
            if len(matches)!=1:
                raise ValueError('SHAPE_PARENT_CALL_CHILD_JOIN_AMBIGUOUS:'+str(dependency))
            row.update(callee=matches[0],child_proof=children[matches[0]],
                static_propagation=properties['PropagatedStaticSwitchParameters'],
                function_specifiers=properties['FunctionSpecifiers'],signature=properties['Signature'],
                rule='Exact saved argument pins, selected version and child source algorithm. Native FunctionCall Compile binds caller constants/alias/function context and DI signature; no per-name default implementation or invented RNG invocations')
            calls.append(dict(node=n['index'],callee=matches[0]))
        elif cls == 'NiagaraNodeStaticSwitch':
            descriptor = struct_fields(properties['SwitchTypeData'])
            row.update(selector=properties['InputParameterName'],descriptor=descriptor,
                native_default_type='Bool',options=int(properties['NumOptionsPerVariable']),
                rule='Native constructor defaults Bool/Enum=null; empty descriptor is NOT an unknown enum. Compiler SwitchConstant or actual propagated function/pin constant selects source branch. Bool true chooses first half, false second; integer clamps to valid group; enum uses native option-count/index checks. Only selected input group compiles; absent required static constant is an error, not false')
        elif cls == 'NiagaraNodeSelect':
            selectors = [p for p in inputs if persistent.get(p['key'])==properties['SelectorPinGuid']]
            if len(selectors)!=1:
                raise ValueError('SHAPE_PARENT_RUNTIME_SELECTOR_GUID_JOIN_MISSING')
            row.update(selector=selectors[0]['key'],selector_type=properties['SelectorPinType'],
                options=int(properties['NumOptionsPerVariable']),
                rule='Native options compiled in source pin order. Bool option values1,0; integer/enum native option table retained. Typed-zero output initialized then matching selector branch assigns it; no match leaves native default. This is runtime selection, not StaticSwitch culling')
        elif cls == 'NiagaraNodeIf':
            by_guid = {persistent[p['key']]:p for p in n['pins'] if p['key'] in persistent}
            condition = by_guid.get(properties['ConditionPinGuid'])
            if not condition or condition['direction']!='INPUT':
                raise ValueError('SHAPE_PARENT_IF_CONDITION_GUID_JOIN_MISSING')
            branches=[]
            for entry in array_entries(properties['PathAssociatedPinGuids']):
                fields=struct_fields(entry)
                if any(guid not in by_guid for guid in fields.values()):
                    raise ValueError('SHAPE_PARENT_IF_PATH_GUID_JOIN_MISSING')
                branches.append({k:by_guid[v]['key'] for k,v in fields.items()})
            row.update(condition=condition['key'],branches=branches,
                rule='Compile condition then true/false source paths; native Translator.If declares result and source codechunk conditional assignments. Compile order is not an assertion that both RNG paths execute at runtime')
        else:
            raise ValueError('SHAPE_PARENT_NODE_SEMANTICS_UNASSESSED:'+cls)
        row['inputs'] = [p['key'] for p in inputs]
        row['outputs'] = [p['key'] for p in outputs]
        program.append(row)
    types, pin_definitions = {}, {}
    for key, pin in pins.items():
        type_id = digest(pin['type'])
        types[type_id] = pin['type']
        pin_definitions[key] = {k:v for k,v in pin.items() if k!='type'}
        pin_definitions[key]['type_ref'] = type_id
    return dict(schema='SOLUM_UE511_SHAPE_SOURCE_PROGRAM_V1',commit=COMMIT,
        graph_sha256=SHAPE_SPEC[0],projection_sha256=PROJECTIONS[SHAPE],
        pin_map_sha256=PIN_MAP_SHA,sources=sources,program=program,children=children,
        pin_definitions=pin_definitions,type_definitions=types,
        reads=defaults,state_writes=writes,calls=calls,gaps=[],proof_credit=0,
        scheduling='Source CompilePin follows actual first linked output or typed default. CompileOutputPin updates static constants, uses source codechunk cache per function context and emits bound node outputs. This does NOT cache random samples across invocations. Function/map aliases and culling must precede native emitted call scheduling; exact child RNG counter/seed contracts remain in each bound proof',
        source_state='Spawn/update and Script.Context compiler switches retain exact input groups. Stored Local/Module/StackContext shape position/vector/normal/tangent writes and all transform/pivot/scaling inputs remain source edges; no simplified generic sphere/box substitute',
        execution='NOT_TESTED',visual='NOT_TESTED')


def publish_shape_parent_source(data, graph, source_dir, packet):
    from ue_stage2_status_ready import digest
    if digest(shape_parent_source_program(data,graph,source_dir))!=digest(packet) or packet['gaps']:
        raise ValueError('SHAPE_PARENT_SOURCE_PROGRAM_CHANGED')
    rule=dict(
        inputs='Exact771-node selected parent source program and20 independently proven child versions/DI signatures; actual current caller InputMap/BeginDefaults, compiler usage/context/localspace/static values, RI overrides and resource/random-state ports',
        defaults_overrides='Every MapGet fallback joined individually by fresh PersistentGuid, including duplicate variable names. Current prior writes and actual caller overrides win; source DI/matrix/integer/float/bool defaults follow native typed schema, not catalogue guesses',
        branch='All saved branch groups retained with source static/runtime selector distinction. Compiler SwitchConstant is not inferred from displayed UndefinedParameter label. Unknown required caller static/enum/DI input cannot select an invented branch',
        ordering=packet['scheduling'],time='Invocation/usage and explicit source current/stored-state reads; no fixed phase clock or repeated preparation on each shape query inferred',
        units='Source native math,angles/matrices and caller UE-unit dimensions; normalized-turn Sine/Cosine use TWO_PI/Period whereas Radians functions do not. Native clamp/negative/zero behavior retained',
        space='Exact source graph transform order/type,offset/rotation/scale modes,pivots,current owner/localspace and source tangent/normal construction. Position uses native w1 and vector w0; no forced normalization or distanceLOD',
        rng='Bound source child seeded/unseeded random rules and codechunk/calling-context scheduling. ExecutionIndex/current random states are inputs,not independent recreated streams',
        state=packet['source_state'],outputs='OutputMap with exact selected aliased state writes; source program only,not generated SOLUM mesh or live samples',
        side_effects='Native state writes and DI queries only on selected source paths; comments/disconnected/cull branches do not become work',
        resource_binding=dict(shared_packet_field='stage2_warrior_shape_source_program_v1',packet_sha256=digest(packet),graph_sha256=SHAPE_SPEC[0],pin_map_sha256=PIN_MAP_SHA),
        typed_external_inputs='Actual source invocation frame: incoming/initial particle data,current compiler/enum/static values,current matrices and scalar/DI parameters,determinism/seed/execindex. Missing inputs reject; no inferred world values',
        proof_scope='PARAMETRIC_SELECTED_PARENT_SOURCE_ALGORITHM_NOT_SOLUM_LOWERING_OR_DEVICE_EXECUTION',execution='NOT_TESTED',visual='NOT_TESTED')
    data['stage2_warrior_shape_source_program_v1']=packet
    publish_version_proof(data,SHAPE,VERSION,rule,
        ['UE_COMMIT:'+COMMIT,'UE_EDITOR_GRAPH:'+SHAPE_SPEC[0],'SOURCE_PROGRAM_SHA256:'+digest(packet)]
        +[name+':sha256='+value[1] for name,value in packet['sources'].items()],
        ['test_ue_stage2_shape_box_completion_contract.py:ParentSourceTests'],
        'ue_stage2_shape_parent_source_program_v1')


def build_proof(data, graphs, source_dir):
    """Only updates the supplied in-memory ledger; caller owns publication."""
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT or set(graphs) != set(SPECS):
        raise ValueError("SHAPE_BOX_SOURCE_IDENTITY_CHANGED")
    sources = verify_source(source_dir)
    items = data["stage2_active_dependency_worklist"]["items"]
    for key in SPECS:
        summary = items[key]["source_graph"]
        if (summary["graph_sha256"], summary["node_count"], summary["function_dependency_count"],
                bool(summary["custom_hlsl_nodes"])) != SPECS[key]:
            raise ValueError("SHAPE_BOX_GRAPH_IDENTITY_CHANGED:" + key)
        verify_graph(key, graphs[key])
        if sorted(items[key]["control"]["outgoing_graph_edges"]) != sorted(items[child]["control"]["id"] for child in CHILDREN[key]):
            raise ValueError("SHAPE_BOX_DEPENDENCY_CHANGED:" + key)
        for child in CHILDREN[key]:
            if child != INLINE and not version_rule_proven(items[child]["control"]["version_proofs"][VERSION]):
                raise ValueError("SHAPE_BOX_CHILD_NOT_PROVEN:" + child)
    custom = shared.properties(graphs[BOX]["nodes"][3])
    if (hashlib.sha256(custom["CustomHlsl"].encode()).hexdigest() != CODE_SHA or
            items[INLINE]["code_sha256"] != CODE_SHA or
            custom["AbsoluteIncludeFilePaths"] != "" or custom["VirtualIncludeFilePaths"] != ""):
        raise ValueError("SHAPE_BOX_INLINE_BODY_OR_INCLUDES_CHANGED")
    # Validate every candidate before modifying even the in-memory proof set.
    rules = {INLINE: inline_contract(), BOX: box_contract(graphs[BOX]),
             POSITION: position_contract(data, graphs[POSITION])}
    source_refs = ["UE5.1.1:" + name + ":source_sha256=" + entry[1] for name, entry in sources.items()]
    for key in (INLINE, BOX, POSITION):
        refs = list(source_refs)
        owner = BOX if key == INLINE else key
        refs += ["UE_EDITOR_GRAPH:" + SPECS[owner][0], "SEMANTIC_PROJECTION_SHA256:" + PROJECTIONS[owner]]
        if key in (INLINE, BOX):
            refs += ["CUSTOM_HLSL_SHA256:" + CODE_SHA]
        if key == POSITION:
            refs += ["CURRENT_PIN_MAP_SHA256:" + PIN_MAP_SHA]
        refs += ["CHILD_VERSION_PROOF:" + items[child]["control"]["version_proofs"][VERSION]["id"] for child in CHILDREN.get(key, ())]
        if not version_rule_proven(items[key]["control"]["version_proofs"][VERSION]):
            publish_version_proof(data, key, VERSION, rules[key], refs,
                                  ["tools/ue_asset_tool/tests/test_ue_stage2_shape_box_completion_contract.py"],
                                  "ue_stage2_shape_box_completion_contract_v1")
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--editor-archive", type=Path, required=True)
    parser.add_argument("--ue-source", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.requirements.read_bytes())
    before = data["stage2_status_ready_v1"]["proven_effect_links"]
    try:
        result = build_proof(data, shared.load_graphs(data, args.editor_archive, SPECS), args.ue_source)
    except (ValueError, KeyError, OSError) as error:
        print(json.dumps({"OWNER": "ue_stage2_shape_box_completion_contract", "REASON_CODE": str(error),
                          "INPUT_STATE": "PINNED_LEDGER_GRAPH_SOURCE_BUNDLE", "EXPECTED": "ALL_CANDIDATE_SOURCE_CHECKS_PASS",
                          "ACTUAL": "SOURCE_BUNDLE_REJECTED", "ACTION_TAKEN": "NO_DISK_WRITE_NO_PARENT_CERTIFICATION"}))
        raise SystemExit(2)
    after = result["stage2_status_ready_v1"]["proven_effect_links"]
    print(json.dumps({"status": "DRY_SOURCE_CONTRACT_CHECKED", "written": False,
                      "strict_before": before, "strict_after": after, "delta": after-before,
                      "shape_parent": "UNASSESSED", "runtime": "NOT_TESTED", "visual": "NOT_TESTED"}))


if __name__ == "__main__":
    main()
