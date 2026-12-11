include(FetchContent)
find_package(Threads REQUIRED)

# Upstream has no release tags; use the full commit as the version.
set(xatlas_revision f700c7790aaa030e794b52ba7791a05c085faf0c)
set(SOLUM_XATLAS_ARCHIVE "" CACHE FILEPATH "Local copy of the pinned xatlas source archive")
set(xatlas_url "https://codeload.github.com/jpcy/xatlas/tar.gz/${xatlas_revision}")
if(SOLUM_XATLAS_ARCHIVE)
    set(xatlas_url "${SOLUM_XATLAS_ARCHIVE}")
endif()
FetchContent_Declare(solum_xatlas
    URL "${xatlas_url}"
    TIMEOUT 120
    URL_HASH SHA256=57b56dbedab3bf0a487e4c0ed3cc3fe79210d4a008d59a8326af59196a3487eb
    TLS_VERIFY TRUE
    SOURCE_SUBDIR source/xatlas)
FetchContent_MakeAvailable(solum_xatlas)

# Build only the MIT-licensed core, not the upstream viewer or examples.
set(xatlas_core "${solum_xatlas_SOURCE_DIR}/source/xatlas")
add_library(solum_xatlas STATIC "${xatlas_core}/xatlas.cpp")
set_target_properties(solum_xatlas PROPERTIES
    POSITION_INDEPENDENT_CODE ON
    CXX_VISIBILITY_PRESET hidden
    VISIBILITY_INLINES_HIDDEN YES)
target_compile_features(solum_xatlas PRIVATE cxx_std_17)
target_include_directories(solum_xatlas SYSTEM PUBLIC "${xatlas_core}")
target_link_libraries(solum_xatlas PRIVATE Threads::Threads)
