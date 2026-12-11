#!/usr/bin/env python3
"""Explicit, bounded Android Qt archive installation; never executes installer scripts/builds."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / '_work/toolchains/qt_android_6.11.1'
TARGET = BASE / 'kit'
RECEIPT = BASE / 'receipt.json'
URL = 'https://download.qt.io/online/qtsdkrepository/all_os/android/qt6_6111/qt6_6111_arm64_v8a/'
CAP = 512 * 1024 * 1024
RESERVE = 1024 * 1024 * 1024


def fetch(url, cap):
    with urllib.request.urlopen(url, timeout=30) as response:
        if not response.url.startswith('https://'):
            raise ValueError('KIT_INSECURE_REDIRECT')
        value = response.read(cap + 1)
        if len(value) > cap:
            raise ValueError('KIT_DOWNLOAD_BUDGET')
        return value


def main():
    BASE.mkdir(parents=True, exist_ok=True)
    if TARGET.exists():
        raise ValueError('KIT_TARGET_EXISTS_NO_OVERWRITE')
    raw = fetch(URL + 'Updates.xml', 1024 * 1024)
    if b'<!DOCTYPE' in raw or b'<!ENTITY' in raw:
        raise ValueError('KIT_XML_DTD_REJECTED')
    metadata = ET.fromstring(raw)
    names = ['qt.qt6.6111.android_arm64_v8a',
             'qt.qt6.6111.addons.qtshadertools.android_arm64_v8a']
    packages = [p for p in metadata.findall('PackageUpdate') if p.findtext('Name') in names]
    if len(packages) != 2:
        raise ValueError('KIT_PACKAGE_SET')
    bound = sum(int(p.find('UpdateFile').attrib['UncompressedSize']) for p in packages)
    compressed = sum(int(p.find('UpdateFile').attrib['CompressedSize']) for p in packages)
    if bound > CAP or shutil.disk_usage(BASE).free < bound + compressed + RESERVE:
        raise ValueError('KIT_DISK_BUDGET_KEEP_1_GIB_FREE')
    record = dict(owner='QT_ANDROID_KIT_INSTALL', status='STARTED_NOT_READY',
        version='6.11.1', abi='arm64-v8a', metadata_url=URL + 'Updates.xml',
        metadata_sha256=hashlib.sha256(raw).hexdigest(),
        upper_uncompressed_bytes=bound, upper_download_bytes=compressed,
        reserve_bytes=RESERVE, archives=[], native_build=False, apk_build=False,
        integration='UNAVAILABLE_NOT_BUILT', installer_scripts_executed=False)
    RECEIPT.write_text(json.dumps(record, indent=2) + '\n')
    total = 0
    try:
        with tempfile.TemporaryDirectory(prefix='install-', dir=BASE) as temporary:
            work = Path(temporary)
            stage = work / 'stage'
            stage.mkdir()
            for package in packages:
                for archive in package.findtext('DownloadableArchives').split(','):
                    archive = archive.strip()
                    if archive.split('-')[0] not in {'qtbase', 'qtdeclarative', 'qtsvg', 'qtshadertools'}:
                        continue  # No Qt Creator, examples, docs, tools, debug symbols, other ABIs.
                    remote = URL + package.findtext('Name') + '/' + package.findtext('Version') + archive
                    expected = fetch(remote + '.sha1', 256).decode().strip().split()[0]
                    if not re.fullmatch('[0-9a-fA-F]{40}', expected):
                        raise ValueError('KIT_CHECKSUM_FORMAT')
                    path = work / archive
                    sha1, sha256, size = hashlib.sha1(), hashlib.sha256(), 0
                    with urllib.request.urlopen(remote, timeout=30) as response, path.open('xb') as output:
                        if not response.url.startswith('https://'):
                            raise ValueError('KIT_INSECURE_REDIRECT')
                        while block := response.read(256 * 1024):
                            size += len(block)
                            if size > compressed or shutil.disk_usage(BASE).free < RESERVE:
                                raise ValueError('KIT_DOWNLOAD_DISK_BUDGET')
                            sha1.update(block); sha256.update(block); output.write(block)
                    if sha1.hexdigest() != expected.lower():
                        raise ValueError('KIT_CHECKSUM_MISMATCH')
                    listing = subprocess.check_output(['7z', 'l', '-slt', str(path)], text=True, timeout=30)
                    members = listing.split('----------\n', 1)[1].split('\n\n')
                    unpacked = 0
                    for member in members:
                        values = dict(line.split(' = ', 1) for line in member.splitlines() if ' = ' in line)
                        if 'Path' not in values:
                            continue
                        p = PurePosixPath(values['Path'])
                        if p.is_absolute() or '..' in p.parts or '\\' in str(p) or not p.parts:
                            raise ValueError('KIT_ARCHIVE_PATH_UNSAFE')
                        if any(k in values for k in ('Symbolic Link', 'Hard Link')):
                            raise ValueError('KIT_ARCHIVE_LINK_UNASSESSED')
                        unpacked += int(values.get('Size', 0))
                    total += unpacked
                    if total > bound or total > CAP or shutil.disk_usage(BASE).free < unpacked + RESERVE:
                        raise ValueError('KIT_EXTRACT_DISK_BUDGET')
                    subprocess.run(['7z', 'x', '-y', '-o' + str(stage), str(path)],
                                   check=True, stdout=subprocess.DEVNULL, timeout=90)
                    record['archives'].append(dict(url=remote, download_bytes=size,
                        uncompressed_bytes=unpacked, sha1=expected, sha256=sha256.hexdigest()))
                    path.unlink()  # Exact freshly downloaded file, not an existing user cache.
                    RECEIPT.write_text(json.dumps(record, indent=2) + '\n')
                    print(archive.split('-')[0] + ': verified/extracted', flush=True)
            for required in ('lib/libQt6Core_arm64-v8a.so', 'lib/libQt6Quick_arm64-v8a.so',
                             'plugins/platforms/libplugins_platforms_qtforandroid_arm64-v8a.so'):
                if not (stage / required).is_file():
                    raise ValueError('KIT_REQUIRED_RUNTIME_MEMBER_MISSING:' + required)
            os.replace(stage, TARGET)
        record.update(status='INSTALLED_NOT_INTEGRATED', installed_logical_bytes=total,
                      free_bytes_after=shutil.disk_usage(BASE).free)
    except Exception as error:
        record.update(status='FAIL', reason=str(error)[:300], action='KEEP_EXISTING_QT_APP_UNCHANGED')
        raise
    finally:
        RECEIPT.write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps({k: record[k] for k in ('status', 'installed_logical_bytes', 'free_bytes_after')}))


if __name__ == '__main__':
    main()
