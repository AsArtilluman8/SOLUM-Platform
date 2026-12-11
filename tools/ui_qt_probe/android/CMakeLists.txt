cmake_minimum_required(VERSION 3.22)
project(solum_editor_android_probe LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
if(SOLUM_ANDROIDDEPLOYQT_EXECUTABLE)
    if(NOT EXISTS "${SOLUM_ANDROIDDEPLOYQT_EXECUTABLE}")
        message(FATAL_ERROR "SOLUM androiddeployqt host executable missing")
    endif()
    add_executable(Qt6::androiddeployqt IMPORTED GLOBAL)
    set_target_properties(Qt6::androiddeployqt PROPERTIES
        IMPORTED_LOCATION "${SOLUM_ANDROIDDEPLOYQT_EXECUTABLE}")
endif()
find_package(Qt6 6.11.1 EXACT REQUIRED COMPONENTS Quick QuickControls2)
qt_standard_project_setup(REQUIRES 6.11)
qt_add_executable(solum_editor_probe host_main.cpp ../UiPreferences.h ../UiFileBrowser.h ../UiGameplayDocument.h ../UiEditorSession.h ../UiGameplayWorkspace.h ../UiProjectSession.h ../UiProjectStore.h)
target_include_directories(solum_editor_probe PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/..")
target_include_directories(solum_editor_probe SYSTEM PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/../../../_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include")
set(_solum_ui_qml "${CMAKE_CURRENT_SOURCE_DIR}/EditorHostProbe.qml" "${CMAKE_CURRENT_SOURCE_DIR}/EditorShell.qml")
set_source_files_properties("${CMAKE_CURRENT_SOURCE_DIR}/EditorHostProbe.qml"
    PROPERTIES QT_RESOURCE_ALIAS "EditorHostProbe.qml")
set_source_files_properties("${CMAKE_CURRENT_SOURCE_DIR}/EditorShell.qml"
    PROPERTIES QT_RESOURCE_ALIAS "EditorShell.qml")
foreach(_file Theme ScopedTheme SolumButton SolumIcon ValueField NumberEditor SolumSlider
        AlphaSlider Checkerboard ColorSwatch PropertyInspector PropertyRow SettingsPanel
        HsvPicker CurveEditor FolderActions DataDocumentList ActionMenu GraphPalette GraphNodeInspector GraphView SolumSearchField SectionHeader ColorEditor StyleEditor SolumSegments SolumEmptyState SolumToast SolumDialog ResourceTile ResourcePresentation LoadingScreen)
    set(_path "${CMAKE_CURRENT_SOURCE_DIR}/../${_file}.qml")
    set_source_files_properties("${_path}" PROPERTIES QT_RESOURCE_ALIAS "${_file}.qml")
    list(APPEND _solum_ui_qml "${_path}")
endforeach()
foreach(_file ProjectHomePresentation ProjectCreatePresentation BrandHeader LauncherArt LauncherButton LauncherSurface LauncherText)
    set(_path "${CMAKE_CURRENT_SOURCE_DIR}/../previews/${_file}.qml")
    set_source_files_properties("${_path}" PROPERTIES QT_RESOURCE_ALIAS "previews/${_file}.qml")
    list(APPEND _solum_ui_qml "${_path}")
endforeach()
qt_add_qml_module(solum_editor_probe
    URI Solum.EditorProbe
    VERSION 1.0
    QML_FILES ${_solum_ui_qml})
# Reconfigure on icon additions; preflight compares the full SVG set with the generated QRC.
# CONFIGURE_DEPENDS adds an always-dirty phony edge, making Ninja dry-run freshness unprovable.
file(GLOB_RECURSE _solum_icons "${CMAKE_CURRENT_SOURCE_DIR}/../assets/icons/*.svg")
foreach(_icon IN LISTS _solum_icons)
    file(RELATIVE_PATH _alias "${CMAKE_CURRENT_SOURCE_DIR}/.." "${_icon}")
    set_source_files_properties("${_icon}" PROPERTIES QT_RESOURCE_ALIAS "${_alias}")
endforeach()
qt_add_resources(solum_editor_probe solum_editor_icons PREFIX "/qt/qml/Solum/EditorProbe" FILES ${_solum_icons})
set(_solum_launcher_icons)
foreach(_file user-circle projects-light search-light back-light)
    set(_path "${CMAKE_CURRENT_SOURCE_DIR}/../previews/assets/${_file}.svg")
    set_source_files_properties("${_path}" PROPERTIES QT_RESOURCE_ALIAS "previews/assets/${_file}.svg")
    list(APPEND _solum_launcher_icons "${_path}")
endforeach()
qt_add_resources(solum_editor_probe solum_launcher_icons PREFIX "/qt/qml/Solum/EditorProbe" FILES ${_solum_launcher_icons})
set(_solum_icon_license "${CMAKE_CURRENT_SOURCE_DIR}/../assets/icons/LICENSE.txt")
set_source_files_properties("${_solum_icon_license}" PROPERTIES QT_RESOURCE_ALIAS "assets/icons/LICENSE.txt")
qt_add_resources(solum_editor_probe solum_editor_icon_license PREFIX "/qt/qml/Solum/EditorProbe" FILES "${_solum_icon_license}")
set(_solum_font_files)
foreach(_font Onest.ttf OFL.txt PROVENANCE.json Exo2.ttf EXO2-OFL.txt EXO2-PROVENANCE.md)
    set(_path "${CMAKE_CURRENT_SOURCE_DIR}/../assets/fonts/${_font}")
    set_source_files_properties("${_path}" PROPERTIES QT_RESOURCE_ALIAS "assets/fonts/${_font}")
    list(APPEND _solum_font_files "${_path}")
endforeach()
qt_add_resources(solum_editor_probe solum_editor_fonts PREFIX "/qt/qml/Solum/EditorProbe" FILES ${_solum_font_files})
set(_solum_brand_assets)
foreach(_brand solum-lockup-teal.png loading-poster.png launcher-concept-art.png project-world-template.jpg project-scene-template.jpg project-alpine-concept.png)
    set(_path "${CMAKE_CURRENT_SOURCE_DIR}/../assets/brand/${_brand}")
    set_source_files_properties("${_path}" PROPERTIES QT_RESOURCE_ALIAS "assets/brand/${_brand}")
    list(APPEND _solum_brand_assets "${_path}")
endforeach()
# BIG_RESOURCES: rcc emits the ~7 MiB brand images as an object file instead of a C++ byte array
# (the array compile exceeded the 1100 MiB build-memory guard on 2026-11-19).
qt_add_resources(solum_editor_probe solum_editor_brand BIG_RESOURCES PREFIX "/qt/qml/Solum/EditorProbe" FILES ${_solum_brand_assets})
target_link_libraries(solum_editor_probe PRIVATE Qt6::Quick Qt6::QuickControls2)
set_target_properties(solum_editor_probe PROPERTIES
    SKIP_BUILD_RPATH TRUE
    INSTALL_RPATH ""
    QT_ANDROID_MIN_SDK_VERSION 28
    QT_ANDROID_TARGET_SDK_VERSION 36
    QT_ANDROID_COMPILE_SDK_VERSION 36)
# Separate witness target only: no engine/Gradle source set includes this directory.
# AAR/runtime packaging + verified STL/toolchain required before any Activity wiring.
