#include "SolumGameplayGraph.h"
#include "SolumGameplayDocument.h"
#include "SolumCreatorEngineBindings.h"
#include <iostream>

using namespace solum::creator;
using namespace solum::creator::game;
static unsigned checks = 0;
static void check(bool ok, const char* name) {
    if (!ok) throw std::runtime_error(name);
    ++checks;
}
template<class Action> static void reject(Action action, const char* code) {
    try { action(); } catch (const ContractError& error) { check(error.code == code, code); return; }
    throw std::runtime_error(std::string("expected rejection: ") + code);
}
static Node constant(std::size_t out, Value value, std::size_t next = End) {
    Node n; n.op=Op::Constant; n.out=out; n.literal=std::move(value); n.next=next; return n;
}
static Node read(std::size_t out, std::string name, std::size_t next = End) {
    Node n; n.op=Op::Read; n.out=out; n.name=std::move(name); n.next=next; return n;
}
static Node write(std::string name, std::size_t arg, std::size_t next = End) {
    Node n; n.op=Op::Write; n.name=std::move(name); n.args={arg}; n.next=next; return n;
}
static Node binary(Op op, std::size_t out, std::size_t a, std::size_t b, std::size_t next = End) {
    Node n; n.op=op; n.out=out; n.args={a,b}; n.next=next; return n;
}
static Node returning(std::size_t value = End) {
    Node n; n.op=Op::Return; if(value!=End)n.args={value}; return n;
}
static Program fixture() {
    Graph hero; hero.id="Hero";
    hero.variables={{"hits", int64_t{0}, Access::Public}, {"clock", 0.0, Access::Public},
                    {"secret", false, Access::Private}};
    Function boot; boot.name="boot"; boot.registers={Type::Integer};
    boot.nodes={constant(0,int64_t{7},1),write("hits",0)};
    Function tick; tick.name="tick"; tick.inputs={Type::Float};
    tick.registers={Type::Float,Type::Float,Type::Float};
    tick.nodes={read(1,"clock",1),binary(Op::Add,2,0,1,2),write("clock",2)};
    Function sum; sum.name="sum"; sum.access=Access::Public;
    sum.inputs={Type::Integer,Type::Integer}; sum.registers={Type::Integer,Type::Integer,Type::Integer};
    sum.output=Type::Integer; sum.nodes={binary(Op::Add,2,0,1,1),returning(2)};
    Function call; call.name="call"; call.registers={Type::Integer,Type::Integer,Type::Integer};
    Node invoke; invoke.op=Op::Call; invoke.name="sum"; invoke.args={0,1}; invoke.out=2; invoke.next=3;
    call.nodes={constant(0,int64_t{10},1),constant(1,int64_t{20},2),invoke,write("hits",2)};
    Function branch; branch.name="choose"; branch.inputs={Type::Boolean};
    branch.registers={Type::Boolean,Type::Integer};
    Node select; select.op=Op::Branch; select.args={0}; select.branches={1,3};
    branch.nodes={select,constant(1,int64_t{1},2),write("hits",1),constant(1,int64_t{2},4),write("hits",1)};
    Function sequence; sequence.name="sequence"; sequence.registers={Type::Integer};
    Node fork; fork.op=Op::Sequence; fork.branches={1,3}; fork.next=5;
    sequence.nodes={fork,constant(0,int64_t{3},2),write("hits",0),constant(0,int64_t{4},4),
                    write("hits",0),constant(0,int64_t{5},6),write("hits",0)};
    hero.functions={boot,tick,sum,call,branch,sequence};
    hero.events={{"BeginPlay","boot"},{"Tick","tick"},{"Call","call"},
                 {"Choose","choose"},{"Sequence","sequence"}};
    return {{hero}};
}
static int64_t hits(const Runtime& runtime, InstanceId id) {
    return std::get<int64_t>(runtime.readPublic(id,"hits"));
}
static void functional() {
    Runtime runtime(fixture()); auto hero=runtime.create("Hero"), other=runtime.create("Hero");
    check(runtime.state(hero)==State::Created && hits(runtime,hero)==0,"created/default");
    check(!runtime.tick(hero,.1).accepted,"tick before begin");
    check(runtime.start(hero).accepted && hits(runtime,hero)==7,"begin play");
    check(!runtime.start(hero).accepted && hits(runtime,hero)==7,"begin exactly once");
    check(runtime.start(other).accepted && hits(runtime,other)==7,"independent instance");
    for(int i=0;i<60;++i)check(runtime.tick(hero,1.0/60).accepted,"tick");
    check(std::abs(std::get<double>(runtime.readPublic(hero,"clock"))-1.0)<1e-12,"accumulation");
    check(runtime.send(hero,"Call").accepted && hits(runtime,hero)==30,"local function call");
    auto called=runtime.call(hero,"sum",{int64_t{6},int64_t{9}});
    check(called.accepted && called.output && std::get<int64_t>(*called.output)==15,"public host call result");
    check(!runtime.call(hero,"boot").accepted && runtime.state(hero)==State::Active,"host cannot call private");
    check(runtime.call(hero,"bad\nname").reason=="GAME_IDENTIFIER","diagnostics cannot inject lines");
    check(runtime.send(hero,"\xf0\x9f\x98\x80").reason=="GAME_IDENTIFIER","public identifier boundary ASCII");
    check(hits(runtime,other)==7,"instance isolation");
    check(runtime.send(hero,"Choose",{true}).accepted && hits(runtime,hero)==1,"branch true");
    check(runtime.send(hero,"Choose",{false}).accepted && hits(runtime,hero)==2,"branch false");
    check(runtime.send(hero,"Sequence").accepted && hits(runtime,hero)==5,"sequence branches then continuation");
    reject([&]{runtime.readPublic(hero,"secret");},"GAME_PRIVATE_VARIABLE");
    check(!runtime.send(hero,"Tick",{.1}).accepted,"cannot synthesize tick");
    check(!runtime.send(hero,"BeginPlay").accepted,"cannot repeat lifecycle event");
    check(!runtime.tick(hero,-1).accepted && runtime.state(hero)==State::Active,"bad dt no mutation");
    check(!runtime.tick(hero,std::numeric_limits<double>::quiet_NaN()).accepted,"NaN dt");
    check(!runtime.send(hero,"Choose",{int64_t{1}}).accepted
          && runtime.state(hero)==State::Active,"no implicit bool conversion");
    check(!runtime.send(hero,"missing").accepted,"missing event");
    check(runtime.stop(hero).accepted && runtime.state(hero)==State::Stopped,"stop");
    check(!runtime.tick(hero,.1).accepted && !runtime.start(hero).accepted,"stopped no restart");
    check(runtime.destroy(hero) && !runtime.destroy(hero),"destroy once");
    check(!runtime.send(hero,"Call").accepted,"destroyed handle rejected");
    check(runtime.create("Hero")>other,"handles not recycled");
}
static void allTypes() {
    std::vector<Value> values={.25,int64_t{-123},true,std::string("Привет"),Vector{{1,2,3}},Transform{}};
    for(const auto& value:values) {
        Graph g; g.id="Types"; g.variables={{"value",value,Access::Public}};
        Function f; f.name="set"; f.registers={type(value)};
        f.nodes={constant(0,value,1),write("value",0)};
        g.functions={f}; g.events={{"BeginPlay","set"}};
        auto encoded=Document::encode(Program{{g}});
        auto restored=Document::decode(encoded);
        check(Document::encode(restored)==encoded,"all types stable serialization");
        Runtime runtime(std::move(restored)); auto id=runtime.create("Types");
        check(runtime.start(id).accepted && runtime.readPublic(id,"value")==value,"all six types");
    }
    reject([]{game::validate(Value{std::numeric_limits<double>::infinity()});},"GAME_FLOAT_NONFINITE");
    reject([]{game::validate(Value{Vector{{0,NAN,0}}});},"GAME_VECTOR_NONFINITE");
    Transform bad; bad.trs[6]=2;
    reject([&]{game::validate(Value{bad});},"GAME_QUATERNION_NOT_UNIT");
    bad=Transform{};bad.trs[7]=0;
    reject([&]{game::validate(Value{bad});},"GAME_SCALE_ZERO");
    bad=Transform{};bad.trs[7]=-1;game::validate(Value{bad});++checks;
}
static void validation() {
    auto p=fixture(); p.graphs.push_back(p.graphs[0]);
    reject([&]{p.validate();},"GAME_GRAPH_DUPLICATE");
    p=fixture();p.graphs[0].functions[0].nodes[0].literal=false;
    reject([&]{p.validate();},"GAME_CONSTANT_TYPE");
    p=fixture();p.graphs[0].functions[0].nodes[0].next=9999;
    reject([&]{p.validate();},"GAME_EDGE_RANGE");
    p=fixture();p.graphs[0].functions[0].nodes[0].out=99;
    reject([&]{p.validate();},"GAME_REGISTER_RANGE");
    p=fixture();p.graphs[0].functions[0].nodes[0].op=static_cast<Op>(99);
    reject([&]{p.validate();},"GAME_OPCODE_UNKNOWN");
    p=fixture();p.graphs[0].events["Tick"]="boot";
    reject([&]{p.validate();},"GAME_TICK_SIGNATURE");
    p=fixture();p.graphs[0].events["BeginPlay"]="sum";
    reject([&]{p.validate();},"GAME_EVENT_RETURN_TYPE");
    p=fixture();p.graphs[0].variables.push_back(p.graphs[0].variables[0]);
    reject([&]{p.validate();},"GAME_VARIABLE_DUPLICATE");
}
static void faults() {
    auto p=fixture();
    p.graphs[0].functions[0].nodes={write("hits",0)};
    Runtime uninitialized(p);auto id=uninitialized.create("Hero");auto r=uninitialized.start(id);
    check(!r.accepted && r.reason=="GAME_READ_UNINITIALIZED" && r.stateChanged
          && uninitialized.state(id)==State::Faulted,"read before initialization faults");
    p=fixture();p.graphs[0].functions[0].nodes[1].next=1;
    Runtime loop(p);id=loop.create("Hero");r=loop.start(id);
    check(!r.accepted && r.reason=="GAME_STEP_BUDGET" && r.steps==10001
          && loop.state(id)==State::Faulted && hits(loop,id)==7,"bounded loop preserves actual writes");
    check(r.diagnostic().find("STATE_MAY_HAVE_CHANGED")!=std::string::npos,"no false rollback");
    p=fixture();auto& boot=p.graphs[0].functions[0];
    boot.registers={Type::Integer,Type::Integer,Type::Integer};
    boot.nodes={constant(0,std::numeric_limits<int64_t>::max(),1),constant(1,int64_t{1},2),
                binary(Op::Add,2,0,1,3),write("hits",2)};
    Runtime overflow(p);id=overflow.create("Hero");r=overflow.start(id);
    check(!r.accepted && r.reason=="GAME_INTEGER_OVERFLOW" && hits(overflow,id)==0,"int overflow before write");
    p=fixture();Node self;self.op=Op::Call;self.name="boot";
    p.graphs[0].functions[0].nodes={self};Runtime recursion(p);id=recursion.create("Hero");
    r=recursion.start(id);check(!r.accepted && r.reason=="GAME_CALL_DEPTH_BUDGET","recursive bound");
}
static void crossCalls() {
    auto p=fixture();Graph caller;caller.id="Caller";caller.variables={{"answer",int64_t{0},Access::Public}};
    Function f;f.name="invoke";f.inputs={Type::Integer};
    f.registers={Type::Integer,Type::Integer,Type::Integer,Type::Integer};
    Node n;n.op=Op::Call;n.receiver=0;n.graph="Hero";n.name="sum";n.args={1,2};n.out=3;n.next=3;
    f.nodes={constant(1,int64_t{100},1),constant(2,int64_t{23},2),n,write("answer",3)};
    caller.functions={f};caller.events={{"Invoke","invoke"}};p.graphs.push_back(caller);
    Runtime runtime(p);auto target=runtime.create("Hero"), source=runtime.create("Caller");
    runtime.start(target);runtime.start(source);
    check(runtime.send(source,"Invoke",{target}).accepted
          && std::get<int64_t>(runtime.readPublic(source,"answer"))==123,"public cross graph call");
    p.graphs[0].functions[2].access=Access::Private;
    reject([&]{p.validate();},"GAME_PRIVATE_CALL");
    runtime.destroy(target);auto r=runtime.send(source,"Invoke",{target});
    check(!r.accepted && r.reason=="GAME_INSTANCE_STALE" && runtime.state(source)==State::Faulted,
          "stale callee faults caller safely");
}
static void dispatchers() {
    auto p=fixture();auto& g=p.graphs[0];g.dispatchers={{"Hit",{Type::Boolean}}};
    Function emit;emit.name="emit";emit.inputs={Type::Boolean};emit.registers={Type::Boolean};
    Node n;n.op=Op::Emit;n.name="Hit";n.args={0};emit.nodes={n};
    g.functions.push_back(emit);g.events["Emit"]="emit";
    Runtime runtime(p);auto sender=runtime.create("Hero"), receiver=runtime.create("Hero");
    // Components must be able to prepare subscriptions before the BeginPlay phase.
    auto prepared=runtime.subscribe(sender,"Hit",receiver,"Choose");
    check(runtime.unsubscribe(prepared),"created subscriptions may be prepared before activation");
    runtime.start(sender);runtime.start(receiver);
    auto token=runtime.subscribe(sender,"Hit",receiver,"Choose");
    reject([&]{runtime.subscribe(sender,"Hit",receiver,"Choose");},"GAME_SUBSCRIPTION_DUPLICATE");
    reject([&]{runtime.subscribe(sender,"Hit",receiver,"Call");},"GAME_SUBSCRIPTION_TYPE");
    reject([&]{runtime.subscribe(sender,"Hit",receiver,"BeginPlay");},"GAME_SUBSCRIPTION_EVENT");
    check(runtime.send(sender,"Emit",{true}).accepted && hits(runtime,receiver)==1,"event dispatcher typed delivery");
    check(runtime.unsubscribe(token) && !runtime.unsubscribe(token),"unsubscribe idempotent");
    check(runtime.send(sender,"Emit",{false}).accepted && hits(runtime,receiver)==1,"no event after unsubscribe");
    runtime.subscribe(sender,"Hit",receiver,"Choose");runtime.stop(receiver);
    check(runtime.send(sender,"Emit",{false}).accepted,"stop removes subscription");
    auto fresh=runtime.create("Hero");runtime.start(fresh);
    runtime.subscribe(sender,"Hit",fresh,"Choose");runtime.destroy(fresh);
    check(runtime.send(sender,"Emit",{false}).accepted,"destroy removes subscription");
    p.graphs[0].functions.back().nodes[0].args.clear();
    reject([&]{p.validate();},"GAME_DISPATCHER_ARITY");
    p=fixture();auto& preparedGraph=p.graphs[0];preparedGraph.dispatchers={{"Hit",{Type::Boolean}}};
    Function emitBoot;emitBoot.name="emitBoot";emitBoot.registers={Type::Boolean};
    Node hit;hit.op=Op::Emit;hit.name="Hit";hit.args={0};
    emitBoot.nodes={constant(0,true,1),hit};preparedGraph.functions.push_back(emitBoot);
    preparedGraph.events["BeginPlay"]="emitBoot";
    Runtime preparedRuntime(p);auto before=preparedRuntime.create("Hero"),after=preparedRuntime.create("Hero");
    preparedRuntime.subscribe(before,"Hit",after,"Choose");
    check(preparedRuntime.startAll({before,after}).accepted && hits(preparedRuntime,after)==1,
        "prepared listener receives peer BeginPlay emission");
}
static void documents() {
    auto encoded=Document::encode(fixture());
    auto restored=Document::decode(encoded);
    check(Document::encode(restored)==encoded,"program roundtrip canonical");
    Runtime runtime(std::move(restored));auto id=runtime.create("Hero");
    check(runtime.start(id).accepted && runtime.send(id,"Call").accepted && hits(runtime,id)==30,
        "loaded graph same execution");
    reject([]{Document::decode("{}");},"FIELD_MISSING");
    auto bad=encoded;auto at=bad.find("\"version\":1");bad.replace(at,11,"\"version\":3");
    reject([&]{Document::decode(bad);},"GAME_DOCUMENT_VERSION");
    bad=encoded;at=bad.find("CONSTANT");bad.replace(at,8,"UNKNOWN");
    reject([&]{Document::decode(bad);},"GAME_OPCODE_UNKNOWN");
    bad=encoded;at=bad.find("\"id\":\"Hero\"");bad.insert(at,"\"id\":\"Other\",");
    reject([&]{Document::decode(bad);},"FIELD_DUPLICATE");
    bad=encoded;const std::string needle="\"type\":\"INTEGER\",\"value\":\"0\"";
    at=bad.find(needle);check(at!=std::string::npos,"integer fixture present");
    bad.replace(at,needle.size(),"\"type\":\"INTEGER\",\"value\":\"9223372036854775808\"");
    reject([&]{Document::decode(bad);},"GAME_DOCUMENT_INTEGER");
    auto p=fixture();p.graphs[0].variables[0].initial=std::numeric_limits<int64_t>::max();
    check(std::get<int64_t>(Document::decode(Document::encode(p)).graphs[0].variables[0].initial)
        ==std::numeric_limits<int64_t>::max(),"lossless int64 max");
    p.graphs[0].variables[0].initial=std::numeric_limits<int64_t>::min();
    check(std::get<int64_t>(Document::decode(Document::encode(p)).graphs[0].variables[0].initial)
        ==std::numeric_limits<int64_t>::min(),"lossless int64 min");
}
static void arithmetic() {
    for(auto op:{Op::Add,Op::Subtract,Op::Multiply,Op::Less,Op::Equal}) {
        for(bool integral:{false,true}) {
            Graph graph;graph.id="Math";Function function;function.name="calculate";function.access=Access::Public;
            Type number=integral?Type::Integer:Type::Float;
            Type result=(op==Op::Less||op==Op::Equal)?Type::Boolean:number;
            function.inputs={number,number};function.registers={number,number,result};function.output=result;
            function.nodes={binary(op,2,0,1,1),returning(2)};graph.functions={function};
            Runtime runtime(Program{{graph}});auto id=runtime.create("Math");runtime.start(id);
            Value left=integral?Value{int64_t{7}}:Value{7.0},right=integral?Value{int64_t{3}}:Value{3.0};
            auto receipt=runtime.call(id,"calculate",{left,right});
            check(receipt.accepted && receipt.output.has_value(),"math returned typed value");
            if(op==Op::Less||op==Op::Equal)check(!std::get<bool>(*receipt.output),"comparison correct");
            else {int expected=op==Op::Add?10:op==Op::Subtract?4:21;
                check(integral?std::get<int64_t>(*receipt.output)==expected:std::get<double>(*receipt.output)==expected,
                    "numeric result correct");}
            check(runtime.tick(id,.1).accepted,"optional tick is no op");
        }
    }
    for(auto op:{Op::Add,Op::Subtract}) {
        Graph g;g.id="Vectors";Function f;f.name="v";f.access=Access::Public;
        f.inputs={Type::Vector,Type::Vector};f.registers={Type::Vector,Type::Vector,Type::Vector};f.output=Type::Vector;
        f.nodes={binary(op,2,0,1,1),returning(2)};g.functions={f};Runtime r(Program{{g}});auto id=r.create("Vectors");r.start(id);
        auto result=r.call(id,"v",{Vector{{1,2,3}},Vector{{3,2,1}}});
        check(result.accepted && std::get<Vector>(*result.output)==(op==Op::Add?Vector{{4,4,4}}:Vector{{-2,0,2}}),
            "vector operation correct");
    }
    auto p=fixture();p.graphs[0].functions[2].inputs={Type::Float,Type::Float};
    p.graphs[0].functions[2].registers={Type::Float,Type::Float,Type::Float};
    p.graphs[0].functions[2].output=Type::Float;
    // Drop the old integer caller so only this independent float boundary is exercised.
    p.graphs[0].functions.erase(p.graphs[0].functions.begin()+3);p.graphs[0].events.erase("Call");
    Runtime overflow(p);auto id=overflow.create("Hero");overflow.start(id);
    auto receipt=overflow.call(id,"sum",{std::numeric_limits<double>::max(),std::numeric_limits<double>::max()});
    check(!receipt.accepted && receipt.reason=="GAME_FLOAT_OVERFLOW","finite float inputs can overflow");
}
static void engineCalls() {
    Graph graph;graph.id="PhysicsMath";Function f;f.name="mass";f.access=Access::Public;
    f.inputs={Type::String,Type::Float,Type::Boolean};f.registers={Type::String,Type::Float,Type::Boolean,Type::Float};
    f.output=Type::Float;Node n;n.op=Op::HostCall;n.name="matter.solid_mass";n.args={0,1,2};n.out=3;n.next=1;
    f.nodes={n,returning(3)};graph.functions={f};Program program{{graph}};
    auto bindings=enginePureBindings();
    reject([&]{program.validate();},"GAME_HOST_BINDING_MISSING");
    auto encoded=Document::encode(program,bindings);
    Runtime runtime(Document::decode(encoded,bindings),bindings);auto id=runtime.create("PhysicsMath");runtime.start(id);
    auto result=runtime.call(id,"mass",{std::string("solum.metal.steel"),.001,true});
    check(result.accepted && result.output && std::abs(std::get<double>(*result.output)-7.85)<1e-12,
        "actual canonical Matter solid_mass called");
    result=runtime.call(id,"mass",{std::string("solum.metal.steel"),.001,false});
    check(!result.accepted && result.reason=="GAME_HOST_REJECTED:SolumMatterCore:SOLID_VOLUME_UNPROVEN",
        "canonical owner rejects unproven solid volume");
    id=runtime.create("PhysicsMath");runtime.start(id);
    result=runtime.call(id,"mass",{std::string("unknown"),.001,true});
    check(!result.accepted && result.reason=="GAME_HOST_REJECTED:SolumMatterCore:PRESET_NOT_REGISTERED",
        "no guessed material profile");
    auto bad=program;bad.graphs[0].functions[0].nodes[0].args={0};
    reject([&]{bad.validate(bindings);},"GAME_HOST_ARITY");
    bindings[0].invoke=[](const std::vector<Value>&)->HostResult{return {true, false, {}};};
    Runtime wrong(program,bindings);id=wrong.create("PhysicsMath");wrong.start(id);
    result=wrong.call(id,"mass",{std::string("solum.metal.steel"),.001,true});
    check(!result.accepted && result.reason=="GAME_RESULT_TYPE","wrong callback result rejected");
    bindings[0].invoke=[](const std::vector<Value>&)->HostResult{throw std::runtime_error("failure");};
    Runtime throwing(program,bindings);id=throwing.create("PhysicsMath");throwing.start(id);
    result=throwing.call(id,"mass",{std::string("solum.metal.steel"),.001,true});
    check(!result.accepted && result.reason=="GAME_HOST_EXCEPTION:SolumMatterCore"
          && throwing.state(id)==State::Faulted,"host exceptions bounded and faulted");
    graph.functions[0].name="box";graph.functions[0].inputs={Type::Vector};
    graph.functions[0].registers={Type::Vector,Type::Float};graph.functions[0].nodes[0].name="matter.box_volume";
    graph.functions[0].nodes[0].args={0};graph.functions[0].nodes[0].out=1;graph.functions[0].nodes[1].args={1};
    bindings=enginePureBindings();Runtime box(Program{{graph}},bindings);id=box.create("PhysicsMath");box.start(id);
    result=box.call(id,"box",{Vector{{.5,1,2}}});
    check(result.accepted && std::get<double>(*result.output)==8,"actual canonical box_volume called");
}
static void instanceConfiguration() {
    Graph a;a.id="A";a.variables={{"peer",int64_t{0},Access::Public},{"secret",false,Access::Private}};
    Function boot;boot.name="boot";boot.registers={Type::Integer};
    Node call;call.op=Op::Call;call.receiver=0;call.graph="B";call.name="ping";
    boot.nodes={read(0,"peer",1),call};a.functions={boot};a.events={{"BeginPlay","boot"}};
    Graph b;b.id="B";b.variables={{"hits",int64_t{0},Access::Public}};
    Function ping;ping.name="ping";ping.access=Access::Public;ping.registers={Type::Integer};
    ping.nodes={constant(0,int64_t{1},1),write("hits",0)};b.functions={ping};
    Runtime runtime(Program{{a,b}});auto first=runtime.create("A"),second=runtime.create("B");
    auto result=runtime.configure(first,"peer",second);
    check(result.accepted && result.stateChanged && std::get<int64_t>(runtime.readPublic(first,"peer"))==second,
        "instance override before start");
    check(!runtime.configure(first,"peer",second).stateChanged,"equal override is no op");
    check(runtime.configure(first,"peer",true).reason=="GAME_VARIABLE_TYPE","no implicit instance override coercion");
    check(runtime.configure(first,"secret",true).reason=="GAME_PRIVATE_VARIABLE","private property override denied");
    check(runtime.configure(first,"unknown",true).reason=="GAME_VARIABLE_MISSING","unknown override denied");
    check(runtime.state(first)==State::Created,"failed preparation leaves created instance editable");
    auto extra=runtime.create("A");
    check(std::get<int64_t>(runtime.readPublic(extra,"peer"))==0,"override does not mutate class or peer defaults");
    result=runtime.startAll({first,first});
    check(!result.accepted && !result.stateChanged && runtime.state(first)==State::Created,
        "duplicate activation rejected before mutation");
    result=runtime.startAll({first,999999});
    check(!result.accepted && !result.stateChanged && runtime.state(first)==State::Created,
        "all group handles validated before activation");
    result=runtime.startAll({first,second});
    check(result.accepted && std::get<int64_t>(runtime.readPublic(second,"hits"))==1,
        "BeginPlay cross call sees peer active even before peer BeginPlay");
    check(runtime.configure(first,"peer",second).reason=="GAME_VARIABLE_CONFIG_STATE"
        && runtime.state(first)==State::Active,"configuration cannot silently change live game state");
    check(!runtime.startAll({}).accepted,"empty activation rejected");
    // Failure in one BeginPlay faults the whole newly activated group, no silent partial success.
    auto faulty=runtime.create("A"),partner=runtime.create("B");
    result=runtime.startAll({faulty,partner});
    check(!result.accepted && runtime.state(faulty)==State::Faulted
        && runtime.state(partner)==State::Faulted,"activation group fails closed");
}
static void instanceInspector() {
    auto p=fixture();
    Runtime hidden(p); auto h=hidden.create("Hero");
    check(hidden.instanceProperties(h).empty(),"public does not imply editor exposure");
    check(hidden.configureInstance(h,"hits",int64_t{4}).reason=="GAME_VARIABLE_NOT_INSTANCE_EDITABLE",
        "hidden public rejected by inspector");
    p.graphs[0].variables[0].instanceEditable=true;
    p.graphs[0].variables[2].instanceEditable=true;
    auto encoded=Document::encode(p);
    check(encoded.find("\"version\":2")!=std::string::npos,"exposure explicitly versions document");
    auto restored=Document::decode(encoded);
    check(Document::encode(restored)==encoded,"v2 exposure/private access roundtrip");
    Runtime runtime(restored);auto a=runtime.create("Hero"),b=runtime.create("Hero");
    auto props=runtime.instanceProperties(a);
    check(props.size()==2 && props[0].name=="hits" && !props[0].overridden,
        "only checked variables appear in stable definition order");
    check(runtime.configureInstance(a,"secret",true).accepted,"private exposed property editable by trusted editor");
    reject([&]{runtime.readPublic(a,"secret");},"GAME_PRIVATE_VARIABLE");
    check(runtime.configure(a,"secret",false).reason=="GAME_PRIVATE_VARIABLE",
        "editor exposure does not grant cross-graph access");
    check(runtime.instanceProperties(a)[1].overridden && !runtime.instanceProperties(b)[1].overridden,
        "override isolated from peer");
    check(runtime.configureInstance(a,"hits",int64_t{25}).stateChanged,"author override");
    props=runtime.instanceProperties(a);
    check(std::get<int64_t>(props[0].value)==25 && std::get<int64_t>(props[0].defaultValue)==0,
        "default separate from instance value");
    props[0].name="copy";props[0].value=int64_t{999};
    check(runtime.instanceProperties(a)[0].name=="hits" && hits(runtime,a)==25,"snapshot owns copies");
    check(!runtime.configureInstance(a,"hits",int64_t{25}).stateChanged,"equal edit no op");
    check(runtime.configureInstance(a,"hits",true).reason=="GAME_VARIABLE_TYPE" && hits(runtime,a)==25,
        "wrong type no mutation");
    check(runtime.configureInstance(a,"hits",INFINITY).reason=="GAME_FLOAT_NONFINITE",
        "nonfinite rejected without mutation");
    check(runtime.configureInstance(a,"absent",false).reason=="GAME_VARIABLE_MISSING","unknown rejected");
    check(runtime.resetInstance(a,"clock").reason=="GAME_VARIABLE_NOT_INSTANCE_EDITABLE","hidden reset rejected");
    check(runtime.resetInstance(a,"hits").stateChanged && hits(runtime,a)==0
        && !runtime.instanceProperties(a)[0].overridden,"reset clears override");
    check(!runtime.resetInstance(a,"hits").stateChanged,"equal reset no op");
    check(Document::encode(restored)==encoded,"instance edits do not mutate blueprint definition");
    check(runtime.start(a).accepted,"play after inspector preparation");
    reject([&]{runtime.instanceProperties(a);},"GAME_VARIABLE_CONFIG_STATE");
    check(runtime.resetInstance(a,"hits").reason=="GAME_VARIABLE_CONFIG_STATE" && hits(runtime,a)==7,
        "reset never rewinds live runtime");
    runtime.destroy(b);
    reject([&]{runtime.instanceProperties(b);},"GAME_INSTANCE_STALE");
    check(runtime.configureInstance(b,"hits",int64_t{1}).reason=="GAME_INSTANCE_STALE","stale edit rejected");
    auto bad=encoded;auto at=bad.find("\"instanceEditable\":true");
    bad.replace(at,23,"\"instanceEditable\":1");
    reject([&]{Document::decode(bad);},"GAME_INSTANCE_EDITABLE_TYPE");
    auto legacy=Document::decode(Document::encode(fixture()));
    check(!legacy.graphs[0].variables[0].instanceEditable,"v1 never auto exposes public variables");
    // Required v2 metadata cannot be omitted, including false values on hidden variables.
    bad=encoded;at=bad.find(",\"instanceEditable\":true");bad.erase(at,24);
    reject([&]{Document::decode(bad);},"FIELD_MISSING");
    auto oldWithFlag=Document::encode(fixture());at=oldWithFlag.find("\"access\":\"PUBLIC\"");
    oldWithFlag.insert(at,"\"instanceEditable\":true,");
    reject([&]{Document::decode(oldWithFlag);},"FIELD_UNKNOWN");
    p.graphs[0].variables[0].instanceEditable=false;p.graphs[0].variables[2].instanceEditable=false;
    check(Document::encode(p)==Document::encode(fixture()),"unchecking all returns canonical legacy graph");
    Graph defaults;defaults.id="Defaults";defaults.variables={{"damage",int64_t{25},Access::Private,true}};
    Runtime rdefault(Program{{defaults}});auto d=rdefault.create("Defaults");
    check(rdefault.configureInstance(d,"damage",int64_t{100}).accepted
        && rdefault.resetInstance(d,"damage").accepted
        && std::get<int64_t>(rdefault.instanceProperties(d)[0].value)==25,"reset nonzero authored default, not zero");
    for(const Value& value:std::vector<Value>{.5,int64_t{25},true,std::string("Имя"),Vector{{1,2,3}},Transform{}}) {
        Graph g;g.id="Properties";g.variables={{"parameter",value,Access::Private,true}};
        Runtime r(Program{{g}});auto id=r.create("Properties");
        check(r.instanceProperties(id)[0].value==value && r.configureInstance(id,"parameter",value).accepted,
            "all six types exposed without coercion");
    }
}
int main() {
    try { functional();allTypes();validation();faults();crossCalls();dispatchers();documents();arithmetic();engineCalls();instanceConfiguration();instanceInspector();
        std::cout << "GAMEPLAY_CORE_CHECKS=" << checks << " PASS\n";
        std::cout << "ANDROID_LINKAGE=UNAVAILABLE_NOT_BUILT\n";
    } catch(const std::exception& error) {std::cerr<<error.what()<<'\n';return 1;}
}
