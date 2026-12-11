#!/usr/bin/env python3
"""Recover omitted Editor PersistentGuid only through exact saved node/pin identity.

Supplemental raw metadata, not replacement Editor truth or Niagara interpretation.
No nearest-name joins, no pin-order fallback, no raw values overriding Editor data.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ueassettool.package import UnrealPackage
from ueassettool.blueprint import BlueprintGraphDecoder
from ue_source_behavior_cache import read_cached, write_json


def guid(value):
    return (value or "").replace("-", "").upper()


def raw_pin_map(path):
    with UnrealPackage(path, hash_export_payloads=False) as package:
        graph = BlueprintGraphDecoder(package).decode(include_niagara=True)
    if graph.get("status") != "VERIFIED":
        return {"status": "RAW_GRAPH_NOT_VERIFIED", "raw_status": graph.get("status"), "pins": {}}
    pins = {}
    ambiguous = set()
    for g in graph.get("graphs", []):
        for n in g.get("nodes", []):
            node_guid = guid(n.get("properties", {}).get("NodeGuid"))
            for pin in n.get("pins", []):
                key = node_guid + ":" + guid(pin.get("reference", {}).get("pin_id"))
                row = {"persistent_guid": guid(pin.get("persistent_guid")), "class": n.get("class"),
                       "name": pin.get("name"), "direction": pin.get("direction", "").upper(),
                       "type_category": pin.get("type", {}).get("category"),
                       "type_object": pin.get("type", {}).get("subcategory_object"),
                       "default": pin.get("default_value"),
                       "links": sorted(guid(x["pin_id"]) for x in pin.get("linked_to", []) if x),
                       "provenance": pin.get("provenance")}
                if key in pins and any(pins[key][k] != row[k] for k in row if k != "provenance"):
                    ambiguous.add(key)
                else:
                    pins[key] = row
    for key in ambiguous:
        pins.pop(key, None)
    return {"status": "RAW_GRAPH_VERIFIED", "pins": pins, "ambiguous": sorted(ambiguous)}


def match_pin(node, pin, raw, linked_ids=None):
    """Return missing GUID only if independent serialized identity/shape matches."""
    key = guid(node.get("guid")) + ":" + guid(pin.get("guid"))
    row = raw.get("pins", {}).get(key)
    if not row:
        return None
    obj = pin.get("type", {}).get("PinSubCategoryObject", "")
    type_object = obj.split("'", 1)[1].rstrip("'").strip('"') if "'" in obj else obj
    if any((row["class"] != node["class"], row["name"] != pin["name"],
            row["direction"] != pin["direction"], row["type_category"] != pin["type"].get("PinCategory"),
            row["type_object"] != type_object, row["default"] != pin.get("default_value"))):
        return None
    if not row["persistent_guid"] or row["persistent_guid"] == "0" * 32:
        return None
    if linked_ids is not None and row["links"] != sorted(linked_ids):
        return None
    return row["persistent_guid"]


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--donors", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    requirements = json.loads((args.donors / "translated/three_pack_source_behavior_requirements.json").read_text())
    catalog = json.loads((args.donors / "translated/three_pack_effect_catalog.json").read_text())
    keys = {k for e in requirements["effects"] for k in e["graph_reachable_dependency_closure"]}
    keys.update(s["script_key"] for e in requirements["effects"] for s in e["stages"])
    packages = sorted({k.split(".", 1)[0] for k in keys})
    game_files = {}
    for effect in catalog["niagara_systems"]:
        source = Path(effect["source_path"])
        # Resolve custom packages under the same actual content root, not by asset name.
        for part in ("HealPositive", "PortalVFX", "Barbar"):
            if part in source.parts:
                content = Path(*source.parts[:source.parts.index(part)])
                game_files["/Game/" + part + "/"] = content
    decoder = hashlib.sha256()
    for path in sorted((Path(__file__).resolve().parents[1] / "src/ueassettool").glob("*.py")):
        decoder.update(path.name.encode()); decoder.update(path.read_bytes())
    decoder_sha = decoder.hexdigest()
    result = {"schema": 1, "decoder_sha256": decoder_sha, "packages": {}}
    args.cache.mkdir(parents=True, exist_ok=True)
    for number, package in enumerate(packages, 1):
        candidates = []
        if package.startswith("/Niagara/"):
            candidates.append(args.donors / "ue51_builtin_selected" / (package[len("/Niagara/"):] + ".uasset"))
        elif package.startswith("/Game/"):
            candidates.extend(root / (package[len("/Game/"):] + ".uasset")
                              for prefix, root in game_files.items() if package.startswith(prefix))
        files = [p for p in candidates if p.is_file()]
        if len(files) != 1:
            result["packages"][package] = {"status": "EXACT_LOCAL_RAW_SOURCE_UNAVAILABLE"}
            continue
        source = files[0]
        with source.open("rb") as handle:
            sha = hashlib.file_digest(handle, "sha256").hexdigest()
        dest = args.cache / (sha + ".json")
        if dest.is_file():
            data = read_cached(dest)
        else:
            data = {}
        if data.get("decoder_sha256") != decoder_sha:
            start = time.monotonic()
            try:
                data = raw_pin_map(source)
            except Exception as exc:
                data = {"status": "RAW_DECODE_FAILURE", "exception": type(exc).__name__ + ":" + str(exc), "pins": {}}
            data.update(source=str(source), source_sha256=sha, decoder_sha256=decoder_sha)
            # Generated compressed metadata only; source packages untouched.
            import gzip
            dest.write_bytes(gzip.compress(json.dumps(data, separators=(",", ":")).encode(), compresslevel=3, mtime=0))
            print(json.dumps({"number": number, "total": len(packages), "package": package,
                              "status": data["status"], "pins": len(data["pins"]),
                              "seconds": round(time.monotonic() - start, 2)}), flush=True)
        result["packages"][package] = {"status": data["status"], "source_sha256": sha,
                                       "file": dest.name, "pins": len(data.get("pins", {}))}
        write_json(args.cache / "index.json", result)
    write_json(args.cache / "index.json", result)
    print(json.dumps({"complete": True, "packages": len(packages),
                      "available": sum("file" in x for x in result["packages"].values())}))


if __name__ == "__main__":
    main()
