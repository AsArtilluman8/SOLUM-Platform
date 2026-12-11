"""Bounded source-selected birth lowering; not another Niagara scheduler.

The existing evaluator owns graph selection/binding. This residual only keeps
live inputs and arithmetic instead of freezing a synthetic evaluation. Random
calls retain graph traversal order, explicitly NOT certified UE compiled order.
"""
import math
import struct


def ordered_spawn_calls(stage, *, allow_literal_module_overrides=False, bound_module_calls=(),
                        lower_linked_function_inputs=False):
    """Follow serialized parameter-map execution, never export/list order.

    This bounded direct-module chain does not certify compiled RNG ordering.
    Unsupported map mutations reject rather than disappearing from the stage.
    """
    nodes = {n["export_index"]: n for n in stage.get("nodes", [])}
    if len(nodes) != len(stage.get("nodes", [])):
        raise ValueError("SPAWN_CHAIN_DUPLICATE_NODE")
    incoming = {}
    for edge in stage.get("edges", []):
        key = (edge["target_node"], edge["target_pin"])
        if key in incoming:
            raise ValueError("SPAWN_CHAIN_AMBIGUOUS_INPUT")
        incoming[key] = (edge["source_node"], edge["source_pin"])
    outputs = [n for n in nodes.values() if n.get("class") == "NiagaraNodeOutput"]
    if len(outputs) != 1:
        raise ValueError("SPAWN_CHAIN_OUTPUT_UNVERIFIED")
    calls = {c["node"]: c for c in stage.get("function_calls", [])}
    if len(calls) != len(stage.get("function_calls", [])):
        raise ValueError("SPAWN_CHAIN_DUPLICATE_CALL")
    chain, visited = [], set()
    current = outputs[0]
    while True:
        index = current["export_index"]
        if index in visited:
            raise ValueError("SPAWN_CHAIN_CYCLE")
        visited.add(index)
        kind = current.get("class")
        if kind == "NiagaraNodeInput":
            break
        if kind == "NiagaraNodeFunctionCall":
            call = calls.get(current.get("object"))
            if call is None:
                raise ValueError("SPAWN_CHAIN_CALL_IDENTITY_MISSING")
            chain.append(call)
            inputs = [p for p in current.get("pins", [])
                      if p.get("direction") == "input" and p.get("name") == "InputMap"]
        elif kind == "NiagaraNodeOutput":
            inputs = [p for p in current.get("pins", []) if p.get("direction") == "input"]
        elif kind == "NiagaraNodeParameterMapSet" and allow_literal_module_overrides:
            # These writes are already evaluated by bind_callsite_parameters
            # in each source body. They are not another runtime dispatch.
            # Admit only consumed module inputs, not arbitrary state writes.
            # Spawn may request structural ordering of linked function inputs
            # only because its following source-body compiler lowers them.
            inputs = [p for p in current.get("pins", []) if p.get("direction") == "input"
                      and p.get("type", {}).get("object") == "/Script/Niagara.NiagaraParameterMap"]
            writes = [p for p in current.get("pins", []) if p.get("direction") == "input"
                      and p.get("type", {}).get("subcategory") == "ParameterPin"]
            names = {call.get("display_name") for call in chain}
            composed_names = {call.get("display_name") for call in calls.values()
                              if call.get("node") in bound_module_calls}
            assignments = [r for r in stage.get("typed_assignments", [])
                           if r.get("target_node") == index]
            if not writes or len(assignments) != len(writes):
                raise ValueError("SPAWN_CHAIN_MAP_OVERRIDE_NOT_BOUND")
            for pin in writes:
                matches = [r for r in assignments if r.get("target_pin") == pin.get("pin_id")]
                if (len(matches) != 1 or "." not in pin.get("name", "")
                        or matches[0].get("target_name") != pin.get("name")
                        or matches[0].get("target_type") != pin.get("type")):
                    raise ValueError("SPAWN_CHAIN_MAP_OVERRIDE_NOT_BOUND:" + str(pin.get("name")))
                row=matches[0];namespace=pin['name'].split('.',1)[0]
                literal=(namespace in names and pin.get('linked_count')==0
                    and row.get('source_kind')=='LITERAL_OVERRIDE' and row.get('literal')==pin.get('literal'))
                # Only already-composed source consumers can admit linked
                # callsite values/DI handles. Their producer must not become
                # a second dispatch, and ordinary emitter-state writes do
                # not acquire a certificate merely by being present in IR.
                linked=(namespace in composed_names and pin.get('linked_count')==1
                    and row.get('source_kind') in ('LINKED_CURVE_FUNCTION','CURVE_DATA_INTERFACE')
                    and row.get('source_node') in nodes
                    and incoming.get((index,pin['pin_id']))==(row['source_node'],row.get('source_pin')))
                source_node=nodes.get(row.get('source_node'),{})
                source_call=calls.get(source_node.get('object'),{})
                function_input=(lower_linked_function_inputs and namespace in names
                    and pin.get('linked_count')==1 and row.get('source_kind')=='LINKED_FUNCTION_UNEXECUTED'
                    and source_node.get('class')=='NiagaraNodeFunctionCall'
                    and row.get('source_function') is not None
                    and source_call.get('function_script')==row.get('source_function')
                    and source_call.get('selected_script_version')==row.get('source_function_version')
                    and incoming.get((index,pin['pin_id']))==(row['source_node'],row.get('source_pin')))
                if not (literal or linked or function_input):
                    raise ValueError("SPAWN_CHAIN_MAP_OVERRIDE_NOT_BOUND:" + str(pin.get("name")))
        else:
            raise ValueError("SPAWN_CHAIN_MAP_OPERATOR_UNLOWERED:" + str(kind))
        if len(inputs) != 1:
            raise ValueError("SPAWN_CHAIN_MAP_INPUT_UNVERIFIED")
        origin = incoming.get((index, inputs[0]["pin_id"]))
        if origin is None or origin[0] not in nodes:
            raise ValueError("SPAWN_CHAIN_LINK_MISSING")
        producer = nodes[origin[0]]
        pins = [p for p in producer.get("pins", []) if p.get("pin_id") == origin[1]]
        if len(pins) != 1 or pins[0].get("direction") != "output" \
                or (producer.get("class") == "NiagaraNodeFunctionCall"
                    and pins[0].get("name") != "OutputMap"):
            raise ValueError("SPAWN_CHAIN_PRODUCER_NOT_PARAMETER_MAP")
        current = producer
    return list(reversed(chain))


class Ref:
    def __init__(self, builder, register, width, kind):
        self.builder, self.register, self.width, self.kind = builder, register, width, kind

    def __deepcopy__(self, memo):
        return self  # immutable reference, including across nested parameter maps


def dynamic(value):
    return isinstance(value, Ref)


class Builder:
    def __init__(self, sim_target, *, reuse_constants=False, reuse_expressions=False):
        if sim_target not in ("ENiagaraSimTarget::GPUComputeSim", "ENiagaraSimTarget::CPUSim"):
            raise ValueError("BIRTH_PROGRAM_BACKEND_UNVERIFIED")
        self.sim_target = sim_target
        self.instructions = []
        self._constants = {} if reuse_constants else None
        self._expressions = {} if reuse_expressions else None

    def __deepcopy__(self, memo):
        return self

    def current_particle_field(self, name, width, kind='float', *, initial=False):
        if not isinstance(name,str) or not (name.startswith(('Particles.','Emitter.','System.','Engine.'))
                or name in ('DataInstance.Alive','Transient.ScalabilityExecutionState')):
            raise ValueError('CURRENT_PARTICLE_FIELD_IDENTITY_INVALID')
        return self.emit('INITIAL_PARTICLE_FIELD' if initial else 'CURRENT_PARTICLE_FIELD',
            width=width,kind=kind,source_field=name)

    def native_curve(self, receiver, index, channels):
        import re
        if (not isinstance(receiver,dict) or receiver.get('schema')!='solum.native-curve-current-receiver/v1'
                or receiver.get('channels')!=channels
                or not re.fullmatch(r'[/A-Za-z0-9_.:@|\-]{1,2048}',str(receiver.get('receiver','')))
                or not re.fullmatch(r'[0-9a-f]{64}',str(receiver.get('source_sha256','')))
                or any(type(receiver.get(k)) not in (int,float) or not math.isfinite(receiver[k])
                    for k in ('minimum','inverse','intervals'))
                or not 0<=receiver['intervals']<=4096 or receiver['intervals']!=int(receiver['intervals'])):
            raise ValueError('BIRTH_NATIVE_CURVE_RECEIVER_UNVERIFIED')
        value=self.ref(index)
        if value.kind!='float' or value.width!=1:
            raise ValueError('BIRTH_NATIVE_CURVE_INDEX_TYPE_INVALID')
        return self.emit('NATIVE_CURVE',(value,),width=channels,
            curve_receiver=receiver['receiver'],curve_source_sha256=receiver['source_sha256'],
            values=[receiver['minimum'],receiver['inverse'],receiver['intervals']])

    def emit(self, op, inputs=(), *, width=1, kind="float", **extra):
        args = [self.ref(v).register for v in inputs]
        # SSA references fix both value and evaluation inputs. Reuse only
        # explicitly pure expressions; owner/field reads and random draws
        # retain their original calls and ordering. Default legacy route stays
        # byte-identical. Resource sampling is deliberately excluded.
        pure = op in ('Numeric::Add','Numeric::Subtract','Numeric::Mul','Numeric::Div',
                      'PACK','COMPONENT','SELECT','SQRT','RSQRT','RCP','SIN','COS',
                      'NORMALIZE','POW','ACOS','ABS','FLOOR','NEGATE',
                      'CMP_GT','CMP_LT','CMP_LE','CMP_GE','CMP_EQ','CMP_NE')
        key = (op, tuple(args), width, kind, extra.get('component'))
        reusable = pure and not (set(extra)-{'component'}) and self._expressions is not None
        if reusable and key in self._expressions:
            return self._expressions[key]
        if len(self.instructions) >= 512 or width not in range(1, 5):
            raise ValueError("BIRTH_PROGRAM_BUDGET_EXCEEDED")
        register = len(self.instructions)
        self.instructions.append(dict(op=op, args=args, width=width, kind=kind, **extra))
        result = Ref(self, register, width, kind)
        if reusable:
            self._expressions[key] = result
        return result

    def ref(self, value):
        if isinstance(value, Ref):
            if value.builder is not self:
                raise ValueError("BIRTH_PROGRAM_MIXED_OWNERS")
            return value
        seq = list(value) if isinstance(value, (list, tuple)) else [value]
        if not seq or any(type(v) not in (int, float, bool) or not math.isfinite(v) for v in seq):
            raise ValueError("BIRTH_PROGRAM_CONSTANT_UNSUPPORTED")
        kind = "bool" if all(type(v) is bool for v in seq) else (
            "int" if all(type(v) is int for v in seq) else "float")
        # Only immutable literals are shared. Preserve signed zero and nominal
        # types; never intern random calls, current inputs or mutable fields.
        key = (kind, tuple(struct.pack('!d', float(v)) for v in seq))
        if self._constants is not None and key in self._constants:
            return self._constants[key]
        result = self.emit("CONST", width=len(seq), kind=kind, values=seq)
        if self._constants is not None:
            self._constants[key] = result
        return result

    def operator(self, op, args):
        if op in ('Numeric::Sine(Degrees)','Numeric::Cosine(Degrees)'):
            # Pinned UE5.1 standard operators: convert degrees component-wise
            # then use the existing sine/cosine ISA, not another executor.
            if list(args)!=['A']:raise ValueError('BIRTH_DEGREE_TRIG_ARITY_INVALID')
            value=self.ref(args['A'])
            if value.kind!='float':raise ValueError('BIRTH_DEGREE_TRIG_FLOAT_REQUIRED')
            radians=self.operator('Numeric::Mul',{'A':math.pi/180.0,'B':value})
            return self.operator('Numeric::Sine(Radians)' if op=='Numeric::Sine(Degrees)' else
                'Numeric::Cosine(Radians)',{'A':radians})
        if op=='Numeric::DegreesToRadians':
            # Pinned UE5.1 NiagaraEditorCommon: float (PI/180.0f)*A.
            # Reuse the typed MUL path and existing scalar constant policy.
            if list(args)!=['A']:raise ValueError('BIRTH_DEGREES_ARITY_INVALID')
            value=self.ref(args['A'])
            if value.kind!='float' or value.width!=1:raise ValueError('BIRTH_DEGREES_SCALAR_FLOAT_REQUIRED')
            return self.operator('Numeric::Mul',{'A':math.pi/180.0,'B':value})
        if op=='Numeric::RadiansToDegrees':
            # UE5.1 declares scalar Float, not a generic vector numeric pin.
            if list(args)!=['A']:raise ValueError('BIRTH_RADIANS_ARITY_INVALID')
            value=self.ref(args['A'])
            if value.kind!='float' or value.width!=1:
                raise ValueError('BIRTH_RADIANS_SCALAR_FLOAT_REQUIRED')
            return self.operator('Numeric::Mul',{'A':180.0/math.pi,'B':value})
        if op=='Numeric::Pow':
            if list(args)!=['A','B']:raise ValueError('BIRTH_POW_ARITY_INVALID')
            refs=[self.ref(value) for value in args.values()]
            if any(r.kind!='float' for r in refs) or len({r.width for r in refs if r.width!=1})>1:
                raise ValueError('BIRTH_POW_TYPE_INVALID')
            # Runtime preserves selected HLSL versus legacy VM safe-pow policy.
            # Never fold constants using an assumed backend or integer overload.
            return self.emit('POW',refs,width=max(r.width for r in refs))
        if op in ('Numeric::Add','Numeric::Subtract','Numeric::Mul') and len(args)>(3 if op=='Numeric::Mul' else 2):
            if list(args)[:2]!=['A','B']:raise ValueError('BIRTH_ADDED_INPUT_ORDER_INVALID')
            refs=[self.ref(value) for value in args.values()]
            if any(value.kind!='float' for value in refs):
                raise ValueError('BIRTH_ADDED_INPUT_FLOAT_CONTRACT_REQUIRED')
            if len({value.width for value in refs if value.width!=1})>1:
                raise ValueError('BIRTH_ADDED_INPUT_SHAPE_INVALID')
            result=refs[0]
            for value in refs[1:]:result=self.operator(op,{'A':result,'B':value})
            return result
        if op=='Numeric::Lerp':
            if list(args)!=['A','B','C']:raise ValueError('BIRTH_LERP_ARITY_INVALID')
            refs=[self.ref(value) for value in args.values()]
            if any(value.kind!='float' for value in refs):
                raise ValueError('BIRTH_LERP_FLOAT_CONTRACT_REQUIRED')
            if len({value.width for value in refs if value.width!=1})>1:
                raise ValueError('BIRTH_LERP_SHAPE_INVALID')
            a,b,c=refs
            one_minus=self.operator('Numeric::Subtract',{'A':1.,'B':c})
            left=self.operator('Numeric::Mul',{'A':a,'B':one_minus})
            right=self.operator('Numeric::Mul',{'A':b,'B':c})
            return self.operator('Numeric::Add',{'A':left,'B':right})
        if op=='Numeric::FMod':
            # UE5.1 NiagaraEmitterInstanceShader.usf ModuloPrecise:
            # x-y*trunc(x/y), NOT the existing fast FMOD opcode. Express trunc
            # with existing typed floor/select; source integer overload remains
            # unsupported rather than being silently converted to float.
            if list(args)!=['A','B']:raise ValueError('BIRTH_PRECISE_FMOD_ARITY_INVALID')
            a,b=(self.ref(v) for v in args.values())
            if a.kind!='float' or b.kind!='float' or len({r.width for r in (a,b) if r.width!=1})>1:
                raise ValueError('BIRTH_PRECISE_FMOD_FLOAT_TYPE_REQUIRED')
            q=self.operator('Numeric::Div',{'A':a,'B':b})
            channels=[]
            for axis in range(q.width):
                value=q if q.width==1 else self.emit('COMPONENT',(q,),component=axis)
                negative=self.operator('Numeric::CmpLT',{'A':value,'B':0.})
                floor=self.operator('Numeric::Floor',{'A':value})
                opposite=self.operator('Numeric::Negate',{'A':value})
                ceil=self.operator('Numeric::Negate',{'A':self.operator('Numeric::Floor',{'A':opposite})})
                channels.append(self.select(negative,ceil,floor))
            truncated=channels[0] if len(channels)==1 else self.emit('PACK',channels,width=len(channels))
            product=self.operator('Numeric::Mul',{'A':b,'B':truncated})
            return self.operator('Numeric::Subtract',{'A':a,'B':product})
        if op=='Numeric::FModFast':
            if list(args)!=['A','B']:raise ValueError('BIRTH_FMOD_ARITY_INVALID')
            refs=[self.ref(v) for v in args.values()]
            if any(r.kind!='float' for r in refs) or len({r.width for r in refs if r.width!=1})>1:
                raise ValueError('BIRTH_FMOD_FLOAT_TYPE_INVALID')
            return self.emit('FMOD',refs,width=max(r.width for r in refs))
        # Pinned UE5.1 NiagaraEditorCommon source formulas. These compose the
        # existing typed residual; no independent force solver is substituted.
        if op=='Numeric::Madd':
            if list(args)!=['A','B','C']:raise ValueError('BIRTH_MADD_ARITY_INVALID')
            product=self.operator('Numeric::Mul',{'A':args['A'],'B':args['B']})
            return self.operator('Numeric::Add',{'A':product,'B':args['C']})
        if op in ('Numeric::Max','Numeric::Min'):
            if len(args)<2 or list(args)[:2]!=['A','B']:raise ValueError('BIRTH_MINMAX_ARITY_INVALID')
            refs=[self.ref(value) for value in args.values()]
            width=max(value.width for value in refs)
            if len({value.width for value in refs if value.width!=1})>1 or len({value.kind for value in refs})!=1 \
                    or refs[0].kind=='bool' or (width>1 and refs[0].kind!='float'):
                raise ValueError('BIRTH_MINMAX_NUMERIC_TYPE_INVALID')
            channels=[]
            for axis in range(width):
                values=[value if value.width==1 else self.emit('COMPONENT',(value,),kind=value.kind,component=axis) for value in refs]
                result=values[0]
                for other in values[1:]:
                    comparison=self.operator('Numeric::CmpGT' if op=='Numeric::Max' else 'Numeric::CmpLT',
                        {'A':result,'B':other})
                    result=self.select(comparison,result,other)
                channels.append(result)
            return channels[0] if width==1 else self.emit('PACK',channels,width=width,kind=refs[0].kind)
        if op=='Numeric::Clamp':
            if list(args)!=['A','Min','Max']:raise ValueError('BIRTH_CLAMP_ARITY_INVALID')
            if any(self.ref(value).width!=1 for value in args.values()):
                raise ValueError('BIRTH_CLAMP_SCALAR_CONTRACT_REQUIRED')
            low=self.operator('Numeric::Max',{'A':args['A'],'B':args['Min']})
            return self.operator('Numeric::Min',{'A':low,'B':args['Max']})
        if op=='Boolean::LogicNot':
            # UE5.1 NiagaraEditorCommon.cpp LogicNot: one bool input A,
            # HLSL !{0}; static resolution !InPinValues[0]. Keep the existing
            # typed SELECT executor, rather than introducing another opcode.
            if list(args)!=['A']:raise ValueError('BIRTH_LOGIC_NOT_ARITY_INVALID')
            value=self.ref(args['A'])
            if value.width!=1 or value.kind!='bool':raise ValueError('BIRTH_LOGIC_NOT_TYPE_INVALID')
            return self.select(value,False,True)
        if op in ('Boolean::LogicOr','Boolean::LogicAnd'):
            # Both pinned UE operators support added bool inputs. Exact graph
            # input ordering is retained by the caller; there is no 3-pin cap.
            if len(args)<2 or list(args)[:2]!=['A','B']:raise ValueError('BIRTH_LOGIC_ARITY_INVALID')
            refs=[self.ref(v) for v in args.values()]
            if any(r.width!=1 or r.kind!='bool' for r in refs):raise ValueError('BIRTH_LOGIC_TYPE_INVALID')
            result=refs[0]
            for other in refs[1:]:
                result=self.select(result,True,other) if op=='Boolean::LogicOr' else self.select(result,other,False)
            return result
        if op=='Vector3::Cross':
            if list(args)!=['A','B']:raise ValueError('BIRTH_CROSS_ARITY_INVALID')
            a,b=self.ref(args['A']),self.ref(args['B'])
            if any(r.width!=3 or r.kind!='float' for r in (a,b)):raise ValueError('BIRTH_CROSS_TYPE_INVALID')
            ac=[self.emit('COMPONENT',(a,),component=i) for i in range(3)]
            bc=[self.emit('COMPONENT',(b,),component=i) for i in range(3)]
            components=[]
            for i,j,k in ((0,1,2),(1,2,0),(2,0,1)):
                left=self.operator('Numeric::Mul',{'A':ac[j],'B':bc[k]})
                right=self.operator('Numeric::Mul',{'A':ac[k],'B':bc[j]})
                components.append(self.operator('Numeric::Subtract',{'A':left,'B':right}))
            return self.emit('PACK',components,width=3)
        comparisons={'Numeric::CmpLT':'CMP_LT','Numeric::CmpLE':'CMP_LE','Numeric::CmpGT':'CMP_GT',
                     'Numeric::CmpGE':'CMP_GE','Numeric::CmpEQ':'CMP_EQ','Numeric::CmpNE':'CMP_NE',
                     'Numeric::CmpNEQ':'CMP_NE'}
        if op in comparisons:
            if list(args)!=['A','B']:raise ValueError('BIRTH_COMPARE_ARITY_INVALID')
            refs=[self.ref(v) for v in args.values()]
            if any(r.width!=1 or r.kind=='bool' for r in refs):raise ValueError('BIRTH_COMPARE_TYPE_INVALID')
            return self.emit(comparisons[op],refs,kind='bool')
        if op=='Numeric::Length':
            if set(args)!={'A'}: raise ValueError('BIRTH_UNARY_ARITY_INVALID')
            squared=self.operator('Numeric::Dot',{'A':args['A'],'B':args['A']})
            return self.emit('SQRT',(squared,))
        if op=='Numeric::Dot':
            if set(args)!={'A','B'}: raise ValueError('BIRTH_DOT_ARITY_INVALID')
            a,b=self.ref(args['A']),self.ref(args['B'])
            if a.width!=b.width or a.kind!='float' or b.kind!='float':
                raise ValueError('BIRTH_DOT_TYPE_INVALID')
            products=[]
            for axis in range(a.width):
                x=self.emit('COMPONENT',(a,),component=axis)
                y=self.emit('COMPONENT',(b,),component=axis)
                products.append(self.emit('Numeric::Mul',(x,y)))
            result=products[0]
            for product in products[1:]: result=self.emit('Numeric::Add',(result,product))
            return result
        # UE5.1 RcpFast requests reciprocal arithmetic (rcp(A)); the existing
        # target RCP owner supplies it. This does not certify UE approximation
        # bit parity, which remains a separate backend execution gate.
        unary={'Numeric::Negate':'NEGATE','Numeric::Floor':'FLOOR','Numeric::Sqrt':'SQRT','Numeric::Normalize':'NORMALIZE',
               'Numeric::RSqrt':'RSQRT','Numeric::Rcp':'RCP','Numeric::RcpFast':'RCP',
               'Numeric::Sine(Radians)':'SIN','Numeric::Cosine(Radians)':'COS',
               'Numeric::ArcCosine(Radians)':'ACOS','Numeric::Abs':'ABS'}
        if op in unary:
            if list(args)!=['A']: raise ValueError('BIRTH_UNARY_ARITY_INVALID')
            a=self.ref(args['A'])
            if a.kind!='float': raise ValueError('BIRTH_UNARY_TYPE_INVALID')
            return self.emit(unary[op],(a,),width=a.width)
        if op=='Numeric::OneMinus':
            if list(args)!=['A']: raise ValueError('BIRTH_UNARY_ARITY_INVALID')
            a=self.ref(args['A'])
            return self.emit('Numeric::Subtract',(1.,a),width=a.width)
        if op in ('Numeric::Sine','Numeric::Cosine'):
            if set(args)!={'Angle','Period'}: raise ValueError('BIRTH_PERIODIC_ARITY_INVALID')
            a,p=self.ref(args['Angle']),self.ref(args['Period'])
            if a.width!=1 or p.width!=1 or a.kind!='float' or p.kind!='float':
                raise ValueError('BIRTH_PERIODIC_TYPE_INVALID')
            scale=self.emit('Numeric::Div',(2*math.pi,p))
            radians=self.emit('Numeric::Mul',(a,scale))
            return self.emit('SIN' if op=='Numeric::Sine' else 'COS',(radians,))
        refs = [self.ref(v) for v in args.values()]
        if len({r.width for r in refs if r.width != 1}) > 1:
            raise ValueError("BIRTH_PROGRAM_SHAPE_MISMATCH")
        width = max(r.width for r in refs)
        names = list(args)
        allowed = {"Numeric::Add", "Numeric::Subtract", "Numeric::Mul", "Numeric::Div"}
        if op not in allowed or names not in (["A", "B"], ["A", "B", "C"]) \
                or (len(names) == 3 and op != "Numeric::Mul"):
            raise ValueError("BIRTH_PROGRAM_OPERATOR_UNLOWERED:" + str(op))
        kind = "int" if all(r.kind == "int" for r in refs) else "float"
        if any(r.kind == "bool" for r in refs):
            raise ValueError("BIRTH_PROGRAM_ARITHMETIC_BOOL")
        return self.emit(op, refs, width=width, kind=kind)

    def matrix_transform(self, op, matrix, vector):
        rows = [self.ref(row) for row in matrix]
        value = self.ref(vector)
        if len(rows)!=4 or any(r.width!=4 or r.kind!='float' for r in rows) \
                or value.width!=3 or value.kind!='float':
            raise ValueError('BIRTH_MATRIX_TRANSFORM_TYPE_INVALID')
        components=[]
        for column in range(3):
            parts=[]
            for row in range(3):
                a=self.emit('COMPONENT',(value,),component=row)
                b=self.emit('COMPONENT',(rows[row],),component=column)
                parts.append(self.emit('Numeric::Mul',(a,b)))
            result=self.emit('Numeric::Add',(parts[0],parts[1]))
            result=self.emit('Numeric::Add',(result,parts[2]))
            if op=='Matrix::TransformPosition':
                translation=self.emit('COMPONENT',(rows[3],),component=column)
                result=self.emit('Numeric::Add',(result,translation))
            components.append(result)
        return self.emit('PACK',components,width=3)

    def random(self, op, args):
        seeded = "Seeded" in op
        integer = "Integer" in op
        if list(args) != (["Max", "Seed 1", "Seed 2", "Seed 3"] if seeded else ["Max"]):
            raise ValueError("BIRTH_PROGRAM_RNG_ARITY_INVALID")
        refs = [self.ref(v) for v in args.values()]
        if integer and (refs[0].kind != "int" or refs[0].width != 1):
            raise ValueError("BIRTH_PROGRAM_RNG_INTEGER_TYPE_INVALID")
        if any(r.kind != "int" or r.width != 1 for r in refs[1:]):
            raise ValueError("BIRTH_PROGRAM_RNG_SEED_TYPE_INVALID")
        if self.sim_target.endswith('::CPUSim') and op=='Numeric::Rand' and refs[0].kind=='float':
            # UE5.1 ShaderFormatVectorVM scalarizes special vector calls in
            # component order; each scalar executes one four-lane VM register.
            draws=[]
            for axis in range(refs[0].width):
                maximum=refs[0] if refs[0].width==1 else self.emit('COMPONENT',(refs[0],),component=axis)
                draws.append(self.emit('Numeric::Rand Float',(maximum,)))
            return draws[0] if len(draws)==1 else self.emit('PACK',draws,width=len(draws))
        if self.sim_target.endswith("::CPUSim") and (op not in ("Numeric::Rand Float","Numeric::Rand Integer","Numeric::SeededRand Float") or refs[0].width != 1):
            raise ValueError("BIRTH_PROGRAM_CPU_RNG_UNLOWERED:" + op + ":width=" + str(refs[0].width))
        if op in ("Numeric::Rand", "Numeric::SeededRand") and refs[0].kind != "float":
            raise ValueError("BIRTH_PROGRAM_GENERIC_INTEGER_UNLOWERED")
        return self.emit(op, refs, width=refs[0].width, kind="int" if integer else "float")

    def select(self, condition, yes, no):
        c, a, b = (self.ref(v) for v in (condition, yes, no))
        if c.kind != "bool" or c.width != 1 or (a.width, a.kind) != (b.width, b.kind):
            raise ValueError("BIRTH_PROGRAM_SELECT_TYPE_INVALID")
        return self.emit("SELECT", (c, a, b), width=a.width, kind=a.kind)

    def convert(self, node, inputs, outputs, input_value):
        from .module_eval import _guid_fields
        connections = (node.get("source_properties") or {}).get("Connections", {})
        rows = connections.get("items", [])
        if not rows or connections.get("count") != len(rows):
            raise ValueError("BIRTH_PROGRAM_CONVERT_CONNECTIONS_INVALID")
        values = {pin["id"]: self.ref(input_value(node, pin)) for pin in inputs}
        if len(outputs)==1 and outputs[0].get('type',{}).get('object')=='/Script/Niagara.NiagaraSpawnInfo':
            target=outputs[0];members={};kinds={'Count':'int','InterpStartDt':'float',
                'IntervalDt':'float','SpawnGroup':'int'}
            for row in rows:
                f=_guid_fields(row);source=next((p for p in inputs if p['id']==f.get('SourcePinId')),None)
                path=f.get('DestinationPath',{});names=path.get('items',[])
                if source is None or f.get('DestinationPinId')!=target['id'] \
                        or f.get('SourcePath')!={'count':1,'items':['Value']} \
                        or path.get('count')!=1 or len(names)!=1 or names[0] not in kinds or names[0] in members:
                    raise ValueError('BIRTH_PROGRAM_SPAWN_INFO_CONNECTION_INVALID')
                value=values[source['id']];member=names[0]
                if value.width!=1 or value.kind not in ('float','int'):
                    raise ValueError('BIRTH_PROGRAM_SPAWN_INFO_TYPE_INVALID')
                if value.kind!=kinds[member]:
                    value=self.emit('CAST',(value,),kind=kinds[member])
                members[member]=value
            if set(members)!=set(kinds):raise ValueError('BIRTH_PROGRAM_SPAWN_INFO_INCOMPLETE')
            return [(target,members)]
        types = {"/Script/Niagara.NiagaraFloat": (1,"float"),
                 "/Script/Niagara.NiagaraID": (2,"int"),
                 "/Script/Niagara.NiagaraInt32": (1,"int"),
                 "/Script/Niagara.NiagaraBool": (1,"bool")}
        for typ, width in (("Vector2f",2), ("Vector2D",2), ("Vector3f",3),
                           ("Vector",3), ("Vector4f",4), ("Vector4",4), ("Quat4f",4), ("Quat",4), ("LinearColor",4)):
            types["/Script/CoreUObject." + typ] = (width,"float")
        targets = {p["id"]: p for p in outputs}
        result = {p["id"]: {} for p in outputs}
        def axis(pin, path):
            typ = pin.get("type", {}).get("object")
            if typ not in types or path.get("count") != 1 or len(path.get("items", [])) != 1:
                raise ValueError("BIRTH_PROGRAM_CONVERT_TYPE_PATH_UNLOWERED")
            width, kind = types[typ]
            axes = ['Index','AcquireTag']if typ=='/Script/Niagara.NiagaraID'else ["Value"] if width == 1 else list("RGBA" if typ.endswith(".LinearColor") else "XYZW")[:width]
            if path["items"][0] not in axes:
                raise ValueError("BIRTH_PROGRAM_CONVERT_MEMBER_INVALID")
            return axes.index(path["items"][0]), width, kind
        for row in rows:
            f = _guid_fields(row)
            source = next((p for p in inputs if p["id"] == f.get("SourcePinId")), None)
            target = targets.get(f.get("DestinationPinId"))
            if source is None or target is None:
                raise ValueError("BIRTH_PROGRAM_CONVERT_PIN_INVALID")
            src, sw, sk = axis(source, f.get("SourcePath", {}))
            dst, dw, dk = axis(target, f.get("DestinationPath", {}))
            value = values[source["id"]]
            if (value.width, value.kind) != (sw, sk) or dst in result[target["id"]]:
                raise ValueError("BIRTH_PROGRAM_CONVERT_SOURCE_TYPE_INVALID")
            part = self.emit("COMPONENT", (value,), kind=sk, component=src) if sw > 1 else value
            if dk != sk:
                part = self.emit("CAST", (part,), kind=dk)
            result[target["id"]][dst] = part
        lowered = []
        for target in outputs:
            width, kind = types[target["type"]["object"]]
            components = result[target["id"]]
            if set(components) != set(range(width)):
                raise ValueError("BIRTH_PROGRAM_CONVERT_INCOMPLETE")
            lowered.append((target, self.emit("PACK", [components[i] for i in range(width)],
                                               width=width, kind=kind)))
        return lowered

    def finish(self, evaluated):
        fields = {name: self.ref(value).register for name, value in evaluated["fields"].items()}
        # Unreferenced source-state reads are side-effect-free. Do not demand
        # current inputs from pruned static branches merely because ports were
        # declared. Keep EVERY other instruction (notably RNG), in its order.
        used=set(fields.values())
        used.update(a for row in self.instructions for a in row['args'])
        keep=[i for i,row in enumerate(self.instructions)
              if row['op'] not in ('CURRENT_PARTICLE_FIELD','INITIAL_PARTICLE_FIELD') or i in used]
        remap={old:new for new,old in enumerate(keep)}
        code=[dict(self.instructions[i],args=[remap[a] for a in self.instructions[i]['args']]) for i in keep]
        fields={name:remap[register] for name,register in fields.items()}
        return {"schema": "solum.vfx-birth-program/v1", "instructions": code,
                "fields": fields, "sim_target": self.sim_target,
                "source_identity": evaluated["source_identity"],
                "source_version": evaluated["source_version"], "source_sha256": evaluated["source_sha256"],
                "local_space": evaluated["context"]["local_space"],
                "execution_scope": "SELECTED_INITIALIZE_BODY_ONLY",
                "random_order": "SOURCE_GRAPH_ORDER_NOT_UE_COMPILED_ORDER",
                "full_spawn_admitted": False}


def compile_initialize_birth(motion, emitter):
    from .semantic_adapter import evaluate_initialize_birth
    builder = Builder(motion["emitter_sim_targets"].get(emitter))
    position = builder.emit("OWNER_POSITION", width=3)
    result = evaluate_initialize_birth(motion, emitter,
        engine_parameters={"Engine.Owner.Position": position},
        vm_intrinsics={"Solum.BirthLowering": builder})
    program = builder.finish(result)
    stages = [s for s in motion["stages"]
              if s["script"] == motion["emitter_stage_scripts"][emitter]["spawn"]]
    if len(stages) != 1:
        raise ValueError("SPAWN_CHAIN_STAGE_UNVERIFIED")
    try:
        calls = ordered_spawn_calls(stages[0])
        program["source_spawn_module_order"] = [c["node"] for c in calls]
        program["unexecuted_spawn_modules"] = [
            {"node": c["node"], "function_script": c.get("function_script"),
             "selected_script_version": c.get("selected_script_version")}
            for c in calls if c.get("function_script") != result["source_identity"]]
        program["source_spawn_chain_status"] = "SERIALIZED_ORDER_ONLY_NOT_FULL_EXECUTION"
    except ValueError as exc:
        program["source_spawn_chain_status"] = "UNASSESSED"
        program["source_spawn_chain_reason"] = str(exc)
    return program


def compile_spawn_birth(motion, emitter):
    """Lower the complete direct source spawn chain atomically.

    Unlike compile_initialize_birth this cannot omit subsequent modules. It is
    still not scheduler/RNG parity admission; unavailable graph inputs/operators
    fail at their exact module boundary, before any recipe can be constructed.
    """
    from .semantic_adapter import evaluate_initialize_birth
    from .module_eval import (bind_callsite_parameters, evaluate_graph,
        resolve_callsite_static_switches, resolve_compiler_static_switches,
        source_system_parameters)
    stages = [s for s in motion["stages"]
              if s["script"] == motion["emitter_stage_scripts"][emitter]["spawn"]]
    if len(stages) != 1 or stages[0].get("blockers"):
        raise ValueError("SPAWN_CHAIN_STAGE_UNVERIFIED")
    stage = stages[0]
    # bind_callsite_parameters below evaluates every selected linked producer
    # from its exact source graph. This permits ordering module-input MapSet,
    # never dropping a particle-state write or admitting an unknown body.
    calls = ordered_spawn_calls(stage,allow_literal_module_overrides=True,
        lower_linked_function_inputs=True)
    initialize = "/Niagara/Modules/Spawn/Initialization/V2/InitializeParticle.InitializeParticle"
    if not calls or calls[0].get("function_script") != initialize:
        raise ValueError("SPAWN_CHAIN_INITIALIZE_NOT_FIRST")
    builder = Builder(motion["emitter_sim_targets"].get(emitter))
    position = builder.emit("OWNER_POSITION", width=3)
    intrinsics = {"Solum.BirthLowering": builder,"Solum.SourceEngine":motion.get('source_engine')}
    local_space=motion.get('emitter_local_spaces',{}).get(emitter)
    if type(local_space) is not bool:
        raise ValueError('SPAWN_CHAIN_EMITTER_LOCALSPACE_UNVERIFIED')
    engine = {"Engine.Owner.Position": position}
    for name,op in (("Engine.Owner.SystemLocalToWorld","OWNER_LOCAL_TO_WORLD_ROW"),
                    ("Engine.Owner.SystemWorldToLocal","OWNER_WORLD_TO_LOCAL_ROW"),
                    ("Engine.Owner.SystemLocalToWorldNoScale","OWNER_LOCAL_TO_WORLD_NO_SCALE_ROW"),
                    ("Engine.Owner.SystemWorldToLocalNoScale","OWNER_WORLD_TO_LOCAL_NO_SCALE_ROW")):
        engine[name]=tuple(builder.emit(op,width=4,component=i) for i in range(4))
    result = evaluate_initialize_birth(motion, emitter,
        engine_parameters=engine, vm_intrinsics=intrinsics)
    # Compile-time emitter property, not an external Engine input or a
    # renderer-world guess. Source TransformVector reads it as a map value.
    engine['Emitter.Localspace']=local_space
    parameters = source_system_parameters(motion, emitter)
    parameters.update(engine)
    parameters.setdefault("InputMap", {}).update(result["fields"])
    parameters["InputMap"].update(engine)
    parameters.update(result["fields"])
    graphs = motion.get("source_module_graphs", {})
    executed = [calls[0]["node"]]
    for call in calls[1:]:
        identity = call.get("function_script")
        graph = graphs.get(str(identity) + "|" + str(call.get("selected_script_version")))
        if not graph or graph.get("source_identity") != identity or not graph.get("source_sha256"):
            raise ValueError("SPAWN_MODULE_SOURCE_UNAVAILABLE:" + str(identity))
        try:
            bound = bind_callsite_parameters(stage, call, parameters,
                defer_unresolved=True, assignment_graphs=graphs,
                compiler_context=result["context"], intrinsics=intrinsics)
            switches = resolve_callsite_static_switches(graph, call, graph.get("source_enum_root"))
            switches.update(resolve_compiler_static_switches(graph, **result["context"]))
            outputs = evaluate_graph(graph, bound, switches, function_graphs=graphs,
                compiler_context=result["context"], intrinsics=intrinsics)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("SPAWN_MODULE_LOWERING_FAILED:" + str(identity) + ":" + str(exc)) from exc
        fields = {name: value for name, value in outputs.items() if name.startswith("Particles.")}
        result["fields"].update(fields)
        parameters.update(fields);parameters["InputMap"].update(fields)
        executed.append(call["node"])
    program = builder.finish(result)
    program["execution_scope"] = "SOURCE_DIRECT_SPAWN_MODULE_CHAIN_HOST_ONLY"
    program["source_module_order"] = executed
    program["full_spawn_admitted"] = False
    return program


def verified_particle_stage_graph(motion, emitter, phase, source_graph, expected_source_sha256):
    """Project one exact source Spawn/Update output, not all shared graph stages.

    This verifies structural selection only. It does not supply missing current
    particle/DI inputs or certify execution semantics.
    """
    if phase not in ('spawn','update'):
        raise ValueError('PARTICLE_GRAPH_PHASE_UNSUPPORTED')
    prefix=phase.upper()+'_GRAPH_'
    identity=motion['emitter_stage_scripts'][emitter][phase]
    if source_graph.get('schema')!='solum.niagara-versioned-graph-ir/v1' \
            or source_graph.get('source_identity')!=identity \
            or source_graph.get('source_sha256')!=expected_source_sha256 \
            or not isinstance(expected_source_sha256,str) or len(expected_source_sha256)!=64:
        raise ValueError(prefix+'SOURCE_IDENTITY_OR_HASH_INVALID')
    stages=[s for s in motion['stages'] if s['script']==identity]
    if len(stages)!=1 or stages[0].get('blockers'):
        raise ValueError(prefix+'STAGE_UNVERIFIED')
    output_ids={n['export_index'] for n in stages[0]['nodes'] if n.get('class')=='NiagaraNodeOutput'}
    outputs=[n for n in source_graph['nodes'] if n['kind']=='NiagaraNodeOutput' and n['id'] in output_ids]
    if len(output_ids)!=1 or len(outputs)!=1:
        raise ValueError(prefix+'OUTPUT_IDENTITY_UNVERIFIED')
    # One source NiagaraGraph owns several stages. Follow only the selected
    # source output's upstream dependencies; other stage inputs are not needed.
    needed=set(output_ids)
    while True:
        parents={e['source_node'] for e in source_graph['edges'] if e['target_node'] in needed}
        if parents<=needed:break
        needed.update(parents)
    projected=dict(source_graph)
    projected['nodes']=[n for n in source_graph['nodes'] if n['id'] in needed]
    projected['edges']=[e for e in source_graph['edges'] if e['target_node'] in needed]
    if {n['id'] for n in projected['nodes']}!=needed:
        raise ValueError(prefix+'DEPENDENCY_NODE_MISSING')
    return stages[0], projected


def _particle_graph_inputs(motion,emitter,stage):
    from .module_eval import source_system_parameters
    context={'usage':stage['usage'],'local_space':motion['emitter_local_spaces'].get(emitter),
        'sim_target':motion['emitter_sim_targets'].get(emitter),
        'determinism':motion['emitter_random_contexts'].get(emitter,{}).get('deterministic')}
    builder=Builder(context['sim_target'], reuse_constants=True, reuse_expressions=True)
    parameters=source_system_parameters(motion,emitter)
    if type(context['local_space']) is not bool:
        raise ValueError('PARTICLE_GRAPH_EMITTER_LOCALSPACE_UNVERIFIED')
    engine={'Engine.Owner.Position':builder.emit('OWNER_POSITION',width=3),
            'Emitter.Localspace':context['local_space']}
    # Pinned NiagaraEmitterInstance.cpp286/523-524/1422-1423 and
    # NiagaraSystemInstance.cpp1932-1952: these are CURRENT engine-owned int
    # parameters, not source asset defaults or newly generated compiler seeds.
    # Builder.finish drops unused ports. An executor must publish real state;
    # this declaration does not admit a provider or certify RNG ordering.
    for name in ('Engine.Emitter.InstanceSeed','Engine.Emitter.RandomSeed',
                 'Engine.System.RandomSeed','Engine.System.TickCount'):
        engine[name]=builder.current_particle_field(name,1,'int')
    if motion.get('source_engine')=='5.1.1-23901901 ++UE5+Release-5.1':
        # Pinned FHlslNiagaraTranslator 5484-5512: local SimulationPosition
        # is zero; world-space resolves to the SAME external owner-position
        # input. This alias does not certify the current provider's LWC inputs.
        engine['Engine.Emitter.SimulationPosition']=(0.,0.,0.) if context['local_space'] \
            else engine['Engine.Owner.Position']
    for name,op in (('Engine.Owner.SystemLocalToWorld','OWNER_LOCAL_TO_WORLD_ROW'),
                   ('Engine.Owner.SystemWorldToLocal','OWNER_WORLD_TO_LOCAL_ROW'),
                   ('Engine.Owner.SystemLocalToWorldNoScale','OWNER_LOCAL_TO_WORLD_NO_SCALE_ROW'),
                   ('Engine.Owner.SystemWorldToLocalNoScale','OWNER_WORLD_TO_LOCAL_NO_SCALE_ROW')):
        engine[name]=tuple(builder.emit(op,width=4,component=i) for i in range(4))
    parameters.update(engine);parameters.setdefault('InputMap',{}).update(engine)
    # Source rapid constants belong to this stage's exact function instances.
    # Seed the parameter map, so actual upstream graph writes can override them.
    names=[c.get('display_name') for c in stage.get('function_calls',[]) if c.get('display_name')]
    if len(names)!=len(set(names)):raise ValueError('SPAWN_GRAPH_CALL_INSTANCE_AMBIGUOUS')
    rapid={}
    for row in stage.get('rapid_iteration_parameters',[]):
        raw=row.get('name','')
        matches=[name for name in names if '.'+name+'.' in raw]
        if len(matches)>1:raise ValueError('SPAWN_GRAPH_RAPID_INSTANCE_AMBIGUOUS')
        if not matches:continue
        name=matches[0];key=name+'.'+raw.split('.'+name+'.',1)[1]
        if key in rapid:raise ValueError('SPAWN_GRAPH_RAPID_VALUE_AMBIGUOUS')
        value=row.get('value');rapid[key]=tuple(value) if isinstance(value,list) else value
    parameters.update(rapid);parameters['InputMap'].update(rapid)
    return context,builder,parameters


def compile_spawn_graph_birth(motion, emitter, source_graph, expected_source_sha256, *, dataset_fields=None):
    """Lower complete source Spawn, including map writes; not VM admission."""
    from .module_eval import evaluate_graph
    stage,projected=verified_particle_stage_graph(motion,emitter,'spawn',source_graph,expected_source_sha256)
    context,builder,parameters=_particle_graph_inputs(motion,emitter,stage)
    # Declared base dataset, not emitter/world defaults. UE5.1
    # InitSpawnVariables2963-3004 + GatherVariableForDataSetAccess2387-2444
    # zero each component before executing the original Spawn body, then
    # initializes DataInstance.Alive=true. Unknown shapes fail closed.
    for name,shape in (dataset_fields or {}).items():
        if not isinstance(name,str) or not (name.startswith('Particles.') or name=='DataInstance.Alive'):
            raise ValueError('SPAWN_DATASET_FIELD_INVALID')
        if not isinstance(shape,(tuple,list)) or len(shape)!=2 or shape[0] not in (1,2,3,4) \
                or shape[1] not in ('float','int','bool') or (shape[1]!='float' and shape[0]!=1):
            raise ValueError('SPAWN_DATASET_FIELD_SHAPE_UNSUPPORTED')
        if name.startswith('Particles.Initial.') or name.startswith('Particles.Previous.'):
            raise ValueError('SPAWN_DATASET_DERIVED_FIELD_UNSUPPORTED:'+name)
        value=True if name=='DataInstance.Alive' else False if shape[1]=='bool' else 0 if shape[1]=='int' else \
            0. if shape[0]==1 else (0.,)*shape[0]
        if name=='DataInstance.Alive' and tuple(shape)!=(1,'bool'):
            raise ValueError('SPAWN_DATASET_ALIVE_TYPE_INVALID')
        parameters['InputMap'][name]=builder.ref(value)
    outputs=evaluate_graph(projected,parameters,function_graphs=motion.get('source_module_graphs',{}),
        compiler_context=context,intrinsics={'Solum.BirthLowering':builder,'Solum.SourceEngine':motion.get('source_engine')})
    fields={k:v for k,v in outputs.items() if k.startswith('Particles.') or k=='DataInstance.Alive'}
    if dataset_fields and 'Particles.Position' in dataset_fields:
        # HandlePreviousValuesForSpawn2537-2574 copies final Spawn position.
        fields['Particles.Previous.Position']=fields['Particles.Position']
    if not {'Particles.Position','Particles.Lifetime','Particles.Color'}<=set(fields):
        raise ValueError('SPAWN_GRAPH_REQUIRED_PARTICLE_OUTPUTS_MISSING')
    program=builder.finish({'fields':fields,
        'source_identity':stage['script'],'source_version':source_graph.get('selected_version'),
        'source_sha256':expected_source_sha256,'context':context})
    program['execution_scope']='COMPLETE_SOURCE_SPAWN_GRAPH_HOST_ONLY'
    return program


def compile_update_graph_step(motion, emitter, source_graph, expected_source_sha256,
        *, current_fields, initial_fields=None, curve_ports=None, previous_fields=None, static_fields=None,
        source_compiled_script=None):
    """Source Update residual with explicit current/initial/DI ports.

    This compiler does not manufacture birth defaults, infer CurveIndex, or
    admit a live effect. The existing source scheduler must publish these ports.
    Unknown source inputs still fail at the exact active dependency.
    """
    from .module_eval import evaluate_graph
    stage,projected=verified_particle_stage_graph(motion,emitter,'update',source_graph,expected_source_sha256)
    context,builder,parameters=_particle_graph_inputs(motion,emitter,stage)
    static_fields=static_fields or {}
    for name,value in static_fields.items():
        if not isinstance(name,str) or not name.startswith('Particles.') or type(value) is not bool:
            raise ValueError('UPDATE_STATIC_FIELD_CONTRACT_INVALID')
        if name in current_fields and tuple(current_fields[name])!=(1,'bool'):
            raise ValueError('UPDATE_STATIC_FIELD_TYPE_CONFLICT:'+name)
    ports={'Engine.DeltaTime':builder.emit('CURRENT_STEP_DELTA')}
    for name,shape in current_fields.items():
        if name in static_fields:continue
        if name.startswith('Particles.Previous.'):
            raise ValueError('UPDATE_PREVIOUS_FIELD_IS_DATASET_ENTRY_DERIVED:'+name)
        if not isinstance(shape,(list,tuple)) or len(shape)!=2:
            raise ValueError('UPDATE_CURRENT_FIELD_SHAPE_INVALID')
        ports[name]=builder.current_particle_field(name,shape[0],shape[1])
    ports.update(static_fields)
    # UE5.1 NiagaraHlslTranslator.cpp3066-3096 / 3807-3836:
    # base Update dataset does NOT load Previous attributes from history;
    # it assigns them from their parent attributes on dataset entry.
    # This reference is captured before the selected stage writes Position.
    if 'Particles.Position' in ports:
        ports['Particles.Previous.Position']=ports['Particles.Position']
    for destination,source in (previous_fields or {}).items():
        if not destination.startswith('Particles.Previous.') or not source.startswith('Particles.') \
                or source.startswith(('Particles.Previous.','Particles.Initial.')) or source not in current_fields:
            raise ValueError('UPDATE_PREVIOUS_SOURCE_BINDING_UNPROVEN:'+destination)
        ports[destination]=ports[source]
    # Same base-dataset loader initializes Alive=true before the source
    # ParticleState body decides survival; stale prior output is not the input.
    if 'DataInstance.Alive' in ports:
        ports['DataInstance.Alive']=builder.ref(True)
    for name,shape in (initial_fields or {}).items():
        if name.startswith('Particles.Initial.') and 'Particles.'+name[len('Particles.Initial.'):] in static_fields:
            continue
        if not isinstance(name,str) or not name.startswith('Particles.Initial.'):
            raise ValueError('UPDATE_INITIAL_FIELD_NAMESPACE_INVALID')
        if not isinstance(shape,(list,tuple)) or len(shape)!=2:
            raise ValueError('UPDATE_INITIAL_FIELD_SHAPE_INVALID')
        field='Particles.'+name[len('Particles.Initial.'):]
        ports[name]=builder.current_particle_field(field,shape[0],shape[1],initial=True)
    for name,receiver in (curve_ports or {}).items():
        if not isinstance(name,str) or name in ports or name in parameters:
            raise ValueError('UPDATE_CURVE_PORT_DUPLICATE_OR_INVALID')
        # Signature-specific NativeLookup validation happens at the source
        # member call, not by asset/display name or guessed age dependency.
        ports[name]=receiver
    parameters.update(ports);parameters['InputMap'].update(ports)
    intrinsics={'Solum.BirthLowering':builder,'Solum.SourceEngine':motion.get('source_engine')}
    source_constants={}
    if source_compiled_script is not None:
        expected=stage['script']
        actual=source_compiled_script.get('path','')
        if actual.replace(':','.',1)!=expected.replace(':','.',1):
            raise ValueError('UPDATE_COMPILED_SOURCE_OWNER_MISMATCH')
        def caller_id():
            if 'Translator.CallID' not in source_constants:
                from .gpu_wrapper_fields import source_cpu_single_caller_id_contract
                from .gpu_composite_schedule import SOURCE_REVISION
                source_constants['Translator.CallID']=source_cpu_single_caller_id_contract(
                    source_compiled_script,source_revision=SOURCE_REVISION)
            return source_constants['Translator.CallID']['value']
        intrinsics['Solum.SourceCallerID']=caller_id
    outputs=evaluate_graph(projected,parameters,function_graphs=motion.get('source_module_graphs',{}),
        compiler_context=context,intrinsics=intrinsics)
    fields={}
    for name,value in outputs.items():
        if name in static_fields:
            if type(value) is not bool or value is not static_fields[name]:
                raise ValueError('UPDATE_STATIC_FIELD_WRITE_CONFLICT:'+name)
            continue
        if name.startswith('Particles.Initial.'):
            if name not in ports or value is not ports[name]:
                raise ValueError('UPDATE_INITIAL_SNAPSHOT_WRITE_UNSUPPORTED:'+name)
            continue
        if name.startswith('Particles.') or name=='DataInstance.Alive':fields[name]=value
    if not fields:raise ValueError('UPDATE_GRAPH_PARTICLE_OUTPUTS_MISSING')
    program=builder.finish({'fields':fields,'source_identity':stage['script'],
        'source_version':source_graph.get('selected_version'),'source_sha256':expected_source_sha256,'context':context})
    program['update_program']=True
    if source_constants:program['source_compiler_constants']=source_constants
    if static_fields:program['source_static_fields']=dict(static_fields)
    program['execution_scope']='COMPLETE_SOURCE_UPDATE_GRAPH_HOST_ONLY'
    return program


def inspect_source_emitter_batch(motion, source_root_sha256, *, curve_ports_by_emitter=None,include_programs=False):
    """Inspect independent saved emitter calls without executing through gaps.

    Successful lowering proves only the body. Unknown calls stay UNASSESSED;
    failures retain identity/version and do not suppress independent emitters.
    """
    handlers = {
        '/Niagara/Modules/Emitter/EmitterState.EmitterState': compile_emitter_state_step,
        '/Niagara/Modules/Emitter/SpawnRate.SpawnRate': compile_spawn_rate_step,
        '/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous': compile_spawn_burst_step,
    }
    findings = []
    composed = set()
    graphs = motion.get('source_module_graphs', {})
    stages = motion.get('stages', [])
    for emitter, scripts in sorted(motion.get('emitter_stage_scripts', {}).items()):
        identity = scripts.get('emitter_update')
        selected = [stage for stage in stages if stage.get('script') == identity]
        if len(selected) != 1:
            findings.append({'emitter': emitter, 'stage': identity,
                'status': 'BLOCKED_BY_DEPENDENCY', 'reason': 'SOURCE_STAGE_NOT_UNIQUE'})
            continue
        for call in selected[0].get('function_calls', []):
            module = call.get('function_script')
            version = call.get('selected_script_version')
            row = {'emitter': emitter, 'stage': identity, 'call': call.get('node'),
                   'module': module, 'version': version}
            handler = handlers.get(module)
            if handler is None:
                row.update(status='UNASSESSED', reason='BODY_HANDLER_NOT_ASSESSED')
            else:
                graph = graphs.get(str(module) + '|' + str(version))
                if graph is None:
                    row.update(status='BLOCKED_BY_DEPENDENCY', reason='SELECTED_MODULE_GRAPH_MISSING')
                else:
                    try:
                        extra = {}
                        if handler is compile_spawn_rate_step and emitter in (curve_ports_by_emitter or {}):
                            extra['curve_ports'] = curve_ports_by_emitter[emitter]
                        program = handler(motion, emitter, graph,
                                          graph.get('source_sha256'), source_root_sha256, **extra)
                        row.update(status='BODY_LOWERED', reason='NOT_RUNTIME_ADMISSION',
                                   instructions=len(program.get('instructions', [])))
                        if include_programs:
                            row['program']=program
                            if handler in (compile_emitter_state_step,compile_spawn_rate_step):
                                try:
                                    row['initial_program']=handler(motion,emitter,graph,
                                        graph.get('source_sha256'),source_root_sha256,initial_step=True,**extra)
                                    row['initial_status']='PREPARED_NOT_RUNTIME_ADMISSION'
                                except (ValueError,KeyError,TypeError) as error:
                                    row.update(initial_status='BLOCKED',initial_reason=str(error)[:500])
                        # Node IDs are local to a stage graph, not global to
                        # the asset/batch. A producer lowered in one emitter
                        # must not certify an unrelated same-numbered call.
                        composed.update((emitter,identity,r['source_call'])
                                        for r in program.get('source_dependency_calls',[]))
                    except (ValueError, KeyError, TypeError) as error:
                        reason = str(error).split(':', 1)[0]
                        dependency = reason in ('MODULE_EVAL_FUNCTION_SOURCE_MISSING',
                                                'MODULE_EVAL_DEFAULT_BINDING_TARGET_MISSING')
                        row.update(status='BLOCKED_BY_DEPENDENCY' if dependency else 'CONFIRMED_GAP',
                                   reason=reason, detail=str(error)[:500])
            findings.append(row)
    for row in findings:
        if row['status']=='UNASSESSED' and (row['emitter'],row['stage'],row.get('call')) in composed:
            row.update(status='COMPOSED_BODY_LOWERED',reason='SOURCE_LINKED_PRODUCER_NOT_RUNTIME_ADMISSION')
    groups = {}
    for row in findings:
        key = row['status'] + '|' + row['reason']
        groups.setdefault(key, []).append({k: row.get(k) for k in
                                          ('emitter', 'stage', 'call', 'module', 'version')})
    return {'scope': 'INDEPENDENT_EMITTER_BODY_LOWERING_NOT_RUNTIME_OR_PARITY',
            'runtime_admitted': False, 'source_root_sha256': source_root_sha256,
            'findings': findings, 'shared_causes': groups}


def inspect_saved_emitter_batch(root,*,include_programs=False):
    """One bounded pass over saved Warrior fixtures, no re-export/build/run."""
    import json
    from pathlib import Path
    from .module_graph import reuse_source_policy_graphs
    root = Path(root)
    paths = sorted(root.glob('*/import_pipeline/motion_bindings.json'))
    if not paths or len(paths) > 100:
        raise ValueError('SOURCE_EMITTER_BATCH_FIXTURE_BUDGET_OR_EMPTY')
    bundles = [json.loads(p.read_bytes()) for p in sorted(root.glob(
        '*/import_pipeline/module_graphs/*dispatch_bundle.json'))]
    results = {}
    for path in paths:
        name = path.parent.parent.name
        motion = json.loads(path.read_bytes())
        if motion.get('source_engine') != '5.1.1-23901901 ++UE5+Release-5.1' \
                or not motion.get('emitter_stage_scripts'):
            results[name] = {'status': 'UNASSESSED',
                'reason': 'SAVED_MOTION_SOURCE_ENGINE_OR_STAGE_IDENTITIES_MISSING'}
            continue
        meta = path.parent / 'decoded_source_meta.json'
        if meta.is_file():
            sha = json.loads(meta.read_bytes()).get('source_sha256')
        else:
            summaries = sorted(path.parent.parent.glob('*.niagara.summary.json'))
            hashes = {json.loads(p.read_bytes()).get('source', {}).get('sha256') for p in summaries}
            sha = next(iter(hashes)) if len(hashes) == 1 else None
        if not isinstance(sha, str) or len(sha) != 64 \
                or any(c not in '0123456789abcdef' for c in sha):
            results[name] = {'status': 'BLOCKED_BY_DEPENDENCY', 'reason': 'SAVED_ROOT_HASH_NOT_UNIQUE'}
            continue
        candidates = [{'source_engine': motion['source_engine'],
                       'source_module_graphs': b.get('graphs', {})} for b in bundles]
        try:
            for _ in range(1 + sum(len(c['source_module_graphs']) for c in candidates)):
                if not reuse_source_policy_graphs(motion, candidates)['joined']:
                    break
            else:
                raise ValueError('SOURCE_BODY_BATCH_CACHE_CLOSURE_DID_NOT_CONVERGE')
            curve_ports = None
            alias_packet = path.parent / 'source_emitter_namespace_binding.json'
            native_cache = root / 'source_native_curve_bindings.json'
            if alias_packet.is_file() and native_cache.is_file():
                from .binding_plan import plan_emitter_current_curve_ports
                document=json.loads(alias_packet.read_bytes())['source_document']
                if document.get('source',{}).get('sha256')!=sha:
                    raise ValueError('SOURCE_BODY_BATCH_NAMESPACE_ROOT_HASH_MISMATCH')
                plan=plan_emitter_current_curve_ports(document,json.loads(native_cache.read_bytes()))
                curve_ports={e:r['curve_ports'] for e,r in plan['emitters'].items()}
            results[name] = inspect_source_emitter_batch(motion, sha,curve_ports_by_emitter=curve_ports,
                include_programs=include_programs)
        except (ValueError, KeyError, TypeError) as error:
            results[name] = {'status': 'BLOCKED_BY_DEPENDENCY',
                             'reason': str(error).split(':', 1)[0], 'detail': str(error)[:500]}
    return {'schema': 'solum.source-emitter-body-batch/v1', 'runtime_admitted': False,
            'fixture_count': len(paths), 'results': results}


def ordered_emitter_dispatch_programs(motion, inspection, emitter):
    """Join prepared bodies in serialized parameter-map order, not export order.

    Linked producers already lowered inside a consumer never dispatch twice.
    Unknown/missing calls reject the whole selected stage. Data preparation is
    not native/current-input admission or a replacement Niagara scheduler.
    """
    identity = motion.get('emitter_stage_scripts', {}).get(emitter, {}).get('emitter_update')
    stages = [s for s in motion.get('stages', []) if s.get('script') == identity]
    if not identity or len(stages) != 1:
        raise ValueError('SOURCE_DISPATCH_STAGE_NOT_UNIQUE')
    rows = [r for r in inspection.get('findings', []) if r.get('emitter') == emitter]
    by_call = {r.get('call'): r for r in rows}
    if len(by_call) != len(rows):
        raise ValueError('SOURCE_DISPATCH_DUPLICATE_BODY')
    bound_calls=set()
    for row in rows:
        program=row.get('program')
        if row.get('status')!='BODY_LOWERED' or not isinstance(program,dict):continue
        if (program.get('source_call')!=row.get('call') or program.get('source_identity')!=identity
                or program.get('source_sha256')!=inspection.get('source_root_sha256')):
            raise ValueError('SOURCE_DISPATCH_PROGRAM_OWNER_MISMATCH')
        bound_calls.add(row['call'])
        bound_calls.update(dep['source_call'] for dep in program.get('source_dependency_calls',[])
            if by_call.get(dep.get('source_call'),{}).get('status')=='COMPOSED_BODY_LOWERED')
    normal, initial, calls = [], [], []
    for call in ordered_spawn_calls(stages[0],allow_literal_module_overrides=True,bound_module_calls=bound_calls):
        row = by_call.get(call['node'])
        if row is None or row.get('stage') != identity or row.get('module') != call.get('function_script'):
            raise ValueError('SOURCE_DISPATCH_CALL_BODY_MISMATCH')
        if row.get('status') != 'BODY_LOWERED' or not isinstance(row.get('program'), dict):
            raise ValueError('SOURCE_DISPATCH_BODY_NOT_READY:' + str(row.get('reason')))
        program = row['program']
        if program.get('source_call') != call['node'] or program.get('source_identity') != identity \
                or program.get('source_sha256') != inspection.get('source_root_sha256'):
            raise ValueError('SOURCE_DISPATCH_PROGRAM_OWNER_MISMATCH')
        first = row.get('initial_program', program)
        if row.get('initial_status') == 'BLOCKED':
            raise ValueError('SOURCE_DISPATCH_INITIAL_BODY_NOT_READY:' + str(row.get('initial_reason')))
        normal.append(program)
        initial.append(first)
        calls.append(call['node'])
    if not normal:
        raise ValueError('SOURCE_DISPATCH_EMPTY_STAGE')
    consumed = {dep['source_call'] for p in normal for dep in p.get('source_dependency_calls', [])}
    extra = set(by_call) - set(calls)
    if extra - consumed or any(by_call[c].get('status') != 'COMPOSED_BODY_LOWERED' for c in extra):
        raise ValueError('SOURCE_DISPATCH_UNCONSUMED_CALL')
    return {'source_identity': identity, 'source_root_sha256': inspection['source_root_sha256'],
            'source_call_order': calls, 'programs': normal, 'initial_programs': initial,
            'runtime_admitted': False, 'scope': 'SOURCE_ORDERED_EMITTER_DISPATCH_DATA'}


def compile_spawn_burst_step(motion, emitter, source_graph, expected_module_sha256, source_root_sha256):
    """Source selected burst body, not scheduling or particle admission."""
    from .module_eval import (bind_callsite_parameters, resolve_callsite_static_switches,
        resolve_compiler_static_switches, evaluate_graph)
    identity = motion['emitter_stage_scripts'][emitter]['emitter_update']
    stages = [s for s in motion['stages'] if s['script'] == identity]
    module = '/Niagara/Modules/Emitter/SpawnBurst_Instantaneous.SpawnBurst_Instantaneous'
    if len(stages) != 1 or stages[0].get('blockers') \
            or motion.get('source_engine') != '5.1.1-23901901 ++UE5+Release-5.1':
        raise ValueError('SPAWN_BURST_SOURCE_STAGE_UNVERIFIED')
    stage = stages[0]
    calls = [c for c in stage['function_calls'] if c.get('function_script') == module]
    if len(calls) != 1 or source_graph.get('source_identity') != module \
            or source_graph.get('source_sha256') != expected_module_sha256 \
            or not isinstance(source_root_sha256, str) or len(source_root_sha256) != 64:
        raise ValueError('SPAWN_BURST_SOURCE_IDENTITY_OR_REVISION_INVALID')
    call = calls[0]
    if call.get('selected_script_version') != source_graph.get('selected_version'):
        raise ValueError('SPAWN_BURST_SOURCE_VERSION_MISMATCH')
    parameters = bind_callsite_parameters(stage, call, source_graph=source_graph,
        assignment_graphs=motion.get('source_module_graphs', {}))
    builder = Builder('ENiagaraSimTarget::CPUSim')
    ports = {name: builder.current_particle_field(name, 1) for name in
        ('Emitter.LoopedAge', 'Emitter.LoopCount', 'Engine.Emitter.SpawnCountScale')}
    ports['Engine.DeltaTime'] = builder.emit('CURRENT_STEP_DELTA')
    parameters['InputMap'] = {**parameters, **ports}
    switches = resolve_callsite_static_switches(source_graph, call, source_graph.get('source_enum_root'))
    context = {'usage': stage['usage'], 'sim_target': 'ENiagaraSimTarget::CPUSim'}
    switches.update(resolve_compiler_static_switches(source_graph, **context))
    result = evaluate_graph(source_graph, parameters, switches=switches,
        compiler_context=context, function_graphs=motion.get('source_module_graphs', {}),
        intrinsics={'Solum.BirthLowering': builder, 'Solum.SourceEngine': motion['source_engine']})
    info = result.get('Emitter.Module.SpawnBurst')
    if not isinstance(info, dict) or set(info) != {'Count', 'InterpStartDt', 'IntervalDt', 'SpawnGroup'} \
            or 'Output.Module.HasSpawnedThisFrame' not in result:
        raise ValueError('SPAWN_BURST_SOURCE_OUTPUT_INCOMPLETE')
    fields = {'Emitter.Module.SpawnBurst.' + k: v for k, v in info.items()}
    fields['Output.Module.HasSpawnedThisFrame'] = result['Output.Module.HasSpawnedThisFrame']
    program = builder.finish({'fields': fields, 'source_identity': identity,
        'source_version': source_graph['selected_version'], 'source_sha256': source_root_sha256,
        'context': {'local_space': False}})
    program.update(update_program=True, execution_scope='SOURCE_SPAWN_BURST_ONLY_NOT_SCHEDULER',
        source_module_identity=module, source_module_sha256=expected_module_sha256, source_call=call['node'])
    return program


def compile_spawn_rate_step(motion,emitter,source_graph,expected_module_sha256,source_root_sha256,*,curve_ports=None,initial_step=False):
    """Original single SpawnRate body; NOT full emitter/controller admission.

    Uses the same bounded typed executor as source particle bodies. State and
    Engine scale must be current component-owned inputs, never frame defaults.
    """
    from .module_eval import (bind_callsite_parameters,resolve_callsite_static_switches,
        resolve_compiler_static_switches,evaluate_graph)
    identity=motion['emitter_stage_scripts'][emitter]['emitter_update']
    stages=[s for s in motion['stages'] if s['script']==identity]
    if len(stages)!=1 or stages[0].get('blockers') or motion.get('source_engine')!='5.1.1-23901901 ++UE5+Release-5.1':
        raise ValueError('SPAWN_RATE_SOURCE_STAGE_UNVERIFIED')
    stage=stages[0];calls=[c for c in stage['function_calls']
        if c.get('function_script')==source_graph.get('source_identity')]
    if len(calls)!=1 or source_graph.get('source_identity')!='/Niagara/Modules/Emitter/SpawnRate.SpawnRate' \
            or source_graph.get('source_sha256')!=expected_module_sha256 \
            or not isinstance(source_root_sha256,str) or len(source_root_sha256)!=64:
        raise ValueError('SPAWN_RATE_SOURCE_IDENTITY_OR_REVISION_INVALID')
    call=calls[0]
    if call.get('selected_script_version') is not None and call['selected_script_version']!=source_graph.get('selected_version'):
        raise ValueError('SPAWN_RATE_SOURCE_VERSION_MISMATCH')
    builder=Builder('ENiagaraSimTarget::CPUSim')
    ports={name:builder.current_particle_field(name,1) for name in
        ('Emitter.LoopedAge','Emitter.NormalizedLoopAge','Emitter.Module.SpawnRemainder','Engine.Emitter.SpawnCountScale')}
    initialization_sha=None
    if initial_step:
        initialization_sha=_verify_empty_source_spawn(motion,
            motion['emitter_stage_scripts'][emitter]['emitter_spawn'],{'NiagaraNodeInput','NiagaraNodeOutput'})
        # EmitterState already published age/loop inputs earlier in this same
        # chain. Only this module's uninitialized accumulator reads its original
        # MapGet default; subsequent frames retain the committed remainder.
        del ports['Emitter.Module.SpawnRemainder']
    ports['Engine.DeltaTime']=builder.emit('CURRENT_STEP_DELTA')
    if curve_ports is not None and not isinstance(curve_ports,dict):
        raise ValueError('SPAWN_RATE_CURRENT_CURVE_PORTS_INVALID')
    if set(curve_ports or {}) & set(ports):
        raise ValueError('SPAWN_RATE_CURRENT_CURVE_OVERRIDES_STATE')
    context={'usage':stage['usage'],'sim_target':'ENiagaraSimTarget::CPUSim'}
    dependency_calls=[]
    intrinsics={'Solum.BirthLowering':builder,'Solum.SourceEngine':motion['source_engine'],
                'Solum.SourceGraphReceipts':dependency_calls}
    parameters=bind_callsite_parameters(stage,call,{'InputMap':{**ports,**(curve_ports or {})}},
        assignment_graphs=motion.get('source_module_graphs',{}),source_graph=source_graph,
        compiler_context=context,intrinsics=intrinsics)
    parameters['InputMap']={**parameters,**ports}
    switches=resolve_callsite_static_switches(source_graph,call,source_graph.get('source_enum_root'))
    switches.update(resolve_compiler_static_switches(source_graph,**context))
    result=evaluate_graph(source_graph,parameters,switches=switches,compiler_context=context,
        function_graphs=motion.get('source_module_graphs',{}),intrinsics=intrinsics)
    info=result.get('Emitter.Module.SpawnOutputInfo')
    if not isinstance(info,dict) or set(info)!={'Count','InterpStartDt','IntervalDt','SpawnGroup'}:
        raise ValueError('SPAWN_RATE_SOURCE_OUTPUT_INCOMPLETE')
    fields={'Emitter.Module.SpawnOutputInfo.'+k:v for k,v in info.items()}
    fields['Emitter.Module.SpawnRemainder']=result['Emitter.Module.SpawnRemainder']
    program=builder.finish({'fields':fields,'source_identity':identity,
        'source_version':source_graph.get('selected_version'),'source_sha256':source_root_sha256,
        'context':{'local_space':False}})
    program.update(update_program=True,execution_scope='SOURCE_SPAWN_RATE_ONLY_NOT_EMITTER_STATE',
        source_module_identity=source_graph['source_identity'],source_module_sha256=expected_module_sha256,
        source_call=call['node'])
    program['source_dependency_calls']=dependency_calls
    if initial_step:
        program.update(initial_history='SOURCE_MAP_GET_DEFAULTS',initialization_sha256=initialization_sha)
    return program


def _verify_empty_source_spawn(motion,script,allowed_classes):
    """Only a source-proven passthrough permits original MapGet defaults.
    Zero function calls alone is insufficient: assignments and unknown nodes
    may initialize history. Do not infer zero-valued runtime state."""
    stages=[s for s in motion.get('stages',[]) if s.get('script')==script]
    if len(stages)!=1:
        raise ValueError('SOURCE_INITIALIZATION_STAGE_MISSING')
    stage=stages[0]
    if stage.get('blockers') or stage.get('function_calls') or stage.get('typed_assignments') \
            or not stage.get('nodes') or any(n.get('class') not in allowed_classes for n in stage['nodes']):
        raise ValueError('SOURCE_INITIALIZATION_NOT_PASSTHROUGH')
    if not isinstance(stage.get('sha256'),str) or len(stage['sha256'])!=64:
        raise ValueError('SOURCE_INITIALIZATION_REVISION_MISSING')
    if allowed_classes=={'NiagaraNodeInput','NiagaraNodeOutput'}:
        nodes=stage['nodes']
        if len(nodes)!=2 or {n['class'] for n in nodes}!=allowed_classes:
            raise ValueError('SOURCE_INITIALIZATION_NOT_PASSTHROUGH')
        for node,other in ((nodes[0],nodes[1]),(nodes[1],nodes[0])):
            pins=node.get('pins',[])
            if len(pins)!=1 or pins[0].get('linked_count')!=1 \
                    or len(pins[0].get('links',[]))!=1 \
                    or pins[0]['links'][0].get('node')!=other.get('object'):
                raise ValueError('SOURCE_INITIALIZATION_LINK_UNVERIFIED')
    return stage['sha256']


def _complete_initial_history(fields,shapes,prefix,graph):
    """Preserve source literal defaults even when first-frame dead-branch
    pruning omits their reads. Linked/bound defaults require proper lowering."""
    from .module_eval import _literal,_source_default_binding
    for name in shapes:
        if not name.startswith(prefix) or name in fields:
            continue
        defaults=[]
        for node in graph.get('nodes',[]):
            if node.get('kind')!='NiagaraNodeParameterMapGet':continue
            for pin in node.get('pins',[]):
                if pin.get('direction')!='output' or pin.get('name')!=name:continue
                if _source_default_binding(graph,pin) is not None:
                    raise ValueError('SOURCE_INITIAL_HISTORY_BOUND_DEFAULT_UNLOWERED:'+name)
                ident=node.get('default_pin_bindings',{}).get(pin['id'])
                candidates=[p for p in node['pins'] if p['id']==ident]
                if len(candidates)!=1 or any(e.get('target_pin')==ident for e in graph.get('edges',[])):
                    raise ValueError('SOURCE_INITIAL_HISTORY_LINKED_DEFAULT_UNLOWERED:'+name)
                defaults.append(_literal(candidates[0]))
        if not defaults or any(v!=defaults[0] for v in defaults):
            raise ValueError('SOURCE_INITIAL_HISTORY_DEFAULT_UNKNOWN_OR_AMBIGUOUS:'+name)
        fields[name]=defaults[0]


def compile_emitter_state_step(motion,emitter,source_graph,expected_module_sha256,source_root_sha256,*,initial_step=False):
    """Original EmitterState body in the existing executor; current world and
    system state remains explicitly supplied by the component owner."""
    from .module_eval import (bind_callsite_parameters,resolve_callsite_static_switches,
        resolve_compiler_static_switches,evaluate_graph)
    identity=motion['emitter_stage_scripts'][emitter]['emitter_update']
    stages=[s for s in motion['stages'] if s['script']==identity]
    if len(stages)!=1 or stages[0].get('blockers') or motion.get('source_engine')!='5.1.1-23901901 ++UE5+Release-5.1':
        raise ValueError('EMITTER_STATE_SOURCE_STAGE_UNVERIFIED')
    stage=stages[0];calls=[c for c in stage['function_calls'] if c.get('function_script')==source_graph.get('source_identity')]
    if len(calls)!=1 or source_graph.get('source_identity')!='/Niagara/Modules/Emitter/EmitterState.EmitterState' \
            or source_graph.get('source_sha256')!=expected_module_sha256 \
            or not isinstance(source_root_sha256,str) or len(source_root_sha256)!=64:
        raise ValueError('EMITTER_STATE_SOURCE_IDENTITY_OR_REVISION_INVALID')
    call=calls[0]
    if call.get('selected_script_version') is not None and call['selected_script_version']!=source_graph.get('selected_version'):
        raise ValueError('EMITTER_STATE_SOURCE_VERSION_MISMATCH')
    parameters=bind_callsite_parameters(stage,call,assignment_graphs=motion.get('source_module_graphs',{}),source_graph=source_graph)
    builder=Builder('ENiagaraSimTarget::CPUSim')
    shapes={'Emitter.Age':(1,'float'),'Emitter.CurrentLoopDuration':(1,'float'),
        'Emitter.CurrentLoopDelay':(1,'float'),
        'Emitter.DistanceTraveled':(1,'float'),'Emitter.ExecutionState':(1,'int'),
        'Emitter.ExecutionStateSource':(1,'int'),'Emitter.LoopCount':(1,'float'),'Emitter.LoopedAge':(1,'float'),
        'Engine.Emitter.NumParticles':(1,'int'),'Engine.Owner.LODDistanceFraction':(1,'float'),
        'Engine.Owner.Velocity':(3,'float'),'System.ExecutionState':(1,'int'),'System.ExecutionStateSource':(1,'int'),
        'System.Age':(1,'float'),'System.LoopedAge':(1,'float'),'System.CurrentLoopDuration':(1,'float'),
        'System.CurrentLoopDelay':(1,'float'),'System.LoopCount':(1,'float'),
        'System.NormalizedLoopAge':(1,'float'),'System.bCompleteOnInactive':(1,'bool')}
    ports={name:builder.current_particle_field(name,*shape) for name,shape in shapes.items()}
    initialization_sha=None
    if initial_step:
        initialization_sha=_verify_empty_source_spawn(motion,
            motion['emitter_stage_scripts'][emitter]['emitter_spawn'],{'NiagaraNodeInput','NiagaraNodeOutput'})
        ports={name:port for name,port in ports.items() if not name.startswith('Emitter.')}
    ports['Engine.DeltaTime']=builder.emit('CURRENT_STEP_DELTA')
    parameters['InputMap']={**parameters,**ports}
    switches=resolve_callsite_static_switches(source_graph,call,source_graph.get('source_enum_root'))
    context={'usage':stage['usage'],'sim_target':'ENiagaraSimTarget::CPUSim'}
    switches.update(resolve_compiler_static_switches(source_graph,**context))
    initial_history={name:None for name in shapes if initial_step and name.startswith('Emitter.')}
    result=evaluate_graph(source_graph,parameters,switches=switches,compiler_context=context,
        function_graphs=motion.get('source_module_graphs',{}),intrinsics={'Solum.BirthLowering':builder,
            'Solum.SourceEngine':motion['source_engine'],'Solum.SourceInitialHistory':initial_history})
    fields={k:v for k,v in result.items() if k.startswith('Emitter.') or k in
        ('Transient.FirstFrame','Transient.ScalabilityEmitterExecutionState')}
    fields={**{k:v for k,v in initial_history.items() if v is not None},**fields}
    if initial_step:_complete_initial_history(fields,shapes,'Emitter.',source_graph)
    if not {'Emitter.Age','Emitter.ExecutionState','Emitter.LoopedAge'}<=set(fields):
        raise ValueError('EMITTER_STATE_SOURCE_OUTPUT_INCOMPLETE')
    program=builder.finish({'fields':fields,'source_identity':identity,
        'source_version':source_graph.get('selected_version'),'source_sha256':source_root_sha256,
        'context':{'local_space':False}})
    program.update(update_program=True,execution_scope='SOURCE_EMITTER_STATE_ONLY_NOT_FULL_CONTROLLER',
        source_module_identity=source_graph['source_identity'],source_module_sha256=expected_module_sha256,
        source_call=call['node'])
    if initial_step:
        program.update(initial_history='SOURCE_MAP_GET_DEFAULTS',initialization_sha256=initialization_sha)
    return program


def compile_system_state_step(motion,source_graph,expected_module_sha256,source_root_sha256,*,initial_step=False):
    """Selected original SystemState update body, NOT full System scheduler.

    Current owner/scalability inputs and previous System history are required
    typed inputs. Emitter wrappers and their original handle ordering remain
    caller-owned; this body must not stand in for complete SystemUpdate.
    """
    import re
    from .module_eval import (bind_callsite_parameters,resolve_callsite_static_switches,
        resolve_compiler_static_switches,evaluate_graph)
    stages=[s for s in motion.get('stages',[])
            if s.get('usage')=='ENiagaraScriptUsage::SystemUpdateScript']
    if len(stages)!=1 or stages[0].get('blockers') or motion.get('source_engine')!='5.1.1-23901901 ++UE5+Release-5.1':
        raise ValueError('SYSTEM_STATE_SOURCE_STAGE_UNVERIFIED')
    stage=stages[0];calls=[c for c in stage['function_calls']
        if c.get('function_script')==source_graph.get('source_identity')]
    if len(calls)!=1 or source_graph.get('source_identity')!='/Niagara/Modules/System/SystemState.SystemState' \
            or source_graph.get('source_sha256')!=expected_module_sha256 \
            or not re.fullmatch('[0-9a-f]{64}',str(source_root_sha256)):
        raise ValueError('SYSTEM_STATE_SOURCE_IDENTITY_OR_REVISION_INVALID')
    call=calls[0]
    if call.get('selected_script_version') is not None and call['selected_script_version']!=source_graph.get('selected_version'):
        raise ValueError('SYSTEM_STATE_SOURCE_VERSION_MISMATCH')
    graphs=motion.get('source_module_graphs',{})
    parameters=bind_callsite_parameters(stage,call,assignment_graphs=graphs)
    builder=Builder('ENiagaraSimTarget::CPUSim')
    shapes={'System.Age':(1,'float'),'System.LoopedAge':(1,'float'),
        'System.CurrentLoopDuration':(1,'float'),'System.CurrentLoopDelay':(1,'float'),
        'System.LoopCount':(1,'float'),'System.ExecutionState':(1,'int'),
        'System.ExecutionStateSource':(1,'int'),'Engine.Owner.ExecutionState':(1,'int'),
        'Engine.System.NumEmittersAlive':(1,'int'),'Transient.ScalabilityExecutionState':(1,'int')}
    ports={name:builder.current_particle_field(name,*shape) for name,shape in shapes.items()}
    initialization_sha=None
    if initial_step:
        initialization_sha=_verify_empty_source_spawn(motion,
            stage['script'].rsplit('.',1)[0]+'.SystemSpawnScript',
            {'NiagaraNodeInput','NiagaraNodeOutput','NiagaraNodeEmitter'})
        # Every wrapped emitter spawn must also be source-proven passthrough.
        # This does not certify system scheduler policy or current owner inputs.
        for scripts in motion.get('emitter_stage_scripts',{}).values():
            _verify_empty_source_spawn(motion,scripts['emitter_spawn'],{'NiagaraNodeInput','NiagaraNodeOutput'})
        ports={name:port for name,port in ports.items() if not name.startswith('System.')}
    ports['Engine.DeltaTime']=builder.emit('CURRENT_STEP_DELTA')
    parameters['InputMap']={**parameters,**ports}
    context={'usage':stage['usage'],'sim_target':'ENiagaraSimTarget::CPUSim'}
    switches=resolve_callsite_static_switches(source_graph,call,source_graph.get('source_enum_root'))
    switches.update(resolve_compiler_static_switches(source_graph,**context))
    initial_history={name:None for name in shapes if initial_step and name.startswith('System.')}
    result=evaluate_graph(source_graph,parameters,switches=switches,compiler_context=context,
        function_graphs=graphs,intrinsics={'Solum.BirthLowering':builder,
            'Solum.SourceEngine':motion['source_engine'],'Solum.SourceInitialHistory':initial_history})
    fields={k:v for k,v in result.items() if k.startswith('System.') or k=='Transient.FirstFrame'}
    fields={**{k:v for k,v in initial_history.items() if v is not None},**fields}
    if initial_step:_complete_initial_history(fields,shapes,'System.',source_graph)
    if not {'System.Age','System.LoopedAge','System.ExecutionState','System.bCompleteOnInactive'}<=set(fields):
        raise ValueError('SYSTEM_STATE_SOURCE_OUTPUT_INCOMPLETE')
    program=builder.finish({'fields':fields,'source_identity':stage['script'],
        'source_version':source_graph.get('selected_version'),'source_sha256':source_root_sha256,
        'context':{'local_space':False}})
    program.update(update_program=True,execution_scope='SOURCE_SYSTEM_STATE_ONLY_NOT_SYSTEM_SCHEDULER',
        source_module_identity=source_graph['source_identity'],source_module_sha256=expected_module_sha256,
        source_call=call['node'])
    if initial_step:
        program.update(initial_history='SOURCE_MAP_GET_DEFAULTS',initialization_sha256=initialization_sha)
    return program


def field_bounds(program, field):
    """Conservative resource envelope, never particle values or sampled RNG.

    Only traverses the requested field. Live owner coordinates have no finite
    envelope here and must not be replaced by an invented zero position.
    """
    code, memo = program["instructions"], {}

    def visit(register):
        if register in memo:
            return memo[register]
        row = code[register]
        op, width = row["op"], row["width"]
        args = row["args"]
        if op == "CONST":
            result = [(float(v), float(v)) for v in row["values"]]
        elif op == "PACK":
            result = [visit(a)[0] for a in args]
        elif op == "COMPONENT":
            result = [visit(args[0])[row["component"]]]
        elif op == "SELECT":
            # Union both branches; no need to fabricate a random condition.
            result = [(min(a[0], b[0]), max(a[1], b[1]))
                      for a, b in zip(visit(args[1]), visit(args[2]))]
        elif op == "CAST" and row["kind"] == "float":
            result = visit(args[0])
        elif op.startswith("Numeric::") and "Rand" in op:
            result = [(min(0., lo), max(0., hi)) for lo, hi in visit(args[0])]
        elif op in ("Numeric::Add", "Numeric::Subtract", "Numeric::Mul", "Numeric::Div"):
            values = [visit(a) for a in args]
            result = []
            for component in range(width):
                lo, hi = values[0][component if len(values[0]) > 1 else 0]
                for value in values[1:]:
                    a, b = value[component if len(value) > 1 else 0]
                    if op == "Numeric::Add": lo, hi = lo + a, hi + b
                    elif op == "Numeric::Subtract": lo, hi = lo - b, hi - a
                    else:
                        if op == "Numeric::Div":
                            if a <= 0 <= b:
                                raise ValueError("BIRTH_BOUND_DIVISION_ZERO")
                            a, b = 1. / b, 1. / a
                        products = (lo*a, lo*b, hi*a, hi*b)
                        lo, hi = min(products), max(products)
                result.append((lo, hi))
        else:
            raise ValueError("BIRTH_FIELD_BOUND_UNPROVEN:" + field + ":" + op)
        if len(result) != width or any(not math.isfinite(x) for pair in result for x in pair):
            raise ValueError("BIRTH_FIELD_BOUND_INVALID:" + field)
        memo[register] = result
        return result

    return visit(program["fields"][field])
