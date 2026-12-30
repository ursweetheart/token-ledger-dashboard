"""Gateway startup may take a minute while Prisma prepares the database."""
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from backend.connection_config import route_id
from backend.connection_worker import Worker


class RolloutStartupTests(unittest.TestCase):
    def rollout(self, ready_after):
        elapsed = [0]
        started = {}
        deployed = []
        content = b'model_list: []\n'

        def sleep(seconds):
            elapsed[0] += seconds

        def compose(*args):
            if args[0] == 'up':
                service = args[-1]
                started[service] = elapsed[0]
                deployed.append(service)
                return b''
            return content if args[-1] == '/app/config.yaml' else b''

        def call(service, path):
            if path == '/health/liveliness' and elapsed[0] - started[service] < ready_after:
                raise RuntimeError('Gateway unavailable or invalid response')
            return {}, {'data': []}

        with tempfile.TemporaryDirectory() as folder:
            routes = Path(folder) / 'config.yaml'
            routes.write_bytes(content)
            worker = Worker.__new__(Worker)
            worker.paths = {'routes': routes, 'environment': Path(folder) / 'managed.env'}
            worker.gateways = [SimpleNamespace(call=lambda path, service=service: call(service, path))
                               for service in ('litellm-1', 'litellm-2')]
            with patch.object(worker, 'compose', side_effect=compose), \
                    patch('backend.connection_worker.time.sleep', side_effect=sleep):
                worker.rollout()
        return deployed, elapsed[0]

    def test_rollout_waits_for_slow_startup_on_both_instances(self):
        deployed, elapsed = self.rollout(60)
        self.assertEqual(deployed, ['litellm-1', 'litellm-2'])
        self.assertGreaterEqual(elapsed, 120)

    def test_rollout_stops_when_gateway_never_becomes_ready(self):
        with self.assertRaisesRegex(RuntimeError, 'litellm-1 did not become healthy'):
            self.rollout(float('inf'))


class VertexKeyRolloutTests(unittest.TestCase):
    PREVIOUS = b'model_list: []\n'
    CANDIDATE = (b"model_list:\n- model_name: m\n  litellm_params:\n"
                 b"    vertex_credentials: /app/vertex-keys/KEY_MANAGED_AB.json\n")

    def make_worker(self, folder, mounted_key):
        root = Path(folder)
        worker = Worker.__new__(Worker)
        worker.state = root
        worker.paths = {name: root / name for name in ('routes', 'override', 'environment')}
        worker.paths['routes'].write_bytes(self.PREVIOUS)
        (root / 'vertex-keys').mkdir()
        (root / 'vertex-keys' / 'KEY_MANAGED_AB.json').write_bytes(b'{"stored": 1}')
        worker.gateways = [SimpleNamespace(call=lambda path: ({}, {'data': []}))] * 2

        def compose(*args):
            if args[-1] == '/app/config.yaml':
                return worker.paths['routes'].read_bytes()
            return mounted_key if args[-1].startswith('/app/vertex-keys/') else b''

        worker.compose = compose
        worker.secrets = lambda: {}
        worker.files = lambda: {}
        worker.baseline = lambda: {'files': {}}
        return worker

    def test_wrong_mounted_key_fails_and_restore_brings_the_previous_files_back(self):
        operation = '00000000-0000-0000-0000-000000000001'
        with tempfile.TemporaryDirectory() as folder:
            worker = self.make_worker(folder, b'{"other": 2}')
            worker.snapshot(operation)
            worker.paths['routes'].write_bytes(self.CANDIDATE)
            worker.paths['override'].write_bytes(b'volumes: [vertex-keys]\n')
            with self.assertRaisesRegex(RuntimeError, 'Vertex key file mismatch'):
                worker.rollout()
            worker.restore(operation)
            self.assertEqual(worker.paths['routes'].read_bytes(), self.PREVIOUS)
            self.assertFalse(worker.paths['override'].exists(), 'the key mount must be gone')

    def test_matching_mounted_key_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            worker = self.make_worker(folder, b'{"stored": 1}')
            worker.paths['routes'].write_bytes(self.CANDIDATE)
            worker.rollout()


class TwoCredentialTests(unittest.TestCase):
    PROFILE = {'code': 'two-routes', 'user_mode': 'single', 'secret_ref': 'KEY_MANAGED_AAAA', 'models': [
        {'alias': 'studio', 'upstream': 'gemini/m'},
        {'alias': 'vertex', 'upstream': 'vertex_ai/m', 'auth_type': 'vertex_sa', 'secret_ref': 'VSA_BBBB',
         'vertex_project': 'demo', 'vertex_location': 'global'}]}

    def make_worker(self):
        worker = Worker.__new__(Worker)
        worker.store = MagicMock()
        return worker

    def test_verification_fails_and_names_the_second_credential_when_it_is_rejected(self):
        worker = self.make_worker()
        worker.store.operation.return_value = {'kind': 'verify', 'status': 'queued', 'code': 'two-routes'}
        worker.store.profile.return_value = {'applied': self.PROFILE}
        called = []

        def call(path, data, key=None):
            called.append(data['model'])
            raise RuntimeError('Gateway HTTP 401')

        worker.gateways = [SimpleNamespace(master='sk-master', call=call)]
        worker._verify('op', 'sk-agent')
        status, stage, result = worker.store.stage.call_args.args[1:4]
        self.assertEqual((status, stage, called), ('failed', 'request', ['vertex']))
        self.assertEqual(result['reason'], 'Model vertex: Gateway HTTP 401')

    def test_preview_refuses_a_missing_key_file_of_one_entry(self):
        worker = self.make_worker()
        worker.store.profile.return_value = {'revision': 1, 'draft': self.PROFILE}
        worker.baseline = lambda: {'files': {}, 'registry': {}, 'ownership': {}}
        worker.files = lambda: {}
        worker.db_state = lambda cn: {}
        routes = MagicMock()
        routes.read_text.return_value = 'model_list: []'
        worker.paths = {'routes': routes}
        worker.catalog = lambda: {'providers': ['gemini', 'vertex_ai'],
                                  'models': {'gemini': ['gemini/m'], 'vertex_ai': ['vertex_ai/m']}}
        worker.secrets = lambda: {'KEY_MANAGED_AAAA': 'x'}
        worker.vertex_keys = lambda: {}
        with self.assertRaisesRegex(ValueError, 'service account file'):
            worker.preview('two-routes', 1, cn=object())


class AddedRouteWorkerTests(unittest.TestCase):
    PROFILE = {'code': 'dms-feedback', 'mode': 'add_routes', 'models': [
        {'alias': 'dms-vertex', 'upstream': 'vertex_ai/m', 'auth_type': 'vertex_sa', 'secret_ref': 'VSA_BBBB'},
        {'alias': 'dms-studio', 'upstream': 'gemini/m', 'secret_ref': 'KEY_MANAGED_AAAA'}]}

    def make_worker(self, key=None, call=None):
        worker = Worker.__new__(Worker)
        worker.store = MagicMock()
        worker.store.profile.return_value = {'applied': self.PROFILE}
        worker.store.operation.return_value = {'id': 'op', 'kind': 'verify', 'status': 'queued', 'code': 'dms-feedback'}
        worker.lock = MagicMock()
        state = dict(key or {})

        def update(path, data, **_):
            state.update(models=data['models'])
            return {}, {}

        worker.gateways = [SimpleNamespace(master='sk-master', key=lambda alias: dict(state), call=call or update)]
        return worker

    def test_verification_needs_every_added_route_to_answer_on_its_own_route(self):
        def call(path, data, key=None):
            alias = data['model']
            return {'x-litellm-model-id': route_id('dms-feedback', alias if alias == 'dms-vertex' else 'other')}, {}
        worker = self.make_worker(call=call)
        worker._verify('op', 'sk-agent')
        status, _, result = worker.store.stage.call_args.args[1:4]
        self.assertEqual(status, 'failed')
        self.assertEqual(result['reason'], 'Model dms-studio: did not reach its own route')

    def test_a_name_is_added_to_a_limited_key_and_nothing_else_changes(self):
        worker = self.make_worker(key={'models': ['gemini/*'], 'metadata': {'tags': ['dms-feedback'], 'x': 1}})
        result = worker.add_key_model('dms-feedback', 'dms', 'dms-vertex')
        self.assertEqual(result['models'], ['gemini/*', 'dms-vertex'])

    def test_a_key_of_another_agent_or_an_unapplied_name_is_refused(self):
        worker = self.make_worker(key={'models': ['a'], 'metadata': {'tags': ['crm']}})
        for name in ('dms-vertex', 'never-applied'):
            with self.assertRaises(ValueError):
                worker.add_key_model('dms-feedback', 'crm', name)

    def test_listing_shows_routes_and_keys_without_credentials(self):
        worker = self.make_worker()
        worker.baseline = lambda: {'ownership': ['connection-x']}
        routes = MagicMock()
        routes.read_text.return_value = """model_list:
- {model_name: gemini/*, litellm_params: {model: gemini/*, api_key: SECRET, tags: [dms-feedback]}}
- {model_name: v, litellm_params: {model: vertex_ai/m, tags: [dms-feedback]}, model_info: {id: connection-x}}
- {model_name: c, litellm_params: {model: gemini/c, tags: [crm]}}
"""
        worker.paths = {'routes': routes}
        worker.quota_list = lambda: {'keys': [
            {'key_alias': 'dms', 'models': ['gemini/*'], 'token': 'HASH', 'metadata': {'tags': ['dms-feedback']}},
            {'key_alias': 'old', 'metadata': {'tags': ['dms-feedback']}, 'expires': '2020-01-01T00:00:00Z'}]}
        result = worker.agent('dms-feedback')
        self.assertEqual([(r['name'], r['path'], r['added']) for r in result['routes']],
                         [('gemini/*', 'ai_studio', False), ('v', 'vertex', True)])
        self.assertEqual(result['keys'], [{'key_alias': 'dms', 'models': ['gemini/*']}])
        self.assertNotIn('SECRET', repr(result))


class ComposeFilesTests(unittest.TestCase):
    def test_recreating_the_gateway_keeps_the_ports_from_runtime_yaml(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            (state / 'runtime.yaml').write_text('services: {}')
            worker = Worker.__new__(Worker)
            worker.root = worker.state = state
            worker.paths = {'override': state / 'compose.connections.yaml'}  # absent, as after a restore
            with patch('backend.connection_worker.subprocess.run',
                       return_value=SimpleNamespace(returncode=0, stdout=b'')) as run:
                worker.compose('up')
            self.assertIn(str(state / 'runtime.yaml'), run.call_args.args[0])
            self.assertNotIn(str(worker.paths['override']), run.call_args.args[0])


if __name__ == '__main__':
    unittest.main()
