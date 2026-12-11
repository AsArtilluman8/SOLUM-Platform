#!/usr/bin/env python3
"""Bounded diagnostic SPIR-V instrumentation, actual set-2 2D material reads only.

Preserves original instructions and decorations. Adds a sampling function after each supported
sample. Draw provenance is supplied by the native diagnostic descriptor. Does not reconstruct
SOURCE evaluation or assert that filtered-value replay equals texture execution.
"""
import argparse
import collections
import csv
import hashlib
import json
import math
import pathlib
import re
import struct
import subprocess


def instrument(path):
    text = subprocess.check_output(['spirv-dis', str(path)], text=True)
    lines = text.splitlines()
    defs = {}
    sets, bindings, locations, builtins = {}, {}, {}, {}
    for line in lines:
        m = re.match(r'\s*(%\S+) = (.+)', line)
        if m:
            defs[m[1]] = m[2].split()
        m = re.match(r'\s*OpDecorate (%\S+) (DescriptorSet|Binding|Location|BuiltIn) (\S+)', line)
        if m:
            target = {'DescriptorSet': sets, 'Binding': bindings,
                      'Location': locations, 'BuiltIn': builtins}[m[2]]
            target[m[1]] = m[3]
    def find(parts):
        return next((key for key, val in defs.items() if val == parts), None)
    void = find(['OpTypeVoid']); uint = find(['OpTypeInt','32','0'])
    flt = find(['OpTypeFloat','32']); boolean = find(['OpTypeBool'])
    if not all([void,uint,flt,boolean]):
        return {'status':'SKIPPED_NO_SURFACE_TYPES'}
    v2 = find(['OpTypeVector',flt,'2']); v4 = find(['OpTypeVector',flt,'4'])
    frag = next((v for v,b in builtins.items() if b == 'FragCoord'), None)
    if not v2 or not v4 or not frag:
        return {'status':'SKIPPED_NO_2D_FRAGMENT_INPUT'}
    if '3' in sets.values():
        return {'status':'BLOCKED_DESCRIPTOR_SET3_IN_USE'}
    def root(value):
        seen = set()
        while value in defs and value not in seen:
            seen.add(value); d = defs[value]
            if d[0] in ('OpLoad','OpAccessChain','OpInBoundsAccessChain'):
                value = d[2]
            elif d[0] == 'OpSampledImage': value = d[2]
            else: break
        return value
    sites = []
    for index,line in enumerate(lines):
        m = re.match(r'\s*(%\S+) = OpImageSampleImplicitLod (\S+) (\S+) (\S+)(.*)',line)
        if not m: continue
        result,result_type,sampler,uv,tail = m.groups()
        resource = root(sampler)
        if sets.get(resource) != '2': continue
        if result_type != v4 or defs.get(uv, ['',None])[1] != v2:
            continue
        tail = tail.split()
        if tail and (len(tail) != 2 or tail[0] != 'Bias'): continue
        sites.append({'line':index,'result':result,'uv':uv,
                      'bias':tail[1] if tail else '%tr_float0',
                      'binding':int(bindings[resource]),'resource':resource,
                      'site':len(sites),'resultId':result})
    if not sites: return {'status':'SKIPPED_NO_SUPPORTED_MATERIAL_READ'}
    declarations = [f'%tr_array = OpTypeRuntimeArray {uint}',
                    '%tr_block = OpTypeStruct %tr_array',
                    '%tr_ptr = OpTypePointer StorageBuffer %tr_block',
                    f'%tr_wordptr = OpTypePointer StorageBuffer {uint}',
                    '%tr_buffer = OpVariable %tr_ptr StorageBuffer',
                    f'%tr_function_type = OpTypeFunction {void} {v2} {v2} {v2} {v4} {flt} {uint} {uint}',
                    f'%tr_float0 = OpConstant {flt} 0']
    for i in sorted(set(range(65)) | {128,256,4096} | {s['binding'] for s in sites}):
        declarations.append(f'%tr_u{i} = OpConstant {uint} {i}')
    decorations = ['OpDecorate %tr_array ArrayStride 4',
                  'OpMemberDecorate %tr_block 0 Offset 0','OpDecorate %tr_block Block',
                  'OpDecorate %tr_buffer DescriptorSet 3','OpDecorate %tr_buffer Binding 0']
    func = [f'%tr_capture = OpFunction {void} None %tr_function_type',
            f'%tr_uv = OpFunctionParameter {v2}',f'%tr_dx = OpFunctionParameter {v2}',
            f'%tr_dy = OpFunctionParameter {v2}',f'%tr_value = OpFunctionParameter {v4}',
            f'%tr_bias = OpFunctionParameter {flt}', f'%tr_site = OpFunctionParameter {uint}',
            f'%tr_binding = OpFunctionParameter {uint}', '%tr_entry = OpLabel',
            f'%tr_coord = OpLoad {v4} {frag}',
            f'%tr_xf = OpCompositeExtract {flt} %tr_coord 0',
            f'%tr_yf = OpCompositeExtract {flt} %tr_coord 1',
            f'%tr_x = OpConvertFToU {uint} %tr_xf',f'%tr_y = OpConvertFToU {uint} %tr_yf',
            f'%tr_xmod = OpBitwiseAnd {uint} %tr_x %tr_u31',
            f'%tr_ymod = OpBitwiseAnd {uint} %tr_y %tr_u31',
            f'%tr_xok = OpULessThan {boolean} %tr_xmod %tr_u2',
            f'%tr_yok = OpULessThan {boolean} %tr_ymod %tr_u2',
            f'%tr_xyok = OpLogicalAnd {boolean} %tr_xok %tr_yok',
            '%tr_enableptr = OpAccessChain %tr_wordptr %tr_buffer %tr_u0 %tr_u1',
            f'%tr_enable = OpLoad {uint} %tr_enableptr',
            f'%tr_enabled = OpINotEqual {boolean} %tr_enable %tr_u0',
            f'%tr_take = OpLogicalAnd {boolean} %tr_xyok %tr_enabled',
            'OpSelectionMerge %tr_end None','OpBranchConditional %tr_take %tr_allocate %tr_end',
            '%tr_allocate = OpLabel',
            '%tr_countptr = OpAccessChain %tr_wordptr %tr_buffer %tr_u0 %tr_u0',
            f'%tr_slot = OpAtomicIAdd {uint} %tr_countptr %tr_u1 %tr_u0 %tr_u1',
            f'%tr_fits = OpULessThan {boolean} %tr_slot %tr_u128',
            'OpSelectionMerge %tr_done None','OpBranchConditional %tr_fits %tr_write %tr_done',
            '%tr_write = OpLabel',f'%tr_mul = OpIMul {uint} %tr_slot %tr_u32',
            f'%tr_base = OpIAdd {uint} %tr_mul %tr_u64']
    values = ['%tr_site','%tr_binding','%tr_x','%tr_y']
    for vec,n in [('%tr_uv',2),('%tr_dx',2),('%tr_dy',2)]:
        for j in range(n):
            name=f'%tr_comp{len(values)}'
            func += [f'{name} = OpCompositeExtract {flt} {vec} {j}',
                     f'{name}bits = OpBitcast {uint} {name}']
            values.append(name+'bits')
    func.append(f'%tr_biasbits = OpBitcast {uint} %tr_bias'); values.append('%tr_biasbits')
    front = next((v for v,b in builtins.items() if b == 'FrontFacing'),None)
    if front:
        func += [f'%tr_front = OpLoad {boolean} {front}',
                 f'%tr_frontuint = OpSelect {uint} %tr_front %tr_u1 %tr_u0']
        values.append('%tr_frontuint')
    else: values.append('%tr_u0')
    for j in range(4):
        func += [f'%tr_result{j} = OpCompositeExtract {flt} %tr_value {j}',
                 f'%tr_resultbits{j} = OpBitcast {uint} %tr_result{j}']
        values.append(f'%tr_resultbits{j}')
    input_map = []
    # Preserve raw execution inputs. Location semantics are described separately from source.
    for var,loc in sorted(locations.items(),key=lambda p:int(p[1])):
        d = defs.get(var,[])
        if len(d)<3 or d[0]!='OpVariable' or d[2]!='Input': continue
        ptr = defs[d[1]]; typ=ptr[2]; td=defs[typ]
        if td[0]=='OpTypeVector' and td[1]==flt: count=int(td[2]); scalar=flt
        elif td==['OpTypeInt','32','1'] or td==['OpTypeInt','32','0']: count=1; scalar=typ
        else: continue
        if int(loc) not in (6,7,8,10,11) or len(values)+count>32: continue
        name=f'%tr_input{loc}'; func.append(f'{name} = OpLoad {typ} {var}')
        input_map.append({'location':int(loc),'word':len(values),'components':count,'type':td})
        for j in range(count):
            component=name
            if count>1:
                component=f'{name}c{j}';func.append(f'{component} = OpCompositeExtract {scalar} {name} {j}')
            bits=f'{component}bits';func.append(f'{bits} = OpBitcast {uint} {component}')
            values.append(bits)
    values.extend(['%tr_u0']*(32-len(values)))
    for j,val in enumerate(values):
        func += [f'%tr_index{j} = OpIAdd {uint} %tr_base %tr_u{j}',
                 f'%tr_ptr{j} = OpAccessChain %tr_wordptr %tr_buffer %tr_u0 %tr_index{j}',
                 f'OpStore %tr_ptr{j} {val}']
    func += ['OpBranch %tr_done','%tr_done = OpLabel','OpBranch %tr_end',
             '%tr_end = OpLabel','OpReturn','OpFunctionEnd']
    for s in reversed(sites):
        k=s['site']
        call=[f'%tr_site_dx{k} = OpDPdx {v2} {s["uv"]}',
              f'%tr_site_dy{k} = OpDPdy {v2} {s["uv"]}',
              f'%tr_call{k} = OpFunctionCall {void} %tr_capture {s["uv"]} %tr_site_dx{k} '
              f'%tr_site_dy{k} {s["result"]} {s["bias"]} %tr_u{k} %tr_u{s["binding"]}']
        lines[s['line']+1:s['line']+1]=call
    first_type=next(i for i,l in enumerate(lines) if '= OpType' in l)
    lines[first_type:first_type]=decorations
    first_func=next(i for i,l in enumerate(lines) if '= OpFunction ' in l)
    lines[first_func:first_func]=declarations
    lines+=func
    assembly=path.with_suffix('.trace.spvasm')
    output=path.with_name(path.name.replace('.source.spv','.trace.spv'))
    assembly.write_text('\n'.join(lines)+'\n')
    subprocess.run(['spirv-as','--target-env','vulkan1.1',str(assembly),'-o',str(output)],check=True)
    subprocess.run(['spirv-val','--target-env','vulkan1.1',str(output)],check=True)
    return {'status':'INSTRUMENTED','sites':sites,'inputs':input_map,
            'sampling':'2x2 contiguous quad per32x32 pixels; per draw128 request cap; overflow invalidates',
            'scope':'set2 material implicit2D samples only; other samples unsupported',
            'primitiveIdentity':'native draw renderPrimitive handle + instance raw input if present',
            'surfaceAddress':'primitive/instance + exact UV/derivative/LOD bits, no quantization'}


def analyze_capture(path):
    """Inspect the existing bounded binary contract; never turn request counts into ms.

    Capture is BEFORE applyAlphaMask / evaluateMaterial. Helpers cannot be measured by
    these storage side effects. Overflowed draws retain a counter, not a representative
    record sample. These distinctions are mandatory for the late-lighting Gate B.
    """
    binary=(path/'requests.bin').read_bytes()
    if len(binary)<24:
        raise ValueError('TRACE_HEADER_TRUNCATED')
    magic,frame,draw_count,stride,words,capacity=struct.unpack_from('<6I',binary)
    if magic!=0x53545231 or words!=32 or stride<256+capacity*words*4:
        raise ValueError('TRACE_HEADER_CONTRACT_MISMATCH')
    if len(binary)!=24+(draw_count+1)*stride:
        raise ValueError('TRACE_BUFFER_SIZE_MISMATCH')
    metadata=json.loads((path/'instrumentation.json').read_text())
    with (path/'draws.tsv').open() as stream:
        rows=list(csv.DictReader(stream,delimiter='\t'))
    if len(rows)!=draw_count or [int(r['draw']) for r in rows]!=list(range(1,draw_count+1)):
        raise ValueError('TRACE_DRAW_JOIN_MISMATCH')
    programs={}; overflow=[]; all_pixels=set(); finite_errors=0
    for row in rows:
        draw=int(row['draw']); base=24+draw*stride
        count,enabled,record_draw,record_frame=struct.unpack_from('<4I',binary,base)
        if (enabled,record_draw,record_frame)!=(1,draw,frame):
            raise ValueError(f'TRACE_GENERATION_MISMATCH:{draw}')
        program=row['program']; info=metadata[program]
        if info['status']!='INSTRUMENTED':
            raise ValueError(f'TRACE_UNKNOWN_PROGRAM:{program}')
        if program not in programs:
            programs[program]={'programName':info['programName'],'draws':0,
                'requests':0,'storedRequests':0,'overflowDraws':0,
                'rasterFlags':collections.Counter(),'siteCounts':collections.Counter(),
                'site0Requests':0,'site0Pixels':set(),'blendDraws':0,
                'sampledPixelsByDrawInstanceQuad':collections.defaultdict(set)}
        stat=programs[program];flags=int(row['rasterFlags'])
        stat['draws']+=1;stat['requests']+=count;stat['storedRequests']+=min(count,capacity)
        stat['rasterFlags'][str(flags)]+=1;stat['blendDraws']+=bool(flags&4)
        if count>capacity:
            stat['overflowDraws']+=1
            overflow.append({'draw':draw,'program':program,'requests':count,'capacity':capacity})
        valid_sites={s['site'] for s in info['sites']}
        for index in range(min(count,capacity)):
            offset=base+256+index*128; record=struct.unpack_from('<32I',binary,offset)
            site,binding,x,y=record[:4]
            if site not in valid_sites or (x&31)>1 or (y&31)>1:
                raise ValueError(f'TRACE_RECORD_CONTRACT_MISMATCH:{draw}:{index}')
            if binding!=info['sites'][site]['binding']:
                raise ValueError(f'TRACE_SAMPLE_BINDING_MISMATCH:{draw}:{index}')
            values=struct.unpack_from('<7f',binary,offset+16)+struct.unpack_from('<4f',binary,offset+48)
            finite_errors+=sum(not math.isfinite(v) for v in values)
            stat['siteCounts'][str(site)]+=1
            if site==0:
                stat['site0Requests']+=1;stat['site0Pixels'].add((x,y));all_pixels.add((x,y))
                # This is draw+instance, NOT primitive triangle identity. A quad may
                # contain several triangles and rejected alpha; not hardware quad utilization.
                stat['sampledPixelsByDrawInstanceQuad'][(draw,record[27],x//2,y//2)].add((x,y))
    for stat in programs.values():
        pixels=stat.pop('site0Pixels');quads=stat.pop('sampledPixelsByDrawInstanceQuad')
        stat['uniqueSampledSite0Pixels']=len(pixels)
        stat['sampledDrawInstanceQuads']=len(quads)
        stat['observedPixelsPerDrawInstanceQuad']=sum(map(len,quads.values()))/len(quads) if quads else None
        stat['recordCoverage']='TRUNCATED_NOT_REPRESENTATIVE' if stat['overflowDraws'] else 'COMPLETE_FOR_FIXED_SAMPLING_GRID'
    return {'schema':'solum.main_request_trace_analysis/v1','frame':frame,
        'physicalDraws':draw_count,'bufferBytes':len(binary),'capacityPerDraw':capacity,
        'requestsSha256':hashlib.sha256(binary).hexdigest(),
        'totalSampleRequests':sum(s['requests'] for s in programs.values()),
        'storedSampleRequests':sum(s['storedRequests'] for s in programs.values()),
        'uniqueSampledSite0Pixels':len(all_pixels),'nonfiniteObservedValues':finite_errors,
        'overflow':overflow,'programs':programs,
        'captureContract':'PARTIAL_OVERFLOW' if overflow else 'PASS',
        'eligibleMainMs':None,'eligibleFinalSampleFraction':None,'helperLaneLightingCostMs':None,
        'forwardSourceRequiredFraction':None,'sceneAddedOverheadMs':None,
        'gateB':'BLOCKED_ELIGIBLE_LIGHTING_COST_UNMEASURED',
        'reason':'Actual material-read trace, not post-alpha lighting invocation/final-sample or helper-cost trace. '
            'Draw/texture-read fractions cannot be used as GPU-time fractions; instrumented run timings are contaminated.',
        'nativeConsumerAllowed':False,'performanceCreditMs':0}


def main():
    p=argparse.ArgumentParser();p.add_argument('directory',type=pathlib.Path)
    p.add_argument('--analyze-capture',action='store_true')
    p.add_argument('--output',type=pathlib.Path)
    a=p.parse_args()
    if a.analyze_capture:
        result=analyze_capture(a.directory)
        payload=json.dumps(result,indent=2)+'\n'
        if a.output:a.output.write_text(payload)
        print(payload)
        return
    result={}
    for path in sorted(a.directory.glob('*.source.spv')):
        r=instrument(path)
        r['programName']=path.with_name(path.name.replace('.source.spv','.name.txt')).read_text()
        result[path.stem.split('.')[0]]=r
    (a.directory/'instrumentation.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v['status'] for k,v in result.items()},indent=2))


if __name__=='__main__': main()
