"""Decode a whole UE reference project (Content/) into per-asset JSON + INDEX.md.

Used for read-only study references (e.g. a water plugin project): every
material / material function / instance / parameter collection, Niagara
system/emitter/module, Blueprint, curve/data asset is exported as one JSON
next to a compact ``summary``; textures get a verified image export (water-
relevant ones by default).  ``build_index`` turns the summaries into
``INDEX.md``: techniques found, parameters, shader formulas, Blueprint
simulation call graph and links to the per-asset files.

Work is resumable: an asset whose JSON already exists for the same source
size is skipped, so a time budget can split a large project across runs.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from .contracts import (
    export_auto_contract, export_blueprint_contract, export_material_contract,
    export_niagara_contract,
)
from .curve import CURVE_CLASSES
from .material import MATERIAL_ROOT_CLASSES
from .material_formula import formulas_text, material_formulas
from .package import UnrealPackage

SCHEMA = "solum.reference-asset/v1"
INVENTORY_SCHEMA = "solum.reference-inventory/v1"

TEXTURE_CLASSES = {"Texture2D", "TextureCube", "VolumeTexture", "Texture2DArray", "TextureCubeArray"}
SKIP_CLASSES = {
    "StaticMesh", "SkeletalMesh", "Skeleton", "World", "SoundWave", "SoundCue", "AnimSequence",
    "PhysicsAsset", "Font", "FontFace", "LandscapeLayerInfoObject", "MapBuildDataRegistry",
}
FAMILY_ORDER = ("material", "niagara", "blueprint", "data", "texture")

TECHNIQUES: dict[str, str] = {
    "shallow_water_simulation": r"shallow|simulat|solver|domain|heightfield|velocity|momentum|advect|flux(?:surface|simulation|state)",
    "flow_map": r"flow ?map|flowmap|\bflow|_flow|flow_",
    "foam": r"foam",
    "caustics": r"caustic",
    "buoyancy": r"buoyan|pontoon|floating",
    "waves_coastline": r"wave|coast|shore|gerstner|ocean|swell",
    "surface_shading": r"surface|refract|absorb|scatter|fresnel|reflect|water_?color|depth",
    "underwater": r"underwater|bubble|volume|fog",
    "wetness": r"\bwet|_wet|wetness",
    "interaction_modifiers": r"modifier|interact|splash|ripple|impulse|wake|brush",
    "readback_data": r"readback|render ?target|\brt_|_rt\b|data",
}

WATER_TEXTURE = re.compile(
    r"caust|foam|wave|flow|noise|mask|water|ripple|splash|bubble|wet|normal|_n\b|height|perlin|voronoi|cloud",
    re.IGNORECASE,
)


def _write_json(path: Path, value: Any, *, indent: int | None = 1) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=indent, default=str) + "\n", encoding="utf-8")
    temporary.replace(path)


def classify(classes: set[str]) -> str:
    if any("Niagara" in value for value in classes):
        return "niagara"
    if any(value in ("Blueprint", "BlueprintGeneratedClass", "WidgetBlueprint", "AnimBlueprint")
           or value.endswith("BlueprintGeneratedClass") for value in classes):
        return "blueprint"
    if any(value in MATERIAL_ROOT_CLASSES or value.startswith("MaterialExpression") for value in classes):
        return "material"
    if classes & TEXTURE_CLASSES:
        return "texture"
    if classes & SKIP_CLASSES or not classes:
        return "skip"
    if any(value in CURVE_CLASSES for value in classes):
        return "data"
    return "data"


def techniques_for(text: str) -> list[str]:
    lowered = text.lower()
    return [name for name, pattern in TECHNIQUES.items() if re.search(pattern, lowered)]


# -- property helpers (raw PropertyParser values) -----------------------
def _deep_find(value: Any, key: str, depth: int = 0) -> Any:
    if depth > 6:
        return None
    if isinstance(value, dict):
        for item in value.get("properties", []) if isinstance(value.get("properties"), list) else []:
            if item.get("name") == key and str(item.get("decode_status", "")).startswith("decoded"):
                return item.get("value")
        for item in value.get("properties", []) if isinstance(value.get("properties"), list) else []:
            found = _deep_find(item.get("value"), key, depth + 1)
            if found is not None:
                return found
        if key in value and not isinstance(value.get("properties"), list):
            return value[key]
    return None


def _leaf(reference: Any) -> str | None:
    if isinstance(reference, dict) and isinstance(reference.get("object"), str):
        reference = reference["object"]
    if isinstance(reference, str):
        return reference.rsplit("/", 1)[-1].split(".")[-1].split(":")[-1]
    return None


def node_label(node: dict[str, Any]) -> str:
    """Human label for a K2/Niagara editor node: class + member/function name."""
    cls = str(node.get("class") or "")
    props = node.get("properties") or {}
    wrapper = {"properties": [{"name": key, "value": value, "decode_status": "decoded"} for key, value in props.items()]}
    for key in ("FunctionReference", "EventReference", "VariableReference", "DelegateReference"):
        member = _deep_find(props.get(key), "MemberName") if key in props else None
        if member:
            parent = _leaf(_deep_find(props.get(key), "MemberParent"))
            return f"{cls.replace('K2Node_', '')}:{parent + '.' if parent else ''}{member}"
    for key in ("CustomFunctionName", "FunctionDisplayName"):
        value = _deep_find(wrapper, key)
        if isinstance(value, str) and value and value != "None":
            return f"{cls.replace('K2Node_', '')}:{value}"
    for key in ("FunctionScript", "MacroGraphReference", "StructType", "TargetType", "ComponentClass"):
        value = _leaf(_deep_find(wrapper, key))
        if value and value != "None":
            return f"{cls.replace('K2Node_', '')}:{value}"
    return cls.replace("K2Node_", "")


def graph_summary(graph: dict[str, Any] | None, *, limit: int = 400) -> list[dict[str, Any]]:
    """Per editor graph: ordered unique node labels (calls, events, variables)."""
    result = []
    for item in (graph or {}).get("graphs", []):
        labels: list[str] = []
        counts: Counter[str] = Counter()
        for node in item.get("nodes", []):
            label = node_label(node)
            if label in ("EdGraphNode_Comment", "Knot", "NiagaraNodeOutput"):
                continue
            counts[label] += 1
            if counts[label] == 1:
                labels.append(label)
        result.append({
            "graph": _leaf(item.get("graph")) or str(item.get("graph")),
            "node_count": len(item.get("nodes", [])),
            "edge_count": len(item.get("edges", [])),
            "nodes": labels[:limit],
        })
    return result


# -- per-family summaries -----------------------------------------------
def summarize_material(contract: dict[str, Any], formulas: dict[str, Any]) -> dict[str, Any]:
    roots = contract.get("roots") or []
    parameters = {}
    for item in contract.get("parameters", []):
        name = str(item.get("name"))
        default = item.get("default_value")
        if default is None and item.get("texture") is not None:
            default = _leaf(item.get("texture"))
        parameters[name] = {"class": str(item.get("class", "")).replace("MaterialExpression", ""),
                            "default": default, "group": item.get("group")}
    for name, item in (formulas.get("parameters") or {}).items():
        parameters.setdefault(name, item)
    instance_overrides = []
    for instance in contract.get("material_instances", []):
        parent = _leaf(instance.get("parent"))
        if parent:
            instance_overrides.append({"kind": "parent", "name": parent, "value": None})
        for value in list(instance.get("dynamic_parameters") or []) + list(instance.get("static_parameters") or []):
            if isinstance(value, dict):
                instance_overrides.append({"kind": value.get("kind"), "name": value.get("name"),
                                           "value": value.get("value")})
    collections = []
    for collection in contract.get("parameter_collections", []):
        for value in collection.get("parameters", []) or []:
            collections.append({"kind": value.get("kind"), "name": value.get("name"),
                                "default": value.get("default_value")})
    attrs = roots[0].get("attributes", {}) if roots else {}
    return {
        "kind": contract.get("asset_kind"),
        "status": contract.get("status"),
        "root_class": roots[0].get("class") if roots else None,
        "blend_mode": attrs.get("BlendMode"),
        "shading_model": attrs.get("ShadingModel") or attrs.get("ShadingModels"),
        "domain": attrs.get("MaterialDomain"),
        "node_count": (contract.get("graph") or {}).get("node_count", 0),
        "parameters": parameters,
        "function_inputs": [item.get("name") for item in contract.get("function_inputs", [])],
        "function_outputs": [item.get("name") for item in contract.get("function_outputs", [])],
        "function_calls": formulas.get("function_calls", {}),
        "instance_overrides": instance_overrides,
        "collection_parameters": collections,
        "formulas": formulas_text(formulas),
        "custom_code": formulas.get("custom_code", {}),
        "textures": sorted(set(formulas.get("textures", {}).values())),
        "unsupported_count": len(contract.get("unsupported", [])),
    }


def summarize_niagara(contract: dict[str, Any]) -> dict[str, Any]:
    systems = []
    for system in contract.get("systems", []):
        systems.append({
            "emitters": [{"name": item.get("name"), "emitter": _leaf(item.get("emitter"))}
                         for item in system.get("emitters", [])],
            "user_parameters": [
                {"name": item.get("name"), "type": _leaf((item.get("type") or {}).get("object")),
                 "value": (item.get("value") or {}).get("value", (item.get("value") or {}).get("object"))}
                for item in system.get("exposed_parameters", [])
            ],
        })
    scripts = [{"object": _leaf(item.get("object")), "usage": item.get("usage"), "status": item.get("status")}
               for item in contract.get("scripts", [])]
    return {
        "status": contract.get("status"),
        "systems": systems,
        "scripts": scripts,
        "graphs": graph_summary(contract.get("graph"), limit=120),
        "dependencies": sorted({_leaf(item.get("object")) or "" for item in contract.get("dependencies", [])
                                if re.search(r"Material|Texture|Mesh|Niagara|Curve", str(item.get("class", "")))}),
    }


def summarize_blueprint(contract: dict[str, Any]) -> dict[str, Any]:
    variables = {}
    for export in contract.get("exports", []):
        if not str(export.get("object", "")).split(":")[-1].split(".")[-1].startswith("Default__"):
            continue
        for item in export.get("properties", []) or []:
            value = item.get("value")
            if isinstance(value, (bool, int, float, str)):
                variables[str(item.get("name"))] = value
            elif isinstance(value, dict) and "object" in value:
                variables[str(item.get("name"))] = _leaf(value)
    return {
        "status": contract.get("status"),
        "graphs": graph_summary(contract.get("graph")),
        "defaults": variables,
        "components": [_leaf(item.get("object")) for item in contract.get("component_templates", []) if isinstance(item, dict)],
        "dependencies": sorted({_leaf(item.get("object")) or "" for item in contract.get("dependencies", [])
                                if re.search(r"Material|Texture|RenderTarget|Niagara|Curve|DataAsset",
                                             str(item.get("class", "")))}),
    }


def summarize_data(contract: dict[str, Any]) -> dict[str, Any]:
    values = {}
    for export in contract.get("exports", []):
        for item in export.get("properties", []) or []:
            value = item.get("value")
            if isinstance(value, (bool, int, float, str)):
                values[f"{_leaf(export.get('object'))}.{item.get('name')}"] = value
    keys = contract.get("total_key_count")
    return {"status": contract.get("status"), "schema": contract.get("schema"),
            "values": dict(list(values.items())[:80]), "curve_key_count": keys}


def export_texture(asset: Path, target_base: Path) -> dict[str, Any]:
    """Verified image export; the suffix follows the TextureSource format."""
    from .media import export_media
    suffix = ".png"
    for _attempt in range(3):
        try:
            result = export_media(asset, target_base.with_suffix(suffix), kind="texture")
            return {"status": result.get("status"), "output": result.get("output"),
                    "validation": result.get("validation")}
        except Exception as exc:  # noqa: BLE001 - recorded per asset
            match = re.search(r"(?:TextureSource|extracted) (\.\w+)", str(exc))
            if match and match.group(1) != suffix:
                suffix = match.group(1)
                continue
            raise
    raise RuntimeError("texture suffix negotiation did not converge")


# -- project walk ---------------------------------------------------------
def _relative_key(content_root: Path, asset: Path) -> str:
    return asset.relative_to(content_root).with_suffix("").as_posix()


def inventory(content_root: Path, out: Path) -> dict[str, Any]:
    path = out / "INVENTORY.json"
    previous = {}
    if path.is_file():
        previous = {item["key"]: item for item in json.loads(path.read_text(encoding="utf-8")).get("assets", [])}
    records = []
    for asset in sorted(content_root.rglob("*.uasset")) + sorted(content_root.rglob("*.umap")):
        key = _relative_key(content_root, asset)
        size = asset.stat().st_size
        cached = previous.get(key)
        if cached and cached.get("size") == size:
            records.append(cached)
            continue
        try:
            with UnrealPackage(asset) as package:
                classes = sorted({value.class_name or "<unknown>" for value in package.exports})
            records.append({"key": key, "path": str(asset), "size": size, "classes": classes,
                            "family": "skip" if asset.suffix == ".umap" else classify(set(classes))})
        except Exception as exc:  # noqa: BLE001
            records.append({"key": key, "path": str(asset), "size": size, "classes": [],
                            "family": "error", "error": f"{type(exc).__name__}: {exc}"})
    result = {"schema": INVENTORY_SCHEMA, "content_root": str(content_root), "assets": records,
              "families": dict(Counter(item["family"] for item in records))}
    _write_json(path, result)
    return result


def texture_selected(key: str, mode: str) -> bool:
    if mode == "all":
        return True
    if mode == "none":
        return False
    return "/Demo/" not in f"/{key}/" or bool(WATER_TEXTURE.search(key.rsplit("/", 1)[-1]))


def decode_asset(record: dict[str, Any], out: Path, *, textures: str) -> dict[str, Any]:
    asset = Path(record["path"])
    family = record["family"]
    wrapper: dict[str, Any] = {"schema": SCHEMA, "key": record["key"], "family": family,
                               "classes": record["classes"], "source": {"path": str(asset), "size": record["size"]}}
    if family == "material":
        contract = export_material_contract(asset)
        try:
            formulas = material_formulas(contract)
        except Exception as exc:  # noqa: BLE001 - keep the exact contract even if printing fails
            formulas = {"status": "FORMULA_ERROR", "reason": f"{type(exc).__name__}: {exc}"}
        wrapper.update(summary=summarize_material(contract, formulas), formulas=formulas, contract=contract)
    elif family == "niagara":
        contract = export_niagara_contract(asset)
        wrapper.update(summary=summarize_niagara(contract), contract=contract)
    elif family == "blueprint":
        contract = export_blueprint_contract(asset)
        wrapper.update(summary=summarize_blueprint(contract), contract=contract)
    elif family == "data":
        contract = export_auto_contract(asset)
        wrapper.update(summary=summarize_data(contract), contract=contract)
    elif family == "texture":
        if texture_selected(record["key"], textures):
            wrapper["summary"] = export_texture(asset, out / "textures" / record["key"])
        else:
            wrapper["summary"] = {"status": "NOT_EXPORTED", "reason": f"texture mode {textures}"}
    return wrapper


def decode_project(content_root: str | Path, out: str | Path, *, budget_seconds: float | None = None,
                   families: tuple[str, ...] = FAMILY_ORDER, textures: str = "water",
                   retry_errors: bool = False,
                   log: Callable[[str], None] = print) -> dict[str, Any]:
    content_root, out = Path(content_root), Path(out)
    started = time.monotonic()
    records = inventory(content_root, out)["assets"]
    selected = [item for family in FAMILY_ORDER if family in families
                for item in records if item["family"] == family]
    done = skipped = errors = pending = 0
    for ordinal, record in enumerate(selected, 1):
        target = out / "assets" / f"{record['key']}.json"
        brief = out / "summaries" / f"{record['key']}.json"
        if brief.is_file() and target.is_file():
            try:
                previous = json.loads(brief.read_text(encoding="utf-8"))
                cached_summary = previous.get("summary")
                wants_pixels = record["family"] == "texture" and texture_selected(record["key"], textures)
                reusable_summary = cached_summary is not None and not (
                    wants_pixels and cached_summary.get("status") == "NOT_EXPORTED"
                )
                if previous.get("source", {}).get("size") == record["size"] and (
                        reusable_summary or ("error" in previous and not retry_errors)):
                    skipped += 1
                    continue
            except (OSError, ValueError):
                pass
        if budget_seconds is not None and time.monotonic() - started > budget_seconds:
            pending = len(selected) - ordinal + 1
            log(f"BUDGET_EXHAUSTED pending={pending}")
            break
        try:
            wrapper = decode_asset(record, out, textures=textures)
            done += 1
        except Exception as exc:  # noqa: BLE001 - every failure is reported in INDEX.md
            wrapper = {"schema": SCHEMA, "key": record["key"], "family": record["family"],
                       "classes": record["classes"], "source": {"path": record["path"], "size": record["size"]},
                       "error": f"{type(exc).__name__}: {exc}"}
            errors += 1
        _write_json(target, wrapper, indent=None)
        _write_json(brief, {key: wrapper.get(key) for key in ("schema", "key", "family", "classes", "source",
                                                             "summary", "error") if key in wrapper})
        if ordinal % 50 == 0:
            log(f"DECODE_PROGRESS {ordinal}/{len(selected)} done={done} errors={errors}")
    result = {"selected": len(selected), "decoded": done, "reused": skipped, "errors": errors, "pending": pending}
    log("DECODE_PROJECT " + json.dumps(result))
    return result


# -- INDEX.md ---------------------------------------------------------------
def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _fmt(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.6g}"
    if isinstance(value, dict):
        if isinstance(value.get("fields"), dict):
            return _fmt(value["fields"])
        lowered = {str(k).lower(): v for k, v in value.items()}
        axes = [lowered[a] for a in "rgba" if a in lowered] or [lowered[a] for a in "xyzw" if a in lowered]
        if len(axes) >= 2 and all(isinstance(v, (int, float)) for v in axes):
            return "(" + ", ".join(_fmt(v) for v in axes) + ")"
        if "object" in value:
            return str(_leaf(value))
        return _clip(json.dumps(value, ensure_ascii=False, default=str), 80)
    return str(value)


def _asset_tokens(entry: dict[str, Any]) -> str:
    summary = entry.get("summary") or {}
    parts = [entry["key"]]
    parts += list((summary.get("parameters") or {}).keys())
    parts += list((summary.get("function_calls") or {}).keys())
    for graph in summary.get("graphs", []) or []:
        parts += graph.get("nodes", [])[:200]
    return " ".join(str(item) for item in parts)


def load_entries(out: Path) -> list[dict[str, Any]]:
    entries = []
    for path in sorted((out / "summaries").rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        full = Path("assets") / path.relative_to(out / "summaries")
        entries.append({"key": data.get("key"), "family": data.get("family"),
                        "file": full.as_posix().replace(" ", "%20"),
                        "summary": data.get("summary"), "error": data.get("error"), "classes": data.get("classes", [])})
    return entries


def build_index(out: str | Path, *, title: str = "Reference project", formula_lines: int = 40,
                related: list[str] | tuple[str, ...] = ()) -> dict[str, Any]:
    out = Path(out)
    entries = load_entries(out)
    inventory_data = json.loads((out / "INVENTORY.json").read_text(encoding="utf-8")) if (out / "INVENTORY.json").is_file() else {}
    by_family: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        by_family.setdefault(entry["family"], []).append(entry)
    decoded_keys = {entry["key"] for entry in entries}
    expected = [item for item in inventory_data.get("assets", []) if item.get("family") in FAMILY_ORDER]
    pending = [item["key"] for item in expected if item["key"] not in decoded_keys]
    errors = [entry for entry in entries if entry.get("error")]
    techniques: dict[str, list[dict[str, Any]]] = {name: [] for name in TECHNIQUES}
    for entry in entries:
        if entry.get("family") == "texture":
            continue
        for name in techniques_for(_asset_tokens(entry)):
            techniques[name].append(entry)

    lines = [f"# {title}: decoded index", "",
             f"Source: `{inventory_data.get('content_root', '?')}`. Generated by `ueassettool decode-project` / "
             "`project-index`; every asset has a JSON in `assets/` (`summary` + full decoder `contract`).", "",
             "| family | packages in project | decoded JSON | errors |", "|---|---|---|---|"]
    families = Counter(item.get("family") for item in inventory_data.get("assets", []))
    for family in FAMILY_ORDER + ("skip", "error"):
        lines.append(f"| {family} | {families.get(family, 0)} | {len(by_family.get(family, []))} | "
                     f"{sum(1 for e in by_family.get(family, []) if e.get('error'))} |")
    lines += ["", f"Pending (not decoded yet): {len(pending)}. Asset decode errors: {len(errors)}.", ""]
    if related:
        lines += ["Related own code to compare with: " + ", ".join(f"`{item}`" for item in related), ""]

    lines += ["## Techniques", "", "Keyword match over asset path, parameter names, called functions and graph nodes.", ""]
    for name, members in techniques.items():
        if not members:
            continue
        lines.append(f"### {name} ({len(members)})")
        for entry in members[:60]:
            summary = entry.get("summary") or {}
            params = ", ".join(list((summary.get("parameters") or {}).keys())[:8])
            lines.append(f"- [{entry['key']}]({entry['file']}) — {entry['family']}" + (f"; params: {params}" if params else ""))
        if len(members) > 60:
            lines.append(f"- … and {len(members) - 60} more")
        lines.append("")

    lines += ["## Materials and material functions", ""]
    custom_seen: dict[str, str] = {}
    for entry in by_family.get("material", []):
        summary = entry.get("summary") or {}
        if entry.get("error"):
            continue
        head = f"### [{entry['key']}]({entry['file']})"
        lines.append(head)
        meta = [f"{summary.get('root_class')}", f"status {summary.get('status')}", f"nodes {summary.get('node_count')}"]
        for key in ("domain", "blend_mode", "shading_model"):
            if summary.get(key):
                meta.append(f"{key} {_fmt(summary[key])}")
        lines.append("- " + "; ".join(meta))
        if summary.get("function_inputs"):
            lines.append("- inputs: " + ", ".join(str(x) for x in summary["function_inputs"]))
        if summary.get("function_outputs"):
            lines.append("- outputs: " + ", ".join(str(x) for x in summary["function_outputs"]))
        params = summary.get("parameters") or {}
        if params:
            lines.append("- parameters: " + "; ".join(
                f"{name}={_fmt(item.get('default'))}" for name, item in list(params.items())[:40]))
        overrides = [item for item in summary.get("instance_overrides", []) if item.get("name")]
        if overrides:
            lines.append("- instance: " + "; ".join(
                f"{item['kind']} {item['name']}" + (f"={_fmt(item['value'])}" if item.get("value") is not None else "")
                for item in overrides[:40]))
        if summary.get("collection_parameters"):
            lines.append("- collection: " + "; ".join(
                f"{item['name']}={_fmt(item['default'])}" for item in summary["collection_parameters"][:40]))
        if summary.get("function_calls"):
            lines.append("- calls: " + ", ".join(sorted(summary["function_calls"])))
        if summary.get("textures"):
            lines.append("- textures: " + ", ".join(summary["textures"]))
        formula = (summary.get("formulas") or "").splitlines()
        if formula:
            lines.append("```hlsl")
            lines += [_clip(line, 400) for line in formula[:formula_lines]]
            if len(formula) > formula_lines:
                lines.append(f"// … {len(formula) - formula_lines} more statements in JSON `formulas`")
            lines.append("```")
        for label, custom in (summary.get("custom_code") or {}).items():
            code = str(custom.get("code") or "")
            if code in custom_seen:
                lines.append(f"- custom `{label}`: same HLSL as {custom_seen[code]}")
                continue
            custom_seen[code] = f"{entry['key']}:{label}"
            lines += [f"- custom `{label}` ({custom.get('output_type')}, inputs {custom.get('inputs')}):", "```hlsl",
                      *[_clip(line, 400) for line in code.replace("\r", "").splitlines()[:80]], "```"]
        lines.append("")

    lines += ["## Blueprints (simulation and actors): graph nodes in serialized order", ""]
    for entry in by_family.get("blueprint", []):
        summary = entry.get("summary") or {}
        if entry.get("error"):
            continue
        lines.append(f"### [{entry['key']}]({entry['file']}) — {summary.get('status')}")
        if summary.get("dependencies"):
            lines.append("- uses: " + ", ".join(summary["dependencies"][:40]))
        defaults = summary.get("defaults") or {}
        if defaults:
            lines.append("- defaults: " + "; ".join(f"{k}={_fmt(v)}" for k, v in list(defaults.items())[:40]))
        for graph in summary.get("graphs", []):
            nodes = [n for n in graph.get("nodes", []) if not n.startswith(("Self", "Tunnel"))]
            lines.append(f"- `{graph['graph']}` ({graph['node_count']} nodes, {graph['edge_count']} links): "
                         + _clip(" → ".join(nodes), 1500))
        lines.append("")

    lines += ["## Niagara", ""]
    for entry in by_family.get("niagara", []):
        summary = entry.get("summary") or {}
        if entry.get("error"):
            continue
        lines.append(f"### [{entry['key']}]({entry['file']}) — {summary.get('status')}")
        for system in summary.get("systems", []):
            lines.append("- emitters: " + ", ".join(f"{e['name']}({e['emitter']})" for e in system.get("emitters", [])))
            if system.get("user_parameters"):
                lines.append("- user parameters: " + "; ".join(
                    f"{p['name']}={_fmt(p.get('value'))}" for p in system["user_parameters"][:40]))
        modules = []
        for graph in summary.get("graphs", []):
            modules += [n.split(":", 1)[1] for n in graph.get("nodes", []) if n.startswith("NiagaraNodeFunctionCall:")]
        if modules:
            lines.append("- modules: " + ", ".join(dict.fromkeys(modules)))
        if summary.get("dependencies"):
            lines.append("- uses: " + ", ".join(summary["dependencies"][:30]))
        lines.append("")

    lines += ["## Data assets and curves", ""]
    for entry in by_family.get("data", []):
        summary = entry.get("summary") or {}
        if entry.get("error"):
            continue
        values = "; ".join(f"{k}={_fmt(v)}" for k, v in list((summary.get("values") or {}).items())[:20])
        lines.append(f"- [{entry['key']}]({entry['file']}) {', '.join(entry['classes'][:3])}" + (f": {values}" if values else ""))
    lines.append("")

    lines += ["## Textures", "", "| texture | export | size |", "|---|---|---|"]
    for entry in by_family.get("texture", []):
        summary = entry.get("summary") or {}
        output = (summary.get("output") or {}).get("path")
        validation = summary.get("validation") or {}
        size = f"{validation.get('width', '?')}x{validation.get('height', '?')}" if validation else ""
        link = f"[{Path(output).name}]({os.path.relpath(output, out)})" if output else (entry.get("error") and "error") or summary.get("status")
        lines.append(f"| [{entry['key']}]({entry['file']}) | {link} | {size} |")
    lines.append("")

    if errors or pending:
        lines += ["## Decoder gaps", ""]
        for entry in errors:
            lines.append(f"- {entry['key']} ({entry['family']}): `{_clip(str(entry['error']), 300)}`")
        for key in pending[:200]:
            lines.append(f"- pending: {key}")
        lines.append("")
    (out / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"entries": len(entries), "errors": len(errors), "pending": len(pending),
            "techniques": {name: len(members) for name, members in techniques.items() if members}}
