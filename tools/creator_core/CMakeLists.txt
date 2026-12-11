cmake_minimum_required(VERSION 3.22)
project(solum_creator_core LANGUAGES CXX)
# Explicit future Android build target; NOT invoked by host checks or the current app Gradle build.
if(NOT ANDROID)
    message(FATAL_ERROR "Use an Android NDK toolchain; host unit checks have separate runners")
endif()
set(SOLUM_RAPIDJSON_INCLUDE "" CACHE PATH "Existing licensed RapidJSON include root")
if(NOT EXISTS "${SOLUM_RAPIDJSON_INCLUDE}/rapidjson/document.h")
    message(FATAL_ERROR "SOLUM_RAPIDJSON_INCLUDE must point to the existing dependency")
endif()
add_library(solum_creator_core SHARED
    ../../apps/engine/src/main/cpp/creator/SolumCreatorCoreJni.cpp)
target_compile_features(solum_creator_core PRIVATE cxx_std_17)
target_include_directories(solum_creator_core SYSTEM PRIVATE "${SOLUM_RAPIDJSON_INCLUDE}")
target_compile_options(solum_creator_core PRIVATE -Wall -Wextra)
set(SOLUM_CREATOR_PACKAGING_DIR "${CMAKE_BINARY_DIR}/packaging" CACHE PATH "Explicit native package staging root")
set_target_properties(solum_creator_core PROPERTIES
    CXX_VISIBILITY_PRESET hidden
    VISIBILITY_INLINES_HIDDEN YES
    LIBRARY_OUTPUT_DIRECTORY "${SOLUM_CREATOR_PACKAGING_DIR}/${ANDROID_ABI}")
