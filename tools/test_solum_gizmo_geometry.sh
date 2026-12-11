#!/usr/bin/env bash
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
gizmo_test_temp="$(mktemp -d "${TMPDIR:-/tmp}/solum-gizmo-contract.XXXXXX")"
trap 'rm -rf -- "$gizmo_test_temp"' EXIT
javac -d "$gizmo_test_temp" \
    apps/engine/src/main/java/com/solum/engine/editor/SolumEditorGizmoHitTest.java \
    apps/engine/src/main/java/com/solum/engine/editor/SolumEditorGizmoGeometryV1.java \
    tools/p63_tests/SolumGizmoGeometryContractTest.java
java -cp "$gizmo_test_temp" SolumGizmoGeometryContractTest
