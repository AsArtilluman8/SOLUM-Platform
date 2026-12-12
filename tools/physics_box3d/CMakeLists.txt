cmake_minimum_required(VERSION 3.20)
project(SolumBox3D LANGUAGES C CXX)
# Builds Box3D from the fetched upstream tree with our own targets, so upstream
# samples/tests (and their FetchContent downloads) never run in checks.
if(NOT BOX3D_SOURCE OR NOT IS_DIRECTORY "${BOX3D_SOURCE}/src" OR NOT IS_DIRECTORY "${BOX3D_SOURCE}/include")
  message(FATAL_ERROR "BOX3D_SOURCE must be the fetched Box3D tree with src/ and include/ (run fetch_box3d.sh)")
endif()
file(GLOB_RECURSE BOX3D_SOURCES CONFIGURE_DEPENDS "${BOX3D_SOURCE}/src/*.c" "${BOX3D_SOURCE}/src/*.cpp")
list(LENGTH BOX3D_SOURCES BOX3D_SOURCE_COUNT)
if(BOX3D_SOURCE_COUNT EQUAL 0)
  message(FATAL_ERROR "No .c/.cpp files under ${BOX3D_SOURCE}/src")
endif()
message(STATUS "Box3D translation units: ${BOX3D_SOURCE_COUNT}")

set(CMAKE_C_STANDARD 17)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
find_package(Threads REQUIRED)

# Upstream Box3D compiled once, shared by every target below.
add_library(box3d_objects OBJECT ${BOX3D_SOURCES})
target_include_directories(box3d_objects PUBLIC "${BOX3D_SOURCE}/include" PRIVATE "${BOX3D_SOURCE}/src")

# Plain Box3D .so with --no-undefined: proves every symbol resolves; source of the API inventory.
add_library(solum_box3d SHARED $<TARGET_OBJECTS:box3d_objects>)
target_link_options(solum_box3d PRIVATE "-Wl,--no-undefined")
target_link_libraries(solum_box3d PRIVATE m Threads::Threads)

# SOLUM world on Box3D (the only code that calls the Box3D API).
add_library(solum_box3d_core STATIC solum_box3d_world.cpp $<TARGET_OBJECTS:box3d_objects>)
target_include_directories(solum_box3d_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}" "${BOX3D_SOURCE}/include"
  PRIVATE "${CMAKE_BINARY_DIR}")
target_link_libraries(solum_box3d_core PUBLIC m Threads::Threads)

if(ANDROID)
  # JNI bridge (same wire format as the Jolt P2 bridge); jni.h comes from the NDK sysroot.
  add_library(solum_box3d_physics SHARED solum_box3d_physics_jni.cpp)
  if(EXISTS "${CMAKE_BINARY_DIR}/com_solum_engine_physics_SolumBox3DPhysicsBackend.h")
    target_compile_options(solum_box3d_physics PRIVATE -include "${CMAKE_BINARY_DIR}/com_solum_engine_physics_SolumBox3DPhysicsBackend.h")
  endif()
  target_link_libraries(solum_box3d_physics PRIVATE solum_box3d_core log)
  target_link_options(solum_box3d_physics PRIVATE "-Wl,--no-undefined")
else()
  add_executable(solum_box3d_host_test host_test.cpp)
  target_link_libraries(solum_box3d_host_test PRIVATE solum_box3d_core)
endif()
