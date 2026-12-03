"""Write a retrieval plan/manifest and verified reread outside the source tree."""
from argparse import ArgumentParser
from datetime import datetime, timezone
import json
from pathlib import Path

from patchpilot.retrieval import Retriever, load_map, read_spill


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = args.output.resolve()
    if output.is_relative_to(root):
        parser.error('--output must be outside companion/')
    output.mkdir(parents=True, exist_ok=False)
    retriever = Retriever(root, load_map(root / 'fixtures/retrieval/map.json'))
    result = retriever.run(seed=['implementation', 'acceptance', 'issue'],
                           required=['implementation', 'acceptance', 'dependency'],
                           query='pagination tenant', budget=1000,
                           spill_root=output / 'spills',
                           now=datetime(2026, 9, 23, tzinfo=timezone.utc))
    (output / 'manifest.json').write_text(json.dumps(result, indent=2, sort_keys=True)+'\n')
    dependency = next(s for s in result['sources'] if s['id'] == 'dependency')
    excerpt = read_spill(output / 'spills', dependency['spill'], start=2, stop=3)
    (output / 'reread.txt').write_text(excerpt+'\n')
    print(json.dumps({'decision': result['decision'], 'selected_ids': result['selected_ids'],
                      'denied_ids': result['denied_ids'], 'plan': result['plan'],
                      'metrics': result['metrics'], 'reread': excerpt}, indent=2))
    return 0 if result['decision'] == 'ready' else 2


if __name__ == '__main__':
    raise SystemExit(main())
