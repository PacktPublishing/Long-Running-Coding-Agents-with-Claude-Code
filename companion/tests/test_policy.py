from patchpilot.contract import TaskContract
from patchpilot.policy import check_path, check_paths


CONTRACT = TaskContract(
    objective="bounded edits",
    allowed_paths=("src", "README.md"),
    protected_paths=("src/auth",),
    verifier_commands=(("true",),),
    max_iterations=2,
    max_elapsed_seconds=5,
    max_repeated_action=2,
)


def test_policy_allows_only_allowlisted_prefixes() -> None:
    assert check_path(CONTRACT, "src/widget.py").allowed
    assert check_path(CONTRACT, "README.md").allowed
    decision = check_path(CONTRACT, "docs/design.md")
    assert not decision.allowed
    assert decision.reason == "outside allowed paths: docs/design.md"


def test_protected_path_wins_over_allowlist() -> None:
    decision = check_path(CONTRACT, "src/auth/tokens.py")
    assert not decision.allowed
    assert decision.reason == "protected path: src/auth/tokens.py"


def test_policy_rejects_absolute_traversal_and_lookalike_prefixes() -> None:
    for path in ("/src/widget.py", "src/../secret", "src2/widget.py", "src\\widget.py"):
        assert not check_path(CONTRACT, path).allowed


def test_batch_decisions_are_sorted_and_deduplicated() -> None:
    assert [path for path, _ in check_paths(CONTRACT, ["src/z.py", "src/a.py", "src/z.py"])] == [
        "src/a.py", "src/z.py"
    ]
