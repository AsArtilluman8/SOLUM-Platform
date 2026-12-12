cmake_minimum_required(VERSION 3.24)
project(SolumJoltPhysicsP2 LANGUAGES CXX)

option(SOLUM_TERMUX_ANDROID_NATIVE "Use Termux's Android-targeted clang on an Android host" OFF)
option(SOLUM_PHYSICS_HOST_TEST "Build the production spatial query test on the host" OFF)
if(NOT ANDROID AND NOT SOLUM_TERMUX_ANDROID_NATIVE AND NOT SOLUM_PHYSICS_HOST_TEST)
    message(FATAL_ERROR "Use the Android NDK toolchain or opt into the host test")
endif()
if(SOLUM_TERMUX_ANDROID_NATIVE)
    # Termux clang is itself Android-targeted. The stock NDK compiler is an x86 host
    # executable and cannot run on this ARM device, so do not pretend CMake is
    # cross-compiling through it. The build script verifies the target triple first.
    add_compile_options(--target=aarch64-linux-android26)
    add_link_options(--target=aarch64-linux-android26)
endif()
# Fetch source only, without requiring git or a developer's source checkout.
set(SOLUM_JOLT_PIN 0373ec0dd762e4bc2f6acdb08371ee84fa23c6db)
include(FetchContent)
FetchContent_Declare(jolt
    URL "https://codeload.github.com/jrouwe/JoltPhysics/tar.gz/${SOLUM_JOLT_PIN}"
    URL_HASH SHA256=834644d7e9dffee9be0220748015667649d3361611b01c7e6839a5eb58e89711
    SOURCE_SUBDIR Build
    BINARY_DIR "${CMAKE_CURRENT_BINARY_DIR}/jolt")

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
set(OVERRIDE_CXX_FLAGS OFF CACHE BOOL "" FORCE)
# Only the Jolt library itself: Jolt's own tests, samples and viewer would otherwise
# join "all" and multiply the build time (host check and Android build).
set(TARGET_UNIT_TESTS OFF CACHE BOOL "" FORCE)
set(TARGET_HELLO_WORLD OFF CACHE BOOL "" FORCE)
set(TARGET_PERFORMANCE_TEST OFF CACHE BOOL "" FORCE)
set(TARGET_SAMPLES OFF CACHE BOOL "" FORCE)
set(TARGET_VIEWER OFF CACHE BOOL "" FORCE)
FetchContent_MakeAvailable(jolt)

if(SOLUM_PHYSICS_HOST_TEST)
    find_package(JNI REQUIRED COMPONENTS JVM)
    enable_testing()
    add_executable(solum_spatial_queries_check SpatialQueriesCheck.cpp)
    target_include_directories(solum_spatial_queries_check PRIVATE ${JNI_INCLUDE_DIRS})
    target_link_libraries(solum_spatial_queries_check PRIVATE Jolt)
    target_compile_features(solum_spatial_queries_check PRIVATE cxx_std_17)
    add_test(NAME solum_spatial_queries COMMAND solum_spatial_queries_check)
else()
    add_library(solum_jolt_physics SHARED solum_jolt_physics_jni.cpp)
    target_link_libraries(solum_jolt_physics PRIVATE Jolt log android)
    target_compile_features(solum_jolt_physics PRIVATE cxx_std_17)
    # The NDK injects -g even in Release. Keep debug sections out of the
    # verified ELF before Gradle packages it verbatim.
    target_compile_options(Jolt PRIVATE -g0)
    target_compile_options(solum_jolt_physics PRIVATE -g0)
    target_link_options(solum_jolt_physics PRIVATE
        -Wl,--no-undefined -Wl,--strip-debug -Wl,--exclude-libs,ALL)
endif()
