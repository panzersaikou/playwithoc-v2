import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend_new'))
from scripts import configure_api
from storygraph.llm import Model


def client_module():
    spec = importlib.util.spec_from_file_location('test_configured_client', ROOT / 'backend_new/gpt_client/llm_client.py')
    client = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(client)
    return client


class ApiSetupTests(unittest.TestCase):
    def test_deepseek_pro_preset_only_prompts_for_key_and_keeps_existing_story(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {}, clear=True):
            root = Path(temp)
            target = root / 'backend_new/.env'
            target.parent.mkdir()
            target.write_text('LLM_PROVIDER=aigc\nDEEPSEEK_API_KEY=saved-local-test\nDEEPSEEK_MODEL=old-model\nDEEPSEEK_API_URL=https://example.com/wrong\nSTORY_WORKSPACE_ROOT=/existing/story\n')
            with patch.object(configure_api, 'ROOT', root), patch('builtins.input', side_effect=AssertionError('Unexpected URL/model prompt')), patch('getpass.getpass', return_value=''), contextlib.redirect_stdout(io.StringIO()) as out:
                configure_api.configure(deepseek_pro=True)
            values = configure_api.values_from(target)
            self.assertEqual(values['DEEPSEEK_API_KEY'], 'saved-local-test')
            self.assertEqual(values['DEEPSEEK_MODEL'], 'deepseek-v4-pro')
            self.assertEqual(values['DEEPSEEK_API_URL'], 'https://api.deepseek.com/chat/completions')
            self.assertEqual(values['DEEPSEEK_BASE_URL'], 'https://api.deepseek.com')
            self.assertEqual(values['LLM_PROVIDER'], 'deepseek')
            self.assertEqual(values['DEEPSEEK_THINKING'], 'disabled')
            self.assertEqual(values['DEEPSEEK_RESPONSE_FORMAT'], '1')
            self.assertEqual(values['LLM_TIMEOUT'], '180')
            self.assertEqual(values['STORY_WORKSPACE_ROOT'], '/existing/story')
            self.assertNotIn('saved-local-test', out.getvalue())

    def test_deepseek_pro_requests_explicit_mode_in_story_and_graph(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({'choices': [{'message': {'content': '{"ok":true}'}}]}).encode()
        config = {'LLM_PROVIDER': 'deepseek', 'DEEPSEEK_API_KEY': 'local-test', 'DEEPSEEK_MODEL': 'deepseek-v4-pro',
                  'DEEPSEEK_THINKING': 'disabled', 'DEEPSEEK_REASONING_EFFORT': 'high',
                  'DEEPSEEK_RESPONSE_FORMAT': '1', 'LLM_TIMEOUT': '180'}
        with patch.dict(os.environ, config, clear=True), patch('urllib.request.urlopen', return_value=response) as requests:
            client = client_module()
            self.assertEqual(client.call_single_json('Return JSON', 'Test'), {'ok': True})
            self.assertEqual(Model().call('Return JSON', {'action': 'test'}), {'ok': True})
            self.assertEqual(requests.call_count, 2)
            for call in requests.call_args_list:
                self.assertEqual(call.args[0].full_url, 'https://api.deepseek.com/chat/completions')
                body = json.loads(call.args[0].data)
                self.assertEqual(body['model'], 'deepseek-v4-pro')
                self.assertEqual(body['thinking'], {'type': 'disabled'})
                self.assertNotIn('reasoning_effort', body)
                self.assertEqual(body['response_format'], {'type': 'json_object'})
                self.assertEqual(call.kwargs['timeout'], 180)
            os.environ.update(DEEPSEEK_THINKING='enabled', DEEPSEEK_REASONING_EFFORT='low')
            client.call_single_text('System', 'Test')
            body = json.loads(requests.call_args.args[0].data)
            self.assertEqual(body['thinking'], {'type': 'enabled'})
            self.assertEqual(body['reasoning_effort'], 'low')

    def test_explicit_provider_unifies_graph_and_story_even_with_old_generic_settings(self):
        with patch.dict(os.environ, {'LLM_PROVIDER': 'deepseek', 'DEEPSEEK_API_KEY': 'local-test',
                                    'DEEPSEEK_MODEL': 'selected-model', 'LLM_API_KEY': 'old-test',
                                    'LLM_MODEL': 'old-model'}, clear=True):
            model = Model()
            self.assertEqual(model.model, 'selected-model')
            self.assertEqual(model.key, 'local-test')
            self.assertEqual(client_module().describe_llm_config()['provider'], 'deepseek')

    def test_compatible_api_is_used_for_text_json_repair_and_conversation(self):
        with patch.dict(os.environ, {'LLM_PROVIDER': 'compatible', 'LLM_API_KEY': 'local-test',
                                    'LLM_MODEL': 'chosen-model', 'LLM_BASE_URL': 'https://example.com/v1'}, clear=True):
            client = client_module()
            with patch('openai.OpenAI') as constructor:
                client.get_client()
                self.assertEqual(constructor.call_args.kwargs['base_url'], 'https://example.com/v1')
                self.assertEqual(constructor.call_args.kwargs['api_key'], 'local-test')
            sdk = MagicMock()
            sdk.chat.completions.create.return_value.choices[0].message.content = '{"ok":true}'
            with patch.object(client, 'get_client', return_value=sdk):
                client.call_single_text('system', 'text')
                self.assertEqual(client.call_single_json('system', 'json'), {'ok': True})
                client._repair_json_with_model('{bad}', 100)
                _, messages = client.init_multi_round('system', 'first')
                client.continue_multi_round(messages, 'second')
            self.assertEqual(sdk.chat.completions.create.call_count, 5)
            for call in sdk.chat.completions.create.call_args_list:
                self.assertEqual(call.kwargs['model'], 'chosen-model')
            self.assertEqual(Model().model, 'chosen-model')

    def test_local_config_import_keeps_story_and_database_and_hides_key(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / 'backend_new/.env'
            target.parent.mkdir()
            target.write_text('STORY_WORKSPACE_ROOT=/existing/stories\nNEO4J_PASSWORD=existing-database\n')
            original = root / 'original.env'
            original.write_text('LLM_PROVIDER=aigc\nAIGC_API_KEY=local-private-test\nAIGC_MODEL=chosen-model\nSTORY_WORKSPACE_ROOT=/old/server\n')
            out = io.StringIO()
            with patch.object(configure_api, 'ROOT', root), patch('builtins.input', side_effect=[str(original), '1', '', '']), patch('getpass.getpass', return_value=''), contextlib.redirect_stdout(out):
                configure_api.configure()
            values = configure_api.values_from(target)
            self.assertEqual(values['STORY_WORKSPACE_ROOT'], '/existing/stories')
            self.assertEqual(values['NEO4J_PASSWORD'], 'existing-database')
            self.assertEqual(values['AIGC_API_KEY'], 'local-private-test')
            self.assertEqual(values['STORY_ALLOW_FALLBACK'], '0')
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertNotIn('local-private-test', out.getvalue())

    def test_connection_check_exercises_both_clients_without_story_payload(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({'choices': [{'message': {'content': '{"ok":true}'}}]}).encode()
        with patch.dict(os.environ, {'LLM_PROVIDER': 'aigc', 'AIGC_API_KEY': 'local-private-test',
                                    'AIGC_MODEL': 'chosen-model'}, clear=True), patch('urllib.request.urlopen', return_value=response) as requests, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertTrue(configure_api.check_connection())
            self.assertEqual(requests.call_count, 2)
            for call in requests.call_args_list:
                body = json.loads(call.args[0].data)
                self.assertEqual(body['model'], 'chosen-model')
                self.assertIn('Connection test' if call == requests.call_args_list[0] else 'connection_test', str(body))
            self.assertNotIn('local-private-test', out.getvalue())
        self.assertNotIn('private-token', configure_api.safe_error(RuntimeError('HTTP 401 private-token')))

    def test_homepage_frontend_assets_status_and_missing_routes(self):
        from flask import Flask
        from storygraph.legacy import LegacyBridge
        from storygraph.legacy_server import mount_graph
        from storygraph.service import Service
        from storygraph.store import Store
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {'LLM_PROVIDER': 'deepseek',
                'DEEPSEEK_API_KEY': 'local-private-test', 'DEEPSEEK_MODEL': 'chosen-model'}, clear=True):
            root = Path(temp)
            front = root / 'dist'
            store = Store(root / 'test.db')
            app = mount_graph(Flask('setup_routes'), Service(store, Model()), LegacyBridge(root / 'sagas', store))
            client = app.test_client()
            with patch('storygraph.legacy_server.FRONTEND', front):
                with client.get('/') as response:
                    self.assertEqual(response.status_code, 200)
                    self.assertIn('configure_api.py', response.get_data(as_text=True))
                with client.get('/favicon.ico') as response:
                    self.assertEqual(response.status_code, 200)
                with client.get('/playwithoc-live') as response:
                    self.assertEqual(response.status_code, 503)
                self.assertFalse(client.get('/api/setup/status').get_json()['frontend_ready'])
                (front / 'js').mkdir(parents=True)
                (front / 'index.html').write_text('<html>story frontend</html>')
                (front / 'js/app.js').write_text('window.storyLoaded = true;')
                with client.get('/playwithoc-live') as response:
                    self.assertEqual(response.status_code, 200)
                with client.get('/js/app.js') as response:
                    self.assertEqual(response.status_code, 200)
                self.assertEqual(client.get('/js/../../backend_new/.env').status_code, 404)
                self.assertEqual(client.get('/api/does-not-exist').status_code, 404)
                status = client.get('/api/setup/status')
                self.assertTrue(status.get_json()['story']['configured'])
                self.assertTrue(status.get_json()['frontend_ready'])
                self.assertNotIn('local-private-test', status.get_data(as_text=True))


if __name__ == '__main__':
    unittest.main()
