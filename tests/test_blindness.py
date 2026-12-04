"""Cross-cutting G1/G2 blindness check and audit tests."""

from __future__ import annotations

import json
import pathlib

import pytest

from backend.factory.agents.judge import rewrite_feedback_blind_safe
from backend.factory.agents.schemas import JudgeFeedbackItem
from backend.factory.governance.access import AccessDenied, ContextBroker

ROOT = pathlib.Path(__file__).resolve().parents[1]
AUDIT_PATH = ROOT / "seed" / "evidence" / "blindness-audit.json"


def test_head_a_prompt_with_test_body_is_refused() -> None:
    test_body = (
        "def test_alias_resolution_handles_nested_groups():\n"
        "    runner = CliRunner()\n"
        "    result = runner.invoke(cli, ['al', '--verbose'])\n"
        "    assert result.exit_code == 0 and 'alias-ran' in result.output\n"
        "    assert result.output.strip() == 'nested-alias-resolution-output'\n"
    )
    with pytest.raises(AccessDenied):
        ContextBroker.build(
            "headA",
            {
                "instruction": "Support command aliases on click.Group.",
                "source_excerpt": "class Group(Command):\n    pass\n",
                "judge_feedback_names": f"Test failure details:\n{test_body}",
            },
            secrets={"tests": test_body},
        )


def test_judge_feedback_quoting_test_code_is_rewritten_to_names_only() -> None:
    raw_feedback = [
        JudgeFeedbackItem(
            target="headA",
            criterion="clarity",
            issue=(
                "The assertion `assert result.exit_code == 0 and result.output == 'expected-alias-token'` "
                "fails because empty alias list wasn't handled."
            ),
            quote="Support command aliases",
            test="tests/test_feature.py::test_alias_resolution_handles_nested_groups",
        )
    ]
    rewritten = rewrite_feedback_blind_safe(raw_feedback)
    assert len(rewritten) == 1
    assert "assert result.exit_code" not in rewritten[0]["issue"]
    assert "expected-alias-token" not in rewritten[0]["issue"]
    assert "test_alias_resolution_handles_nested_groups" in rewritten[0]["issue"]

    # Rewritten names-only feedback passes ContextBroker + G2 blindness check
    test_body = (
        "def test_alias_resolution_handles_nested_groups():\n"
        "    result = CliRunner().invoke(cli, ['al'])\n"
        "    assert result.exit_code == 0 and result.output == 'expected-alias-token'\n"
    )
    bundle = ContextBroker.build(
        "headA",
        {
            "instruction": "Support command aliases on click.Group.",
            "source_excerpt": "class Group(Command):\n    pass\n",
            "judge_feedback_names": rewritten[0]["issue"],
        },
        secrets={"tests": test_body},
    )
    assert bundle.blindness_check == "pass"


def test_shared_interface_example_passes_blindness_check() -> None:
    shared_sig = (
        "def add_alias(self, cmd_name: str, alias: str, *, allow_override: bool = False) -> None:\n"
        "    '''Register an alias for an existing subcommand on this Group instance.'''\n"
    )
    test_body = (
        f"{shared_sig}"
        "def test_register_alias_public_api():\n"
        "    grp = click.Group()\n"
        "    assert hasattr(grp, 'add_alias')\n"
    )
    bundle = ContextBroker.build(
        "headA",
        {
            "instruction": "Implement the following interface:\n" + shared_sig,
            "interface": shared_sig,
            "source_excerpt": "class Group(Command):\n    pass\n",
        },
        secrets={"tests": test_body},
    )
    assert bundle.blindness_check == "pass"


def test_blindness_audit_report_has_zero_violations() -> None:
    assert AUDIT_PATH.is_file(), "re-run scripts/audit_blindness.py"
    audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
    assert audit["runsAudited"] >= 3
    assert audit["totalChecks"] >= 10
    assert audit["totalViolations"] == 0
    assert audit["passed"] is True


def test_bug_report_repro_setup_exempt_while_test_assertions_remain_blocked() -> None:
    repro_setup = (
        "@click.command()\n"
        "@click.option('--count', type=int, help='Number of greetings.')\n"
        "def cli_command_repro(count):\n"
        "    click.echo(f'count={count}')\n"
    )
    bug_report = f"# Bug Report\n\n## Summary\nExplicit parameter target overwritten.\n\n## Steps to reproduce\n```python\n{repro_setup}```\n"
    test_body = (
        f"{repro_setup}"
        "def test_explicit_parameter_error_preserves_target():\n"
        "    runner = CliRunner()\n"
        "    result = runner.invoke(cli_command_repro, ['--count', 'bad'])\n"
        "    assert 'Invalid value for' in result.output and result.exit_code == 2\n"
    )
    bundle = ContextBroker.build(
        "headA",
        {"instruction": bug_report, "buggy_source": "def augment_usage_errors(): pass\n"},
        secrets={"tests": test_body},
    )
    assert bundle.blindness_check == "pass"

    # Leaking assertions or test_* definitions inside Steps to reproduce still fails G2
    leaked_assertions = (
        "def test_leaked_regression_check():\n"
        "    result = CliRunner().invoke(cli_command_repro, ['--count', 'bad'])\n"
        "    assert result.exit_code == 2 and 'Invalid value for' in result.output\n"
    )
    leaky_report = f"# Bug Report\n\n## Steps to reproduce\n```python\n{leaked_assertions}```\n"
    with pytest.raises(AccessDenied, match="blindness_violation"):
        ContextBroker.build(
            "headA",
            {"instruction": leaky_report, "buggy_source": "def augment_usage_errors(): pass\n"},
            secrets={"tests": leaked_assertions},
        )
