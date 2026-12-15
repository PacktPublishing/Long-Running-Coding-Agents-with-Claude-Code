#!/usr/bin/env python3
"""Capture public Appendix C sources without authentication; retrieval is not approval."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import urlsplit

SOURCES = (
    ('01-cli', 'https://code.claude.com/docs/en/cli-reference'),
    ('02-cli-baseline', 'https://github.com/anthropics/claude-code/releases/tag/v2.1.289'),
    ('03-sdk', 'https://code.claude.com/docs/en/agent-sdk/python'),
    ('04-sdk-baseline', 'https://github.com/anthropics/claude-agent-sdk-python/releases/tag/v0.2.163'),
    ('05-hooks', 'https://code.claude.com/docs/en/hooks'),
    ('06-skills', 'https://code.claude.com/docs/en/skills'),
    ('07-mcp', 'https://code.claude.com/docs/en/mcp'),
    ('08-mcp-spec', 'https://modelcontextprotocol.io/specification/2026-07-28'),
    ('09-worktrees', 'https://code.claude.com/docs/en/worktrees'),
    ('10-cloud', 'https://code.claude.com/docs/en/claude-code-on-the-web'),
    ('11-environments', 'https://code.claude.com/docs/en/cloud-environments'),
    ('12-managed', 'https://platform.claude.com/docs/en/managed-agents/overview'),
    ('13-cli-recheck', 'https://github.com/anthropics/claude-code/releases/tag/v2.1.309'),
    ('14-sdk-recheck', 'https://github.com/anthropics/claude-agent-sdk-python/releases/tag/v0.2.173'),
    ('15-changelog', 'https://code.claude.com/docs/en/changelog'),
    ('16-cli-latest', 'https://api.github.com/repos/anthropics/claude-code/releases/latest'),
    ('17-sdk-latest', 'https://api.github.com/repos/anthropics/claude-agent-sdk-python/releases/latest'),
)
MAX_BYTES = 8 * 1024 * 1024
# Data a usable capture must contain. A page that lacks it is recorded as unusable.
EXPECTED = {
    '02-cli-baseline': (b'v2.1.289',),
    '04-sdk-baseline': (b'v0.2.163',),
    '13-cli-recheck': (b'v2.1.309',),
    '14-sdk-recheck': (b'v0.2.173',),
    '15-changelog': (b'2.1.214',),
    '16-cli-latest': (b'"tag_name"',),
    '17-sdk-latest': (b'"tag_name"',),
}
SIGN_IN_PATH = re.compile(r'/(login|log-in|signin|sign-in|sign_in|session|sessions|sso|oauth|auth)(/|$)', re.I)
SIGN_IN_TITLE = re.compile(rb'<title[^>]*>[^<]*(sign[ -]?in|log[ -]?in|authenticate)', re.I)
PASSWORD_FIELD = re.compile(rb'<input[^>]+type\s*=\s*["\']?password', re.I)


def now():
    return datetime.now(timezone.utc).isoformat()


class HTTPSRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlsplit(newurl)
        if parsed.scheme != 'https' or parsed.username or parsed.password:
            raise ValueError('refusing non-HTTPS or credential-bearing redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def unusable_reason(name, status, final_url, content_type, body):
    """Return why a retrieved response cannot serve as source evidence, or None."""
    if status is None or not 200 <= status < 300:
        return 'HTTP status ' + str(status)
    if not body:
        return 'empty body'
    html = 'html' in (content_type or '').lower() or body.lstrip()[:15].lower().startswith((b'<!doctype html', b'<html'))
    if html and (SIGN_IN_PATH.search(urlsplit(final_url or '').path)
                 or SIGN_IN_TITLE.search(body) or PASSWORD_FIELD.search(body)):
        return 'HTML sign-in page returned with HTTP ' + str(status)
    missing = [m.decode() for m in EXPECTED.get(name, ()) if m not in body]
    if missing:
        return 'expected page or release data missing: ' + ', '.join(missing)
    return None


def capture(destination, sources=SOURCES, opener=None, timeout=30):
    # Atomic reservation: existing directories, files and symlinks are never reused.
    destination.mkdir(mode=0o700, parents=False, exist_ok=False)
    if opener is None:
        opener = urllib.request.build_opener(HTTPSRedirect())
    manifest = {'started_utc': now(), 'retrieval_only': True, 'sources': []}
    for name, url in sources:
        row = {'name': name, 'requested_url': url, 'started_utc': now(), 'status': None, 'ok': False}
        try:
            parsed = urlsplit(url)
            if parsed.scheme != 'https' or parsed.username or parsed.password:
                raise ValueError('only unauthenticated HTTPS sources are supported')
            request = urllib.request.Request(url, headers={'User-Agent': 'appendix-c-source-check/1.0',
                                                          'Accept-Encoding': 'identity'}, method='GET')
            try:
                response = opener.open(request, timeout=timeout)
            except urllib.error.HTTPError as exc:
                response = exc  # Preserve error bodies and headers as evidence too.
            with response:
                row.update(status=response.code, final_url=response.geturl(),
                           headers=list(response.headers.items()),
                           content_type=response.headers.get('Content-Type'))
                row['redirected'] = row['final_url'] != url
                body = response.read(MAX_BYTES + 1)
            truncated = len(body) > MAX_BYTES
            body = body[:MAX_BYTES]
            filename = name + '.body'
            with (destination / filename).open('xb') as stream:
                stream.write(body)
            row.update(body_file=filename, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                       truncated=truncated)
            reason = 'response exceeded size limit' if truncated else unusable_reason(
                name, row['status'], row['final_url'], row['content_type'], body)
            row.update(usable=reason is None, ok=reason is None)
            if reason:
                row['error'] = 'unusable source: ' + reason
        except (OSError, ValueError, urllib.error.URLError) as exc:
            row['error'] = str(exc)
        row['finished_utc'] = now()
        manifest['sources'].append(row)
        # Persist completed rows even if a later request is interrupted.
        (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    manifest.update(finished_utc=now(), ok=bool(manifest['sources']) and all(r['ok'] for r in manifest['sources']))
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path, help='new directory in an existing parent; never overwritten')
    args = parser.parse_args()
    try:
        result = capture(args.destination)
    except OSError as exc:
        print('Cannot reserve new evidence directory: ' + str(exc), file=sys.stderr)
        return 2
    print(json.dumps({'destination': str(args.destination.absolute()), 'ok': result['ok'],
                      'retrieved': sum(r['ok'] for r in result['sources']),
                      'attempted': len(result['sources']),
                      'unusable': {r['name']: {'status': r['status'], 'error': r.get('error')}
                                   for r in result['sources'] if not r['ok']}}, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
