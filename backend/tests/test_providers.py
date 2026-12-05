"""H7 ProviderRegistry unit tests covering all 8 provider/cap/misconfig/lock cases."""

from __future__ import annotations

import copy
from types import SimpleNamespace

import pytest

from backend.factory.governance.modes import load_modes, validate_modes
from backend.factory.providers import (
    ANTHROPIC_FALLBACK_BETAS,
    AUTHOR_ROLES,
    AnthropicCompatClient,
    AnthropicRefusalError,
    OpenAIShapingClient,
    ProviderRegistry,
    make_client,
    resolve_env_provider,
    resolve_role_provider_and_model,
    same_model_all_roles,
    trim_groq_messages,
)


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
    monkeypatch.delenv("MINIMAX_M4_PRICE_INPUT_PER_MTOK", raising=False)
    monkeypatch.delenv("MINIMAX_M4_PRICE_OUTPUT_PER_MTOK", raising=False)
    monkeypatch.delenv("MINIMAX_M4_PRICE_CACHED_INPUT_PER_MTOK", raising=False)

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


# ---------------------------------------------------------------------------
# Phase B: judge-selectable LLM providers (OpenAI & Anthropic Claude) mocks
# ---------------------------------------------------------------------------


def test_llm_provider_selection_precedence_and_same_model_flag() -> None:
    # Default unset -> byte-identical MiniMax + Gemini routing
    default_env = {
        "MINIMAX_API_KEY": "mm-key",
        "MINIMAX_SYNTH_MODEL": "MiniMax-M3",
        "MINIMAX_MODEL": "MiniMax-M3.1-Flash",
        "GEMINI_API_KEY": "gm-key",
        "GEMINI_MODEL_ID": "gemini-3.8-flash",
    }
    assert resolve_env_provider("head0", default_env) is None
    assert resolve_role_provider_and_model("head0", env=default_env) == ("minimax", "MiniMax-M3")
    assert resolve_role_provider_and_model("router", env=default_env) == ("gemini", "gemini-3.8-flash")
    assert resolve_role_provider_and_model("eval", env=default_env) == ("minimax", "MiniMax-M3.1-Flash")
    assert same_model_all_roles(env=default_env) is False

    # LLM_PROVIDER applies to all roles unless per-role override sets another provider
    byom_env = {
        "LLM_PROVIDER": "openai",
        "LLM_EVAL_PROVIDER": "anthropic",
        "OPENAI_API_KEY": "sk-oa",
        "OPENAI_MODEL": "gpt-5",
        "OPENAI_PRICE_INPUT_PER_MTOK": "1.25",
        "OPENAI_PRICE_OUTPUT_PER_MTOK": "10.0",
        "ANTHROPIC_API_KEY": "sk-ant",
        "ANTHROPIC_MODEL": "claude-sonnet-5-5",
    }
    assert resolve_env_provider("head0", byom_env) == "openai"
    assert resolve_env_provider("judge", byom_env) == "openai"
    assert resolve_env_provider("eval", byom_env) == "anthropic"
    reg = ProviderRegistry(modes=load_modes(), env=byom_env)
    assert reg.resolve_role_chain("head0") == ["openai"]
    assert reg.resolve_role_chain("judge") == ["openai"]
    assert reg.resolve_role_chain("eval") == ["anthropic"]
    assert same_model_all_roles(env=byom_env) is False

    # Same single OpenAI model across author, checker/judge, and eval -> sameModelAllRoles: True
    mono_env = {
        "LLM_PROVIDER": "openai",
        "OPENAI_API_KEY": "sk-oa",
        "OPENAI_MODEL": "gpt-5",
        "OPENAI_PRICE_INPUT_PER_MTOK": "1.25",
        "OPENAI_PRICE_OUTPUT_PER_MTOK": "10.0",
    }
    assert same_model_all_roles(env=mono_env) is True


def test_openai_and_anthropic_misconfigured_paths() -> None:
    modes = load_modes()

    # Missing OPENAI_API_KEY
    reg1 = ProviderRegistry(
        modes=modes,
        env={"LLM_PROVIDER": "openai", "OPENAI_MODEL": "gpt-5", "OPENAI_PRICE_INPUT_PER_MTOK": "1", "OPENAI_PRICE_OUTPUT_PER_MTOK": "2"},
    )
    res1 = reg1.call_role("judge", [{"role": "user", "content": "hi"}])
    assert not res1.ok
    assert res1.hops[0].status == "provider_misconfigured"

    # Missing OPENAI_MODEL (no hardcoded default)
    reg2 = ProviderRegistry(
        modes=modes,
        env={"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "sk-oa", "OPENAI_PRICE_INPUT_PER_MTOK": "1", "OPENAI_PRICE_OUTPUT_PER_MTOK": "2"},
    )
    res2 = reg2.call_role("judge", [{"role": "user", "content": "hi"}])
    assert not res2.ok
    assert res2.hops[0].status == "provider_misconfigured"

    # Missing or non-positive OPENAI_PRICE_*
    reg3 = ProviderRegistry(modes=modes, env={"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "sk-oa", "OPENAI_MODEL": "gpt-5"})
    res3 = reg3.call_role("judge", [{"role": "user", "content": "hi"}])
    assert not res3.ok
    assert res3.hops[0].status == "provider_misconfigured"

    # Missing ANTHROPIC_API_KEY in synthetic env
    reg4 = ProviderRegistry(modes=modes, env={"LLM_PROVIDER": "anthropic", "ANTHROPIC_MODEL": "claude-sonnet-5-5"})
    res4 = reg4.call_role("judge", [{"role": "user", "content": "hi"}])
    assert not res4.ok
    assert res4.hops[0].status == "provider_misconfigured"

    # Unknown LLM_PROVIDER
    reg5 = ProviderRegistry(modes=modes, env={"LLM_PROVIDER": "unknown_vendor"})
    res5 = reg5.call_role("judge", [{"role": "user", "content": "hi"}])
    assert not res5.ok
    assert res5.hops[0].status == "provider_misconfigured"


def test_openai_param_shaping_and_base_url_forwarding() -> None:
    seen_factory: list[tuple[str, str, str, float]] = []
    captured_kwargs: list[dict] = []

    def _handler(**kwargs):
        captured_kwargs.append(dict(kwargs))
        return _fake_resp('{"verdict": "accept"}', p_tok=500, c_tok=100)

    def _factory(prov: str, key: str, base_url: str, timeout: float):
        seen_factory.append((prov, key, base_url, timeout))
        return _FakeClient(_handler)

    env_reasoning = {
        "LLM_PROVIDER": "openai",
        "OPENAI_API_KEY": "sk-oa",
        "OPENAI_BASE_URL": "https://compat.local/v1",
        "OPENAI_MODEL": "gpt-5",
        "OPENAI_PRICE_INPUT_PER_MTOK": "1.25",
        "OPENAI_PRICE_OUTPUT_PER_MTOK": "10.0",
    }
    reg = ProviderRegistry(modes=load_modes(), env=env_reasoning, client_factory=_factory)
    client = make_client("head0", env=env_reasoning, registry=reg)
    assert isinstance(client, OpenAIShapingClient)
    client.chat.completions.create(
        model="gpt-5",
        messages=[{"role": "user", "content": "x"}],
        temperature=0.2,
        max_tokens=4000,
        reasoning_effort="medium",
        thinking={"type": "enabled"},
        top_k=5,
        reasoning_split=True,
    )
    assert seen_factory[0][:3] == ("openai", "sk-oa", "https://compat.local/v1")
    k0 = captured_kwargs[-1]
    assert k0["max_completion_tokens"] == 4000
    assert "max_tokens" not in k0
    assert "temperature" not in k0
    for mm_key in ("thinking", "top_k", "reasoning_split"):
        assert mm_key not in k0

    # Non-reasoning chat model drops reasoning_effort and keeps max_tokens + temperature
    client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": "y"}],
        temperature=0.1,
        max_tokens=2048,
        reasoning_effort="low",
    )
    k1 = captured_kwargs[-1]
    assert k1["max_tokens"] == 2048
    assert k1["temperature"] == 0.1
    assert "reasoning_effort" not in k1
    assert "max_completion_tokens" not in k1


def test_anthropic_param_shaping_streaming_refusal_fallback_and_cached_tokens() -> None:
    calls: list[tuple[str, dict]] = []

    def _make_anthropic_raw(
        *,
        served_model: str = "claude-sonnet-5-5-fallback",
        stop_reason: str = "end_turn",
        blocks=None,
    ):
        if blocks is None:
            blocks = [
                SimpleNamespace(type="thinking", thinking="internal trace"),
                SimpleNamespace(type="text", text='{"ok": true}'),
            ]
        msg = SimpleNamespace(
            model=served_model,
            stop_reason=stop_reason,
            content=blocks,
            usage=SimpleNamespace(
                input_tokens=100_000,
                output_tokens=10_000,
                cache_read_input_tokens=25_000,
            ),
        )

        class _StreamCtx:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def get_final_message(self):
                return msg

        class _BetaMsgs:
            def create(self, **kwargs):
                calls.append(("beta.create", dict(kwargs)))
                return msg

            def stream(self, **kwargs):
                calls.append(("beta.stream", dict(kwargs)))
                return _StreamCtx()

        return SimpleNamespace(
            messages=SimpleNamespace(create=lambda **kw: msg),
            beta=SimpleNamespace(messages=_BetaMsgs()),
        )

    env = {
        "LLM_PROVIDER": "anthropic",
        "ANTHROPIC_API_KEY": "sk-ant-test",
        "ANTHROPIC_MODEL": "claude-opus-5-5",
    }

    # 1. Normal call (<=16000 max_tokens): system extraction, prefill stripped, no temp/top_p/top_k/thinking, served model recorded
    raw_ok = _make_anthropic_raw(served_model="claude-sonnet-5-5-served")
    reg = ProviderRegistry(modes=load_modes(), env=env, client_factory=lambda *_: raw_ok)
    res = reg.call_role(
        "judge",
        [
            {"role": "system", "content": "Be strict."},
            {"role": "user", "content": "Review candidate."},
            {"role": "assistant", "content": "{prefill"},
        ],
        temperature=0.3,
        max_tokens=8000,
        json_mode=True,
    )
    assert res.ok
    assert res.provider == "anthropic"
    assert res.model == "claude-sonnet-5-5-served"
    assert res.hops[0].model == "claude-sonnet-5-5-served"
    assert res.content == '{"ok": true}'
    assert res.prompt_tokens == 100_000
    assert res.completion_tokens == 10_000
    assert res.cached_tokens == 25_000

    method, sent = calls[-1]
    assert method == "beta.create"
    assert sent["system"] == "Be strict."
    assert sent["messages"] == [{"role": "user", "content": "Review candidate."}]
    assert sent["output_config"] == {"effort": "medium"}
    assert sent["betas"] == list(ANTHROPIC_FALLBACK_BETAS)
    assert sent["fallbacks"] == "default"
    for forbidden in ("temperature", "top_p", "top_k", "thinking", "budget_tokens", "response_format", "reasoning_effort"):
        assert forbidden not in sent

    # 2. Streaming triggered when max_tokens > 16000
    compat = AnthropicCompatClient(raw_ok)
    compat.chat.completions.create(
        model="claude-opus-5-5",
        messages=[{"role": "user", "content": "long response"}],
        max_tokens=24000,
        reasoning_effort="xhigh",
    )
    method2, sent2 = calls[-1]
    assert method2 == "beta.stream"
    assert sent2["output_config"] == {"effort": "high"}

    # 3. stop_reason == "refusal" -> AnthropicRefusalError -> ProviderHop(status="provider_error")
    raw_refusal = _make_anthropic_raw(stop_reason="refusal", blocks=[])
    reg_ref = ProviderRegistry(modes=load_modes(), env=env, client_factory=lambda *_: raw_refusal)
    res_ref = reg_ref.call_role("judge", [{"role": "user", "content": "refuse"}], max_tokens=4096)
    assert not res_ref.ok
    assert res_ref.hops[0].status == "provider_error"
    assert "AnthropicRefusalError" in res_ref.hops[0].reason


def test_openai_and_anthropic_cost_maths_caps_and_ledger(tmp_path) -> None:
    from backend.factory.governance.ledger import append_event, create_ledger_header

    modes = load_modes()
    assert modes["budgets"]["openai"]["totalCapUsd"] == pytest.approx(2.0)
    assert modes["budgets"]["anthropic"]["totalCapUsd"] == pytest.approx(2.0)

    # Anthropic default pricing: Opus 5.5 ($4/$20/$0.20) & Sonnet 5.5 ($2/$10/$0.10)
    reg = ProviderRegistry(
        modes=modes,
        env={
            "ANTHROPIC_API_KEY": "sk-ant",
            "OPENAI_API_KEY": "sk-oa",
            "OPENAI_MODEL": "gpt-5",
            "OPENAI_PRICE_INPUT_PER_MTOK": "2.00",
            "OPENAI_PRICE_OUTPUT_PER_MTOK": "8.00",
            "OPENAI_PRICE_CACHED_INPUT_PER_MTOK": "0.20",
        },
    )
    # Opus: 100k prompt (40k cached @ $0.20 + 60k uncached @ $4.00) + 10k out @ $20.00 = 0.008 + 0.24 + 0.20 = $0.448
    assert reg.estimate_provider_cost(
        "anthropic", 100_000, 10_000, model="claude-opus-5-5", cached_tokens=40_000
    ) == pytest.approx(0.448)
    # Sonnet: 100k prompt (40k cached @ $0.10 + 60k uncached @ $2.00) + 10k out @ $10.00 = 0.004 + 0.12 + 0.10 = $0.224
    assert reg.estimate_provider_cost(
        "anthropic", 100_000, 10_000, model="claude-sonnet-5-5", cached_tokens=40_000
    ) == pytest.approx(0.224)
    # OpenAI: 100k prompt (50k cached @ $0.20 + 50k uncached @ $2.00) + 10k out @ $8.00 = 0.01 + 0.10 + 0.08 = $0.19
    assert reg.estimate_provider_cost(
        "openai", 100_000, 10_000, model="gpt-5", cached_tokens=50_000
    ) == pytest.approx(0.19)

    # Enforce $2.00 cap on OpenAI and Anthropic
    ok_oa, st_oa, _ = reg.reserve_call("openai", 1.50)
    assert ok_oa and st_oa is None
    blocked_oa, st_blk, _ = reg.reserve_call("openai", 0.60)
    assert not blocked_oa and st_blk == "provider_cap"

    ok_ant, st_ant, _ = reg.reserve_call("anthropic", 1.80)
    assert ok_ant and st_ant is None
    blocked_ant, st_ant_blk, _ = reg.reserve_call("anthropic", 0.30)
    assert not blocked_ant and st_ant_blk == "provider_cap"

    # Ledger accumulates openaiCostUsd & anthropicCostUsd
    ledger = create_ledger_header(run_id="run-byom", profile="click", base_commit="abc")
    append_event(ledger, {"proposalId": "item-01", "agent": "router", "provider": "openai", "model": "gpt-5", "costUsd": 0.25})
    append_event(ledger, {"proposalId": "item-01", "agent": "judge", "provider": "anthropic", "model": "claude-sonnet-5-5", "costUsd": 0.12})
    assert ledger["openaiCostUsd"] == pytest.approx(0.25)
    assert ledger["anthropicCostUsd"] == pytest.approx(0.12)


def test_all_three_call_sites_route_through_make_client(monkeypatch) -> None:
    from backend.factory import providers as prov_mod
    from backend.factory import synthesizer as synth_mod
    from backend.factory.profile import load_profile
    from backend.factory.tasktypes import bugsmith as bug_mod
    from backend.factory.tasktypes import reporter as rep_mod

    roles_seen: list[str] = []
    fake_client = _FakeClient(lambda **kw: _fake_resp('{"title": "Bug", "summary": "S", "environment": "E", "stepsToReproduce": ["1", "2"], "expected": "X", "actual": "Y", "impact": "Z", "instructionMd": "## Summary\\nS\\n\\n## Environment\\nE\\n\\n## Steps to reproduce\\n1. Run\\n\\n## Expected\\nX\\n\\n## Actual\\nY\\n\\n## Impact\\nZ"}'))

    def _spy_make_client(role: str, **kwargs):
        roles_seen.append(role)
        return fake_client

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5")
    monkeypatch.setenv("OPENAI_PRICE_INPUT_PER_MTOK", "1.0")
    monkeypatch.setenv("OPENAI_PRICE_OUTPUT_PER_MTOK", "2.0")

    monkeypatch.setattr(synth_mod, "make_client", _spy_make_client)
    monkeypatch.setattr(rep_mod, "make_client", _spy_make_client)

    # Call site 1: synthesizer._build_client
    synth = synth_mod.BlindDualHeadSynthesizer(timeout_seconds=10.0)
    assert synth._build_client("eval") is fake_client

    # Call site 2: tasktypes/reporter.generate_bug_report
    profile = load_profile("click")
    cand = bug_mod.BugCandidate(
        target_file="src/click/core.py",
        target_qualname="Command.main",
        target_span=(1, 10),
        base_patch="diff --git a/src/click/core.py b/src/click/core.py\n",
        fix_patch="diff --git a/src/click/core.py b/src/click/core.py\n",
        bug_notes="missing guard",
        bug_category="missing_guard",
    )
    res_rep = rep_mod.generate_bug_report(cand, profile=profile, dimension="constraints", public_api_exports={"Command"})
    assert "headR" in roles_seen
    assert "eval" in roles_seen
    assert res_rep.model_used == "gpt-5"

    # Call site 3: providers.make_client builds OpenAIShapingClient directly
    monkeypatch.undo()
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5")
    monkeypatch.setenv("OPENAI_PRICE_INPUT_PER_MTOK", "1.0")
    monkeypatch.setenv("OPENAI_PRICE_OUTPUT_PER_MTOK", "2.0")
    built = prov_mod.make_client("head0", timeout_sec=15.0)
    assert isinstance(built, OpenAIShapingClient)


def test_demo_mode_starts_with_zero_keys(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from backend.app.main import app

    for key_var in (
        "MINIMAX_API_KEY",
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "LLM_PROVIDER",
        "LLM_AUTHOR_PROVIDER",
        "LLM_CHECKER_PROVIDER",
        "LLM_EVAL_PROVIDER",
    ):
        monkeypatch.delenv(key_var, raising=False)

    client = TestClient(app)
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_tasks = client.get("/api/tasks")
    assert r_tasks.status_code == 200
    assert len(r_tasks.json()["tasks"]) >= 11

    r_gen = client.post(
        "/api/factory/generate",
        json={"repo": "click", "dimension": "constraints", "demoMode": True},
    )
    assert r_gen.status_code == 200
    assert r_gen.json()["fallbackUsed"] is True


def test_s11_env_example_separates_m3_and_m4_prices(monkeypatch) -> None:
    import pathlib

    from backend import cli as cli_mod
    from backend.factory.synthesizer import estimate_synth_cost_usd

    root = pathlib.Path(__file__).resolve().parents[2]
    env_vars: dict[str, str] = {}
    for raw in (root / ".env.example").read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env_vars[k.strip()] = v.strip().strip('"').strip("'")
        monkeypatch.setenv(k.strip(), env_vars[k.strip()])

    reg = ProviderRegistry(modes=load_modes(), env=env_vars)
    assert reg.estimate_provider_cost("minimax", 1_000_000, 0, model="MiniMax-M3") == pytest.approx(0.30)
    assert reg.estimate_provider_cost("minimax", 1_000_000, 0, model="MiniMax-M4") == pytest.approx(0.80)

    assert estimate_synth_cost_usd(1_000_000, 0, model="MiniMax-M3") == pytest.approx(0.30)
    assert estimate_synth_cost_usd(1_000_000, 0, model="MiniMax-M4") == pytest.approx(0.80)

    m3_rep = cli_mod._render_eval_report(
        [{"slug": "s-m3", "evalModel": "MiniMax-M3", "validation": {"p2pTotal": 1}, "evalMatrix": []}]
    )
    m4_rep = cli_mod._render_eval_report(
        [{"slug": "s-m4", "evalModel": "MiniMax-M4", "validation": {"p2pTotal": 1}, "evalMatrix": []}]
    )
    assert "$0.30 / 1M input" in m3_rep
    assert "$0.80 / 1M input" in m4_rep


def test_s11_llm_provider_minimax_matches_unset() -> None:
    modes = load_modes()
    cal = {"providers": {"gemini": {"byType": {"feature": {"recall": 0.9, "cleanAcceptRate": 0.9}}}}}
    base_env = {
        "MINIMAX_API_KEY": "mm-test",
        "GEMINI_API_KEY": "gm-test",
        "GEMINI_MODEL_ID": "gemini-3.8-flash",
    }
    explicit_env = {**base_env, "LLM_PROVIDER": "minimax"}

    assert resolve_env_provider("router", explicit_env) is None
    assert resolve_env_provider("judge", explicit_env) is None

    reg_unset = ProviderRegistry(modes=modes, env=base_env, calibration=cal)
    reg_minimax = ProviderRegistry(modes=modes, env=explicit_env, calibration=cal)
    assert reg_minimax.resolve_role_chain("router") == ["gemini", "minimax"]
    assert reg_minimax.resolve_role_chain("judge") == reg_unset.resolve_role_chain("judge")

    reg_unset_uncal = ProviderRegistry(modes=modes, env=base_env)
    reg_minimax_uncal = ProviderRegistry(modes=modes, env=explicit_env)
    assert reg_minimax_uncal.resolve_role_chain("judge") == reg_unset_uncal.resolve_role_chain("judge")


def test_s11_minimax_529_retries_and_429_stops_batch(monkeypatch, tmp_path) -> None:
    import json
    from types import SimpleNamespace

    import backend.cli as cli_mod
    from backend.factory.blueprints import BLUEPRINTS
    from backend.factory.profile import load_profile
    from backend.factory.providers import MiniMaxRetryClient, call_with_minimax_retry

    class _StatusError(Exception):
        def __init__(self, msg: str, status_code: int) -> None:
            super().__init__(msg)
            self.status_code = status_code

    # 1. 529 retries twice with ~15s and ~45s and then succeeds
    sleeps: list[float] = []
    attempts = {"n": 0}

    def _flaky_529(**kwargs):
        attempts["n"] += 1
        if attempts["n"] <= 2:
            raise _StatusError(
                "Error code: 529 - The server cluster is currently under high load.", 529
            )
        return _fake_resp('{"ok": true}', p_tok=500, c_tok=100)

    reg = ProviderRegistry(
        modes=load_modes(),
        env={"MINIMAX_API_KEY": "mm-test", "MINIMAX_SYNTH_MODEL": "MiniMax-M4"},
        sleep_fn=sleeps.append,
        client_factory=lambda *_: _FakeClient(_flaky_529),
    )
    res = reg.call_role("head0", [{"role": "user", "content": "propose"}])
    assert res.ok is True
    assert res.retries == 2
    assert len(sleeps) == 2
    assert 12.0 <= sleeps[0] <= 18.0
    assert 38.0 <= sleeps[1] <= 52.0

    # 2. 429 Token Plan / usage limit never retries and stops _cmd_generate_propose batch
    sleeps_429: list[float] = []
    prop_calls = {"n": 0}

    def _always_429(**kwargs):
        prop_calls["n"] += 1
        raise _StatusError(
            "Error code: 429 - Token Plan usage limit reached: Upgrade your Token Plan or purchase Credits. (2056)",
            429,
        )

    retry_client = MiniMaxRetryClient(_FakeClient(_always_429), sleep_fn=sleeps_429.append)
    with pytest.raises(Exception, match="Token Plan"):
        call_with_minimax_retry(lambda: _always_429(), sleep_fn=sleeps_429.append)
    assert sleeps_429 == []
    prop_calls["n"] = 0

    monkeypatch.setenv("MINIMAX_API_KEY", "mm-test")
    monkeypatch.setenv("MINIMAX_SYNTH_MODEL", "MiniMax-M4")
    from backend.factory.synthesizer import BlindDualHeadSynthesizer
    from backend.factory.cartographer import RepoCartographer

    prof = load_profile("click")
    cart = RepoCartographer(profile=prof)
    synth = BlindDualHeadSynthesizer(cartographer=cart, profile=prof)
    monkeypatch.setattr(synth, "_build_client", lambda role="head0": retry_client)

    out_ledger = tmp_path / "m4-429.json"
    args = cli_mod.build_parser().parse_args(
        [
            "generate",
            "--profile",
            "click",
            "--propose",
            "3",
            "--live",
            "--orchestrated",
            "--model",
            "MiniMax-M4",
            "--ledger-out",
            str(out_ledger),
        ]
    )
    rc = cli_mod._cmd_generate_propose(
        args,
        output_dir=tmp_path / "tasks",
        cartographer=cart,
        verifier=SimpleNamespace(repo_path=cart.repo_path, base_commit=prof.base_commit),
        synthesizer=synth,
        packager=SimpleNamespace(),
        p2p_files=["tests/test_basic.py"],
        p2p_checksums={"tests/test_basic.py": "abc"},
        integrity={"p2p_expected_passed": 1},
    )
    assert rc == 1
    assert sleeps_429 == []
    assert prop_calls["n"] == 1
    written = json.loads(out_ledger.read_text(encoding="utf-8"))
    assert len(written["entries"]) == 1
    assert written["entries"][0]["retries"] == 0
    head0_ev = [e for e in written["events"] if e.get("agent") == "head0"][0]
    assert head0_ev["retries"] == 0
    assert head0_ev["model"] == "MiniMax-M4"
