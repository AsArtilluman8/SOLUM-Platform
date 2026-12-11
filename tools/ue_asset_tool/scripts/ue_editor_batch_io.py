#!/usr/bin/env python3
"""Bounded I/O for the existing private UE Editor worker. No SOLUM execution.

Kaggle protocol follows official kagglehub gcs_upload.py/datasets_helpers.py.
Credentials and resumable upload URLs never enter the dataset or stdout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request

OWNER = "illuman8"
TOKEN = Path("/data/data/com.termux/files/home/.kaggle/access_token")
STATE = Path("/root/.local/state/solum-codex/644af050bc09e8fe")


def emit(**value):
    print(json.dumps(value, ensure_ascii=False, sort_keys=True), flush=True)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def save(path, value, private=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".partial")
    fd = os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600 if private else 0o644)
    with os.fdopen(fd, "w") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
    tmp.replace(path)


def api(route, body=None, *, www=False):
    base = "https://www.kaggle.com/api/v1/" if www else "https://api.kaggle.com/v1/"
    token = TOKEN.read_text().strip()
    request = urllib.request.Request(base + route,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        method="GET" if body is None else "POST")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        # Never expose tokens, signed URLs or response bodies to logs.
        raise RuntimeError("KAGGLE_API_HTTP_" + str(error.code) + "_" + route.split("?")[0]) from None


def content_path(row):
    parts = PurePosixPath(row["relative_path"]).parts
    if row["pack"] == "Warrior":
        result = parts[parts.index("Content") + 1:]
    else:
        mount = {"Heal": "HealPositive", "Portal": "PortalVFX"}[row["pack"]]
        result = parts[parts.index(mount):]
    path = PurePosixPath(*result)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError("UNSAFE_CONTENT_PATH")
    return path.as_posix()


def prepare(catalog_path, out):
    catalog_path, out = Path(catalog_path), Path(out)
    catalog = json.loads(catalog_path.read_text())
    roots = catalog["niagara_systems"]
    if len(roots) != 50 or not catalog["class_verification_complete"]:
        raise RuntimeError("EXPECTED_VERIFIED_CATALOG_50")
    out.mkdir(parents=True, exist_ok=True)
    if (out / "manifest.json").exists():
        m = json.loads((out / "manifest.json").read_text())
        if m.get("catalog_sha256") == sha(catalog_path) and sha(out / "assets.bin") == m.get("archive_sha256"):
            emit(stage="inputs_reused", files=len(m["files"]), roots=len(m["roots"]))
            return
        raise RuntimeError("EXISTING_INPUT_IDENTITY_MISMATCH")
    files = {}
    for row in catalog["packages"]:
        source = Path(row["source_path"])
        name = content_path(row)
        if name in files:
            raise RuntimeError("CONTENT_PATH_COLLISION")
        if source.is_symlink() or sha(source) != row["source_sha256"]:
            raise RuntimeError("SOURCE_CHANGED_OR_SYMLINK:" + name)
        files[name] = {"path": name, "source_path": str(source), "sha256": row["source_sha256"],
                       "bytes": source.stat().st_size, "pack": row["pack"], "saved_engine": row.get("engine")}
        for suffix in (".uexp", ".ubulk", ".uptnl"):
            side = source.with_suffix(suffix)
            if side.exists():
                side_name = str(PurePosixPath(name).with_suffix(suffix))
                if side.is_symlink():
                    raise RuntimeError("SIDECAR_SYMLINK")
                files[side_name] = {"path": side_name, "source_path": str(side), "sha256": sha(side),
                                    "bytes": side.stat().st_size, "pack": row["pack"]}
    root_rows = []
    for row in roots:
        relative = content_path(row)
        package = "/Game/" + str(PurePosixPath(relative).with_suffix(""))
        root_rows.append({"pack": row["pack"], "asset_path": package + "." + PurePosixPath(relative).stem,
                          "content_path": relative, "source_sha256": row["source_sha256"],
                          "saved_engine": row["engine"]})
    archive = out / "assets.bin"
    with tarfile.open(archive.with_suffix(".partial"), "w:gz", compresslevel=3) as tar:
        for name, row in sorted(files.items()):
            info = tar.gettarinfo(row["source_path"], arcname="Content/" + name)
            if not info.isfile():
                raise RuntimeError("NON_REGULAR_INPUT")
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mode = 0o444
            with Path(row["source_path"]).open("rb") as source:
                tar.addfile(info, source)
    archive.with_suffix(".partial").replace(archive)
    manifest = {"schema": "SOLUM_UE_EDITOR_BATCH_INPUT_V1", "catalog_sha256": sha(catalog_path),
                "archive_file": archive.name, "archive_sha256": sha(archive), "archive_bytes": archive.stat().st_size,
                "roots": root_rows, "files": [{k:v for k,v in row.items() if k != "source_path"} for row in files.values()],
                "native_source_reads_only": True, "original_assets_resaved": False}
    save(out / "manifest.json", manifest)
    emit(stage="inputs_prepared", roots=len(root_rows), files=len(files), archive_bytes=archive.stat().st_size,
         uncompressed_bytes=sum(row["bytes"] for row in files.values()), sha256=manifest["archive_sha256"])


def private_dataset(slug):
    result = api("datasets/view/" + OWNER + "/" + slug, www=True)
    if result.get("isPrivate") is not True:
        raise RuntimeError("DATASET_NOT_CONFIRMED_PRIVATE")
    return result


def prepare_maps(catalog_path, out):
    """Supplement the existing inputs with omitted maps from the same three mounts."""
    catalog = json.loads(Path(catalog_path).read_text())
    mounts = {}
    for row in catalog['packages']:
        content = PurePosixPath(content_path(row))
        source = Path(row['source_path'])
        mounts[(row['pack'], content.parts[0])] = source.parents[len(content.parts)-2]
    if {pack for pack, _ in mounts} != {'Warrior', 'Heal', 'Portal'}:
        raise RuntimeError('SUPPLEMENT_EXPECTED_THREE_MOUNTS')
    files = {}
    for (pack, mount_name), mount in mounts.items():
        for source in sorted(mount.rglob('*.umap')):
            for path in (source, *(source.with_suffix(s) for s in ('.uexp', '.ubulk', '.uptnl'))):
                if not path.exists(): continue
                if path.is_symlink(): raise RuntimeError('SUPPLEMENT_SYMLINK')
                name = mount_name + '/' + path.relative_to(mount).as_posix()
                if name in files: raise RuntimeError('SUPPLEMENT_DUPLICATE')
                files[name] = dict(path=name, source_path=str(path), pack=pack,
                                   bytes=path.stat().st_size, sha256=sha(path))
    if sum(n.endswith('.umap') for n in files) != 3:
        raise RuntimeError('EXPECTED_THREE_OMITTED_MAPS_REVIEW_REQUIRED')
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    if (out / 'manifest.json').exists():
        old = json.loads((out / 'manifest.json').read_text())
        expected = [{k:v for k,v in r.items() if k != 'source_path'} for r in files.values()]
        if old['files'] == expected and old['archive_sha256'] == sha(out / 'assets.bin'):
            emit(stage='map_supplement_reused', files=len(files)); return
        raise RuntimeError('SUPPLEMENT_ALREADY_EXISTS_WITH_DIFFERENT_IDENTITY')
    with tarfile.open(out / 'assets.bin', 'w:gz', compresslevel=3) as archive:
        for name, row in files.items():
            info = archive.gettarinfo(row['source_path'], arcname='Content/' + name)
            info.uid = info.gid = 0; info.uname = info.gname = ''; info.mode = 0o444
            with Path(row['source_path']).open('rb') as stream: archive.addfile(info, stream)
    manifest = dict(schema='SOLUM_UE_EDITOR_INPUT_SUPPLEMENT_V1',
        reason='UMAP_OMITTED_FROM_UASSET_CATALOGUE', catalog_sha256=sha(catalog_path),
        archive_sha256=sha(out / 'assets.bin'), archive_file='assets.bin',
        files=[{k:v for k,v in r.items() if k != 'source_path'} for r in files.values()])
    save(out / 'manifest.json', manifest)
    emit(stage='map_supplement_prepared', files=len(files), bytes=(out / 'assets.bin').stat().st_size,
         sha256=manifest['archive_sha256'])


def upload_file(path, resume):
    digest = sha(path)
    state_path = STATE / ("ue_batch_upload_" + path.name + ".json")
    old = json.loads(state_path.read_text()) if state_path.exists() else {}
    if old.get("sha256") == digest and old.get("complete"):
        return old["token"]
    if old.get("sha256") != digest or not resume:
        result = api("blobs.BlobApiService/StartBlobUpload", {
            "type": "DATASET", "name": path.name, "contentLength": path.stat().st_size,
            "lastModifiedEpochSeconds": int(path.stat().st_mtime)})
        old = {"sha256": digest, "uri": result["createUrl"], "token": result["token"], "offset": 0}
        save(state_path, old, private=True)
    uri = old["uri"]
    url = urllib.parse.urlparse(uri)
    if url.scheme != "https" or not (url.hostname == "storage.googleapis.com" or url.hostname.endswith(".googleapis.com")):
        raise RuntimeError("UNEXPECTED_UPLOAD_HOST")
    size, offset = path.stat().st_size, int(old["offset"])
    def server_offset():
        request = urllib.request.Request(uri, data=b"", method="PUT", headers={
            "Content-Length": "0", "Content-Range": f"bytes */{size}"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                if response.status not in (200, 201): raise RuntimeError("UPLOAD_QUERY_STATUS")
                return size
        except urllib.error.HTTPError as error:
            if error.code != 308: raise RuntimeError("UPLOAD_QUERY_HTTP_" + str(error.code)) from None
            accepted = error.headers.get("Range", "")
            return int(accepted.split("-")[-1]) + 1 if accepted else 0
    if resume:
        offset = server_offset()
        old.update(offset=offset, complete=offset == size)
        save(state_path, old, private=True)
    failures = 0
    with path.open("rb") as stream:
        while offset < size:
            stream.seek(offset)
            block = stream.read(8 * 1024 * 1024)
            request = urllib.request.Request(uri, data=block, method="PUT", headers={
                "Content-Type": "application/octet-stream", "Content-Length": str(len(block)),
                "Content-Range": f"bytes {offset}-{offset+len(block)-1}/{size}"})
            try:
                with urllib.request.urlopen(request, timeout=180) as response:
                    if response.status not in (200, 201):
                        raise RuntimeError("UPLOAD_FINAL_STATUS")
                    offset = size
            except urllib.error.HTTPError as error:
                if error.code != 308:
                    raise RuntimeError("UPLOAD_HTTP_" + str(error.code)) from None
                accepted = error.headers.get("Range", "")
                if not accepted.startswith("bytes=0-"):
                    raise RuntimeError("UPLOAD_MISSING_ACK_RANGE") from None
                offset = int(accepted.split("-")[-1]) + 1
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                failures += 1
                if failures > 4: raise RuntimeError("UPLOAD_NETWORK_RETRY_LIMIT") from None
                time.sleep(2)
                offset = server_offset()
            old["offset"] = offset
            old["complete"] = offset == size
            save(state_path, old, private=True)
            emit(stage="upload_progress", file=path.name, bytes=offset, total=size)
    return old["token"]


def upload(out, slug, resume):
    out = Path(out)
    receipt_path = out / "private_dataset_receipt.json"
    if receipt_path.exists():
        result = private_dataset(slug)
        emit(stage="dataset_reused", private=True, version=result.get("currentVersionNumber"))
        return
    tokens = [upload_file(out / name, resume) for name in ("manifest.json", "assets.bin")]
    result = api("datasets.DatasetApiService/CreateDataset", {
        "ownerSlug": OWNER, "slug": slug, "title": slug, "isPrivate": True,
        "files": [{"token": t} for t in tokens], "directories": []})
    save(receipt_path, {"slug": OWNER + "/" + slug, "private_requested": True, "response_keys": list(result)})
    private_dataset(slug)
    emit(stage="dataset_created", private=True, slug=slug)


def retrieve(slug, out):
    out = Path(out)
    query = urllib.parse.urlencode({"userName": OWNER, "kernelSlug": slug})
    result = api("kernels/output?" + query, www=True)
    entries = result.get("files", [])
    emit(stage="output_inventory", files=[{"file": r.get("fileName") or r.get("name")} for r in entries])
    for row in entries:
        name = row.get("fileName") or row.get("name")
        if not name or PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts:
            raise RuntimeError("OUTPUT_NAME_INVALID")
        url = row.get("url") or row.get("downloadUrl")
        if not url:
            raise RuntimeError("OUTPUT_DOWNLOAD_URL_MISSING")
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https":
            raise RuntimeError("OUTPUT_URL_NOT_HTTPS")
        destination = out / name
        if destination.exists():
            emit(stage="output_exists", file=name, bytes=destination.stat().st_size)
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        # Signed output URL: no Kaggle bearer header is forwarded.
        with urllib.request.urlopen(url, timeout=120) as response, destination.with_suffix(destination.suffix + ".partial").open("wb") as stream:
            for block in iter(lambda: response.read(4 * 1024 * 1024), b""):
                stream.write(block)
        destination.with_suffix(destination.suffix + ".partial").replace(destination)
        emit(stage="output_saved", file=name, bytes=destination.stat().st_size, sha256=sha(destination))
    # Retain stage receipts, not full notebook source/authenticated response.
    log = result.get("log") or "[]"
    save(out / "worker_log.json", json.loads(log) if isinstance(log, str) else log)


def verify_export(out, input_dir):
    """Validate native receipts and export links without unpacking a large tree."""
    out, input_dir = Path(out), Path(input_dir)
    original = json.loads((input_dir / "manifest.json").read_text())
    receipt = json.loads((out / "execution_receipt.json").read_text())
    failures = []
    for name, row in receipt["output_files"].items():
        if Path(name).name != name or not (out / name).is_file():
            failures.append("OUTPUT_MISSING:" + name)
        elif sha(out / name) != row["sha256"]:
            failures.append("OUTPUT_HASH:" + name)
    if receipt.get("editor_exit") != 0: failures.append("EDITOR_NONZERO_EXIT")
    if receipt.get("input_files_unchanged") is not True: failures.append("INPUT_MUTATION_UNPROVEN")
    index = json.loads((out / "index.json").read_text())
    if index.get("input_archive_sha256") != original["archive_sha256"]:
        failures.append("INPUT_IDENTITY")
    supplement = index.get('supplemental_input')
    if supplement:
        if not (out / 'supplement_manifest.json').is_file():
            failures.append('SUPPLEMENT_MANIFEST_MISSING')
        elif json.loads((out / 'supplement_manifest.json').read_text()) != supplement:
            failures.append('SUPPLEMENT_MANIFEST_MISMATCH')
        if receipt.get('supplemental_input_sha256') != supplement['archive_sha256']:
            failures.append('SUPPLEMENT_RECEIPT_IDENTITY')
    actual = {r["asset_path"]: r for r in index["roots"]}
    expected = {r["asset_path"]: r for r in original["roots"]}
    if len(actual) != 50 or len(index['roots']) != 50 or set(actual) != set(expected): failures.append("ROOT_SET_NOT_50")
    for path, row in actual.items():
        if row.get("source_sha256") != expected.get(path, {}).get("source_sha256"):
            failures.append("ROOT_SOURCE_HASH:" + path)
        if row.get("status") != "EXPORTED": failures.append("ROOT_STATUS:" + path)
    index_files = {r["file"] for group in (index["packages"].values(), index["graphs"].values(), actual.values())
                   for r in group if r.get("file")}
    root_files = {r.get("file") for r in actual.values()}
    seen, root_documents = set(), []
    with tarfile.open(out / "ue_editor_all50_export.tar.gz", "r|gz") as archive:
        for member in archive:
            p = PurePosixPath(member.name)
            if p.is_absolute() or ".." in p.parts or p.parts[0] != "export":
                raise RuntimeError("UNSAFE_EXPORT_ARCHIVE_MEMBER")
            if member.isdir(): continue
            if not member.isfile(): raise RuntimeError("NONREGULAR_EXPORT_MEMBER")
            relative = str(p.relative_to("export"))
            if relative in seen: failures.append("DUPLICATE_ARCHIVE_MEMBER:" + relative)
            seen.add(relative)
            if relative in root_files:
                root_documents.append(json.load(archive.extractfile(member)))
            elif relative == "index.json":
                if json.load(archive.extractfile(member)) != index: failures.append("INDEX_ARCHIVE_MISMATCH")
    for missing in sorted(index_files - seen): failures.append("DANGLING_EXPORT_LINK:" + missing)
    if {r.get('system', {}).get('path') for r in root_documents} != set(expected):
        failures.append('NATIVE_SYSTEM_IDENTITIES_NOT_50')
    for root in root_documents:
        if root.get("schema") != "SOLUM_UE_EDITOR_SYSTEM_V1": failures.append("SYSTEM_SCHEMA")
        scripts = list(root.get("system_scripts", []))
        for emitter in root.get("emitters", []):
            if emitter.get("status") != "EXPORTED": failures.append("EMITTER_DATA:" + emitter.get("id", "UNKNOWN"))
            scripts.extend(emitter.get("scripts", []))
        for script in scripts:
            key = script.get("path", "") + "@" + script.get("exposed_version", "")
            if key not in index["graphs"]: failures.append("STAGE_GRAPH_NOT_EXPORTED:" + key)
            elif index['graphs'][key]['status'] not in ('EXPORTED', 'GENERATED_GPU_STAGE'):
                failures.append('SELECTED_STAGE_GRAPH_FAILED:' + key)
    for row in original['files'] + (supplement['files'] if supplement else []):
        name = PurePosixPath(row["path"])
        if name.suffix in (".uasset", ".umap"):
            package = "/Game/" + str(name.with_suffix(""))
            if index["packages"].get(package, {}).get("status") != "EXPORTED":
                failures.append("INPUT_PACKAGE_NOT_EXPORTED:" + package)
    load_findings = []
    for log in out.glob('UnrealEditor-Cmd*.log'):
        for line in log.read_text(errors="replace").splitlines():
            if re.search(r'(LogLinker|LogUObjectGlobals|LogNiagara|LogPython).*?(Error:|Failed to load|Can.t find|Could not find|Unable to load)', line, re.I):
                load_findings.append(line[:1200])
    if index.get("errors"): failures.append("NATIVE_EXPORT_REPORTED_ERRORS")
    if load_findings: failures.append("EDITOR_LOAD_FINDINGS_REQUIRE_REVIEW")
    # Registry reachability is broader than selected execution. Keep that distinction.
    root_completeness = []
    for root in actual.values():
        pending, visited, issues = [root['asset_path'].split('.')[0]], set(), []
        while pending:
            name = pending.pop()
            if name in visited: continue
            visited.add(name)
            row = index['packages'].get(name, {})
            if row.get('status') not in ('EXPORTED', 'NATIVE_MODULE'):
                issues.append(dict(package=name, status=row.get('status', 'NOT_VISITED')))
            pending.extend(index['dependency_edges'].get(name, []))
        root_completeness.append(dict(asset_path=root['asset_path'], source_sha256=root['source_sha256'],
            native_root_status=root['status'], registry_reachable_packages=len(visited),
            registry_dependency_issues=sorted(issues, key=lambda x:x['package']),
            selected_execution_semantics='NOT_ASSESSED_STAGE1'))
    result = dict(schema="SOLUM_UE_EDITOR_BATCH_LOCAL_VERIFICATION_V1", status="PASS" if not failures else "PARTIAL",
                  roots=len(actual), roots_exported=sum(r.get('status') == 'EXPORTED' for r in actual.values()),
                  emitters=sum(len(r.get('emitters', [])) for r in root_documents),
                  renderers=sum(len(e.get('renderers', [])) for r in root_documents for e in r.get('emitters', [])),
                  packages=len(index['packages']), graphs=len(index['graphs']),
                  failures=failures, native_errors=index.get('errors', []), editor_load_findings=load_findings,
                  engine_version=index.get('engine_version'),
                  source_engine_conversion=index.get('source_engine_conversion'),
                  supplemental_packages=len(supplement['files']) if supplement else 0,
                  per_root_coverage=root_completeness,
                  simulation_or_behavior_parity="NOT_TESTED_STAGE1_EXPORT_ONLY")
    save(out / "local_verification.json", result)
    emit(stage="export_verified", **{k:v for k,v in result.items() if k not in ('native_errors','editor_load_findings','failures','per_root_coverage')},
         failure_count=len(failures), load_findings=len(load_findings))
    if failures: raise RuntimeError("EXPORT_VERIFICATION_PARTIAL_SEE_local_verification.json")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare"); p.add_argument("--catalog", required=True); p.add_argument("--out", required=True)
    p = sub.add_parser("upload"); p.add_argument("--out", required=True); p.add_argument("--slug", required=True); p.add_argument("--resume", action="store_true")
    p = sub.add_parser("retrieve"); p.add_argument("--slug", required=True); p.add_argument("--out", required=True)
    p = sub.add_parser("verify-export"); p.add_argument("--out", required=True); p.add_argument("--input", required=True)
    p = sub.add_parser("prepare-maps"); p.add_argument("--catalog", required=True); p.add_argument("--out", required=True)
    args = parser.parse_args()
    try:
        if args.command == "prepare": prepare(args.catalog, args.out)
        elif args.command == "prepare-maps": prepare_maps(args.catalog, args.out)
        elif args.command == "upload": upload(args.out, args.slug, args.resume)
        elif args.command == "verify-export": verify_export(args.out, args.input)
        else: retrieve(args.slug, args.out)
    except Exception as error:
        emit(stage="failed", reason=str(error) if isinstance(error, (RuntimeError, ValueError)) else type(error).__name__)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
