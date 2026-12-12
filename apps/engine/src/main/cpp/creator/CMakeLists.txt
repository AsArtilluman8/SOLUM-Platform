# Gradle externalNativeBuild target: libsolum_creator_core.so for the APK
# (Anvil recipe editor + gameplay core JNI). Manifold Boolean modifiers and xatlas UV
# unwrap are not part of this JNI translation unit; Boolean modifiers are rejected with
# a reason code when SOLUM_ANVIL_HAS_MANIFOLD is not defined.
cmake_minimum_required(VERSION 3.22)
project(solum_creator_core_apk LANGUAGES CXX)

# RapidJSON is header-only. Copy just its headers (never the whole host /usr/include)
# into the build tree so the NDK sysroot stays clean.
set(SOLUM_RAPIDJSON_INCLUDE "/usr/include" CACHE PATH "Directory containing rapidjson/document.h")
if(NOT EXISTS "${SOLUM_RAPIDJSON_INCLUDE}/rapidjson/document.h")
    message(FATAL_ERROR "CREATOR_RAPIDJSON_MISSING: install rapidjson-dev or set "
        "SOLUM_RAPIDJSON_INCLUDE (looked in ${SOLUM_RAPIDJSON_INCLUDE})")
endif()
set(SOLUM_RAPIDJSON_STAGE "${CMAKE_CURRENT_BINARY_DIR}/rapidjson_include")
file(REMOVE_RECURSE "${SOLUM_RAPIDJSON_STAGE}")
file(COPY "${SOLUM_RAPIDJSON_INCLUDE}/rapidjson" DESTINATION "${SOLUM_RAPIDJSON_STAGE}")
# RapidJSON 1.1.0 assigns a const member in GenericStringRef::operator=, which newer clang
# (NDK 27+) rejects even uninstantiated. The operator is unusable anyway; drop it in the copy.
file(READ "${SOLUM_RAPIDJSON_STAGE}/rapidjson/document.h" SOLUM_RJ_DOCUMENT)
string(REPLACE
    "GenericStringRef& operator=(const GenericStringRef& rhs) { s = rhs.s; length = rhs.length; }"
    "/* SOLUM: ill-formed const-member assignment removed */"
    SOLUM_RJ_DOCUMENT "${SOLUM_RJ_DOCUMENT}")
file(WRITE "${SOLUM_RAPIDJSON_STAGE}/rapidjson/document.h" "${SOLUM_RJ_DOCUMENT}")

add_library(solum_creator_core SHARED SolumCreatorCoreJni.cpp)
target_compile_features(solum_creator_core PRIVATE cxx_std_17)
target_include_directories(solum_creator_core SYSTEM PRIVATE "${SOLUM_RAPIDJSON_STAGE}")
target_compile_options(solum_creator_core PRIVATE -Wall -Wextra -O2 -fexceptions -frtti)
target_link_options(solum_creator_core PRIVATE "-Wl,-z,max-page-size=16384")
set_target_properties(solum_creator_core PROPERTIES
    CXX_VISIBILITY_PRESET hidden
    VISIBILITY_INLINES_HIDDEN YES)
