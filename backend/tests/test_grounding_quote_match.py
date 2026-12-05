"""Regression: P15 grounding verifier must not reject Judge quotes that only drop markdown backticks.

The S12 `prop-10` Judge mapped every test and AC, but its quotes omitted the instruction's
inline-code backticks, so exact substring matching discarded every entry and P15 capped a
Docker-valid, Judge-accepted task. Quote text below is the recorded Judge grounding from
`seed/evidence/factory-run-click-flash-1.json` (seq 41).
"""

from __future__ import annotations

from backend.factory.agents.judge import verify_grounding_map
from backend.factory.agents.schemas import JudgeGroundingItem

INSTRUCTION = """Add an exit-code assertion helper to `click.testing.Result`.

## Acceptance Criteria
AC1: `Result.assert_exit_code(expected)` succeeds without raising when the result's actual exit code equals `expected`.
AC2: `Result.assert_exit_code(expected)` raises `AssertionError` with the exact message `Expected exit code {expected}, got {actual}` when the actual exit code differs.
AC3: `Result.assert_exit_code(expected)` raises `TypeError` with the exact message `expected must be an int` when `expected` is not an integer.
"""

TESTS = """
def test_matching_exit_code_succeeds_without_raising():
    pass

def test_mismatching_exit_code_raises_assertion_error_with_exact_message():
    pass

def test_non_integer_expected_exit_code_raises_type_error_with_exact_message():
    pass
"""

JUDGE_GROUNDING = [
    JudgeGroundingItem(
        requirement="AC1",
        quote="Result.assert_exit_code(expected) succeeds without raising when the result's actual exit code equals expected.",
        tests=["test_matching_exit_code_succeeds_without_raising"],
    ),
    JudgeGroundingItem(
        requirement="AC2",
        quote=(
            "Result.assert_exit_code(expected) raises AssertionError with the exact message "
            "Expected exit code {expected}, got {actual} when the actual exit code differs."
        ),
        tests=["test_mismatching_exit_code_raises_assertion_error_with_exact_message"],
    ),
    JudgeGroundingItem(
        requirement="AC3",
        quote=(
            "Result.assert_exit_code(expected) raises TypeError with the exact message "
            "expected must be an int when expected is not an integer."
        ),
        tests=["test_non_integer_expected_exit_code_raises_type_error_with_exact_message"],
    ),
]


def test_backtick_stripped_quotes_ground_every_test_and_requirement() -> None:
    res = verify_grounding_map(JUDGE_GROUNDING, INSTRUCTION, TESTS)
    assert res.invalid_entries == []
    assert res.ungrounded_tests == []
    assert res.untested_requirements == []
    assert res.traceability_capped is False


def test_curly_quotes_emphasis_and_line_wrapping_still_match() -> None:
    instruction = "## Acceptance Criteria\nAC1: The **result's**\n  exit code is `0`.\n"
    item = JudgeGroundingItem(
        requirement="AC1", quote="The result’s exit code is 0.", tests=["test_zero"]
    )
    res = verify_grounding_map([item], instruction, "def test_zero():\n    pass\n")
    assert res.traceability_capped is False


def test_fabricated_quote_is_still_rejected() -> None:
    item = JudgeGroundingItem(
        requirement="AC1",
        quote="Result.assert_exit_code(expected) logs a warning instead of raising.",
        tests=["test_matching_exit_code_succeeds_without_raising"],
    )
    res = verify_grounding_map([item], INSTRUCTION, TESTS)
    assert len(res.invalid_entries) == 1
    assert "test_matching_exit_code_succeeds_without_raising" in res.ungrounded_tests
    assert res.traceability_capped is True


def test_unknown_test_name_is_still_rejected() -> None:
    item = JudgeGroundingItem(
        requirement="AC1",
        quote="Result.assert_exit_code(expected) succeeds without raising",
        tests=["test_that_does_not_exist"],
    )
    res = verify_grounding_map([item], INSTRUCTION, TESTS)
    assert len(res.invalid_entries) == 1
    assert res.traceability_capped is True
