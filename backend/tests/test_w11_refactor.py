"""W11 offline tests: AST smell detection, refactor metrics/deltas, fb_structure, helper-P2P mutations, RefactorSpecialist & packaging."""

from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.schemas import ValidationEvidence  # noqa: E402
from backend.factory.agents.specialists import RefactorSpecialist  # noqa: E402
from backend.factory.blueprints import FeatureContract, TaskBlueprint  # noqa: E402
from backend.factory.cartographer import RepoCartographer  # noqa: E402
from backend.factory.packager import FB_STRUCTURE_PY, HarborPackager, build_integrity_manifest  # noqa: E402
from backend.factory.profile import load_profile  # noqa: E402
from backend.factory.synthesizer import validate_proposed_contract  # noqa: E402
from backend.factory.tasktypes.smells import compute_code_metrics, detect_smells  # noqa: E402
from backend.factory.verifier import WorktreeVerifier  # noqa: E402


def _make_click_wrap_text_refactor_patch(verifier: WorktreeVerifier) -> tuple[str, str]:
    """Build a valid unified diff extracting `expand_wrap_text` in src/click/formatting.py."""
    wt = verifier._create_worktree(prefix="forgebench-wt-w11test-")
    try:
        target = wt / "src" / "click" / "formatting.py"
        orig = target.read_text(encoding="utf-8")
        helper_def = (
            "def expand_wrap_text(text: str, expand_tabs: bool = True) -> str:\n"
            "    if not text:\n"
            '        return ""\n'
            "    if expand_tabs:\n"
            "        return text.expandtabs()\n"
            "    return text\n\n\n"
        )
        old_stmt = "    text = text.expandtabs()"
        assert old_stmt in orig, "Expected baseline expandtabs line in src/click/formatting.py"
        updated = orig.replace("def wrap_text(", helper_def + "def wrap_text(", 1).replace(
            old_stmt, "    text = expand_wrap_text(text, True)", 1
        )
        target.write_text(updated, encoding="utf-8")
        diff_proc = subprocess.run(
            ["git", "diff", "src/click/formatting.py"],
            cwd=wt,
            capture_output=True,
            text=True,
            check=True,
        )
        return diff_proc.stdout, orig
    finally:
        verifier._cleanup_worktree(wt)


def test_detect_smells_click_and_marshmallow_and_seen_sites() -> None:
    prof_click = load_profile("click")
    cart_click = RepoCartographer(profile=prof_click)
    smells_click = detect_smells(cart_click, prof_click, "constraints", max_candidates=6)
    assert smells_click, "Expected ranked AST smells in click/constraints"
    assert smells_click[0].kind == "duplicate_block"
    assert smells_click[0].clone_stmt_count >= 5
    assert smells_click[0].source_excerpt

    seen = {(smells_click[0].target_file, smells_click[0].primary_qualname)}
    smells_filtered = detect_smells(
        cart_click, prof_click, "constraints", seen_sites=seen, max_candidates=6
    )
    assert all((s.target_file, s.primary_qualname) not in seen for s in smells_filtered)

    prof_marsh = load_profile("marshmallow")
    cart_marsh = RepoCartographer(profile=prof_marsh)
    smells_marsh = detect_smells(cart_marsh, prof_marsh, "param_types", max_candidates=6)
    assert smells_marsh, "Expected ranked AST smells in marshmallow/param_types"
    assert smells_marsh[0].primary_qualname


def test_compute_code_metrics_and_refactor_deltas_and_helper_p2p_mutations() -> None:
    src = (
        "# comment\n"
        "def foo(x: int) -> int:\n"
        "    if x > 0 and x < 10:\n"
        "        return x\n"
        "    return 0\n"
    )
    metrics = compute_code_metrics(src)
    assert metrics["lines"] == 4
    assert metrics["branches"] == 2

    prof = load_profile("click")
    verifier = WorktreeVerifier(profile=prof)
    patch_diff, _ = _make_click_wrap_text_refactor_patch(verifier)

    deltas = verifier.compute_refactor_deltas(patch_diff)
    assert deltas["linesDelta"] == deltas["linesAfter"] - deltas["linesBefore"]
    assert deltas["branchesDelta"] == deltas["branchesAfter"] - deltas["branchesBefore"]
    assert deltas["branchesDelta"] >= 2

    # Verify fb_structure works inside evaluate_patch_in_worktree
    test_py = (
        "def test_structure_and_behavior():\n"
        "    import fb_structure\n"
        "    from click.formatting import expand_wrap_text\n"
        "    assert fb_structure.calls('click.formatting', 'wrap_text', 'expand_wrap_text')\n"
        "    sig = fb_structure.signature_of('click.formatting', 'expand_wrap_text')\n"
        "    assert sig['paramNames'] == ['text', 'expand_tabs']\n"
        "    assert expand_wrap_text('a\\tb') == 'a       b'\n"
        "    assert expand_wrap_text('') == ''\n"
    )
    p2p_files = ["tests/test_formatting.py"]
    wt = verifier._create_worktree(prefix="forgebench-wt-chk-")
    try:
        checksums = verifier.compute_p2p_checksums(wt, p2p_files)
    finally:
        verifier._cleanup_worktree(wt)

    nop_r = verifier.evaluate_patch_in_worktree(
        feature_patch=None,
        test_feature_py=test_py,
        fail_to_pass_nodes=["tests/test_feature.py::test_structure_and_behavior"],
        p2p_files=p2p_files,
        p2p_checksums=checksums,
        run_p2p=False,
        extra_test_files={"fb_structure.py": FB_STRUCTURE_PY},
    )
    assert nop_r.reward == 0.0

    ora_r = verifier.evaluate_patch_in_worktree(
        feature_patch=patch_diff,
        test_feature_py=test_py,
        fail_to_pass_nodes=["tests/test_feature.py::test_structure_and_behavior"],
        p2p_files=p2p_files,
        p2p_checksums=checksums,
        run_p2p=True,
        extra_test_files={"fb_structure.py": FB_STRUCTURE_PY},
    )
    assert ora_r.reward == 1.0
    assert ora_r.p2p_sha256_verified

    mutants = verifier.run_helper_p2p_mutation_check(
        patch_diff,
        p2p_files=p2p_files,
        helper_symbols=["expand_wrap_text"],
        max_mutants=6,
    )
    assert mutants, "Expected AST mutants inside expand_wrap_text body"
    assert any(m.killed for m in mutants), f"Expected existing formatting P2P tests to kill helper mutants: {mutants}"


def test_refactor_contract_gate_specialist_precondition_and_packager_roundtrip(tmp_path: pathlib.Path) -> None:
    prof = load_profile("click")
    cart = RepoCartographer(profile=prof)

    valid_instr = (
        "## Context\nExtract inline tab expansion logic into a single helper.\n\n"
        "## Interface\n```python\ndef expand_wrap_text(text: str, expand_tabs: bool = True) -> str:\n    ...\n```\n\n"
        "## Call Sites\nUpdate `wrap_text` in `src/click/formatting.py` to delegate.\n\n"
        "## Acceptance criteria\n"
        "1. `wrap_text` delegates to `expand_wrap_text` without changing output.\n"
        "2. All existing formatting tests remain green.\n"
        "3. Extracted helper isolates tab-expansion logic cleanly.\n\n"
        "## Grading Rules\nModify files strictly inside `src/click/`.\n"
    )
    contract = FeatureContract(
        task_id="click-refactor-expand-wrap-text",
        slug="click-refactor-expand-wrap-text",
        title="Extract expand_wrap_text helper in formatting",
        dimension="formatting",
        task_type="refactor",
        instruction_style="technical",
        target_modules=["src/click/formatting.py"],
        proposed_symbols=["expand_wrap_text"],
        public_api_contract=["expand_wrap_text(text: str, expand_tabs: bool = True) -> str"],
        error_contracts=["Preserve existing wrap_text error behavior"],
        interface=["click.formatting.expand_wrap_text(text: str, expand_tabs: bool = True) -> str"],
        acceptance_criteria=[
            "1. wrap_text delegates cleanly.",
            "2. Existing formatting tests pass.",
            "3. Reduced inline logic in caller.",
        ],
        instruction_md=valid_instr,
        non_goals=["Do not alter public wrap_text signature."],
    )
    ok_c, errs, _ = validate_proposed_contract(contract, "formatting", cart, [], profile=prof)
    assert ok_c and errs == [], f"Unexpected contract gate errors: {errs}"

    private_contract = contract.model_copy(update={"proposed_symbols": ["_private_helper"]})
    ok_p, priv_errs, _ = validate_proposed_contract(
        private_contract, "formatting", cart, [], profile=prof
    )
    assert not ok_p and any("public Python identifier" in e for e in priv_errs)

    spec = RefactorSpecialist(profile=prof, cartographer=cart)
    from backend.factory.orchestrator import Candidate  # noqa: PLC0415

    assert spec.precondition(Candidate(task_type="refactor", contract=contract)).passed
    assert not spec.precondition(Candidate(task_type="refactor", contract=private_contract)).passed

    verifier = WorktreeVerifier(profile=prof)
    patch_diff, _ = _make_click_wrap_text_refactor_patch(verifier)
    deltas = verifier.compute_refactor_deltas(patch_diff)
    bp = TaskBlueprint(
        contract=contract,
        difficulty="medium",
        tags=["refactor"],
        feature_patch=patch_diff,
        test_feature_py="def test_smoke():\n    assert True\n",
        fail_to_pass=["tests/test_feature.py::test_smoke"],
    )
    packager = HarborPackager(profile=prof)
    wt = verifier._create_worktree(prefix="forgebench-wt-pkg-")
    try:
        integrity = build_integrity_manifest(
            wt, base_commit=prof.base_commit, p2p_expected_passed=10
        )
    finally:
        verifier._cleanup_worktree(wt)

    pkg_dir = packager.write_package(
        output_dir=tmp_path,
        blueprint=bp,
        feature_patch=patch_diff,
        test_feature_py=bp.test_feature_py,
        fail_to_pass=bp.fail_to_pass,
        p2p_files=["tests/test_formatting.py"],
        p2p_checksums={},
        integrity=integrity,
        extra_tags=["generated", "refactor"],
        extra_metadata={
            "refactor_site": "src/click/formatting.py::wrap_text",
            "smell_kind": "high_branch",
            "refactor_lines_delta": deltas["linesDelta"],
            "refactor_branches_delta": deltas["branchesDelta"],
            "refactor_metrics": deltas,
        },
    )
    assert (pkg_dir / "tests" / "fb_structure.py").is_file()
    detail = packager.load_package_detail(
        pkg_dir,
        bp,
        ValidationEvidence(
            harborLintPassed=True,
            nopReward=0.0,
            oracleReward=1.0,
            f2pPassed=1,
            f2pTotal=1,
            p2pPassed=10,
            p2pTotal=10,
            p2pSha256Verified=True,
            mutantsKilled=3,
            mutantsTotal=3,
            noveltyScore=0.9,
        ),
    )
    assert detail.taskType == "refactor"
    assert detail.refactorMetrics == deltas
