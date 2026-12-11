"""Bounded offline RichCurve sampling. This is NOT a runtime execution receipt."""
from __future__ import annotations

import bisect
import hashlib
import json
import math
import struct

from .errors import UEAssetError


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise UEAssetError("CURVE_NONFINITE_OR_MISSING_NUMBER")
    return float(value)


def compile_curve_lut(contract, *, samples=256, start=0.0, end=1.0,
                      empty_default=None, clamp_endpoints=False, sampling="inclusive"):
    """Emit float32 channel-interleaved samples, never claim sampled parity.

    Unknown empty defaults/extrapolation must be explicitly supplied by the caller.
    Weighted tangents, duplicate times and unsupported interpolation fail closed.
    GPU addressing, atlas adjustments and runtime binding remain separate obligations.
    """
    if contract.get("schema") != "ueassettool.curve-contract/v1" or contract.get("status") != "VERIFIED":
        raise UEAssetError("CURVE_CONTRACT_NOT_VERIFIED")
    if type(samples) is not int or not 2 <= samples <= 4096:
        raise UEAssetError("CURVE_SAMPLE_BUDGET_2_TO_4096")
    start, end = _number(start), _number(end)
    if end <= start:
        raise UEAssetError("CURVE_INVALID_DOMAIN")
    if sampling not in ("inclusive", "ue51_atlas"):
        raise UEAssetError("CURVE_SAMPLING_POLICY_UNSUPPORTED")
    if sampling == "ue51_atlas" and (
            not contract.get("source", {}).get("engine", "").startswith("5.1.")
            or contract.get("asset", {}).get("class") != "CurveLinearColor"
            or start != 0.0 or end != 1.0):
        raise UEAssetError("CURVE_UE51_ATLAS_REQUIRES_VERSIONED_LINEAR_COLOR_UNIT_DOMAIN")
    channels = contract.get("channels", [])
    if sampling == "ue51_atlas" and len(channels) != 4:
        raise UEAssetError("CURVE_UE51_ATLAS_REQUIRES_RGBA")
    if not 1 <= len(channels) <= 4 or [c.get("index") for c in channels] != list(range(len(channels))):
        raise UEAssetError("CURVE_CHANNEL_LAYOUT_INVALID")
    assumptions, evaluators = [], []
    for channel in channels:
        if channel.get("status") != "VERIFIED":
            raise UEAssetError("CURVE_CHANNEL_NOT_VERIFIED")
        keys = channel.get("keys", [])
        if len(keys) > 4096 or channel.get("key_count") != len(keys):
            raise UEAssetError("CURVE_KEY_COUNT_INVALID")
        if not keys:
            default = channel.get("default_value")
            if sampling == "ue51_atlas" and channel["index"] == 3:
                # UE 5.1 GetUnadjustedLinearColorValue ignores empty-alpha DefaultValue.
                default = 1.0
            # UE's FLT_MAX sentinel is not a usable empty-channel value.
            if default is None or default >= 3.402823e38:
                if empty_default is None:
                    raise UEAssetError("CURVE_EMPTY_DEFAULT_REQUIRED:" + channel["name"])
                default = empty_default
                assumptions.append({"channel": channel["name"], "empty_default": default})
            default = _number(default)
            evaluators.append(lambda t, value=default: value)
            continue
        times = [_number(k.get("time")) for k in keys]
        if any(b <= a for a, b in zip(times, times[1:])):
            raise UEAssetError("CURVE_KEYS_NOT_STRICTLY_ORDERED")
        for key in keys:
            for field in ("value", "arrive_tangent", "leave_tangent"):
                _number(key.get(field))
            if key.get("tangent_weight_mode", {}).get("value") != 0:
                raise UEAssetError("CURVE_WEIGHTED_TANGENT_UNSUPPORTED")
            if key.get("interp_mode", {}).get("value") not in (0, 1, 2):
                raise UEAssetError("CURVE_INTERPOLATION_UNSUPPORTED")
        sampled_end = (samples - 1) / samples if sampling == "ue51_atlas" else end
        if start < times[0] or sampled_end > times[-1]:
            if not clamp_endpoints:
                raise UEAssetError("CURVE_EXTRAPOLATION_POLICY_REQUIRED")
            assumptions.append({"channel": channel["name"], "extrapolation": "EXPLICIT_CLAMP"})

        def evaluate(t, keys=keys, times=times):
            if t <= times[0]:
                return keys[0]["value"]
            if t >= times[-1]:
                return keys[-1]["value"]
            i = bisect.bisect_right(times, t) - 1
            a, b = keys[i:i + 2]
            dt = b["time"] - a["time"]
            u = (t - a["time"]) / dt
            mode = a["interp_mode"]["value"]
            if mode == 1:
                return a["value"]
            if mode == 0:
                return a["value"] + u * (b["value"] - a["value"])
            return ((2*u**3 - 3*u*u + 1)*a["value"] + (u**3 - 2*u*u + u)*dt*a["leave_tangent"]
                    + (-2*u**3 + 3*u*u)*b["value"] + (u**3 - u*u)*dt*b["arrive_tangent"])
        evaluators.append(evaluate)
    rows = []
    try:
        for i in range(samples):
            t = start + (end-start)*i/(samples if sampling == "ue51_atlas" else samples-1)
            rows.append([struct.unpack("<f", struct.pack("<f", _number(fn(t))))[0] for fn in evaluators])
    except (OverflowError, struct.error) as exc:
        raise UEAssetError("CURVE_FLOAT32_OVERFLOW") from exc
    payload = b"".join(struct.pack("<f", v) for row in rows for v in row)
    canonical = json.dumps(contract, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return {"schema": "solum.curve-lut/v1", "status": "COMPILED_OFFLINE",
            "runtime_bound": False, "source": contract.get("source"), "asset": contract.get("asset"),
            "contract_sha256": hashlib.sha256(canonical).hexdigest(),
            "payload_sha256": hashlib.sha256(payload).hexdigest(), "format": "FLOAT32_LE_CHANNEL_INTERLEAVED",
            "channel_names": [c["name"] for c in channels], "sample_count": samples,
            "domain": [start, end], "sampling_policy": sampling,
            "sample_positions": "i/sample_count" if sampling == "ue51_atlas" else "start+i*(end-start)/(sample_count-1)",
            "sampling_source_commit": "9bd9c8450210e0785ab2f53e71a6f5e4dd880df4" if sampling == "ue51_atlas" else None,
            "assumptions": assumptions, "quality": "SAMPLED_NOT_EXACT_CONTINUOUS_CURVE",
            "missing_proof": ["atlas_adjustments_and_row_mapping", "GPU_sampler_addressing",
                              "runtime_binding", "interpolation_error_bound", "source_visual_parity"],
            "values": rows}
