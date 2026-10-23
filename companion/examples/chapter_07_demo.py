"""Chapter 7: local procedural fixtures. Run from companion/, pass external output dir."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, script):
    path = ROOT / "skills" / name / "scripts" / script
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("missing-script")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    if output.is_relative_to(ROOT.parent):
        parser.error("output directory must be outside the repository")
    output.mkdir(parents=True, exist_ok=True)
    destination = output / "chapter-07-results.json"
    if destination.exists():
        parser.error("refusing to overwrite an existing receipt")
    diagnose = load("patchpilot-diagnose", "diagnose.py")
    verify = load("patchpilot-verify", "verify.py")
    def fixture(package, name):
        return json.loads((ROOT / "skills" / package / "fixtures" / name).read_text())
    results = {
        "evidence_class": "deterministic-local-fixture",
        "diagnosis": diagnose.diagnose(fixture("patchpilot-diagnose", "missing-evidence.json")),
        "accepted_candidate": verify.verify(fixture("patchpilot-verify", "accepted.json")),
        "rejected_candidate": verify.verify(fixture("patchpilot-verify", "rejected.json")),
        "selection": [dict(case, actual=diagnose.select(case["intents"])) for case in fixture("patchpilot-diagnose", "selection.json")],
    }
    if not results["accepted_candidate"]["accepted"] or results["rejected_candidate"]["accepted"]:
        raise RuntimeError("fixture-outcome-mismatch")
    destination.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"diagnosis": results["diagnosis"]["status"], "good": results["accepted_candidate"]["status"], "bad": results["rejected_candidate"]["status"], "receipt": str(destination)}, sort_keys=True))


if __name__ == "__main__":
    main()
