"""Inventory exact supplied contracts; decoding never certifies execution.

This deliberately cannot promote a row to LOWERED without an executor verifier.
The current tool has no such verifier: existing handwritten fixtures are not receipts
for automatic lowering of these exact graph inputs.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from .errors import UEAssetError


def audit_contracts(paths):
    if not 1 <= len(paths) <= 128:
        raise UEAssetError("COVERAGE_INPUT_BUDGET_1_TO_128")
    documents, rows, identities = [], [], set()
    for path in paths:
        path = Path(path)
        if path.stat().st_size > 16 * 1024 * 1024:
            raise UEAssetError("COVERAGE_CONTRACT_TOO_LARGE:" + str(path))
        raw = path.read_bytes()
        data = json.loads(raw)
        if not isinstance(data, dict) or not (
                str(data.get("schema", "")).startswith("ueassettool.")
                or data.get("schema") == "solum.niagara-translation-summary/v2"):
            raise UEAssetError("COVERAGE_EXPECTED_SOURCE_CONTRACT:" + str(path))
        documents.append((str(path), hashlib.sha256(raw).hexdigest(), data))
        for item in [data.get("asset", {})] + data.get("roots", []) + data.get("exports", []):
            if item.get("object"):
                identities.add(item["object"])

    def add(path, digest, pointer, kind, item, decoded=True):
        rows.append({"id": digest + pointer, "kind": kind,
                     "object": item.get("object") or item.get("node"),
                     "capability": item.get("class") or item.get("function_script"),
                     "state": "DECODED" if decoded else "UNSUPPORTED",
                     "owner": "ueassettool.lowering_coverage",
                     "reason": "NO_VERIFIED_LOWERING_RECEIPT" if decoded else "DECODE_NOT_VERIFIED",
                     "expected": "exact input lowering plus downstream executor evidence",
                     "actual": "contract only", "action": "BLOCK_AUTOMATIC_PARITY_PROMOTION",
                     "runtime_executed": None,
                     "provenance": {"file": path, "sha256": digest, "json_pointer": pointer}})
        if len(rows) > 20000:
            raise UEAssetError("COVERAGE_ROW_BUDGET_EXCEEDED")

    dependencies = []
    for path, digest, data in documents:
        add(path, digest, "", "contract", data,
            data.get("status", data.get("contract_status")) in ("VERIFIED", "RAW_VERIFIED"))
        for i, script in enumerate(data.get("scripts", [])):
            for j, call in enumerate(script.get("function_calls", [])):
                add(path, digest, f"/scripts/{i}/function_calls/{j}", "niagara_module", call)
            if data.get("schema") == "solum.niagara-translation-summary/v2":
                graph = script.get("binding_graph")
                if graph is None:
                    add(path, digest, f"/scripts/{i}/binding_graph", "niagara_binding_graph",
                        {"object": script.get("object")}, False)
                    rows[-1]["reason"] = "STAGE_BINDINGS_NOT_PRESERVED"
                    continue
                edges = graph.get("edges", [])
                pin_edges = {(edge.get("from_node"), edge.get("from_pin_id")) for edge in edges}
                pin_edges.update((edge.get("to_node"), edge.get("to_pin_id")) for edge in edges)
                for j, node in enumerate(graph.get("nodes", [])):
                    if node.get("class") not in ("NiagaraNodeParameterMapGet", "NiagaraNodeParameterMapSet"):
                        continue
                    for k, pin in enumerate(node.get("pins", [])):
                        if pin.get("direction") != "input" or pin.get("name") in ("Source", "Dest", "Add"):
                            continue
                        linked = pin.get("value_source") == "LINKED_GRAPH"
                        reachable = (node.get("export_index"), pin.get("pin_id")) in pin_edges
                        decoded = pin.get("status") == "VERIFIED" and (not linked or reachable)
                        add(path, digest, f"/scripts/{i}/binding_graph/nodes/{j}/pins/{k}",
                            "niagara_parameter_map_input", {"object": node.get("object"),
                            "class": node.get("class")}, decoded)
                        rows[-1]["input_state"] = {"name": pin.get("name"),
                            "value_source": pin.get("value_source"), "literal": pin.get("literal"),
                            "link_count": pin.get("linked_count"), "graph_edge_present": reachable}
                        if not decoded:
                            rows[-1]["reason"] = "STAGE_INPUT_LINK_UNRESOLVED" if linked else "STAGE_INPUT_NOT_VERIFIED"
        for key, kind in (("renderers", "renderer"), ("channels", "curve_channel")):
            for i, item in enumerate(data.get(key, [])):
                add(path, digest, f"/{key}/{i}", kind, item,
                    item.get("status", item.get("truth_status")) == "VERIFIED")
        for i, item in enumerate(data.get("graph", {}).get("nodes", [])):
            add(path, digest, f"/graph/nodes/{i}", "material_expression", item,
                item.get("parse_status") == "decoded_properties")
        for key in ("dependencies", "game_dependencies"):
            for i, item in enumerate(data.get(key, [])):
                target = item.get("object")
                # Engine/plugin imports are still recorded; absence isn't silently ignored.
                dependencies.append({"from": path, "pointer": f"/{key}/{i}", "target": target,
                                     "class": item.get("class"),
                                     "resolution": "CONTRACT_PRESENT" if target in identities else "NOT_IN_INPUT_SET"})
    return {"schema": "solum.lowering-coverage/v1", "status": "BLOCKED_NO_EXECUTION_RECEIPTS",
            "scope": "SUPPLIED_CONTRACTS_ONLY_NOT_FULL_DEPENDENCY_CLOSURE",
            "automatic_parity_ready": False, "unclassified_rows": 0,
            "state_counts": dict(Counter(r["state"] for r in rows)),
            "kind_counts": dict(Counter(r["kind"] for r in rows)),
            "rows": rows, "dependencies": dependencies,
            "missing_proof": ["transitive dependency closure", "executor lowering receipts",
                              "runtime input binding", "physical visual parity"]}
