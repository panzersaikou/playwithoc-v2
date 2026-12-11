import contextlib
import io
import json
import os
import ssl
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

from scripts import configure_api, diagnose_deepseek
from storygraph.llm import Model, ModelUnavailable
from test_setup import client_module


CONFIG = {'LLM_PROVIDER': 'deepseek', 'DEEPSEEK_API_KEY': 'local-private-test',
          'DEEPSEEK_MODEL': 'deepseek-v4-pro', 'DEEPSEEK_RESPONSE_FORMAT': '1',
          'LLM_RETRIES': '1', 'LLM_RETRY_DELAY': '0'}


def eof():
    return ssl.SSLEOFError(8, 'UNEXPECTED_EOF_WHILE_READING')


class TransportTests(unittest.TestCase):
    def test_tls_failure_has_one_retry_budget_and_never_falls_back_to_plain_json(self):
        for error in (eof(), urllib.error.URLError(eof()), TimeoutError('timed out')):
            with self.subTest(error=type(error).__name__), patch.dict(os.environ, CONFIG, clear=True), patch('urllib.request.urlopen', side_effect=error) as requests:
                client = client_module()
                with self.assertRaises(client.ModelConnectionError) as caught:
                    client.call_single_json('JSON only', 'Test')
                self.assertEqual(requests.call_count, 2)
                for call in requests.call_args_list:
                    self.assertEqual(json.loads(call.args[0].data)['response_format'], {'type': 'json_object'})
                self.assertNotIn('JSON generation failed', str(caught.exception))
                self.assertNotIn(CONFIG['DEEPSEEK_API_KEY'], str(caught.exception))

    def test_interrupted_response_can_recover_on_a_new_request(self):
        broken = MagicMock()
        broken.__enter__.return_value.read.side_effect = eof()
        success = MagicMock()
        success.__enter__.return_value.read.return_value = json.dumps({'choices': [{'message': {'content': '{"ok":true}'}}]}).encode()
        with patch.dict(os.environ, CONFIG, clear=True), patch('urllib.request.urlopen', side_effect=[broken, success]) as requests:
            self.assertEqual(client_module().call_single_json('JSON only', 'Test'), {'ok': True})
            self.assertEqual(requests.call_count, 2)

    def test_certificate_failure_is_not_retried_and_omits_raw_proxy_details(self):
        error = urllib.error.URLError(ssl.SSLCertVerificationError(1, 'certificate_verify_failed private-proxy-token'))
        with patch.dict(os.environ, CONFIG, clear=True), patch('urllib.request.urlopen', side_effect=error) as requests:
            client = client_module()
            with self.assertRaises(client.ModelConnectionError) as caught:
                client.call_single_json('JSON only', 'Test')
            self.assertEqual(requests.call_count, 1)
            self.assertIn('certificate', str(caught.exception))
            self.assertNotIn('private-proxy-token', str(caught.exception))
            self.assertIn('证书', configure_api.safe_error(caught.exception))

    def test_graph_preserves_safe_transport_diagnosis(self):
        with patch.dict(os.environ, CONFIG, clear=True), patch('urllib.request.urlopen', side_effect=urllib.error.URLError(eof())) as requests:
            with self.assertRaises(ModelUnavailable) as caught:
                Model().call('JSON only', {'action': 'test'})
            self.assertIn('SSL EOF', str(caught.exception))
            self.assertIn('No graph candidate was saved', str(caught.exception))
            self.assertEqual(requests.call_count, 2)
            self.assertIn('diagnose_deepseek.py', configure_api.safe_error(caught.exception))

    def test_probe_401_is_expected_without_sending_key_and_hides_proxy_urls(self):
        opener = MagicMock(side_effect=urllib.error.HTTPError(diagnose_deepseek.URL, 401, 'Unauthorized', {}, io.BytesIO(b'body')))
        with patch.dict(os.environ, CONFIG, clear=True):
            self.assertEqual(diagnose_deepseek.probe(opener), 'HTTP 401')
        request = opener.call_args.args[0]
        self.assertEqual(request.get_method(), 'GET')
        self.assertIsNone(request.data)
        self.assertIsNone(request.get_header('Authorization'))
        opener.side_effect = urllib.error.URLError('http://user:private-proxy-token@localhost')
        self.assertNotIn('private-proxy-token', diagnose_deepseek.probe(opener))

    def test_diagnostic_compares_proxy_paths_without_changing_environment(self):
        direct = MagicMock()
        with patch.dict(os.environ, CONFIG, clear=True), patch('urllib.request.getproxies', return_value={'https': 'http://private-proxy-token@localhost'}), patch('urllib.request.build_opener', return_value=direct) as build, patch.object(diagnose_deepseek, 'probe', side_effect=['SSL EOF', 'HTTP 401']) as probe, contextlib.redirect_stdout(io.StringIO()) as out:
            before = dict(os.environ)
            self.assertEqual(diagnose_deepseek.main(), 0)
            self.assertEqual(dict(os.environ), before)
            self.assertEqual(build.call_args.args[0].proxies, {})
            self.assertIs(probe.call_args_list[1].args[0], direct.open)
            self.assertIn('no_proxy=api.deepseek.com', out.getvalue())
            self.assertNotIn('private-proxy-token', out.getvalue())
            self.assertNotIn(CONFIG['DEEPSEEK_API_KEY'], out.getvalue())


if __name__ == '__main__':
    unittest.main()
