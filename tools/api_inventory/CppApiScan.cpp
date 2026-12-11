#include <clang-c/Index.h>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

static std::string take(CXString value) {
    const char *text=clang_getCString(value); std::string result=text?text:"";
    clang_disposeString(value); return result;
}
static std::string quote(const std::string &value) {
    std::ostringstream out; out<<'"';
    for(unsigned char ch:value) {
        if(ch=='"'||ch=='\\')out<<'\\'<<ch;
        else if(ch<32){const char *hex="0123456789abcdef";out<<"\\u00"<<hex[ch>>4]<<hex[ch&15];}
        else out<<ch;
    }out<<'"';return out.str();
}
struct Context { CXFile file; std::string relative,source; };
static std::string owner(CXCursor cursor) {
    std::vector<std::string> parts;
    for(CXCursor parent=clang_getCursorSemanticParent(cursor);
            !clang_Cursor_isNull(parent)&&clang_getCursorKind(parent)!=CXCursor_TranslationUnit;
            parent=clang_getCursorSemanticParent(parent)) {
        std::string text=take(clang_getCursorSpelling(parent));
        if(text.empty())text="<anonymous>";
        parts.push_back(text);
    }
    std::string result;
    for(auto it=parts.rbegin();it!=parts.rend();++it){if(!result.empty())result+="::";result+=*it;}
    return result;
}
static CXChildVisitResult visit(CXCursor cursor,CXCursor,CXClientData opaque) {
    auto &context=*static_cast<Context*>(opaque);
    CXFile file; unsigned line,column,offset;
    clang_getExpansionLocation(clang_getCursorLocation(cursor),&file,&line,&column,&offset);
    if(!file||!clang_File_isEqual(file,context.file))return CXChildVisit_Continue;
    auto kind=clang_getCursorKind(cursor);
    bool function=kind==CXCursor_FunctionDecl||kind==CXCursor_CXXMethod
        ||kind==CXCursor_Constructor||kind==CXCursor_Destructor
        ||kind==CXCursor_ConversionFunction||kind==CXCursor_FunctionTemplate;
    if(function) {
        CXSourceRange range=clang_getCursorExtent(cursor);
        unsigned start,end;CXFile beginFile,endFile;
        clang_getExpansionLocation(clang_getRangeStart(range),&beginFile,nullptr,nullptr,&start);
        clang_getExpansionLocation(clang_getRangeEnd(range),&endFile,nullptr,nullptr,&end);
        unsigned bodyStart=end;
        clang_visitChildren(cursor,[](CXCursor child,CXCursor,CXClientData out){
            if(clang_getCursorKind(child)==CXCursor_CompoundStmt) {
                unsigned offset;clang_getExpansionLocation(clang_getCursorLocation(child),nullptr,nullptr,nullptr,&offset);
                *static_cast<unsigned*>(out)=offset;
            }return CXChildVisit_Continue;
        },&bodyStart);
        std::string signature;
        if(beginFile&&endFile&&clang_File_isEqual(beginFile,context.file)
                &&clang_File_isEqual(endFile,context.file)&&bodyStart>=start&&bodyStart<=context.source.size())
            signature=context.source.substr(start,bodyStart-start);
        if(signature.empty())signature=take(clang_getTypeSpelling(clang_getCursorType(cursor)));
        auto access=clang_getCXXAccessSpecifier(cursor);
        const char *visibility=access==CX_CXXPrivate?"private":access==CX_CXXProtected?"protected":"public";
        std::string doc=take(clang_Cursor_getRawCommentText(cursor));if(doc.size()>2048)doc.resize(2048);
        std::cout<<"{\"kind\":\"function\",\"path\":"<<quote(context.relative)
            <<",\"owner\":"<<quote(owner(cursor))<<",\"name\":"<<quote(take(clang_getCursorSpelling(cursor)))
            <<",\"line\":"<<line<<",\"signature\":"<<quote(signature)
            <<",\"symbol_key\":"<<quote(take(clang_getCursorUSR(cursor)))
            <<",\"visibility\":"<<quote(visibility)
            <<",\"owner_public\":"<<(access==CX_CXXPrivate||clang_getCursorLinkage(cursor)==CXLinkage_Internal?"false":"true")
            <<",\"definition\":null,\"body_analysis\":\"SKIPPED_FOR_API_INVENTORY\""
            <<",\"native\":true,\"static\":"<<((kind==CXCursor_CXXMethod?clang_CXXMethod_isStatic(cursor):clang_Cursor_getStorageClass(cursor)==CX_SC_Static)?"true":"false")
            <<",\"constructor\":"<<(kind==CXCursor_Constructor?"true":"false")
            <<",\"doc\":"<<quote(doc)<<",\"body_sha256\":\"\"}\n";
        // Function bodies are not API scopes. Template children are a separate declaration of
        // the same function; don't double count them. Named local classes are outside this scope.
        return CXChildVisit_Continue;
    }
    return CXChildVisit_Recurse;
}
int main(int argc,char **argv) {
    if(argc<4)return 2;
    std::ifstream in(argv[1]);std::string source((std::istreambuf_iterator<char>(in)),{});
    if(!in.good()&&!in.eof())return 3;
    CXIndex index=clang_createIndex(0,0);CXTranslationUnit unit=nullptr;
    CXErrorCode error=clang_parseTranslationUnit2(index,argv[1],const_cast<const char**>(argv+3),argc-3,
        nullptr,0,CXTranslationUnit_SkipFunctionBodies|CXTranslationUnit_KeepGoing|CXTranslationUnit_IncludeBriefCommentsInCodeCompletion,&unit);
    if(error!=CXError_Success||!unit){clang_disposeIndex(index);return 4;}
    Context context{clang_getFile(unit,argv[1]),argv[2],source};
    clang_visitChildren(clang_getTranslationUnitCursor(unit),visit,&context);
    std::string errors;unsigned errorCount=0;
    for(unsigned i=0;i<clang_getNumDiagnostics(unit);i++) {
        auto diagnostic=clang_getDiagnostic(unit,i);
        if(clang_getDiagnosticSeverity(diagnostic)>=CXDiagnostic_Error) {
            if(errorCount++<6){if(!errors.empty())errors+=" | ";errors+=take(clang_formatDiagnostic(diagnostic,clang_defaultDiagnosticDisplayOptions()));}
        }clang_disposeDiagnostic(diagnostic);
    }
    std::cout<<"{\"kind\":\"file\",\"path\":"<<quote(context.relative)<<",\"status\":"
        <<quote(errorCount?"PARTIAL_AST":"AST_PARSED")<<",\"errors\":"<<quote(errors)<<"}\n";
    clang_disposeTranslationUnit(unit);clang_disposeIndex(index);
}
