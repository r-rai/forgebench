"""H7 ProviderRegistry unit tests covering all 8 provider/cap/misconfig/lock cases."""

from __future__ import annotations

import copy
from types import SimpleNamespace

import pytest

from backend.factory.governance.modes import load_modes, validate_modes
from backend.factory.providers import AUTHOR_ROLES, ProviderRegistry, trim_groq_messages


class _FakeCompletions:
    def __init__(self, handler):
        self._handler = handler

    def create(self, **kwargs):
        return self._handler(**kwargs)


class _FakeClient:
    def __init__(self, handler):
        self.chat = SimpleNamespace(completions=_FakeCompletions(handler))


def _fake_resp(content: str = '{"ok": true}', p_tok: int = 1000, c_tok: int = 200):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content), finish_reason="stop")],
        usage=SimpleNamespace(
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            completion_tokens_details=SimpleNamespace(reasoning_tokens=50),
        ),
    )


def test_h7_no_extra_keys_uses_minimax_only() -> None:
    modes = load_modes()
    calls: list[tuple[str, str]] = []

    def factory(prov, key, base_url, timeout):
        def _create(**kwargs):
            calls.append((prov, kwargs["model"]))
            return _fake_resp()
        return _FakeClient(_create)

    reg = ProviderRegistry(modes=modes, env={"MINIMAX_API_KEY": "mm-test"}, client_factory=factory)
    for role in ("router", "solver", "judge"):
        res = reg.call_role(role, [{"role": "user", "content": "hi"}])
        assert res.ok
        assert res.provider == "minimax"
    assert all(p == "minimax" for p, _ in calls)


def test_h7_gemini_only_routes_checkers_to_gemini_and_falls_back_on_cap() -> None:
    modes = load_modes()
    # Lower Gemini cap to test $cap boundary cleanly
    modes["budgets"]["gemini"]["totalCapUsd"] = 0.01
    cal = {"providers": {"gemini": {"byType": {"feature": {"recall": 0.9, "cleanAcceptRate": 0.9}}}}}
    env = {
        "MINIMAX_API_KEY": "mm-test",
        "GEMINI_API_KEY": "gm-test",
        "GEMINI_MODEL_ID": "gemini-3.8-flash",
    }

    def factory(prov, key, base_url, timeout):
        def _create(**kwargs):
            # 10,000 input * 0.75/1M + 2,000 output * 3.75/1M = 0.0075 + 0.0075 = $0.015 > $0.01 cap after 1st call
            return _fake_resp(p_tok=10_000, c_tok=2_000)
        return _FakeClient(_create)

    reg = ProviderRegistry(modes=modes, env=env, calibration=cal, client_factory=factory)
    assert reg.primary_judge_provider("feature") == "gemini"

    # First call succeeds on Gemini and spends $0.015 (>= $0.01 cap)
    res1 = reg.call_role("judge", [{"role": "user", "content": "evaluate"}], task_type="feature", estimated_cost_usd=0.005)
    assert res1.ok and res1.provider == "gemini"
    assert reg.get_spend("gemini") == pytest.approx(0.015)

    # Second call hits Gemini cap -> falls back to MiniMax and logs provider_cap
    res2 = reg.call_role("router", [{"role": "user", "content": "route"}], estimated_cost_usd=0.005)
    assert res2.ok and res2.provider == "minimax"
    assert any(h.provider == "gemini" and h.status == "provider_cap" for h in res2.hops)


def test_h7_groq_only_rate_limit_daily_cap_and_trimming() -> None:
    modes = load_modes()
    modes["budgets"]["groq"]["dailyCallLimit"] = 2
    now = [1000.0]

    def clock():
        return now[0]

    def factory(prov, key, base_url, timeout):
        return _FakeClient(lambda **kwargs: _fake_resp())

    reg = ProviderRegistry(
        modes=modes,
        env={"MINIMAX_API_KEY": "mm-test", "GROQ_API_KEY": "gk-test"},
        clock=clock,
        client_factory=factory,
    )

    # Call 1 on Groq succeeds
    r1 = reg.call_role("panel", [{"role": "user", "content": "check"}], override_chain=["groq", "minimax"])
    assert r1.ok and r1.provider == "groq"

    # Immediate call 2 hits 1/60s rate limit -> falls back to MiniMax with provider_skip
    r2 = reg.call_role("panel", [{"role": "user", "content": "check"}], override_chain=["groq", "minimax"])
    assert r2.ok and r2.provider == "minimax"
    assert any(h.provider == "groq" and h.status == "provider_skip" for h in r2.hops)

    # Advance 65s -> Call 2 on Groq succeeds (hits daily limit=2)
    now[0] += 65.0
    r3 = reg.call_role("panel", [{"role": "user", "content": "check"}], override_chain=["groq", "minimax"])
    assert r3.ok and r3.provider == "groq"

    # Advance 65s -> Call 3 hits dailyCallLimit=2 -> provider_cap -> MiniMax takes over
    now[0] += 65.0
    r4 = reg.call_role("panel", [{"role": "user", "content": "check"}], override_chain=["groq", "minimax"])
    assert r4.ok and r4.provider == "minimax"
    assert any(h.provider == "groq" and h.status == "provider_cap" for h in r4.hops)


def test_h7_groq_trimming_patch_context_and_docstrings() -> None:
    context_lines = "\n".join(" unchanged context line" for _ in range(900))
    diff_block = f"diff --git a/src/click/core.py b/src/click/core.py\n@@ -1,5 +1,5 @@\n{context_lines}\n+added = 1"
    doc_block = 'def test_demo():\n    """' + ("long docstring " * 500) + '"""\n    assert True\n'
    trimmed, fits = trim_groq_messages([{"role": "user", "content": diff_block + "\n" + doc_block}], max_input_tokens=7000)
    assert fits
    assert "+added = 1" in trimmed[0]["content"]
    assert "unchanged context line" not in trimmed[0]["content"]

    # Irreducible >7000 token prompt reports fits=False
    huge = "word " * 10000
    _, fits_huge = trim_groq_messages([{"role": "user", "content": huge}], max_input_tokens=7000)
    assert not fits_huge


def test_h7_both_gemini_and_groq_configured() -> None:
    modes = load_modes()
    cal = {"providers": {"gemini": {"byType": {"feature": {"recall": 0.85, "cleanAcceptRate": 0.90}}}}}
    env = {
        "MINIMAX_API_KEY": "mm-test",
        "GEMINI_API_KEY": "gm-test",
        "GEMINI_MODEL_ID": "gemini-3.8-flash",
        "GROQ_API_KEY": "gk-test",
    }
    reg = ProviderRegistry(modes=modes, env=env, calibration=cal)
    assert reg.primary_judge_provider("feature") == "gemini"
    slot1, slot2 = reg.panel_slot_chains("feature")
    assert slot1[0] == "groq"
    assert slot2[0] == "minimax"


def test_h7_misconfigured_gemini_stays_off() -> None:
    modes = load_modes()
    def factory(prov, key, base_url, timeout):
        return _FakeClient(lambda **kwargs: _fake_resp())

    # Only GEMINI_API_KEY set, GEMINI_MODEL_ID missing
    reg = ProviderRegistry(
        modes=modes,
        env={"MINIMAX_API_KEY": "mm-test", "GEMINI_API_KEY": "gm-test"},
        client_factory=factory,
    )
    res = reg.call_role("router", [{"role": "user", "content": "route"}])
    assert res.ok and res.provider == "minimax"
    assert any(h.provider == "gemini" and h.status == "provider_misconfigured" for h in res.hops)

    # Only GEMINI_MODEL_ID set, GEMINI_API_KEY missing
    reg2 = ProviderRegistry(
        modes=modes,
        env={"MINIMAX_API_KEY": "mm-test", "GEMINI_MODEL_ID": "gemini-3.8-flash"},
        client_factory=factory,
    )
    res2 = reg2.call_role("solver", [{"role": "user", "content": "solve"}])
    assert res2.ok and res2.provider == "minimax"
    assert any(h.provider == "gemini" and h.status == "provider_misconfigured" for h in res2.hops)

    # Empty Gemini price -> stays off
    bad_price_modes = copy.deepcopy(modes)
    bad_price_modes["budgets"]["gemini"]["inputPricePerMtok"] = 0
    reg3 = ProviderRegistry(
        modes=bad_price_modes,
        env={"MINIMAX_API_KEY": "mm-test", "GEMINI_API_KEY": "gm-test", "GEMINI_MODEL_ID": "gemini-3.8-flash"},
        client_factory=factory,
    )
    res3 = reg3.call_role("router", [{"role": "user", "content": "route"}])
    assert res3.ok and res3.provider == "minimax"
    assert any(h.provider == "gemini" and h.status == "provider_misconfigured" for h in res3.hops)


def test_h7_author_roles_cannot_be_reassigned() -> None:
    base_modes = load_modes()
    for role in sorted(AUTHOR_ROLES):
        tampered = copy.deepcopy(base_modes)
        tampered["roleProviders"][role] = "gemini"
        with pytest.raises(ValueError, match="locked to 'minimax'"):
            validate_modes(tampered)

    reg = ProviderRegistry(modes=base_modes, env={"MINIMAX_API_KEY": "mm-test", "GEMINI_API_KEY": "gm-test", "GEMINI_MODEL_ID": "gemini-3.8-flash"})
    for role in sorted(AUTHOR_ROLES):
        assert reg.resolve_role_chain(role) == ["minimax"]


def test_m4_pricing_all_three_paths_with_cached_tokens(monkeypatch) -> None:
    from backend import cli as cli_mod
    from backend.factory.synthesizer import (
        BlindDualHeadSynthesizer,
        estimate_cost_usd,
        estimate_synth_cost_usd,
    )

    # 100k prompt tokens (40k cached @ $0.05/1M + 60k uncached @ $0.80/1M) + 20k output @ $3.10/1M
    # = 0.002 + 0.048 + 0.062 = $0.112
    expected_usd = 0.112
    fake_usage = SimpleNamespace(
        prompt_tokens=100_000,
        completion_tokens=20_000,
        prompt_tokens_details=SimpleNamespace(cached_tokens=40_000),
        completion_tokens_details=SimpleNamespace(reasoning_tokens=5_000),
    )
    fake_resp = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'), finish_reason="stop")],
        usage=fake_usage,
    )

    monkeypatch.delenv("MINIMAX_SYNTH_PRICE_INPUT_PER_MTOK", raising=False)
    monkeypatch.delenv("MINIMAX_SYNTH_PRICE_OUTPUT_PER_MTOK", raising=False)
    monkeypatch.delenv("MINIMAX_SYNTH_PRICE_CACHED_INPUT_PER_MTOK", raising=False)

    # Path 1: providers.py (ProviderRegistry)
    reg = ProviderRegistry(
        modes=load_modes(),
        env={"MINIMAX_API_KEY": "mm-test", "MINIMAX_SYNTH_MODEL": "MiniMax-M4"},
        client_factory=lambda *_: _FakeClient(lambda **kw: fake_resp),
    )
    assert reg.estimate_provider_cost("minimax", 100_000, 20_000, model="MiniMax-M4", cached_tokens=40_000) == pytest.approx(expected_usd)
    res = reg.call_role("router", [{"role": "user", "content": "route"}], override_chain=["minimax"])
    assert res.ok
    assert res.model == "MiniMax-M4"
    assert res.cached_tokens == 40_000
    assert res.cost_usd == pytest.approx(expected_usd)

    # Path 2: synthesizer.py (estimate_synth_cost_usd, estimate_cost_usd, _record_completion_telemetry)
    assert estimate_synth_cost_usd(100_000, 20_000, model="MiniMax-M4", cached_tokens=40_000) == pytest.approx(expected_usd)
    assert estimate_cost_usd(100_000, 20_000, model="MiniMax-M4", cached_tokens=40_000) == pytest.approx(expected_usd)
    tel: dict = {}
    BlindDualHeadSynthesizer._record_completion_telemetry(fake_resp, "MiniMax-M4", tel)
    assert tel["cachedTokens"] == 40_000
    assert tel["costUsd"] == pytest.approx(expected_usd)

    # Path 3: cli.py report pricing
    report_md = cli_mod._render_eval_report(
        [
            {
                "slug": "click-demo-m4",
                "evalModel": "MiniMax-M4",
                "evalRecordedAt": "2026-12-05T00:00:00Z",
                "validation": {"p2pTotal": 100},
                "evalMatrix": [
                    {
                        "reasoningEffort": "medium",
                        "reward": 1.0,
                        "f2pPassed": 5,
                        "f2pTotal": 5,
                        "promptTokens": 100_000,
                        "completionTokens": 20_000,
                        "reasoningTokens": 5_000,
                        "cachedTokens": 40_000,
                        "latencyMs": 1000,
                        "costUsd": expected_usd,
                        "outcome": "solved",
                    }
                ],
            }
        ]
    )
    assert "$0.80 / 1M input ($0.05 / 1M cached reads) and $3.10 / 1M output" in report_md
    assert "$0.1120" in report_md
