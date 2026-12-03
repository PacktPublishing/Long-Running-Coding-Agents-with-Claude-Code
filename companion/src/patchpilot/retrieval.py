"""Bounded, deterministic two-stage retrieval; no model or embedding calls.

The map is operator-owned configuration, never issue-supplied policy. Roots
must be stable/private during a run: these checks are not an OS sandbox.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .context import CompiledContext, ContextCompiler, ContextDecision, ContextItem
from .provenance import Authority, SourceTrust


MAX_SOURCE_BYTES = 1024 * 1024
MAX_LINE_BYTES = 8192
MAX_EXCERPT_BYTES = 16384
MAX_PACKAGE_BYTES = 65536


def bounded_bytes(path: Path) -> bytes:
    with path.open('rb') as stream:
        data = stream.read(MAX_SOURCE_BYTES + 1)
    if len(data) > MAX_SOURCE_BYTES:
        raise ValueError('source-byte-limit')
    if any(len(line) > MAX_LINE_BYTES for line in data.splitlines()):
        raise ValueError('line-byte-limit')
    return data


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def confined(root: Path, relative: str) -> Path:
    """Reject absolute paths, traversal and all symlink components."""
    path = Path(relative)
    if not relative or path.is_absolute() or '..' in path.parts:
        raise ValueError('path-escape')
    root = root.resolve(strict=True)
    current = root
    for component in path.parts:
        current = current / component
        if current.is_symlink():
            raise ValueError('symlink-denied')
    resolved = current.resolve(strict=True)
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise ValueError('path-escape')
    return resolved


def read_spill(root: Path, reference: dict, *, start: int = 1, stop: int = 12) -> str:
    """Verify the complete original before returning an inclusive line range."""
    expected = reference.get('sha256', '')
    if not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected):
        raise ValueError('missing-or-invalid-spill-digest')
    if type(start) is not int or type(stop) is not int or start < 1 or stop < start or stop-start >= 200:
        raise ValueError('invalid-line-range')
    data = bounded_bytes(confined(root, reference['path']))
    if digest(data) != expected:
        raise ValueError('spill-digest-mismatch')
    excerpt = '\n'.join(data.decode('utf-8').splitlines()[start-1:stop])
    if len(excerpt.encode()) > MAX_EXCERPT_BYTES:
        raise ValueError('excerpt-byte-limit')
    return excerpt


class Retriever:
    """The supplied narrow map fixes the maximum read scope for both stages."""

    def __init__(self, root: Path, entries: list[dict]):
        self.root = root.resolve(strict=True)
        counts = Counter(e['id'] for e in entries)
        if any(n != 1 for n in counts.values()):
            raise ValueError('duplicate-candidate')
        if len({e['path'] for e in entries}) != len(entries):
            raise ValueError('duplicate-source-path')
        self.entries = {e['id']: dict(e) for e in entries}
        self.cache: dict[str, tuple[str, str]] = {}

    def run(self, *, seed: list[str], required: list[str], query: str,
            budget: int, spill_root: Path, now: datetime | None = None,
            claims: list[dict] | None = None) -> dict:
        if len(set(required)) != len(required) or len(set(seed)) != len(seed):
            raise ValueError('duplicate-request')
        if type(budget) is not int or budget <= 0:
            raise ValueError('invalid-budget')
        # The byte-derived unit cost bounds the sum of selected excerpt bytes.
        budget = min(budget, MAX_PACKAGE_BYTES // 4)
        now = now or datetime.now(timezone.utc)
        spill_root.mkdir(parents=True, exist_ok=True)
        if spill_root.is_symlink():
            raise ValueError('symlink-spill-root')
        seen_claims = set()
        for claim in claims or []:
            identifier = claim['id']
            if identifier in seen_claims:
                raise ValueError('duplicate-candidate')
            seen_claims.add(identifier)
            entry = self.entries.get(identifier)
            if entry is None or claim.get('sha256') != entry['sha256'] or set(claim) != {'id', 'sha256'}:
                raise ValueError('forged-candidate')
        excluded, sources, items, reads = [], [], {}, []
        stale = 0
        checks = 0

        def acquire(identifier: str, reason: str) -> None:
            nonlocal stale, checks
            if identifier in reads:
                return
            reads.append(identifier)
            entry = self.entries.get(identifier)
            if entry is None:
                excluded.append({'id': identifier, 'reason': 'not-in-map'})
                return
            # Origin is assigned by the operator map, not read from file bodies.
            if entry['origin'] != 'repository':
                excluded.append({'id': identifier, 'reason': 'untrusted-source'})
                return
            try:
                data = bounded_bytes(confined(self.root, entry['path']))
            except (OSError, ValueError):
                excluded.append({'id': identifier, 'reason': 'source-unavailable-or-unsafe'})
                return
            actual = digest(data)
            cached = self.cache.get(identifier)
            if cached:
                checks += 1
                if cached[0] != actual:
                    stale += 1
                    del self.cache[identifier]
            if actual != entry['sha256']:
                excluded.append({'id': identifier, 'reason': 'source-digest-mismatch'})
                return
            text = cached[1] if cached and cached[0] == actual else data.decode('utf-8')
            stop = entry.get('excerpt_lines', 12)
            if type(stop) is not int or not 1 <= stop <= 200:
                raise ValueError('invalid-excerpt-lines')
            excerpt = '\n'.join(text.splitlines()[:stop])
            if len(excerpt.encode()) > MAX_EXCERPT_BYTES:
                excluded.append({'id': identifier, 'reason': 'excerpt-byte-limit'})
                return
            self.cache[identifier] = (actual, text)
            spill_path = spill_root / (actual + '.txt')
            if spill_path.is_symlink():
                raise ValueError('symlink-spill-target')
            # Never truncate an existing inode: it may have outside hard links.
            # Same-directory exclusive creation + replace publishes a fresh inode.
            # Roots/ancestors must remain trusted and stable; this is not a
            # dirfd-based defense against hostile concurrent directory replacement.
            fd, temporary = tempfile.mkstemp(prefix='.spill-', dir=spill_root)
            try:
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(data)
                os.replace(temporary, spill_path)
            finally:
                Path(temporary).unlink(missing_ok=True)
            reference = {'path': spill_path.name, 'sha256': actual}
            # Extractive, bounded prefix, not a generated summary.
            lexical = len(set(query.lower().split()) & set(text.lower().split()))
            semantic = int('pagination' in query.lower() and 'cursor' in entry.get('tags', []))
            structural = int(reason == 'required-id-gap')
            recency = int(entry.get('recent', False))
            priority = lexical * 4 + semantic * 2 + structural * 3 + recency
            item = ContextItem(
                id=identifier, semantic_key=identifier, content=excerpt,
                item_class='repository-evidence', source_uri='repo://' + entry['path'],
                source_revision=entry['revision'], observed_at=now,
                freshness_ttl_seconds=60, scope='pagination',
                trust=SourceTrust.REPOSITORY, authority=Authority.PRIMARY,
                estimated_tokens=max(1, len(excerpt.split()), (len(excerpt.encode()) + 3) // 4), priority=priority,
                required=identifier in required,
                content_sha256=digest(excerpt.encode()))
            items[identifier] = item
            sources.append({'id': identifier, 'path': entry['path'], 'revision': entry['revision'],
                            'sha256': actual, 'excerpt_sha256': item.digest,
                            'reason': reason, 'spill': reference,
                            'signals': {'lexical': lexical, 'semantic_standin': semantic,
                                        'structural': structural, 'recency': recency}})

        for identifier in seed:
            acquire(identifier, 'narrow-map-seed')
        initial = sorted(items)
        missing_initial = sorted(set(required) - set(items))
        # Only admitted original seeds may authorize second-stage reads.
        allowed_edges = {d for s in initial for d in self.entries[s].get('dependencies', [])}
        expansion = sorted(set(missing_initial) & allowed_edges)
        for identifier in expansion:
            acquire(identifier, 'required-id-gap')
        try:
            compiled = ContextCompiler().compile(items.values(), budget=budget, scope='pagination', now=now)
        except ValueError as exc:
            if str(exc) != 'required-evidence-exceeds-budget':
                raise
            # Do not turn an unsatisfiable reservation into a partial packet.
            compiled = CompiledContext((), tuple(
                ContextDecision(item, 'required-evidence-exceeds-budget', 'excluded')
                for item in sorted(items.values(), key=lambda value: value.id)
            ), budget, now)
        selected = [d.item.id for d in compiled.included]
        excluded.extend({'id': d.item.id, 'reason': d.reason} for d in compiled.excluded)
        absent = sorted(set(required) - set(selected))
        relevant = {e['id'] for e in self.entries.values() if e.get('relevant', False)}
        hits = len(set(selected) & relevant)
        return {
            'schema_version': 1, 'decision': 'blocked' if absent else 'ready',
            'missing_required': absent, 'selected_ids': selected,
            'denied_ids': sorted(e['id'] for e in excluded), 'exclusions': excluded,
            'plan': {'scope': sorted(self.entries), 'seed': seed, 'initial_ids': initial,
                     'required': required, 'gap': missing_initial, 'expansion_ids': expansion,
                     'expansion_reason': 'required-id-gap' if missing_initial else None,
                     'read_attempts': reads, 'maximum_stages': 2},
            'sources': sources, 'compiler': compiled.manifest(),
            'metrics': {'hit_rate': {'numerator': hits, 'denominator': len(relevant)},
                        'waste': {'numerator': len(selected)-hits, 'denominator': len(selected)},
                        'staleness': {'numerator': stale, 'denominator': checks},
                        'estimated_input_units': compiled.selected_tokens,
                        'cost_method': 'max(whitespace units, ceil(UTF-8 bytes / 4)), not provider tokens'},
        }


def load_map(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding='utf-8'))['entries']
