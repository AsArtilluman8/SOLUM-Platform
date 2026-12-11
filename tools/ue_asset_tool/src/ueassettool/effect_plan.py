"""One effect-level decision over the existing Niagara importer receipts.

This is a compiler stage, not another renderer or a substitute for physical proof.
It joins every active renderer exactly once, preserving source order.  Diagnostic
staging and complete-effect publication are deliberately different decisions.
"""

from collections import Counter

from .semantic_adapter import lower_layer, particle_state_executor_blocker


_DIAGNOSTIC_CONSUMERS = frozenset(("MESH", "SPRITE"))
_HOST_BINDABLE = "HOST_BINDABLE_PHYSICAL_UNVERIFIED"


def compile_effect_plan(renderers, bindings, motion, semantic_lowerer=lower_layer):
    if renderers.get("schema") != "solum.vfx-active-renderer-plan/v1":
        raise ValueError("EFFECT_RENDERER_PLAN_SCHEMA_INVALID")
    if bindings.get("schema") != "solum.vfx-runtime-binding-plan/v1":
        raise ValueError("EFFECT_BINDING_PLAN_SCHEMA_INVALID")
    if motion.get("schema") != "solum.niagara-motion-bindings/v2":
        raise ValueError("EFFECT_MOTION_PLAN_SCHEMA_INVALID")
    source_rows = renderers.get("renderers", [])
    binding_rows = bindings.get("bindings", [])
    source_owners = [row.get("owner") for row in source_rows]
    binding_owners = [row.get("owner") for row in binding_rows]
    if (not source_owners or None in source_owners
            or len(source_owners) != len(set(source_owners))
            or len(binding_owners) != len(set(binding_owners))
            or set(source_owners) != set(binding_owners)):
        raise ValueError("EFFECT_ACTIVE_OWNER_COVERAGE_INVALID")
    by_owner = {row["owner"]: row for row in binding_rows}
    nodes = []
    reasons = Counter()
    for renderer in source_rows:
        owner = renderer["owner"]
        binding = by_owner[owner]
        consumer = renderer.get("kind")
        if consumer != binding.get("consumer"):
            raise ValueError("EFFECT_RENDERER_BINDING_CONSUMER_MISMATCH:" + owner)
        blockers = []
        if binding.get("state") != _HOST_BINDABLE:
            blockers.append(binding.get("reason_code") or "RUNTIME_BINDING_NOT_HOST_READY")
        if consumer not in _DIAGNOSTIC_CONSUMERS:
            blockers.append("RENDERER_EXECUTOR_NOT_CERTIFIED:" + str(consumer))
        if consumer == "MESH" and not renderer.get("mesh"):
            blockers.append("SOURCE_MESH_IDENTITY_MISSING")
        diagnostic_candidate = not blockers
        semantic = None
        try:
            semantic = semantic_lowerer(motion, owner, consumer)
        except (KeyError, TypeError, ValueError) as exc:
            blockers.append("MOTION_SEMANTIC_LOWERING_FAILED:" + str(exc))
            diagnostic_candidate = False
        if semantic is not None:
            setup = semantic.get("particle_setup") or {}
            state = semantic.get("particle_state") or {"status": "NOT_PRESENT"}
            clock_blocker = particle_state_executor_blocker(state, setup)
            if clock_blocker:
                blockers.append(clock_blocker)
                diagnostic_candidate = False
            live_birth = setup.get("status") == "SOURCE_BIRTH_PROGRAM_DIAGNOSTIC"
            if live_birth:
                blockers.append("BIRTH_DISPATCH_PARITY_UNVERIFIED")
            if setup.get("status") != "BOUNDED_ADAPTATION" and not live_birth:
                blockers.append("PARTICLE_SETUP_NOT_LOWERED:" + str(setup.get("reason")))
                diagnostic_candidate = False
            if setup.get("update_execution_status") == "NOT_LOWERED":
                blockers.append("PARTICLE_UPDATE_NOT_LOWERED")
            if semantic.get("unhandled_target_count", 0):
                blockers.append("MOTION_TARGETS_UNHANDLED")
            if semantic.get("gpu_composite_status") == "UNVERIFIED_GRAPH":
                blockers.append("GPU_COMPOSITE_UNVERIFIED")
            if not semantic.get("ready_for_full_effect", False):
                blockers.append("FULL_EFFECT_SEMANTICS_NOT_CERTIFIED")
        if binding.get("quality_obligations"):
            blockers.append("RUNTIME_QUALITY_OBLIGATIONS_UNCLOSED")
        # A host program/binding is never a physical receipt.  Publication is
        # allowed only after a later executor and visual/quality gate consumes
        # this complete plan; this stage never asserts physical_executed.
        compile_ready = not blockers
        for reason in dict.fromkeys(blockers):
            reasons[reason] += 1
        nodes.append({
            "owner": owner, "consumer": consumer,
            "source_renderer_state": renderer.get("host_adapter"),
            "runtime_binding_state": binding.get("state"),
            "diagnostic_candidate": diagnostic_candidate,
            "compile_ready": compile_ready,
            "physical_executed": False,
            "source_removed": False,
            "operation_count": len(semantic.get("operations", [])) if semantic else 0,
            "unhandled_target_count": semantic.get("unhandled_target_count") if semantic else None,
            "blockers": list(dict.fromkeys(blockers)),
        })
    candidate_count = sum(node["diagnostic_candidate"] for node in nodes)
    ready_count = sum(node["compile_ready"] for node in nodes)
    first = next((node for node in nodes if node["blockers"]), None)
    return {
        "schema": "solum.vfx-effect-plan/v1",
        "owner": "ueassettool.effect_plan",
        "status": "COMPILE_READY_PHYSICAL_UNVERIFIED" if ready_count == len(nodes) else "BLOCKED",
        "source_renderer_count": len(nodes),
        "diagnostic_candidate_count": candidate_count,
        "compile_ready_count": ready_count,
        "complete_source_coverage": ready_count == len(nodes),
        "bundle_published": False,
        "physical_executed": False,
        "first_failed_gate": {"owner": first["owner"], "reason_code": first["blockers"][0]}
            if first else None,
        "blocker_counts": dict(sorted(reasons.items())),
        "nodes": nodes,
    }
