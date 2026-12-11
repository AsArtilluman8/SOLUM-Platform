// Offline authoring CHECK_FAST. Runs the SAME native core, no world, renderer, file writes or JNI.
#include "SolumGameplayDocument.h"
#include "SolumCreatorEngineBindings.h"
#include <iostream>
#include <iterator>

using namespace solum::creator;
using namespace solum::creator::game;
static void smallArray(const Json& value, unsigned maximum) {
    require(value.IsArray() && value.Size() <= maximum, "PREVIEW_ARRAY_BUDGET");
}
static std::vector<Value> arguments(const Json& value) {
    smallArray(value,16); std::vector<Value> result;
    for (const auto& v:value.GetArray()) result.push_back(Document::decodeValue(v));
    return result;
}
static void receipt(JsonWriter& writer, const Receipt& value,
                    const std::vector<InstanceProperty>* properties = nullptr) {
    writer.StartObject(); writer.Key("accepted"); writer.Bool(value.accepted);
    writer.Key("stateChanged"); writer.Bool(value.stateChanged);
    writer.Key("reason"); writeString(writer,value.reason);
    writer.Key("steps"); writer.Uint64(value.steps);
    writer.Key("diagnostic"); writeString(writer,value.diagnostic());
    writer.Key("output");
    if(value.output)Document::encodeValue(writer,*value.output);else writer.Null();
    if(properties) { writer.Key("properties"); Document::writeInstanceProperties(writer,*properties); }
    writer.EndObject();
}
static std::string run(const std::string& raw) {
    auto request=parse(raw,1024*1024);
    require(request.HasMember("operation"),"PREVIEW_OPERATION_MISSING");
    auto op=string(request["operation"]);
    require(op=="validate"||op=="preview","PREVIEW_OPERATION_UNKNOWN");
    if(op=="validate")fields(request,{"operation","document"});
    else fields(request,{"operation","document","instances","actions","observe"});
    rapidjson::StringBuffer source;JsonWriter sourceWriter(source);
    require(request["document"].Accept(sourceWriter),"PREVIEW_DOCUMENT_ENCODING");
    auto bindings=enginePureBindings();
    auto program=Document::decode({source.GetString(),source.GetSize()},bindings);
    rapidjson::StringBuffer buffer;JsonWriter writer(buffer);
    writer.StartObject();writer.Key("owner");writer.String("GameplayRuntime");
    writer.Key("proof");writer.String("OFFLINE_CPP_AUTHORING_NOT_ANDROID_WORLD");
    writer.Key("graphCount");writer.Uint64(program.graphs.size());
    writer.Key("operation");writeString(writer,op);
    writer.Key("hostBindings");writer.StartArray();
    for(const auto& binding:bindings) {
        writer.StartObject();writer.Key("name");writeString(writer,binding.name);
        writer.Key("owner");writeString(writer,binding.owner);writer.Key("inputs");writer.StartArray();
        for(auto type:binding.inputs)writer.String(Document::typeLabel(type));
        writer.EndArray();writer.Key("output");writer.String(binding.output?Document::typeLabel(*binding.output):"VOID");
        writer.EndObject();
    }
    writer.EndArray();
    if(op=="validate") {
        writer.Key("accepted");writer.Bool(true);writer.EndObject();
        return {buffer.GetString(),buffer.GetSize()};
    }
    smallArray(request["instances"],8);smallArray(request["actions"],64);smallArray(request["observe"],8);
    Runtime runtime(std::move(program),std::move(bindings));std::map<std::string,InstanceId> instances;
    std::map<std::string,int64_t> subscriptions;
    for(const auto& value:request["instances"].GetArray()) {
        fields(value,{"alias","graph"});auto alias=string(value["alias"],1,128);identifier(alias);
        require(instances.count(alias)==0,"PREVIEW_ALIAS_DUPLICATE");
        instances.emplace(alias,runtime.create(string(value["graph"],1,128)));
    }
    auto identity=[&](const Json& value) {
        auto alias=string(value,1,128);auto found=instances.find(alias);
        require(found!=instances.end(),"PREVIEW_ALIAS_UNKNOWN");return found->second;
    };
    bool accepted=true;
    writer.Key("receipts");writer.StartArray();
    for(const auto& action:request["actions"].GetArray()) {
        require(action.IsObject()&&action.HasMember("op"),"PREVIEW_ACTION_SCHEMA");
        auto name=string(action["op"]);Receipt result;
        std::optional<std::vector<InstanceProperty>> properties;
        if(name=="subscribe") {
            fields(action,{"op","source","dispatcher","target","event","subscription"});
            auto sourceId=identity(action["source"]),targetId=identity(action["target"]);
            auto alias=string(action["subscription"],1,128);identifier(alias);
            require(!subscriptions.count(alias),"PREVIEW_SUBSCRIPTION_ALIAS_DUPLICATE");
            result.instance=sourceId;
            try {
                auto token=runtime.subscribe(sourceId,string(action["dispatcher"],1,128),
                    targetId,string(action["event"],1,128));
                subscriptions.emplace(alias,token);result.accepted=true;result.stateChanged=true;
                result.reason="GAME_SUBSCRIBED";result.output=token;
            } catch(const ContractError& rejected) {result.reason=rejected.code;}
        } else if(name=="unsubscribe") {
            fields(action,{"op","subscription"});auto alias=string(action["subscription"],1,128);
            auto found=subscriptions.find(alias);require(found!=subscriptions.end(),"PREVIEW_SUBSCRIPTION_ALIAS_UNKNOWN");
            bool removed=runtime.unsubscribe(found->second);subscriptions.erase(found);
            result.accepted=removed;result.stateChanged=removed;
            result.reason=removed?"GAME_UNSUBSCRIBED":"GAME_SUBSCRIPTION_STALE";
        } else if(name=="start_all") {
            fields(action,{"op","aliases"});smallArray(action["aliases"],8);
            std::vector<InstanceId> ids;
            for(const auto& alias:action["aliases"].GetArray())ids.push_back(identity(alias));
            result=runtime.startAll(ids);
        } else if(name=="configure" || name=="configure_instance") {
            fields(action,{"op","alias","name","value"});
            auto id=identity(action["alias"]);auto property=string(action["name"],1,128);
            auto value=Document::decodeValue(action["value"]);
            result=name=="configure" ? runtime.configure(id,property,std::move(value))
                : runtime.configureInstance(id,property,std::move(value));
        } else if(name=="reset_instance") {
            fields(action,{"op","alias","name"});
            result=runtime.resetInstance(identity(action["alias"]),string(action["name"],1,128));
        } else if(name=="inspect_instance") {
            fields(action,{"op","alias"});auto id=identity(action["alias"]);result.instance=id;
            try {
                properties=runtime.instanceProperties(id);result.accepted=true;result.reason="GAME_INSPECTED";
            } catch(const ContractError& rejected) {result.reason=rejected.code;}
        } else if(name=="start"||name=="stop"||name=="destroy") {
            fields(action,{"op","alias"});auto id=identity(action["alias"]);
            if(name=="start")result=runtime.start(id);
            else if(name=="stop")result=runtime.stop(id);
            else {bool destroyed=runtime.destroy(id);result.accepted=destroyed;result.stateChanged=destroyed;
                result.reason=destroyed?"GAME_DESTROYED":"GAME_INSTANCE_STALE";result.instance=id;}
        } else if(name=="tick") {
            fields(action,{"op","alias","seconds"});
            require(action["seconds"].IsNumber(),"PREVIEW_SECONDS_TYPE");
            result=runtime.tick(identity(action["alias"]),action["seconds"].GetDouble());
        } else if(name=="send"||name=="call") {
            fields(action,{"op","alias","name","args"});
            auto id=identity(action["alias"]);auto args=arguments(action["args"]);
            auto target=string(action["name"],1,128);
            result=name=="send"?runtime.send(id,target,args):runtime.call(id,target,args);
        } else throw ContractError("PREVIEW_ACTION_UNKNOWN");
        accepted=accepted&&result.accepted;receipt(writer,result,properties ? &*properties : nullptr);
        require(buffer.GetSize()<=256*1024,"PREVIEW_RESPONSE_BUDGET");
    }
    writer.EndArray();writer.Key("observed");writer.StartArray();
    for(const auto& observation:request["observe"].GetArray()) {
        fields(observation,{"alias","variable"});writer.StartObject();
        writer.Key("alias");writeString(writer,string(observation["alias"],1,128));
        writer.Key("variable");writeString(writer,string(observation["variable"],1,128));
        std::optional<Value> value;std::string unavailable;
        try {value=runtime.readPublic(identity(observation["alias"]),string(observation["variable"],1,128));}
        catch(const ContractError& error) {unavailable=error.code;accepted=false;}
        writer.Key("available");writer.Bool(value.has_value());writer.Key("value");
        if(value)Document::encodeValue(writer,*value);else writer.Null();
        writer.Key("reason");writeString(writer,unavailable);writer.EndObject();
        require(buffer.GetSize()<=256*1024,"PREVIEW_RESPONSE_BUDGET");
    }
    writer.EndArray();writer.Key("accepted");writer.Bool(accepted);writer.EndObject();
    require(buffer.GetSize()<=256*1024,"PREVIEW_RESPONSE_BUDGET");
    return {buffer.GetString(),buffer.GetSize()};
}
int main() {
    // Stop before allocating arbitrary stdin size; even direct CLI use is bounded.
    std::string raw;char ch;
    while(std::cin.get(ch)) {
        if(raw.size()>=1024*1024) {std::cerr<<"PREVIEW_REQUEST_BUDGET\n";return 2;}
        raw.push_back(ch);
    }
    try {std::cout<<run(raw)<<'\n';return 0;}
    catch(const ContractError& error) {
        rapidjson::StringBuffer buffer;JsonWriter w(buffer);w.StartObject();
        w.Key("accepted");w.Bool(false);w.Key("owner");w.String("GameplayPreview");
        w.Key("reason");writeString(w,error.code);w.Key("diagnostic");writeString(w,error.what());
        w.EndObject();std::cout.write(buffer.GetString(),buffer.GetSize());std::cout<<'\n';return 2;
    }
}
