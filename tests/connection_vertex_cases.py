"""Vertex key file handling, rollout check and the price reload schedule."""
import json
import tempfile
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.connection_worker import Gateway, Worker, parse_vertex_key

SECRET = 'PRIVATE-MARKER'
KEY = {'type': 'service_account', 'project_id': 'my-project', 'private_key_id': 'abc',
       'private_key': SECRET, 'client_email': 'a@my-project.iam.gserviceaccount.com',
       'token_uri': 'https://oauth2.googleapis.com/token'}


class VertexKeyTests(unittest.TestCase):
    def test_only_known_fields_kept(self):
        self.assertNotIn('extra', parse_vertex_key(json.dumps({**KEY, 'extra': 'x'})))

    def test_rejections_never_quote_the_file(self):
        for value in [json.dumps({**KEY, 'type': 'external_account'}),
                      json.dumps({**KEY, 'token_uri': 'https://evil.example/token'}),
                      json.dumps({**KEY, 'universe_domain': 'evil.example'}),
                      json.dumps({**KEY, 'client_email': ''}),
                      json.dumps({**KEY, 'pad': 'x' * 17000}),
                      SECRET, None]:
            with self.subTest(value=str(value)[:60]):
                with self.assertRaises(ValueError) as caught:
                    parse_vertex_key(value)
                self.assertNotIn(SECRET, str(caught.exception))
                self.assertIsNone(caught.exception.__context__)

    def test_upload_keeps_previous_file_and_hides_private_key(self):
        with tempfile.TemporaryDirectory() as folder:
            worker = Worker.__new__(Worker)
            worker.state = Path(folder)
            worker.lock = nullcontext
            first = worker.import_vertex_key(json.dumps(KEY))
            second = worker.import_vertex_key(json.dumps(KEY))
            self.assertEqual(worker.vertex_keys(), {first['secret_ref'], second['secret_ref']})
            self.assertNotIn(SECRET, json.dumps(first))

    def rollout(self, mounted):
        route = b'model_list:\n- litellm_params:\n    vertex_credentials: /app/vertex-keys/KEY_MANAGED_A.json\n'
        with tempfile.TemporaryDirectory() as folder:
            worker = Worker.__new__(Worker)
            worker.state = Path(folder)
            (worker.state / 'vertex-keys').mkdir()
            (worker.state / 'vertex-keys' / 'KEY_MANAGED_A.json').write_bytes(b'stored')
            routes = worker.state / 'config.yaml'
            routes.write_bytes(route)
            worker.paths = {'routes': routes, 'environment': worker.state / 'managed.env'}
            worker.gateways = [SimpleNamespace(call=lambda path: ({}, {'data': []}))] * 2
            files = {'/app/config.yaml': route, '/app/vertex-keys/KEY_MANAGED_A.json': mounted}
            with patch.object(worker, 'compose', side_effect=lambda *a: files.get(a[-1], b'')):
                worker.rollout()

    def test_rollout_checks_the_mounted_key_file(self):
        self.rollout(b'stored')
        with self.assertRaisesRegex(RuntimeError, 'key file mismatch'):
            self.rollout(b'other')

    def test_price_reload_request(self):
        sent = []

        class Reply:
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, *a): return b'{}'

        def urlopen(request, **kwargs):
            sent.append((request.get_method(), request.full_url))
            return Reply()

        worker = Worker.__new__(Worker)
        worker.gateways = [Gateway('http://127.0.0.1:4001', 'sk-master')]
        with patch('urllib.request.urlopen', urlopen), \
                patch('urllib.request.OpenerDirector.open', lambda self, request, *a, **k: urlopen(request)):
            worker.schedule_price_reload()
        self.assertEqual(sent, [('POST', 'http://127.0.0.1:4001/schedule/model_cost_map_reload?hours=24')])


if __name__ == '__main__':
    unittest.main()
