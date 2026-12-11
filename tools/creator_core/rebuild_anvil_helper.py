#!/usr/bin/env python3
"""Rebuild the MCP Anvil native helper with exactly the command and cache key anvil_tools.helper() computes.
Needed under proot, where one compile (~4 min wall) exceeds helper()'s build timeout. Same compiler, flags, sources."""
import json, os, shutil, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
import anvil_tools as a
names = ("SolumAnvilProfile.h", "SolumAnvilCharacter.h", "SolumAnvilMaterial.h", "SolumAnvilMeasure.h", "SolumSceneDocument.h",
         "SolumBlockoutPrism.h", "SolumCreatorContract.h", "SolumAnvilHead.h", "SolumAnvilEditMesh.h", "SolumAnvilEditRecipe.h",
         "SolumAnvilOutfit.h", "SolumAnvilHair.h", "SolumAnvilBaseShape.h", "SolumAnvilSkin.h")
files = [a.SOURCE, *(a.NATIVE / p for p in names), *sorted((a.INCLUDE / "rapidjson").rglob("*.h"))]
impl = sorted(a.POLY2TRI.rglob("*.cc")); files += impl + sorted(a.POLY2TRI.rglob("*.h"))
extra = ["-DSOLUM_ANVIL_HAS_POLY2TRI", "-isystem", str(a.POLY2TRI), *map(str, impl)] if impl else []
manifold_files, manifold_flags, manifold_libs = a.manifold_inputs()
files += manifold_files
c = shutil.which("clang++")
key = a.sha(json.dumps([subprocess.check_output([c, "--version"], text=True, timeout=5), a.FLAGS, extra, manifold_flags, manifold_libs,
                        {str(p.relative_to(a.ROOT) if p.is_relative_to(a.ROOT) else p): a.sha(p.read_bytes()) for p in files}], sort_keys=True).encode())
a.CACHE.mkdir(parents=True, exist_ok=True)
b = a.CACHE / "native-profile.build"
r = subprocess.run([c, *a.FLAGS, *a.INCLUDE_FLAGS, *extra, *manifold_flags, str(a.SOURCE), *manifold_libs, "-o", str(b)], capture_output=True)
if r.returncode:
    print(r.stderr.decode()[-4000:]); raise SystemExit(1)
os.replace(b, a.CACHE / "native-profile")
a.put_json(a.CACHE / "native-profile.json", dict(key=key, sha256=a.sha((a.CACHE / "native-profile").read_bytes())))
assert a.helper() == a.CACHE / "native-profile", "HELPER_KEY_MISMATCH"
print("HELPER_READY")
