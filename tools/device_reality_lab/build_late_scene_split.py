#!/usr/bin/env python3
"""PROBE: split a certified *existing* opaque subsurface SPIR-V, not an invented BRDF.

One compiled capability signature is lowered in V1. The signature (not an asset name)
is the admission certificate; every other program stays SOURCE. The original main
lighting suffix and its functions are copied. Position/shadow/flags remain FP32;
bounded material/direction data uses FP16 MRTs. Visual equivalence needs device proof.
No extraction, asset cooking, model downloads or native build occurs here.
"""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess


def run(*args):
    return subprocess.check_output(args, text=True)


def parse(line):
    m = re.match(r'\s*(%\w+) = (Op\w+)\s*(.*)', line)
    return (m[1], m[2], m[3].split()) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--source', type=pathlib.Path, required=True)
    ap.add_argument('--output', type=pathlib.Path, required=True)
    a = ap.parse_args()
    raw = a.source.read_bytes()
    fnv = 14695981039346656037
    for byte in raw:
        fnv = ((fnv ^ byte) * 1099511628211) & ((1 << 64) - 1)
    # This certificate identifies an actual post-specialization SOURCE program.
    # Features: opaque, instanced, subsurface, normal/baseAO/specular textures,
    # double-sided, current interaction, directional shadow+IBL+AO+fog.
    assert fnv == 0x530393d2c34d6d0c, 'UNSUPPORTED_COMPILED_CAPABILITY_SIGNATURE_SOURCE'
    a.output.mkdir(parents=True, exist_ok=True)
    lowered = a.output/'source_inlined.spv'
    run('spirv-opt','--inline-entry-points-exhaustive','--eliminate-dead-functions',
        '--eliminate-local-single-block','--eliminate-local-single-store',
        '--scalar-replacement=100','--simplify-instructions',
        '--eliminate-dead-code-aggressive',str(a.source),'-o',str(lowered))
    lines = run('spirv-dis', str(lowered)).splitlines()
    assert not any('OpKill' in x for x in lines), 'OPAQUE_CONTRACT_REQUIRED'
    begin = next(i for i, x in enumerate(lines) if ' OpFunction ' in x)
    cut = next(i + 1 for i, x in enumerate(lines) if '%10671 = OpImageSampleImplicitLod' in x)
    end = next(i for i in range(cut, len(lines)) if 'OpFunctionEnd' in lines[i])
    original_suffix_sha = hashlib.sha256('\n'.join(lines[cut:end]).encode()).hexdigest()

    # Fold only constructor/extract aliases. No floating-point arithmetic is changed.
    aliases, definitions, folded = {}, {}, []
    def resolve(v):
        while v in aliases:
            v = aliases[v]
        return v
    for line in lines:
        rec = parse(line)
        if rec:
            key, op, args = rec
            args = [resolve(x) for x in args]
            if op == 'OpCompositeExtract':
                parent = definitions.get(args[1])
                if parent and parent[0] == 'OpCompositeConstruct' and len(args) == 3:
                    aliases[key] = parent[1][int(args[2]) + 1]
                    line = ''
            if key not in aliases:
                definitions[key] = (op, args)
                line = f'{key} = {op} ' + ' '.join(args)
        else:
            line = re.sub(r'%\w+', lambda m: resolve(m[0]), line)
        folded.append(line)
    # Rewrite every operand/decorate after all aliases are known, without redefining IDs.
    for i, line in enumerate(folded):
        rec = parse(line)
        if rec:
            key, op, args = rec
            folded[i] = f'{key} = {op} ' + ' '.join(resolve(x) for x in args)
        elif 'OpDecorate' not in line and 'OpName' not in line:
            folded[i] = re.sub(r'%\w+', lambda m: resolve(m[0]), line)
    # Decoration on a removed alias can be discarded, not applied to shared constants.
    folded = [x if not any(re.match(r'\s*Op(?:Decorate|Name) '+re.escape(k)+r'\b', x)
                          for k in aliases) else '' for x in folded]
    defs = {rec[0]: (i, rec[1], rec[2]) for i, x in enumerate(folded) if (rec := parse(x))}
    suffix = folded[cut:end]
    used = set(re.findall(r'%\w+', '\n'.join(suffix)))
    live = [k for k, (i, op, _) in defs.items()
            if begin <= i < cut and k in used and op not in ('OpVariable', 'OpLabel')]
    # The exact reflection is re-evaluated once from the very same stored inputs.
    reflect_id = '%12533'
    live.remove(reflect_id)
    # The residual material parameter is only read at ambientOcclusion member4.
    # Tangent-space normal member13 is dead AFTER prepareMaterial has produced
    # the actual world-space normal. Prove this on the compiled function first.
    material_uses = [x for x in folded[end+1:] if '%3878' in x]
    assert all('OpFunctionParameter' in x or re.search(r'OpCompositeExtract %float %3878 4$', x)
               for x in material_uses), 'UNSUPPORTED_RESIDUAL_MATERIAL_MEMBER'
    live.remove('%23881')
    globals_to_save = ['%4175', '%5396', '%5588', '%3594', '%3175', '%3855', '%5562']
    slots, prod, restore = [], [], []
    serial = 0
    def ident():
        nonlocal serial
        serial += 1
        return f'%sl_{serial}'
    def width(typ):
        op, args = defs[typ][1:]
        if op in ('OpTypeFloat', 'OpTypeInt'): return 1
        if op == 'OpTypeVector': return int(args[1])
        raise AssertionError(f'NON_COMPACT_LIVE_TYPE:{typ}:{op}:{args}')
    def save(value, typ, destination, private=False):
        count = width(typ)
        base_type = defs[typ][2][0] if count > 1 else typ
        floats = []
        # A sampled specular texel is consumed only through its red channel.
        # Don't transfer unused components; reconstruct them as zero.
        red_only = value == '%10671'
        for j in range(count):
            if red_only and j > 0:
                floats.append(('%float_0','%float_0'))
                continue
            scalar = value
            if count > 1:
                scalar = ident()
                prod.append(f'{scalar} = OpCompositeExtract {base_type} {value} {j}')
            if defs[base_type][1] == 'OpTypeInt':
                asfloat = ident()
                prod.append(f'{asfloat} = OpConvertSToF %float {scalar}')
                scalar = asfloat
            slot = len(slots)
            slots.append({'value': destination, 'component': j, 'type': base_type})
            loaded = ident()
            restore.append(f'{loaded} = OpCompositeExtract %float %sl_read{slot//4} {slot%4}')
            if defs[base_type][1] == 'OpTypeInt':
                converted = ident()
                restore.append(f'{converted} = OpConvertFToS {base_type} {loaded}')
                loaded = converted
            floats.append((scalar, loaded))
        dst = ident() if private else destination
        if count == 1:
            restore.append(f'{dst} = OpCopyObject {typ} {floats[0][1]}')
        else:
            restore.append(f'{dst} = OpCompositeConstruct {typ} ' + ' '.join(x[1] for x in floats))
        if private: restore.append(f'OpStore {destination} {dst}')
        return [x[0] for j,x in enumerate(floats) if not red_only or j == 0]
    values = []
    def save_global(key):
        ptr_type = defs[key][2][0]
        typ = defs[ptr_type][2][1]
        loaded = ident()
        prod.append(f'{loaded} = OpLoad {typ} {key}')
        return save(loaded, typ, key, private=True)
    # First three MRTs preserve high precision for world/shadow coordinates,
    # viewport and flags (Filament flagsChannels is currently at most 0x3fff).
    for key in ('%5588', '%5562', '%4175'):
        values += save_global(key)
    values += save('%13672', defs['%13672'][2][0], '%13672')
    while len(values) < 12:
        values.append('%float_0')
        slots.append({'value': 'padding', 'type': '%float'})
    for key in live:
        if key != '%13672': values += save(key, defs[key][2][0], key)
    for key in globals_to_save:
        if key not in ('%5588','%5562','%4175'): values += save_global(key)
    assert len(values) <= 27, f'SURFACE_PAYLOAD_EXCEEDS_7_MRT:{len(values)}'
    # Normal/spec/base material values are quantized, no PBR feature is removed.
    # This is a perceptual PROBE, not a claim of bit-exact radiance.
    count = 7
    values += ['%float_0'] * (count*4 - 1 - len(values)) + ['%float_1']
    for i in range(count):
        prod += [f'%sl_pack{i} = OpCompositeConstruct %v4float '+' '.join(values[i*4:i*4+4]),
                 f'OpStore %sl_out{i} %sl_pack{i}']
    prod += ['OpStore %3647 %sl_zero4', 'OpReturn', 'OpFunctionEnd']
    restore += ['%sl_view = OpLoad %v3float %3594',
                '%sl_normal = OpLoad %v3float %3175',
                '%sl_negview = OpFNegate %v3float %sl_view',
                f'{reflect_id} = OpExtInst %v3float %1 Reflect %sl_negview %sl_normal']
    restore += ['%23881 = OpCopyObject %v3float %sl_neutral3']
    # Use original private variables, no derivative/normal-map recomputation.
    a.output.mkdir(parents=True, exist_ok=True)
    def compile_shader(name, preamble, body, is_consumer):
        prefix = list(folded[:begin])
        if is_consumer:
            prefix.insert(0, 'OpCapability InputAttachment')
            prefix = [x for x in prefix if not re.match(r'\s*OpDecorate %5562 ', x)]
            # The former interpolated shadow position is a current stored value.
            prefix = [x.replace('%5562 = OpVariable %_ptr_Input_v4float Input',
                                '%sl_ptrPrivate4 = OpTypePointer Private %v4float\n%5562 = OpVariable %sl_ptrPrivate4 Private') for x in prefix]
        declarations, annotations = preamble
        type_index = next(i for i,x in enumerate(prefix) if 'OpType' in x)
        prefix[type_index:type_index] = annotations
        prefix += declarations
        for i,x in enumerate(prefix):
            if 'OpEntryPoint Fragment' in x:
                # Optimizer removes unused original inputs. %5562 is now Private.
                if is_consumer: x = re.sub(r' %5562\b', '', x)
                else: x += ' '+' '.join(f'%sl_out{k}' for k in range(count))
                prefix[i] = x
        text = '\n'.join(prefix + body + folded[end+1:]) + '\n'
        defined = set(re.findall(r'^\s*(%\w+) = ',text,re.M))
        text = '\n'.join(x for x in text.splitlines()
                         if not (m:=re.match(r'\s*Op(?:Decorate|Name) (%\w+)',x))
                         or m[1] in defined)+'\n'
        asm = a.output / f'{name}.spvasm'
        asm.write_text(text)
        out = a.output / f'{name}.spv'
        run('spirv-as','--target-env','vulkan1.1',str(asm),'-o',str(out))
        run('spirv-val','--target-env','vulkan1.1',str(out))
        run('spirv-opt','--eliminate-dead-functions','--eliminate-dead-code-aggressive',
            '--simplify-instructions','--eliminate-dead-code-aggressive',str(out),'-o',str(out))
        run('spirv-val','--target-env','vulkan1.1',str(out))
        return out
    common = ['%sl_zero4 = OpConstantComposite %v4float %float_0 %float_0 %float_0 %float_0',
              '%sl_neutral3 = OpConstantComposite %v3float %float_0 %float_0 %float_1']
    outs = [f'%sl_out{i} = OpVariable %_ptr_Output_v4float Output' for i in range(count)]
    dec = [f'OpDecorate %sl_out{i} Location {i+1}' for i in range(count)]
    producer = compile_shader('producer', (common+outs,dec), folded[begin:cut]+prod, False)
    entries = [folded[begin], '%sl_entry = OpLabel']
    entries += [x for x in folded[begin:cut] if 'OpVariable' in x]
    for i in range(count):
        entries += [f'%sl_img{i} = OpLoad %sl_image %sl_in{i}',
                    f'%sl_read{i} = OpImageRead %v4float %sl_img{i} %sl_coord']
    entries += ['%sl_valid = OpCompositeExtract %float %sl_read6 3',
                '%sl_ok = OpFOrdEqual %bool %sl_valid %float_1',
                'OpSelectionMerge %sl_body None', 'OpBranchConditional %sl_ok %sl_body %sl_skip',
                '%sl_skip = OpLabel','OpKill','%sl_body = OpLabel']
    suffix = [re.sub(r'%21519\b','%sl_body',x) for x in suffix]
    in_decs = ['%sl_image = OpTypeImage %float SubpassData 0 0 0 2 Unknown',
               '%sl_imageptr = OpTypePointer UniformConstant %sl_image',
               '%sl_v2int = OpTypeVector %int 2',
               '%sl_coord = OpConstantComposite %sl_v2int %int_0 %int_0']
    in_decs += [f'%sl_in{i} = OpVariable %sl_imageptr UniformConstant' for i in range(count)]
    in_annotations = [x for i in range(count) for x in
                      [f'OpDecorate %sl_in{i} DescriptorSet 3',
                       f'OpDecorate %sl_in{i} Binding {i}',
                       f'OpDecorate %sl_in{i} InputAttachmentIndex {i}']]
    consumer = compile_shader('consumer', (common+in_decs,in_annotations),
                              entries+restore+suffix+['OpFunctionEnd'], True)
    consumer_dis = run('spirv-dis',str(consumer))
    # No dependency on the last draw's object/material uniforms is allowed.
    assert not re.search(r'OpDecorate %\w+ DescriptorSet [12]\b',consumer_dis), 'PER_OBJECT_OR_MATERIAL_RESIDUAL'
    assert not re.search(r'OpDecorate %\w+ Location [1-9]\b',consumer_dis), 'UNRESTORED_GEOMETRY_VARYING'
    vs = a.output/'fullscreen.vert'
    vs.write_text('#version 450\nvoid main(){vec2 p=vec2((gl_VertexIndex<<1)&2,gl_VertexIndex&2);gl_Position=vec4(p*2.-1.,0.,1.);}\n')
    run('glslangValidator','-V',str(vs),'-o',str(a.output/'fullscreen.spv'))
    run('spirv-val',str(a.output/'fullscreen.spv'))
    receipt = dict(schema='solum.late_scene_split/v1',oracleOnly=True,
                   sourceSha256=hashlib.sha256(raw).hexdigest(), sourceProgramFNV=f'{fnv:016x}',
                   copiedOriginalLightingSuffixSha256=original_suffix_sha,
                   compiledCapability='OPAQUE_INSTANCED_SUBSURFACE_NORMAL_BASE_AO_SPECULAR_CURRENT',
                   materialNamesUsedForAdmission=False, assetNamesUsed=False,
                   surfaceFloats=len(slots), attachmentCount=count, bytesPerPixel=80,
                   formats=['RGBA32F']*3+['RGBA16F']*4,
                   precision='CURRENT_POSITION_SHADOW_FP32_MATERIAL_DIRECTION_FP16',
                   slots=slots, producerSha256=hashlib.sha256(producer.read_bytes()).hexdigest(),
                   consumerSha256=hashlib.sha256(consumer.read_bytes()).hexdigest(),
                   originalLightingFunctionsCopied=True, perObjectConsumerResidual=False,
                   quality='DEVICE_NOT_TESTED', performance='DEVICE_NOT_TESTED')
    (a.output/'split_receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    (a.output/'certificate.txt').write_text(f'{fnv:016x}\n')
    print(json.dumps(receipt,indent=2))


if __name__ == '__main__': main()
