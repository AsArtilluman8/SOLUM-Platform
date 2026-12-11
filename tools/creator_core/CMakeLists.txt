cmake_minimum_required(VERSION 3.22)
project(solum_creator_core LANGUAGES CXX)

if(POLICY CMP0135)
    cmake_policy(SET CMP0135 NEW)
endif()
include(cmake/Xatlas.cmake)

if(NOT ANDROID)
    include(CTest)
    if(BUILD_TESTING)
        add_executable(check_xatlas check_xatlas.cpp)
        target_compile_features(check_xatlas PRIVATE cxx_std_17)
        target_link_libraries(check_xatlas PRIVATE solum_xatlas)
        add_test(NAME creator_xatlas_smoke COMMAND check_xatlas)
    endif()
    return()
endif()

# Explicit Android target; not invoked by the current app Gradle build.
set(SOLUM_RAPIDJSON_INCLUDE "" CACHE PATH "Existing licensed RapidJSON include root")
if(NOT EXISTS "${SOLUM_RAPIDJSON_INCLUDE}/rapidjson/document.h")
    message(FATAL_ERROR "SOLUM_RAPIDJSON_INCLUDE must point to the existing dependency")
endif()
add_library(solum_creator_core SHARED
    ../../apps/engine/src/main/cpp/creator/SolumCreatorCoreJni.cpp)
target_compile_features(solum_creator_core PRIVATE cxx_std_17)
target_include_directories(solum_creator_core SYSTEM PRIVATE "${SOLUM_RAPIDJSON_INCLUDE}")
target_compile_options(solum_creator_core PRIVATE -Wall -Wextra)
target_link_libraries(solum_creator_core PRIVATE solum_xatlas)
set(SOLUM_CREATOR_PACKAGING_DIR "${CMAKE_BINARY_DIR}/packaging" CACHE PATH "Explicit native package staging root")
set_target_properties(solum_creator_core PROPERTIES
    CXX_VISIBILITY_PRESET hidden
    VISIBILITY_INLINES_HIDDEN YES
    LIBRARY_OUTPUT_DIRECTORY "${SOLUM_CREATOR_PACKAGING_DIR}/${ANDROID_ABI}")

# A target-ABI install of the pinned Apache-2.0 dependency, never the host archive.
option(SOLUM_ANVIL_ENABLE_BOOLEAN "Enable Manifold Boolean modifiers" ON)
if(SOLUM_ANVIL_ENABLE_BOOLEAN)
    find_package(manifold 3.2.1 EXACT CONFIG REQUIRED)
    target_compile_definitions(solum_creator_core PRIVATE SOLUM_ANVIL_HAS_MANIFOLD)
    target_link_libraries(solum_creator_core PRIVATE manifold::manifold)
endif()
