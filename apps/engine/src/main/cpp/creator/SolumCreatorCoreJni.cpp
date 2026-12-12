#include "SolumAnvilEditRecipe.h"
#include "SolumGameplayDocument.h"
#include "SolumCreatorEngineBindings.h"
#include <jni.h>
#include <memory>
#include <mutex>
#include <cstdio>

namespace {
using namespace solum::creator;
using namespace solum::creator::game;
std::mutex sessionsMutex;
std::map<jlong, std::unique_ptr<Runtime>> sessions;
jlong nextSession = 0;
std::map<jlong, std::unique_ptr<anvil::RecipeEdits>> recipeSessions;

anvil::RecipeEdits& recipeSession(jlong handle) {
    const auto found = recipeSessions.find(handle);
    require(found != recipeSessions.end(), "RECIPE_SESSION_STALE");
    return *found->second;
}

Runtime& session(jlong handle) {
    auto found = sessions.find(handle);
    require(found != sessions.end(), "CREATOR_SESSION_STALE");
    return *found->second;
}
std::string input(JNIEnv* env, jbyteArray bytes, std::size_t limit) {
    require(bytes != nullptr, "CREATOR_TRANSPORT_NULL");
    auto size = env->GetArrayLength(bytes);
    require(size >= 0 && static_cast<std::size_t>(size) <= limit, "CREATOR_TRANSPORT_BUDGET");
    std::string result(static_cast<std::size_t>(size), '\0');
    if (size) env->GetByteArrayRegion(bytes, 0, size, reinterpret_cast<jbyte*>(result.data()));
    require(!env->ExceptionCheck(), "CREATOR_TRANSPORT_READ_FAILED");
    return result;
}
jbyteArray output(JNIEnv* env, const std::string& value, std::size_t limit = 65536) {
    require(value.size() <= limit, "CREATOR_TRANSPORT_OUTPUT_BUDGET");
    auto bytes = env->NewByteArray(static_cast<jsize>(value.size()));
    if (bytes && !value.empty())
        env->SetByteArrayRegion(bytes, 0, static_cast<jsize>(value.size()),
            reinterpret_cast<const jbyte*>(value.data()));
    return bytes;
}
void reject(JNIEnv* env, const std::exception& error) noexcept {
    if (env->ExceptionCheck()) return;
    const auto* contract = dynamic_cast<const ContractError*>(&error);
    char diagnostic[768];
    std::snprintf(diagnostic, sizeof(diagnostic),
        "OWNER=CreatorNative REASON_CODE=%.128s INPUT_STATE=ABI_CALL EXPECTED=CHECKED_NATIVE_EXECUTION"
        " ACTUAL=REJECTED_STATE_NOT_PROVEN ACTION_TAKEN=NO_AUTOMATIC_RETRY_REINSPECT_SESSION",
        contract ? contract->code.c_str() : "CREATOR_ABI_EXCEPTION");
    jclass type = env->FindClass("java/lang/IllegalArgumentException");
    if (type) { env->ThrowNew(type, diagnostic); env->DeleteLocalRef(type); }
}
template<class Result, class Action> Result boundary(JNIEnv* env, Result fallback, Action action) noexcept {
    try { std::lock_guard<std::mutex> lock(sessionsMutex); return action(); }
    catch (const std::exception& error) { reject(env, error); return fallback; }
    catch (...) {
        if (!env->ExceptionCheck()) {
            jclass type = env->FindClass("java/lang/IllegalStateException");
            if (type) {env->ThrowNew(type,"OWNER=CreatorNative REASON_CODE=NATIVE_EXCEPTION"
                " INPUT_STATE=ABI_CALL EXPECTED=CHECKED_NATIVE_EXECUTION ACTUAL=UNAVAILABLE"
                " ACTION_TAKEN=NO_AUTOMATIC_RETRY");env->DeleteLocalRef(type);}
        }
        return fallback;
    }
}
std::vector<Value> arguments(JNIEnv* env, jbyteArray bytes) {
    auto document = parse(input(env, bytes, 65536)); fields(document, {"values"});
    const auto& values = document["values"];
    require(values.IsArray() && values.Size() <= 16, "CREATOR_ARGUMENT_BUDGET");
    std::vector<Value> result;
    for (const auto& value : values.GetArray()) result.push_back(Document::decodeValue(value));
    return result;
}
jobject result(JNIEnv* env, const Receipt& receipt) {
    jclass type = env->FindClass("com/solum/engine/creator/SolumGameplayCore$Result");
    if (!type) return nullptr;
    auto constructor = env->GetMethodID(type, "<init>", "(ZZLjava/lang/String;JLjava/lang/String;[B)V");
    if (!constructor) {env->DeleteLocalRef(type);return nullptr;}
    auto reason = env->NewStringUTF(receipt.reason.c_str());
    auto diagnostic = env->NewStringUTF(receipt.diagnostic().c_str());
    jbyteArray value = nullptr;
    if (receipt.output) {
        rapidjson::StringBuffer buffer; JsonWriter writer(buffer);
        Document::encodeValue(writer, *receipt.output);
        value = output(env, {buffer.GetString(), buffer.GetSize()});
    }
    jobject returned = nullptr;
    if (!env->ExceptionCheck() && reason && diagnostic)
        returned = env->NewObject(type, constructor, static_cast<jboolean>(receipt.accepted),
            static_cast<jboolean>(receipt.stateChanged), reason, static_cast<jlong>(receipt.steps),
            diagnostic, value);
    if (value) env->DeleteLocalRef(value);
    if (reason) env->DeleteLocalRef(reason);
    if (diagnostic) env->DeleteLocalRef(diagnostic);
    env->DeleteLocalRef(type);
    return returned;
}
} // namespace

extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nAbiVersion(JNIEnv*, jclass) { return 2; }

extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nOpen(JNIEnv* env, jclass, jbyteArray bytes) {
    return boundary<jlong>(env, 0, [&] {
        require(sessions.size() < 4 && nextSession < std::numeric_limits<jlong>::max(),
            "CREATOR_SESSION_BUDGET");
        auto bindings = enginePureBindings();
        auto program = Document::decode(input(env, bytes, Document::ByteBudget), bindings);
        auto runtime = std::make_unique<Runtime>(std::move(program), std::move(bindings));
        const auto handle = ++nextSession;
        sessions.emplace(handle, std::move(runtime));
        return handle;
    });
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nClose(JNIEnv* env, jclass, jlong handle) {
    (void)boundary<int>(env, 0, [&] {sessions.erase(handle);return 0;});
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nCreate(JNIEnv* env, jclass, jlong handle, jbyteArray name) {
    return boundary<jlong>(env, 0, [&] {return session(handle).create(input(env, name, 128));});
}
extern "C" JNIEXPORT jobject JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nStart(JNIEnv* env, jclass, jlong handle, jlong instance) {
    return boundary<jobject>(env, nullptr, [&] {return result(env, session(handle).start(instance));});
}
extern "C" JNIEXPORT jobject JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nStartAll(JNIEnv* env, jclass, jlong handle, jlongArray values) {
    return boundary<jobject>(env, nullptr, [&] {
        require(values != nullptr, "CREATOR_START_GROUP_NULL");
        auto size = env->GetArrayLength(values);
        require(size >= 0 && size <= 256, "CREATOR_START_GROUP_TRANSPORT_BUDGET");
        std::vector<jlong> raw(static_cast<std::size_t>(size));
        if (size) env->GetLongArrayRegion(values, 0, size, raw.data());
        require(!env->ExceptionCheck(), "CREATOR_TRANSPORT_READ_FAILED");
        std::vector<InstanceId> ids(raw.begin(), raw.end());
        return result(env, session(handle).startAll(ids));
    });
}
extern "C" JNIEXPORT jobject JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nConfigure(JNIEnv* env, jclass, jlong handle, jlong instance,
                                                         jbyteArray name, jbyteArray bytes) {
    return boundary<jobject>(env, nullptr, [&] {
        auto value = parse(input(env, bytes, 65536));
        return result(env, session(handle).configure(instance, input(env, name, 128), Document::decodeValue(value)));
    });
}
extern "C" JNIEXPORT jobject JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nConfigureInstance(JNIEnv* env, jclass, jlong handle,
    jlong instance, jbyteArray name, jbyteArray bytes) {
    return boundary<jobject>(env, nullptr, [&] {
        auto value = parse(input(env, bytes, 65536));
        return result(env, session(handle).configureInstance(instance, input(env, name, 128),
            Document::decodeValue(value)));
    });
}
extern "C" JNIEXPORT jobject JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nResetInstance(JNIEnv* env, jclass, jlong handle,
    jlong instance, jbyteArray name) {
    return boundary<jobject>(env, nullptr, [&] {
        return result(env, session(handle).resetInstance(instance, input(env, name, 128)));
    });
}
extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nInspectInstance(JNIEnv* env, jclass, jlong handle,
    jlong instance) {
    return boundary<jbyteArray>(env, nullptr, [&] {
        auto properties = session(handle).instanceProperties(instance);
        rapidjson::StringBuffer buffer; JsonWriter writer(buffer);
        Document::writeInstanceProperties(writer, properties);
        return output(env, {buffer.GetString(), buffer.GetSize()});
    });
}
extern "C" JNIEXPORT jobject JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nTick(JNIEnv* env, jclass, jlong handle,
                                                    jlong instance, jdouble seconds) {
    return boundary<jobject>(env, nullptr, [&] {return result(env, session(handle).tick(instance, seconds));});
}
extern "C" JNIEXPORT jobject JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nStop(JNIEnv* env, jclass, jlong handle, jlong instance) {
    return boundary<jobject>(env, nullptr, [&] {return result(env, session(handle).stop(instance));});
}
extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nDestroy(JNIEnv* env, jclass, jlong handle, jlong instance) {
    return boundary<jboolean>(env, JNI_FALSE, [&] {return session(handle).destroy(instance) ? JNI_TRUE : JNI_FALSE;});
}
extern "C" JNIEXPORT jobject JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nDispatch(JNIEnv* env, jclass, jlong handle, jlong instance,
                                                       jbyteArray name, jbyteArray bytes, jboolean call) {
    return boundary<jobject>(env, nullptr, [&] {
        auto& runtime = session(handle); auto target = input(env, name, 128); auto values = arguments(env, bytes);
        return result(env, call ? runtime.call(instance, target, values) : runtime.send(instance, target, values));
    });
}
extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nReadPublic(JNIEnv* env, jclass, jlong handle,
                                                         jlong instance, jbyteArray name) {
    return boundary<jbyteArray>(env, nullptr, [&] {
        auto value = session(handle).readPublic(instance, input(env, name, 128));
        rapidjson::StringBuffer buffer; JsonWriter writer(buffer); Document::encodeValue(writer, value);
        return output(env, {buffer.GetString(), buffer.GetSize()});
    });
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nSubscribe(JNIEnv* env, jclass, jlong handle,
    jlong source, jbyteArray dispatcher, jlong receiver, jbyteArray event) {
    return boundary<jlong>(env, 0, [&] {
        return session(handle).subscribe(source, input(env, dispatcher, 128), receiver, input(env, event, 128));
    });
}
extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_creator_SolumGameplayCore_nUnsubscribe(JNIEnv* env, jclass, jlong handle, jlong token) {
    return boundary<jboolean>(env, JNI_FALSE, [&] {return session(handle).unsubscribe(token) ? JNI_TRUE : JNI_FALSE;});
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_creator_SolumAnvilRecipeEditor_nOpen(JNIEnv* env, jclass, jbyteArray bytes) {
    return boundary<jlong>(env, 0, [&] {
        require(recipeSessions.size() < 4 && nextSession < std::numeric_limits<jlong>::max(),
                "RECIPE_SESSION_LIMIT");
        auto recipe = parse(input(env, bytes, anvil::RecipeEdits::MaxBytes), anvil::RecipeEdits::MaxBytes);
        auto edits = std::make_unique<anvil::RecipeEdits>(recipe);
        const auto handle = ++nextSession;
        recipeSessions.emplace(handle, std::move(edits));
        return handle;
    });
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_creator_SolumAnvilRecipeEditor_nApply(JNIEnv* env, jclass, jlong handle, jbyteArray bytes) {
    boundary<bool>(env, false, [&] {
        auto action = parse(input(env, bytes, anvil::RecipeEdits::MaxBytes), anvil::RecipeEdits::MaxBytes);
        recipeSession(handle).apply(action);
        return true;
    });
}
extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_solum_engine_creator_SolumAnvilRecipeEditor_nRead(JNIEnv* env, jclass, jlong handle) {
    return boundary<jbyteArray>(env, nullptr, [&] {
        return output(env, recipeSession(handle).encode(), anvil::RecipeEdits::MaxBytes);
    });
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_creator_SolumAnvilRecipeEditor_nRevision(JNIEnv* env, jclass, jlong handle) {
    return boundary<jlong>(env, -1, [&] { return static_cast<jlong>(recipeSession(handle).revision()); });
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_creator_SolumAnvilRecipeEditor_nClose(JNIEnv* env, jclass, jlong handle) {
    boundary<bool>(env, false, [&] { return recipeSessions.erase(handle) != 0; });
}
extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_solum_engine_creator_SolumAnvilRecipeEditor_nEvaluate(JNIEnv* env, jclass, jlong handle) {
    return boundary<jbyteArray>(env, nullptr, [&] {
        auto recipe = parse(recipeSession(handle).encode(), anvil::RecipeEdits::MaxBytes);
        rapidjson::StringBuffer buf;
        JsonWriter writer(buf);
        anvil::writeRecipeResult(writer, anvil::evalRecipe(recipe), true);
        return output(env, buf.GetString(), 2 * 1024 * 1024);
    });
}
