#include <jni.h>
#include <utils/Panic.h>
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include <unwind.h>

namespace {
char receiptPath[1024] = {};
struct Stack {uintptr_t addresses[24];size_t count=0;};
_Unwind_Reason_Code collect(_Unwind_Context* context,void* data) {
    auto& stack=*static_cast<Stack*>(data);
    if(stack.count==24)return _URC_END_OF_STACK;
    stack.addresses[stack.count++]=_Unwind_GetIP(context);
    return _URC_NO_REASON;
}
void quoted(FILE* f,const char* text) {
    std::fputc('"',f);
    if(text)for(size_t i=0;text[i]&&i<4096;i++) {
        unsigned char c=text[i];
        if(c=='"'||c=='\\'){std::fputc('\\',f);std::fputc(c,f);}
        else if(c=='\n')std::fputs("\\n",f);
        else if(c=='\r')std::fputs("\\r",f);
        else if(c=='\t')std::fputs("\\t",f);
        else if(c>=32)std::fputc(c,f);
    }
    std::fputc('"',f);
}
void panicReceipt(void*,utils::Panic const& p) {
    std::fprintf(stderr,"SOLUM_NATIVE_PANIC TYPE=%s FUNCTION=%s REASON=%s\n",p.getType(),p.getFunction(),p.getReason());
    FILE* f=std::fopen(receiptPath,"wb");if(!f)return;
    std::fputs("{\"OWNER\":\"FilamentDiagnosticPanic\",\"REASON_CODE\":",f);quoted(f,p.getType());
    std::fputs(",\"ACTUAL\":",f);quoted(f,p.getReason());
    std::fputs(",\"function\":",f);quoted(f,p.getFunction());
    std::fputs(",\"detail\":",f);quoted(f,p.what());
    Stack stack;_Unwind_Backtrace(collect,&stack);
    std::fputs(",\"stack\":[",f);
    for(size_t i=0;i<stack.count;i++) {
        Dl_info info={};dladdr(reinterpret_cast<void*>(stack.addresses[i]),&info);
        if(i)std::fputc(',',f);
        std::fprintf(f,"{\"offset\":%llu,\"symbol\":",static_cast<unsigned long long>(
            stack.addresses[i]-reinterpret_cast<uintptr_t>(info.dli_fbase)));
        quoted(f,info.dli_sname);std::fputc('}',f);
    }
    std::fputs("]}\n",f);std::fflush(f);std::fclose(f);
}
}
extern "C" JNIEXPORT void JNICALL
Java_com_google_android_filament_SolumVfxDiagnosticPanic_nInstallReceipt(JNIEnv* env,jclass,jstring path) {
    const char* value=env->GetStringUTFChars(path,nullptr);if(!value)return;
    bool valid=std::strlen(value)<sizeof(receiptPath);
    if(valid)std::strcpy(receiptPath,value);
    env->ReleaseStringUTFChars(path,value);
    if(valid)utils::Panic::setPanicHandler(panicReceipt,nullptr);
}
