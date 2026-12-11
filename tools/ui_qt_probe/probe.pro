# PROBE ONLY. Not linked into the Android application.
QT += core gui qml quick quickcontrols2 testlib svg
CONFIG += c++17 release
CONFIG -= app_bundle debug
TARGET = solum-ui-probe
SOURCES += main.cpp
HEADERS += UiPreferences.h ProbeFixture.h UiPropertyDescriptor.h UiWorkspace.h UiFileBrowser.h UiAssetBridge.h UiAssetCollections.h UiIconProvider.h
HEADERS += UiGraphBridge.h
