"""Thin local Android authoring client. No host registry, arbitrary endpoint or execution."""
from __future__ import annotations

import io
import math
import re
import socket
import struct
import subprocess
import time

MAGIC = 0x534C4131
MAX_FRAME = 65536
ENDPOINT = '\0com.solum.engine.authoring.v1'


class WireError(ValueError):
    pass


def _text(value):
    if not isinstance(value, str):
        raise WireError('TEXT_REQUIRED')
    if len(value) > 4096:
        raise WireError('TEXT_LIMIT')
    raw = value.encode('utf-8', errors='strict')
    if len(raw) > 4096:
        raise WireError('TEXT_LIMIT')
    return struct.pack('>i', len(raw)) + raw


def request_bytes(arguments):
    revision = arguments['expected_revision']
    # Decimal strings preserve int64 through clients whose JSON numbers are doubles.
    if not isinstance(revision, str) or not re.fullmatch(r'0|[1-9][0-9]{0,18}', revision):
        raise WireError('EXPECTED_REVISION_DECIMAL_REQUIRED')
    revision = int(revision)
    if revision > 2**63 - 1:
        raise WireError('EXPECTED_REVISION_RANGE')
    values = arguments['arguments']
    if not isinstance(values, dict) or len(values) > 64:
        raise WireError('ARGUMENT_LIMIT')
    result = struct.pack('>iB', MAGIC, 2) + _text(arguments['request_id'])
    result += _text(arguments['operation']) + struct.pack('>qi', revision, len(values))
    for key, row in values.items():
        if not isinstance(row, dict) or set(row) != {'type', 'value'}:
            raise WireError('TYPED_VALUE_REQUIRED')
        kind, value = row['type'], row['value']
        result += _text(key) + _text(kind)
        if kind in ('STRING', 'ASSET_ID', 'ENTITY_ID'):
            result += _text(value)
        elif kind == 'BOOLEAN':
            if type(value) is not bool:
                raise WireError('BOOLEAN_REQUIRED')
            result += bytes([value])
        elif kind in ('FLOAT', 'FLOAT3'):
            floats = [value] if kind == 'FLOAT' else value
            if not isinstance(floats, list) or len(floats) != (1 if kind == 'FLOAT' else 3):
                raise WireError('FLOAT_SHAPE')
            for number in floats:
                if type(number) not in (float, int) or not math.isfinite(number):
                    raise WireError('FINITE_FLOAT_REQUIRED')
                result += struct.pack('>f', number)
        else:
            raise WireError('VALUE_TYPE_UNKNOWN')
    if len(result) > MAX_FRAME:
        raise WireError('FRAME_LIMIT')
    return result


class Reader:
    def __init__(self, payload):
        if len(payload) > MAX_FRAME:
            raise WireError('RESPONSE_LIMIT')
        self.stream = io.BytesIO(payload)

    def read(self, size):
        value = self.stream.read(size)
        if len(value) != size:
            raise WireError('RESPONSE_TRUNCATED')
        return value

    def unpack(self, fmt):
        return struct.unpack(fmt, self.read(struct.calcsize(fmt)))[0]

    def count(self, maximum=64):
        count = self.unpack('>i')
        if not 0 <= count <= maximum:
            raise WireError('RESPONSE_COUNT')
        return count

    def text(self):
        return self.read(self.count(4096)).decode('utf-8', errors='strict')

    def flag(self):
        value = self.unpack('>B')
        if value not in (0, 1):
            raise WireError('RESPONSE_BOOLEAN')
        return bool(value)

    def values(self):
        result = {}
        for _ in range(self.count()):
            key, kind = self.text(), self.text()
            if key in result:
                raise WireError('RESPONSE_DUPLICATE_KEY')
            if kind in ('STRING', 'ASSET_ID', 'ENTITY_ID'):
                value = self.text()
            elif kind == 'BOOLEAN':
                value = self.flag()
            elif kind in ('FLOAT', 'FLOAT3'):
                value = [self.unpack('>f') for _ in range(1 if kind == 'FLOAT' else 3)]
                if not all(math.isfinite(v) for v in value):
                    raise WireError('RESPONSE_NONFINITE')
                if kind == 'FLOAT':
                    value = value[0]
            else:
                raise WireError('RESPONSE_TYPE_UNKNOWN')
            result[key] = dict(type=kind, value=value)
        return result


def decode(payload):
    reader = Reader(payload)
    if reader.unpack('>i') != MAGIC:
        raise WireError('PROTOCOL_MISMATCH')
    kind = reader.unpack('>B')
    if kind == 0:
        result = dict(ok=False, diagnostic=reader.text())
    elif kind == 1:
        rows = []
        for _ in range(reader.count()):
            row = dict(operation=reader.text(), permission=reader.text(), mutating=reader.flag())
            arguments = {}
            for _ in range(reader.count()):
                key, value = reader.text(), reader.text()
                if key in arguments:
                    raise WireError('RESPONSE_DUPLICATE_KEY')
                arguments[key] = value
            row['arguments'] = arguments
            rows.append(row)
        result = dict(ok=True, operations=rows)
    elif kind == 2:
        result = dict(request_id=reader.text(), operation=reader.text(), ok=reader.flag(),
                      changed=reader.flag(), duplicate=reader.flag(), reason_code=reader.text(),
                      revision_before=str(reader.unpack('>q')), revision_after=str(reader.unpack('>q')),
                      entity_id=reader.text(), actual_values=reader.values(), diagnostic=reader.text())
    else:
        raise WireError('RESPONSE_KIND')
    if reader.stream.read(1):
        raise WireError('RESPONSE_TRAILING_BYTES')
    return result


def _engine_uid():
    result = subprocess.run(['/system/bin/cmd', 'package', 'list', 'packages', '-U',
                             'com.solum.engine'], capture_output=True, text=True, timeout=2)
    matches = re.findall(r'^package:com\.solum\.engine uid:(\d+)\s*$', result.stdout, re.M)
    if result.returncode or len(matches) != 1:
        raise WireError('ENGINE_UID_UNAVAILABLE')
    return int(matches[0])


def _receive(connection, size, deadline=None):
    output = bytearray()
    while len(output) < size:
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('channel_deadline')
            connection.settimeout(remaining)
        part = connection.recv(size - len(output))
        if not part:
            raise WireError('CHANNEL_CLOSED_STATE_UNKNOWN')
        output.extend(part)
    return bytes(output)


def exchange(payload):
    uid = _engine_uid()
    deadline = time.monotonic() + 5
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(5)
        connection.connect(ENDPOINT)
        _, peer_uid, _ = struct.unpack('3i', connection.getsockopt(
            socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize('3i')))
        if peer_uid != uid:
            raise WireError('ENGINE_PEER_UID_MISMATCH')
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('channel_deadline')
        connection.settimeout(remaining)
        connection.sendall(struct.pack('>i', len(payload)) + payload)
        size = struct.unpack('>i', _receive(connection, 4, deadline))[0]
        if not 5 <= size <= MAX_FRAME:
            raise WireError('RESPONSE_LIMIT')
        return decode(_receive(connection, size, deadline))


def call(tool, arguments):
    dry_run = arguments.get('dry_run', True)
    try:
        if tool in ('engine.api_index', 'engine.api_search'):
            try:
                try:
                    from .engine_api_index import catalogue
                except ImportError:
                    from engine_api_index import catalogue
                if tool == 'engine.api_search':
                    try:
                        from .engine_source_inventory import search
                    except ImportError:
                        from engine_source_inventory import search
                    result = search(arguments)
                else:
                    result = catalogue()
                return dict(ok=True, tool=tool, dry_run=dry_run, result=result, errors=[])
            except (OSError, ValueError) as error:
                reason = str(error)[:160] if isinstance(error, ValueError) else type(error).__name__
                return dict(ok=False, tool=tool, dry_run=dry_run, errors=[reason], result=dict(
                    OWNER='ENGINE_SOURCE_INVENTORY' if tool == 'engine.api_search' else 'ENGINE_API_INDEX',
                    REASON_CODE=reason, INPUT_STATE='source_navigation',
                    EXPECTED='existing_owner_symbols_and_checks', ACTUAL='index_stale_or_unavailable',
                    ACTION_TAKEN='NO_EXECUTION_NO_FABRICATED_CAPABILITIES'))
        payload = struct.pack('>iB', MAGIC, 1) if tool == 'engine.catalog' else request_bytes(arguments)
        if dry_run:
            return dict(ok=True, tool=tool, dry_run=True,
                        result=dict(executed=False, envelope_valid=True,
                                    owner_and_semantics_verified=False), errors=[])
        result = exchange(payload)
        if tool == 'engine.catalog' and result['ok'] and 'operations' not in result:
            raise WireError('RESPONSE_KIND_MISMATCH')
        if tool == 'engine.execute' and ('request_id' in result or result['ok']):
            if result.get('request_id') != arguments['request_id'] or result.get('operation') != arguments['operation']:
                raise WireError('RESPONSE_REQUEST_MISMATCH')
        return dict(ok=result['ok'], tool=tool, dry_run=False, result=result,
                    errors=[] if result['ok'] else ['OWNER_REJECTED_OR_UNAVAILABLE'])
    except (WireError, OSError, ValueError, TypeError, KeyError, OverflowError,
            struct.error, subprocess.TimeoutExpired) as error:
        reason = str(error) if isinstance(error, WireError) else type(error).__name__
        diagnostic = dict(OWNER='ENGINE_MCP_LOCAL_CHANNEL', REASON_CODE=reason,
            INPUT_STATE=tool, EXPECTED='TRUSTED_LIVE_APP_OWNER', ACTUAL='NO_VALID_OWNER_RECEIPT',
            ACTION_TAKEN='NO_AUTOMATIC_RETRY_STATE_UNKNOWN_REINSPECT')
        return dict(ok=False, tool=tool, dry_run=dry_run, result=diagnostic, errors=[reason])
