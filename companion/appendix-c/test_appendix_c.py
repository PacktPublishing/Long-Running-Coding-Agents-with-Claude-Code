"""Offline regression tests; injected HTTP responses are explicitly synthetic."""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
import urllib.error
from email.message import Message

ROOT = Path(os.environ['APPENDIX_C_CHECKOUT'])
TEST_ROOT = Path(os.environ['APPENDIX_C_TEST_OUTPUT'])
TEST_ROOT.mkdir(exist_ok=True)


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'companion/appendix-c' / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


versions = load('check_versions')
sources = load('check_sources')


class Reply(io.BytesIO):
    def __init__(self, body=b'contract', code=200, url='https://example.org/final', content_type='text/plain'):
        super().__init__(body)
        self.code = code
        self.url = url
        self.headers = Message()
        self.headers['Content-Type'] = content_type

    def geturl(self):
        return self.url


class Opener:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, []

    def open(self, request, timeout):
        self.calls.append((request, timeout))
        if self.error:
            raise self.error
        return self.reply


class ProbeTests(unittest.TestCase):
    def destination(self):
        return TEST_ROOT / self._testMethodName

    def test_real_sdk_and_companion(self):
        report = versions.collect(ROOT)
        self.assertTrue(report['ok'], report)
        self.assertEqual(report['project']['name'], 'patchpilot-companion')
        self.assertEqual(report['lock_packages']['claude-agent-sdk'], ['0.2.163'])
        self.assertTrue(all(report['option_fields'].values()))
        self.assertFalse(report['live_tested'])

    def test_missing_sdk_fails_without_fallback(self):
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
        run = subprocess.run([sys.executable, '-S', str(ROOT / 'companion/appendix-c/check_versions.py')],
                             capture_output=True, text=True, env=env)
        self.assertEqual(run.returncode, 1)
        report = json.loads(run.stdout)
        self.assertIsNone(report['packages']['claude-agent-sdk'])
        self.assertIn('absent', ' '.join(report['errors']))

    def test_missing_companion_fails(self):
        report = versions.collect(self.destination())
        self.assertFalse(report['ok'])
        self.assertTrue(any('companion metadata' in e for e in report['errors']))

    def test_missing_standalone_fails(self):
        with patch.object(versions.shutil, 'which', return_value=None):
            report = versions.collect(ROOT)
        self.assertFalse(report['ok'])
        self.assertFalse(report['standalone_cli']['ok'])

    def test_cli_nonzero_fails(self):
        with patch.object(versions.subprocess, 'run', return_value=subprocess.CompletedProcess([], 7, '', 'failure')):
            self.assertFalse(versions.binary_identity('/synthetic/claude')['ok'])

    def test_cli_timeout_fails(self):
        with patch.object(versions.subprocess, 'run', side_effect=subprocess.TimeoutExpired('claude', 15)):
            self.assertFalse(versions.binary_identity('/synthetic/claude')['ok'])

    def test_option_rejection_fails(self):
        import claude_agent_sdk
        with patch.object(claude_agent_sdk, 'ClaudeAgentOptions', side_effect=TypeError('unsupported field')):
            report = versions.collect(ROOT)
        self.assertFalse(report['ok'])
        self.assertIn('unsupported field', ' '.join(report['errors']))

    def test_source_success_evidence(self):
        opener = Opener(Reply())
        result = sources.capture(self.destination(), [('one', 'https://example.org/start')], opener)
        self.assertTrue(result['ok'])
        row = result['sources'][0]
        self.assertEqual(row['status'], 200)
        self.assertTrue(row['usable'])
        self.assertTrue(row['redirected'])
        self.assertEqual(row['final_url'], 'https://example.org/final')
        self.assertEqual(row['sha256'], hashlib.sha256((self.destination() / row['body_file']).read_bytes()).hexdigest())
        self.assertTrue(row['headers'])
        self.assertTrue(row['started_utc'])
        self.assertEqual(opener.calls[0][0].method, 'GET')
        self.assertNotIn('Authorization', opener.calls[0][0].headers)
        self.assertEqual(json.loads((self.destination() / 'manifest.json').read_text()), json.loads(json.dumps(result)))

    def test_source_http_error_preserved(self):
        headers = Message(); headers['Content-Type'] = 'text/plain'
        error = urllib.error.HTTPError('https://example.org/no', 404, 'missing', headers, io.BytesIO(b'not found'))
        result = sources.capture(self.destination(), [('one', 'https://example.org/no')], Opener(error=error))
        self.assertFalse(result['ok'])
        self.assertEqual(result['sources'][0]['status'], 404)
        self.assertEqual((self.destination() / 'one.body').read_bytes(), b'not found')

    def test_source_network_failure_recorded(self):
        result = sources.capture(self.destination(), [('one', 'https://example.org/no')],
                                 Opener(error=urllib.error.URLError('synthetic connection failure')))
        self.assertFalse(result['ok'])
        self.assertIsNone(result['sources'][0]['status'])
        self.assertIn('connection failure', result['sources'][0]['error'])

    def test_source_signin_redirect_with_200_is_unusable(self):
        # Synthetic: a release URL redirects to an HTML sign-in page that answers 200.
        page = (b'<!DOCTYPE html><html><head><title>Sign in to GitHub</title></head><body>'
                b'<form action="/session"><input type="password" name="password"></form></body></html>')
        reply = Reply(page, 200, 'https://github.com/login?return_to=%2Freleases', 'text/html; charset=utf-8')
        url = 'https://github.com/anthropics/claude-code/releases/tag/v2.1.289'
        result = sources.capture(self.destination(), [('02-cli-baseline', url)], Opener(reply))
        self.assertFalse(result['ok'])
        row = result['sources'][0]
        self.assertEqual(row['status'], 200)
        self.assertTrue(row['redirected'])
        self.assertFalse(row['usable'])
        self.assertIn('sign-in page', row['error'])
        manifest = json.loads((self.destination() / 'manifest.json').read_text())
        self.assertEqual(manifest['sources'][0]['status'], 200)
        self.assertFalse(manifest['sources'][0]['usable'])
        self.assertEqual((self.destination() / row['body_file']).read_bytes(), page)

    def test_source_signin_title_without_login_path_is_unusable(self):
        page = b'<html><head><title>Log in</title></head><body>Continue</body></html>'
        result = sources.capture(self.destination(), [('one', 'https://example.org/docs')],
                                 Opener(Reply(page, 200, 'https://example.org/docs', 'text/html')))
        self.assertFalse(result['ok'])
        self.assertIn('sign-in page', result['sources'][0]['error'])

    def test_source_missing_release_data_is_unusable(self):
        page = b'<html><head><title>Releases</title></head><body>No matching release</body></html>'
        url = 'https://github.com/anthropics/claude-agent-sdk-python/releases/tag/v0.2.163'
        result = sources.capture(self.destination(), [('04-sdk-baseline', url)],
                                 Opener(Reply(page, 200, url, 'text/html')))
        self.assertFalse(result['ok'])
        self.assertEqual(result['sources'][0]['status'], 200)
        self.assertIn('v0.2.163', result['sources'][0]['error'])

    def test_source_release_with_expected_data_is_usable(self):
        page = b'<html><head><title>Release v0.2.163</title></head><body>v0.2.163 notes</body></html>'
        url = 'https://github.com/anthropics/claude-agent-sdk-python/releases/tag/v0.2.163'
        result = sources.capture(self.destination(), [('04-sdk-baseline', url)],
                                 Opener(Reply(page, 200, url, 'text/html')))
        self.assertTrue(result['ok'], result)
        self.assertFalse(result['sources'][0]['redirected'])

    def test_source_limit_fails(self):
        with patch.object(sources, 'MAX_BYTES', 4):
            result = sources.capture(self.destination(), [('one', 'https://example.org/')], Opener(Reply(b'12345')))
        self.assertFalse(result['ok'])
        self.assertTrue(result['sources'][0]['truncated'])
        self.assertEqual((self.destination() / 'one.body').read_bytes(), b'1234')

    def test_source_empty_fails(self):
        result = sources.capture(self.destination(), [('one', 'https://example.org/')], Opener(Reply(b'')))
        self.assertFalse(result['ok'])

    def test_existing_output_preserved(self):
        dest = self.destination(); dest.mkdir(); (dest / 'sentinel').write_text('keep')
        opener = Opener(Reply())
        with self.assertRaises(FileExistsError):
            sources.capture(dest, opener=opener)
        self.assertEqual(opener.calls, [])
        self.assertEqual((dest / 'sentinel').read_text(), 'keep')

    def test_symlink_output_rejected(self):
        dest = self.destination(); dest.symlink_to(TEST_ROOT, target_is_directory=True)
        with self.assertRaises(FileExistsError):
            sources.capture(dest, opener=Opener(Reply()))

    def test_non_https_refused_without_request(self):
        opener = Opener(Reply())
        result = sources.capture(self.destination(), [('one', 'http://example.org/')], opener)
        self.assertFalse(result['ok']); self.assertEqual(opener.calls, [])

    def test_redirect_downgrade_rejected(self):
        with self.assertRaises(ValueError):
            sources.HTTPSRedirect().redirect_request(None, None, 302, '', {}, 'http://example.org/')


if __name__ == '__main__':
    unittest.main(verbosity=2)
