#!/usr/bin/env python3
"""Bind an accepted APK visual FrameContext to a new canonical APK identity."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import zipfile


def sha256_archive_member(archive: zipfile.ZipFile, name: str) -> str:
    digest = hashlib.sha256()
    with archive.open(name, "r") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk", required=True)
    parser.add_argument("--reference", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--receipt", required=True)
    args = parser.parse_args()

    apk = pathlib.Path(args.apk).resolve()
    reference_path = pathlib.Path(args.reference).resolve()
    reference = json.loads(reference_path.read_text(encoding="utf-8"))
    if reference.get("schema") != "solum.device_twin.frame_context/v2":
        raise ValueError("visual_fixture_schema_invalid")
    celestial = reference.get("celestialControls")
    lighting = reference.get("lightingStateReadback")
    if not isinstance(celestial, dict) or celestial.get("cloudsEnabled") is not True \
            or celestial.get("analyticSky") is not True \
            or celestial.get("cloudQuality") not in ("Medium", "High Experimental"):
        raise ValueError("visual_fixture_uds_cloud_contract_invalid")
    if not isinstance(lighting, dict) \
            or lighting.get("sunAtmosphereMode") != "SKY_ATMOSPHERE":
        raise ValueError("visual_fixture_uds_lighting_contract_invalid")

    reference_assets = reference.get("assetHashes")
    if not isinstance(reference_assets, dict) or not reference_assets:
        raise ValueError("visual_fixture_asset_hashes_missing")
    with zipfile.ZipFile(apk, "r") as archive:
        identity = json.loads(archive.read("assets/solum_build_identity.json"))
        build_id = str(identity.get("buildId", "UNKNOWN"))
        if build_id == "UNKNOWN":
            raise ValueError("visual_fixture_apk_build_id_unknown")
        asset_receipts: dict[str, str] = {}
        for asset, expected in sorted(reference_assets.items()):
            actual = sha256_archive_member(archive, "assets/" + asset)
            if actual != expected:
                raise ValueError(
                    f"visual_fixture_asset_hash_mismatch:{asset}:"
                    f"expected={expected}:actual={actual}")
            asset_receipts[asset] = actual

    bound = json.loads(json.dumps(reference))
    source_build_id = str(bound.get("codeId", "UNKNOWN"))
    source_context_hash = str(bound.pop("contextHash", "UNKNOWN"))
    bound.pop("payloadHash", None)
    bound["codeId"] = build_id
    bound["fixtureId"] = "SOURCE_CLEAN_ACCEPTED_VISUAL_FIXTURE_V1"
    output = pathlib.Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(bound, ensure_ascii=False, separators=(",", ":")) + "\n",
                      encoding="utf-8")
    receipt = {
        "schema": "solum.device_twin.visual_fixture_binding/v1",
        "status": "PASS",
        "sourceReference": str(reference_path),
        "sourceBuildId": source_build_id,
        "sourceContextHash": source_context_hash,
        "boundBuildId": build_id,
        "boundFixtureId": bound["fixtureId"],
        "assetHashesVerified": asset_receipts,
        "policy": "IDENTITY_REBOUND_ONLY_VISUAL_AND_QUALITY_INPUTS_UNCHANGED",
    }
    pathlib.Path(args.receipt).write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    print(f"VISUAL_FIXTURE_BINDING=PASS")
    print(f"SOURCE_BUILD_ID={source_build_id}")
    print(f"BOUND_BUILD_ID={build_id}")
    print(f"SOURCE_CONTEXT_HASH={source_context_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
