from hashlib import sha256
import json
from pathlib import Path
import sys

root = Path.cwd().resolve()  # Run from companion/.
map_path = Path(sys.argv[1]).resolve()
if map_path.is_relative_to(root):
    raise ValueError("map must be outside companion/")
paths = {
    "implementation": "fixtures/pagination/pagination.py",
    "acceptance": "fixtures/pagination/tests/acceptance/test_tenant_boundary.py",
    "dependency": "fixtures/retrieval/dependency.txt",
}
entries = []
for identifier, path in paths.items():
    entries.append({
        "id": identifier, "path": path,
        "sha256": sha256((root / path).read_bytes()).hexdigest(),
        "revision": "reviewed-pagination-lab-v1",
        "origin": "repository", "relevant": True,
        "dependencies": ["dependency"] if identifier == "implementation" else [],
        "tags": ["cursor"], "recent": False, "excerpt_lines": 200,
    })
with map_path.open("x") as stream:
    json.dump({"entries": entries}, stream, indent=2)
map_path.chmod(0o444)
