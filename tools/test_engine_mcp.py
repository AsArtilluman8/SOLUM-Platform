"""Bounded MCP/wire/socket checks; Android UID/Handler lifecycle proof remains unavailable."""
import os
import socket
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / 'mcp_server'))
import engine_tools as engine
import solum_mcp_server as server
import engine_api_index


class ApiIndexTests(unittest.TestCase):
    def test_offline_index_does_not_connect_or_execute(self):
        with patch.object(engine, 'exchange', side_effect=AssertionError('must_not_connect')):
            result = server.call_tool('engine.api_index', {})
        self.assertTrue(result['ok'], result)
        index = result['result']
        self.assertEqual(index['schema'], 'solum.engine.api-index/v1')
        self.assertEqual(index['coverage']['whole_engine'], 'NOT_INVENTORIED')
        self.assertEqual(len(index['functions']), len(engine_api_index.ENTRIES))
        self.assertTrue({'variants.create', 'variants.override', 'variants.reset', 'variants.list'} <=
                        {r['id'] for r in index['functions']})
        self.assertTrue({'gameplay.inspector_properties', 'gameplay.inspector_set',
                         'gameplay.inspector_reset'} <= {r['id'] for r in index['functions']})
        self.assertTrue({'gameplay.configure_instance', 'gameplay.begin_play_group'} <=
                        {r['id'] for r in index['functions']})
        self.assertTrue({'asset.read_small_payload', 'gameplay.asset_open'} <=
                        {r['id'] for r in index['functions']})
        self.assertTrue({'scene.document.inspect', 'scene.document.save',
                         'scene.document.reload'} <= {r['id'] for r in index['functions']})
        self.assertTrue({'gameplay.document_decode', 'gameplay.begin_play', 'gameplay.tick',
                         'project.manifest_decode'} <= {r['id'] for r in index['functions']})
        self.assertTrue(all(row['owner'] in index['source_sha256'] for row in index['functions']))

    def test_index_rejects_unsupported_arguments(self):
        self.assertFalse(server.call_tool('engine.api_index', {'endpoint': 'injected'})['ok'])

    def test_stale_index_not_reported_as_ready(self):
        with patch.object(engine_api_index, 'ENTRIES', (
                ('missing', 'tools/test_engine_mcp.py', 'no_such_engine_api_symbol',
                 'test', 'DIRECT', 'tools/test_engine_mcp.py'),)):
            result = server.call_tool('engine.api_index', {})
        self.assertFalse(result['ok'])
        self.assertEqual(result['result']['OWNER'], 'ENGINE_API_INDEX')
        self.assertIn('API_INDEX_SYMBOL_STALE', result['result']['REASON_CODE'])


def catalog_payload():
    return (struct.pack('>iBi', engine.MAGIC, 1, 1) + engine._text('asset.rename/v1')
            + engine._text('asset.edit') + b'\1' + struct.pack('>i', 1)
            + engine._text('displayName') + engine._text('STRING'))


class EngineMcpTests(unittest.TestCase):
    def arguments(self, **changes):
        result = dict(request_id='test-rename', operation='asset.rename/v1',
                      expected_revision='1', arguments={
                          'assetId': dict(type='ASSET_ID', value='asset:fixture'),
                          'displayName': dict(type='STRING', value='Новое имя')})
        result.update(changes)
        return result

    def test_discovery_preserves_existing_tools(self):
        names = {r['name'] for r in server.tool_list_payload()['tools']}
        self.assertTrue({'engine.catalog', 'engine.execute', 'vfx.open',
                         'solum_print_status'} <= names)

    def test_dry_run_never_connects(self):
        with patch.object(engine, 'exchange', side_effect=AssertionError('must_not_connect')):
            result = server.call_tool('engine.execute', self.arguments())
            self.assertTrue(result['ok'], result)
            self.assertFalse(result['result']['executed'])
            self.assertFalse(result['result']['owner_and_semantics_verified'])

    def test_no_endpoint_or_authority_from_client(self):
        for key in ('endpoint', 'permissions', 'principal', 'uid'):
            result = server.call_tool('engine.catalog', {key: 'injected'})
            self.assertFalse(result['ok'])

    def test_revision_int64_and_numeric_bool_rejected(self):
        for revision in (1, True, '-1', '01', str(2**63), '1.0'):
            self.assertFalse(server.call_tool('engine.execute',
                self.arguments(expected_revision=revision))['ok'])
        self.assertTrue(server.call_tool('engine.execute',
            self.arguments(expected_revision=str(2**63-1)))['ok'])

    def test_invalid_typed_values(self):
        for row in (dict(type='FLOAT', value=float('nan')),
                    dict(type='FLOAT', value=True), dict(type='FLOAT3', value=[1, 2]),
                    dict(type='BOOLEAN', value=1), dict(type='UNKNOWN', value=0),
                    dict(type='STRING', value='a'*4097)):
            result = server.call_tool('engine.execute', self.arguments(arguments={'key': row}))
            self.assertFalse(result['ok'], row)

    def test_frame_limit(self):
        args = {f'arg{i}': dict(type='STRING', value='x'*4096) for i in range(64)}
        self.assertFalse(server.call_tool('engine.execute', self.arguments(arguments=args))['ok'])

    def test_receive_deadline_prevents_unbounded_slow_peer(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            with self.assertRaises(TimeoutError):
                engine._receive(connection, 4, deadline=0)

    def test_response_decoder_and_every_truncation(self):
        payload = catalog_payload()
        decoded = engine.decode(payload)
        self.assertEqual(decoded['operations'][0]['arguments'], {'displayName': 'STRING'})
        for index in range(len(payload)):
            with self.assertRaises((ValueError, struct.error)):
                engine.decode(payload[:index])
        with self.assertRaises(ValueError):
            engine.decode(payload + b'\0')

    def test_fail_closed_no_retry(self):
        with patch.object(engine, 'exchange', side_effect=ConnectionRefusedError()) as exchange:
            result = server.call_tool('engine.catalog', {'dry_run': False})
            self.assertFalse(result['ok'])
            self.assertIn('NO_AUTOMATIC_RETRY', result['result']['ACTION_TAKEN'])
            self.assertEqual(exchange.call_count, 1)

    def test_reply_must_match_request(self):
        with patch.object(engine, 'exchange', return_value=dict(ok=True, request_id='wrong',
                                                               operation='asset.rename/v1')):
            result = server.call_tool('engine.execute', self.arguments(dry_run=False))
            self.assertFalse(result['ok'])
            self.assertIn('RESPONSE_REQUEST_MISMATCH', result['errors'])

    def socket_exchange(self, uid, reply):
        with tempfile.TemporaryDirectory(prefix='solum-engine-wire-') as folder:
            endpoint = str(Path(folder)/'socket')
            received = []
            errors = []
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                listener.bind(endpoint); listener.listen(1); listener.settimeout(2)
                def serve():
                    try:
                        with listener.accept()[0] as connection:
                            connection.settimeout(2)
                            prefix = connection.recv(4)
                            received.append(prefix)
                            if prefix:
                                size = struct.unpack('>i', prefix)[0]
                                engine._receive(connection, size)
                                connection.sendall(reply[:2]); connection.sendall(reply[2:])
                    except Exception as error:
                        errors.append(type(error).__name__)
                worker = threading.Thread(target=serve, daemon=True); worker.start()
                with patch.object(engine, 'ENDPOINT', endpoint), patch.object(engine, '_engine_uid', return_value=uid):
                    result = server.call_tool('engine.catalog', {'dry_run': False})
                worker.join(3)
                self.assertFalse(worker.is_alive())
                self.assertFalse(errors, errors)
            return result, received

    def test_real_local_socket_verified_uid_fragmented_reply(self):
        reply = catalog_payload()
        result, received = self.socket_exchange(os.getuid(), struct.pack('>i', len(reply)) + reply)
        self.assertTrue(result['ok'], result)
        self.assertTrue(received[0])

    def test_peer_uid_mismatch_sends_no_request(self):
        result, received = self.socket_exchange(os.getuid()+1, b'')
        self.assertFalse(result['ok'])
        self.assertIn('ENGINE_PEER_UID_MISMATCH', result['errors'])
        self.assertEqual(received, [b''])

    def test_large_reply_rejected_before_read(self):
        result, _ = self.socket_exchange(os.getuid(), struct.pack('>i', engine.MAX_FRAME+1))
        self.assertFalse(result['ok'])
        self.assertIn('RESPONSE_LIMIT', result['errors'])


if __name__ == '__main__':
    unittest.main()
