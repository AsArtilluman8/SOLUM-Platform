cmake_minimum_required(VERSION 3.20)
project(SolumJoltPhysicsP2 LANGUAGES CXX)

option(SOLUM_TERMUX_ANDROID_NATIVE "Use Termux's Android-targeted clang on an Android host" OFF)
if(NOT ANDROID AND NOT SOLUM_TERMUX_ANDROID_NATIVE)
    message(FATAL_ERROR "P2 adapter must target Android; P1 remains the Termux fixture")
endif()
if(SOLUM_TERMUX_ANDROID_NATIVE)
    # Termux clang is itself Android-targeted. The stock NDK compiler is an x86 host
    # executable and cannot run on this ARM device, so do not pretend CMake is
    # cross-compiling through it. The build script verifies the target triple first.
    add_compile_options(--target=aarch64-linux-android26)
    add_link_options(--target=aarch64-linux-android26)
endif()
if(NOT EXISTS "${JOLT_SOURCE}/Jolt/Jolt.h")
    message(FATAL_ERROR "JOLT_SOURCE must point at the pinned Jolt v5.3.0 source")
endif()

# Keep Jolt's current P1 profile narrow and reproducible. This adapter has no renderer target.
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(INTERPROCEDURAL_OPTIMIZATION OFF CACHE BOOL "" FORCE)
set(GENERATE_DEBUG_SYMBOLS OFF CACHE BOOL "" FORCE)
set(ENABLE_ALL_WARNINGS OFF CACHE BOOL "" FORCE)
set(ENABLE_INSTALL OFF CACHE BOOL "" FORCE)
set(DEBUG_RENDERER_IN_DEBUG_AND_RELEASE OFF CACHE BOOL "" FORCE)
set(PROFILER_IN_DEBUG_AND_RELEASE OFF CACHE BOOL "" FORCE)
set(JPH_ENABLE_VULKAN OFF CACHE BOOL "" FORCE)
add_subdirectory("${JOLT_SOURCE}/Build" jolt)

add_library(solum_jolt_physics SHARED solum_jolt_physics_jni.cpp)
target_link_libraries(solum_jolt_physics PRIVATE Jolt log android)
target_compile_features(solum_jolt_physics PRIVATE cxx_std_17)
target_compile_definitions(solum_jolt_physics PRIVATE SOLUM_JOLT_PIN="0373ec0dd762e4bc2f6acdb08371ee84fa23c6db")
