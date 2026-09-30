import pytest

from patchpilot.circuit import RepeatedActionCircuitBreaker, action_fingerprint


def test_fingerprint_is_stable_across_mapping_order() -> None:
    assert action_fingerprint({"path": "a", "edit": {"x": 1, "y": 2}}) == action_fingerprint(
        {"edit": {"y": 2, "x": 1}, "path": "a"}
    )


def test_breaker_stops_when_identical_action_reaches_threshold() -> None:
    breaker = RepeatedActionCircuitBreaker(2)
    action = {"tool": "edit", "path": "src/a.py", "replacement": "x"}
    assert breaker.record(action) is False
    assert breaker.record({"replacement": "x", "path": "src/a.py", "tool": "edit"}) is True
    assert breaker.count(action) == 2


def test_distinct_actions_have_distinct_counts() -> None:
    breaker = RepeatedActionCircuitBreaker(2)
    assert not breaker.record({"path": "a"})
    assert not breaker.record({"path": "b"})


def test_fingerprint_rejects_non_finite_values() -> None:
    with pytest.raises(ValueError):
        action_fingerprint({"score": float("nan")})


@pytest.mark.parametrize("threshold", [0, -1, True, 1.5])
def test_breaker_rejects_invalid_threshold(threshold) -> None:
    with pytest.raises(ValueError):
        RepeatedActionCircuitBreaker(threshold)
