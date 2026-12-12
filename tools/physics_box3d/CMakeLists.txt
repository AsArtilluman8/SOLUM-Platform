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

# ---- Box3D API probes ------------------------------------------------------------------------
# The upstream API is young; instead of guessing one spelling, compile tiny snippets against the
# real headers and record which spelling exists in solum_b3_config.h. solum_box3d_world.cpp only
# uses spellings a probe confirmed and stops with #error naming the missing piece otherwise.
if(EXISTS "${BOX3D_SOURCE}/include/box3d/box3d.h")
  set(B3_HEADER "box3d/box3d.h")
else()
  file(GLOB_RECURSE B3_HEADER_CANDIDATES RELATIVE "${BOX3D_SOURCE}/include" "${BOX3D_SOURCE}/include/*box3d.h")
  list(GET B3_HEADER_CANDIDATES 0 B3_HEADER)
  if(NOT B3_HEADER)
    message(FATAL_ERROR "No box3d.h under ${BOX3D_SOURCE}/include")
  endif()
endif()
message(STATUS "Box3D public header: ${B3_HEADER}")

include(CheckCXXSourceCompiles)
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)
set(CMAKE_REQUIRED_INCLUDES "${BOX3D_SOURCE}/include")
set(CMAKE_REQUIRED_QUIET ON)
set(B3_PROBES "")
function(b3_probe var body)
  check_cxx_source_compiles("#include <${B3_HEADER}>
void solum_probe(b3WorldId w, b3BodyId b) { (void)w; (void)b; ${body} }" ${var})
  set(B3_PROBES ${B3_PROBES} ${var} PARENT_SCOPE)
endfunction()

b3_probe(SOLUM_B3_CORE "b3WorldDef wd = b3DefaultWorldDef(); wd.gravity = b3Vec3{0.0f, -9.8f, 0.0f};
  b3WorldId nw = b3CreateWorld(&wd); b3World_Step(nw, 0.016f, 4); bool ok = b3World_IsValid(nw);
  b3BodyDef bd = b3DefaultBodyDef(); bd.type = b3_dynamicBody; bd.type = b3_kinematicBody;
  bd.type = b3_staticBody; bd.position = b3Vec3{0.0f, 0.0f, 0.0f}; bd.userData = nullptr;
  b3BodyId nb = b3CreateBody(nw, &bd); ok = ok && b3Body_IsValid(nb);
  b3Vec3 p = b3Body_GetPosition(nb); float m = b3Body_GetMass(nb); void* u = b3Body_GetUserData(nb);
  b3Body_SetLinearVelocity(nb, p); b3Body_SetAngularVelocity(nb, p);
  b3ShapeId s[1]; int n = b3Body_GetShapes(nb, s, 1); ok = ok && b3Shape_IsValid(s[0]);
  float f = b3Shape_GetFriction(s[0]) + b3Shape_GetRestitution(s[0]);
  b3BodyId sb = b3Shape_GetBody(s[0]); b3DestroyBody(sb); b3DestroyWorld(nw);
  (void)ok; (void)m; (void)u; (void)n; (void)f;")
b3_probe(SOLUM_B3_QUAT_XYZW "b3Quat q; q.x = 0.0f; q.y = 0.0f; q.z = 0.0f; q.w = 1.0f; (void)q;")
b3_probe(SOLUM_B3_QUAT_VS "b3Quat q; q.v.x = 0.0f; q.v.y = 0.0f; q.v.z = 0.0f; q.s = 1.0f; (void)q;")
b3_probe(SOLUM_B3_BODYDEF_ROTATION "b3BodyDef d = b3DefaultBodyDef(); b3Quat q = d.rotation; d.rotation = q;")
b3_probe(SOLUM_B3_BODYDEF_ORIENTATION "b3BodyDef d = b3DefaultBodyDef(); b3Quat q = d.orientation; d.orientation = q;")
b3_probe(SOLUM_B3_MATERIAL_NESTED "b3ShapeDef d = b3DefaultShapeDef(); d.density = 1.0f; d.material.friction = 0.5f; d.material.restitution = 0.0f;")
b3_probe(SOLUM_B3_MATERIAL_BASE "b3ShapeDef d = b3DefaultShapeDef(); d.density = 1.0f; d.baseMaterial.friction = 0.5f; d.baseMaterial.restitution = 0.0f;")
b3_probe(SOLUM_B3_MATERIAL_FLAT"b3ShapeDef d = b3DefaultShapeDef(); d.density = 1.0f; d.friction = 0.5f; d.restitution = 0.0f;")
b3_probe(SOLUM_B3_BOX_MAKEBOX_F "b3ShapeDef d = b3DefaultShapeDef(); b3Hull h = b3MakeBox(1.0f, 1.0f, 1.0f); b3ShapeId s = b3CreateHullShape(b, &d, &h); (void)s;")
b3_probe(SOLUM_B3_BOX_MAKEBOX_V "b3ShapeDef d = b3DefaultShapeDef(); b3Hull h = b3MakeBox(b3Vec3{1.0f, 1.0f, 1.0f}); b3ShapeId s = b3CreateHullShape(b, &d, &h); (void)s;")
b3_probe(SOLUM_B3_BOX_BOXHULL_F "b3ShapeDef d = b3DefaultShapeDef(); b3BoxHull h = b3MakeBoxHull(1.0f, 1.0f, 1.0f); b3ShapeId s = b3CreateHullShape(b, &d, &h.base); (void)s;")
b3_probe(SOLUM_B3_BOX_BOXHULL_V "b3ShapeDef d = b3DefaultShapeDef(); b3BoxHull h = b3MakeBoxHull(b3Vec3{1.0f, 1.0f, 1.0f}); b3ShapeId s = b3CreateHullShape(b, &d, &h.base); (void)s;")
b3_probe(SOLUM_B3_GET_ROTATION "b3Quat q = b3Body_GetRotation(b); (void)q;")
b3_probe(SOLUM_B3_GET_TRANSFORM "b3Transform t = b3Body_GetTransform(b); b3Vec3 p = t.p; b3Quat q = t.q; (void)p; (void)q;")
b3_probe(SOLUM_B3_SET_TRANSFORM_PQ "b3Quat q{}; b3Vec3 p{}; b3Body_SetTransform(b, p, q);")
b3_probe(SOLUM_B3_SET_TRANSFORM_XF "b3Transform t{}; b3Body_SetTransform(b, t);")
b3_probe(SOLUM_B3_RAY_CLOSEST "b3Vec3 v{}; b3RayResult r = b3World_CastRayClosest(w, v, v, b3DefaultQueryFilter());
  bool h = r.hit; float f = r.fraction; b3Vec3 p = r.point; b3Vec3 n = r.normal; b3ShapeId s = r.shapeId;
  (void)h; (void)f; (void)p; (void)n; (void)s;")

set(B3_CONFIG "// Generated by tools/physics_box3d/CMakeLists.txt from compile probes; do not edit.\n#pragma once\n#include <${B3_HEADER}>\n")
set(B3_SUMMARY "")
foreach(v IN LISTS B3_PROBES)
  if("${${v}}")
    string(APPEND B3_CONFIG "#define ${v} 1\n")
    string(APPEND B3_SUMMARY " ${v}=1")
  else()
    string(APPEND B3_CONFIG "#define ${v} 0\n")
    string(APPEND B3_SUMMARY " ${v}=0")
  endif()
endforeach()
file(WRITE "${CMAKE_BINARY_DIR}/solum_b3_config.h" "${B3_CONFIG}")
file(WRITE "${CMAKE_BINARY_DIR}/b3_probes.txt" "B3_PROBES${B3_SUMMARY}\n")
message(STATUS "B3_PROBES${B3_SUMMARY}")
unset(CMAKE_TRY_COMPILE_TARGET_TYPE)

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
  target_link_libraries(solum_box3d_physics PRIVATE solum_box3d_core log)
  target_link_options(solum_box3d_physics PRIVATE "-Wl,--no-undefined")
else()
  add_executable(solum_box3d_host_test host_test.cpp)
  target_link_libraries(solum_box3d_host_test PRIVATE solum_box3d_core)
endif()
