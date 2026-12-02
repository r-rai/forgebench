import type {
  EvalRunResponse,
  GenerateTaskResponse,
  HealthResponse,
  TaskPackageDetail,
  TaskPackageSummary,
  TasksListResponse,
  VariationDimension,
  VariationMetrics,
} from "./contracts.ts";

export const PINNED_REPO = "pallets/click";
export const PINNED_RELEASE = "8.5.1";
export const PINNED_BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1";
export const PINNED_SHORT_COMMIT = "cf19179";
export const PINNED_HARBOR_VERSION = "0.25.0";

export interface DimensionMetadata {
  dimension: VariationDimension;
  label: string;
  subsystem: string;
  modules: string[];
  summary: string;
}

export const DIMENSION_META: Record<VariationDimension, DimensionMetadata> = {
  constraints: {
    dimension: "constraints",
    label: "Constraints",
    subsystem: "Core & Decorators",
    modules: ["src/click/core.py", "src/click/decorators.py", "src/click/__init__.py"],
    summary: "Mutually exclusive CLI option validation evaluated against ParameterSource.COMMANDLINE.",
  },
  param_types: {
    dimension: "param_types",
    label: "Param Types",
    subsystem: "Types & Shell Completion",
    modules: ["src/click/types.py", "src/click/__init__.py"],
    summary: "Composite Duration ParamType parsing timedelta strings with bounds and shell completions.",
  },
  formatting: {
    dimension: "formatting",
    label: "Formatting",
    subsystem: "HelpFormatter & Options",
    modules: ["src/click/formatting.py", "src/click/core.py"],
    summary: "Grouped option help_group sections via HelpFormatter.write_grouped_dl with hidden guards.",
  },
  lifecycle: {
    dimension: "lifecycle",
    label: "Lifecycle",
    subsystem: "Command Invocation",
    modules: ["src/click/core.py", "src/click/decorators.py", "src/click/__init__.py"],
    summary: "Composable @before_invoke and @after_invoke lifecycle hooks with FIFO ordering.",
  },
  testing: {
    dimension: "testing",
    label: "Testing",
    subsystem: "CliRunner & Result",
    modules: ["src/click/testing.py"],
    summary: "Structured Result.json()/assert_ok() helpers and CliRunner.invoke_json() history.",
  },
};

export const ALL_DIMENSIONS: VariationDimension[] = [
  "constraints",
  "param_types",
  "formatting",
  "lifecycle",
  "testing",
];

export interface PipelineStageDefinition {
  id: string;
  index: number;
  label: string;
  detail: string;
}

export const PIPELINE_STAGES: PipelineStageDefinition[] = [
  {
    id: "ast_cartography",
    index: 1,
    label: "1. AST Cartography",
    detail: "Scanning click@8.5.1 AST extension points and upstream main non-existence.",
  },
  {
    id: "contract_novelty",
    index: 2,
    label: "2. Contract & Novelty Lock",
    detail: "Locking FeatureContract IR and pairwise AST Jaccard novelty threshold.",
  },
  {
    id: "dual_head_synthesis",
    index: 3,
    label: "3. Blind Dual-Head Synthesis",
    detail: "Decoupled synthesis of feature.patch (Head A) and F2P tests (Head B).",
  },
  {
    id: "worktree_mutant_proof",
    index: 4,
    label: "4. Worktree + 3x Mutant Proof",
    detail: "Verifying P2P SHA-256 lock and killing 3/3 deliberate AST mutants.",
  },
  {
    id: "harbor_seal",
    index: 5,
    label: "5. Harbor v0.25 Seal",
    detail: "Running harbor lint plus Docker -a nop (0.0) and -a oracle (1.0) seal.",
  },
];

export const FALLBACK_TASK_DETAILS: Record<string, TaskPackageDetail> = {
  "click-mutex-option-groups-01": {
    "taskId": "click-mutex-option-groups-01",
    "slug": "click-mutex-option-groups",
    "title": "Mutually Exclusive Option Constraint Groups",
    "dimension": "constraints",
    "targetModules": [
      "src/click/core.py",
      "src/click/decorators.py",
      "src/click/__init__.py"
    ],
    "baseCommit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
    "instructionMd": "# Feature: Mutually Exclusive Option Constraint Groups\n\nImplement support for mutually exclusive CLI option constraint groups in `pallets/click` (`8.5.1`).\n\n## Public API Contract\n1. Add `click.mutually_exclusive(*param_names: str, required: bool = False)` in `src/click/decorators.py` and export `mutually_exclusive` in `src/click/__init__.py`.\n2. Add `constraint_groups: list[tuple[tuple[str, ...], bool]]` attribute on `click.Command` in `src/click/core.py` (defaulting to an empty list `[]`).\n3. When a `click.Command` is invoked via `Command.make_context()` / `parse_args()`:\n   - Determine which parameter names in each group were **explicitly provided** on the command line (using `ctx.get_parameter_source(name) == click.core.ParameterSource.COMMANDLINE`). Default values must **not** count as provided.\n   - If **2 or more** parameters in a group are provided on the command line, raise `click.UsageError` with a message containing `\"mutually exclusive\"` and the conflicting option names (e.g. `\"Options 'json_out' and 'csv_out' are mutually exclusive.\"`).\n   - If `required=True` and **0** parameters in the group are provided on the command line, raise `click.UsageError` with a message containing `\"At least one of\"` and the parameter names.\n   - If `mutually_exclusive` is called with fewer than 2 parameter names, raise `ValueError`.\n4. Existing `click` behavior and `--help` output must remain unchanged.\n",
    "taskToml": "schema_version = \"1.4\"\nartifacts = [\"/app\"]\n\n[metadata]\nauthor_name = \"ForgeBench\"\ndifficulty = \"medium\"\ncategory = \"feature-development\"\nrepo = \"https://github.com/pallets/click\"\nbase_commit = \"cf19179e8e2fd54c601378cec9e0d21bb12b6fb1\"\ntags = [\"python\", \"click\", \"constraints\"]\n\n[verifier]\ntimeout_sec = 300.0\nenvironment_mode = \"separate\"\ncollect = []\n\n[verifier.env]\n\n[agent]\ntimeout_sec = 600.0\n\n[environment]\nnetwork_mode = \"no-network\"\nbuild_timeout_sec = 600.0\nos = \"linux\"\ncpus = 2\nmemory_mb = 2048\nstorage_mb = 4096\nmcp_servers = []\n\n[environment.env]\n\n[solution.env]\n",
    "dockerfile": "FROM python:3.12-slim\n\nWORKDIR /app\n\nRUN apt-get update && apt-get install -y --no-install-recommends git less \\\n    && rm -rf /var/lib/apt/lists/*\n\nRUN git clone https://github.com/pallets/click.git /app \\\n    && git checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \\\n    && pip install --no-cache-dir -e . pytest==8.4.1\n",
    "featurePatch": "diff --git a/src/click/__init__.py b/src/click/__init__.py\nindex a34ab02..65ac889 100644\n--- a/src/click/__init__.py\n+++ b/src/click/__init__.py\n@@ -22,6 +22,7 @@ from .decorators import custom_version_option as custom_version_option\n from .decorators import group as group\n from .decorators import help_option as help_option\n from .decorators import make_pass_decorator as make_pass_decorator\n+from .decorators import mutually_exclusive as mutually_exclusive\n from .decorators import option as option\n from .decorators import pass_context as pass_context\n from .decorators import pass_obj as pass_obj\ndiff --git a/src/click/core.py b/src/click/core.py\nindex e4b6b57..ccc40b8 100644\n--- a/src/click/core.py\n+++ b/src/click/core.py\n@@ -1076,6 +1076,7 @@ class Command:\n         self.no_args_is_help = no_args_is_help\n         self.hidden = hidden\n         self.deprecated = deprecated\n+        self.constraint_groups: list[tuple[tuple[str, ...], bool]] = []\n \n     def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:\n         return {\n@@ -1395,6 +1396,23 @@ class Command:\n \n         ctx.args = args\n         ctx._opt_prefixes.update(parser._opt_prefixes)\n+        if not ctx.resilient_parsing and self.constraint_groups:\n+            for group_names, group_required in self.constraint_groups:\n+                provided = [\n+                    name\n+                    for name in group_names\n+                    if ctx.get_parameter_source(name) == ParameterSource.COMMANDLINE\n+                ]\n+                if len(provided) > 1:\n+                    joined = \", \".join(repr(n) for n in provided)\n+                    raise UsageError(\n+                        f\"Options {joined} are mutually exclusive.\", ctx=ctx\n+                    )\n+                if group_required and len(provided) == 0:\n+                    joined = \", \".join(repr(n) for n in group_names)\n+                    raise UsageError(\n+                        f\"At least one of {joined} must be provided.\", ctx=ctx\n+                    )\n         return args\n \n     def invoke(self, ctx: Context) -> t.Any:\ndiff --git a/src/click/decorators.py b/src/click/decorators.py\nindex 0c7b6c4..779acac 100644\n--- a/src/click/decorators.py\n+++ b/src/click/decorators.py\n@@ -221,6 +221,7 @@ def command(\n         attr_params = attrs.pop(\"params\", None)\n         params = attr_params if attr_params is not None else []\n \n+        constraint_groups = getattr(f, \"__click_constraint_groups__\", [])\n         try:\n             decorator_params = f.__click_params__  # type: ignore\n         except AttributeError:\n@@ -247,6 +248,8 @@ def command(\n \n         cmd = cls(name=cmd_name, callback=f, params=params, **attrs)\n         cmd.__doc__ = f.__doc__\n+        if constraint_groups:\n+            cmd.constraint_groups.extend(reversed(constraint_groups))\n         return cmd\n \n     if func is not None:\n@@ -623,3 +626,22 @@ def help_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:\n     kwargs.setdefault(\"callback\", show_help)\n \n     return option(*param_decls, **kwargs)\n+\n+\n+def mutually_exclusive(\n+    *param_names: str, required: bool = False\n+) -> t.Callable[[FC], FC]:\n+    \"\"\"Declare a mutually exclusive constraint group on a command.\"\"\"\n+    if len(param_names) < 2:\n+        raise ValueError(\"mutually_exclusive requires at least two parameter names.\")\n+\n+    def decorator(f: FC) -> FC:\n+        if isinstance(f, Command):\n+            f.constraint_groups.append((param_names, required))\n+        else:\n+            groups = getattr(f, \"__click_constraint_groups__\", [])\n+            groups.append((param_names, required))\n+            f.__click_constraint_groups__ = groups  # type: ignore[attr-defined]\n+        return f\n+\n+    return decorator\n",
    "solveSh": "#!/usr/bin/env bash\nset -euo pipefail\n\ncd /app\ngit apply /solution/feature.patch\n",
    "testFeaturePy": "import pytest\nimport click\nfrom click.testing import CliRunner\n\n\ndef test_mutually_exclusive_rejects_two_commandline_options():\n    @click.command()\n    @click.option(\"--json-out\", is_flag=True)\n    @click.option(\"--csv-out\", is_flag=True)\n    @click.mutually_exclusive(\"json_out\", \"csv_out\")\n    def export(json_out, csv_out):\n        click.echo(f\"{json_out}:{csv_out}\")\n\n    res = CliRunner().invoke(export, [\"--json-out\", \"--csv-out\"])\n    assert res.exit_code == 2\n    assert \"mutually exclusive\" in res.output.lower()\n    assert \"json_out\" in res.output\n    assert \"csv_out\" in res.output\n\n\ndef test_mutually_exclusive_required_rejects_zero_options():\n    @click.command()\n    @click.option(\"--json-out\", is_flag=True)\n    @click.option(\"--csv-out\", is_flag=True)\n    @click.mutually_exclusive(\"json_out\", \"csv_out\", required=True)\n    def export(json_out, csv_out):\n        click.echo(\"ok\")\n\n    res = CliRunner().invoke(export, [])\n    assert res.exit_code == 2\n    assert \"at least one of\" in res.output.lower()\n\n\ndef test_mutually_exclusive_ignores_default_values():\n    @click.command()\n    @click.option(\"--json-out\", default=False, is_flag=True)\n    @click.option(\"--csv-out\", default=True, is_flag=True)\n    @click.mutually_exclusive(\"json_out\", \"csv_out\")\n    def export(json_out, csv_out):\n        click.echo(f\"{json_out}:{csv_out}\")\n\n    res = CliRunner().invoke(export, [\"--json-out\"])\n    assert res.exit_code == 0\n    assert res.output.strip() == \"True:True\"\n\n\ndef test_mutually_exclusive_works_above_command_decorator():\n    @click.mutually_exclusive(\"alpha\", \"beta\")\n    @click.command()\n    @click.option(\"--alpha\", is_flag=True)\n    @click.option(\"--beta\", is_flag=True)\n    def cmd(alpha, beta):\n        click.echo(\"ok\")\n\n    assert hasattr(cmd, \"constraint_groups\")\n    assert len(cmd.constraint_groups) == 1\n    res = CliRunner().invoke(cmd, [\"--alpha\", \"--beta\"])\n    assert res.exit_code == 2\n\n\ndef test_mutually_exclusive_requires_at_least_two_names():\n    with pytest.raises(ValueError):\n        click.mutually_exclusive(\"only_one\")\n\n\ndef test_mutually_exclusive_allows_single_option_and_help_with_required():\n    @click.command()\n    @click.option(\"--json-out\", is_flag=True, help=\"Emit JSON output.\")\n    @click.option(\"--csv-out\", is_flag=True, help=\"Emit CSV output.\")\n    @click.mutually_exclusive(\"json_out\", \"csv_out\", required=True)\n    def export(json_out, csv_out):\n        click.echo(f\"{json_out}:{csv_out}\")\n\n    ok_res = CliRunner().invoke(export, [\"--csv-out\"])\n    assert ok_res.exit_code == 0\n    assert ok_res.output.strip() == \"False:True\"\n\n    help_res = CliRunner().invoke(export, [\"--help\"])\n    assert help_res.exit_code == 0\n    assert \"--json-out\" in help_res.output\n    assert \"--csv-out\" in help_res.output\n",
    "testSh": "#!/usr/bin/env bash\nset -uo pipefail\n\nmkdir -p /logs/verifier\n\nAPP_DIR=\"/logs/artifacts/app\"\nif [ ! -d \"$APP_DIR\" ]; then\n  APP_DIR=\"/app\"\nfi\ncd \"$APP_DIR\"\n\npip install --no-cache-dir --no-deps --no-build-isolation -e \"$APP_DIR\" >/dev/null 2>&1 || true\n\npython3 - <<'PY'\nimport hashlib\nimport json\nimport os\nimport pathlib\nimport re\nimport subprocess\n\napp_dir = pathlib.Path(os.getcwd())\ntests_dir = pathlib.Path(\"/tests\")\nlogs_dir = pathlib.Path(\"/logs/verifier\")\nf2p_nodes = json.loads((tests_dir / \"fail_to_pass.json\").read_text())\np2p_files = json.loads((tests_dir / \"pass_to_pass.json\").read_text())\nchecksums_file = tests_dir / \"p2p_checksums.json\"\nexpected_checksums = json.loads(checksums_file.read_text()) if checksums_file.is_file() else {}\n\n# 1. Verify SHA-256 checksum integrity of baseline pass_to_pass tests\nsha256_ok = bool(expected_checksums)\nmismatched_files = []\nfor rel_path, expected_hash in expected_checksums.items():\n    target = app_dir / rel_path\n    if not target.is_file():\n        sha256_ok = False\n        mismatched_files.append(f\"{rel_path}:missing\")\n        continue\n    actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()\n    if actual_hash != expected_hash:\n        sha256_ok = False\n        mismatched_files.append(f\"{rel_path}:modified\")\n\nenv = os.environ.copy()\nenv[\"PYTHONPATH\"] = str(app_dir / \"src\")\n\n# 2. Run regression suite (pass_to_pass) only if checksums match\np2p_ok = False\np2p_passed_count = 0\np2p_proc_out = \"\"\np2p_proc_err = \"\"\nif sha256_ok:\n    p2p_proc = subprocess.run(\n        [\"pytest\", \"-q\", *p2p_files],\n        cwd=app_dir,\n        env=env,\n        capture_output=True,\n        text=True,\n    )\n    p2p_proc_out = p2p_proc.stdout\n    p2p_proc_err = p2p_proc.stderr\n    p2p_ok = p2p_proc.returncode == 0\n    m = re.search(r\"(\\d+)\\s+passed\", p2p_proc.stdout)\n    p2p_passed_count = int(m.group(1)) if m else (len(p2p_files) if p2p_ok else 0)\n\n# 3. Run each F2P node individually to compute exact fractional reward\nf2p_passed = 0\nf2p_results = {}\nfor node in f2p_nodes:\n    target = str(tests_dir / node.removeprefix(\"tests/\"))\n    proc = subprocess.run([\"pytest\", \"-q\", target], cwd=app_dir, env=env, capture_output=True, text=True)\n    passed = proc.returncode == 0\n    f2p_results[node] = passed\n    if passed:\n        f2p_passed += 1\n\nf2p_total = len(f2p_nodes)\nreward = 0.0 if not (sha256_ok and p2p_ok) else round(f2p_passed / max(f2p_total, 1), 4)\n\n(logs_dir / \"reward.txt\").write_text(f\"{reward}\\n\")\n(logs_dir / \"details.json\").write_text(\n    json.dumps(\n        {\n            \"reward\": reward,\n            \"p2p_sha256_verified\": sha256_ok,\n            \"mismatched_p2p_files\": mismatched_files,\n            \"p2p_passed\": p2p_ok,\n            \"p2p_passed_count\": p2p_passed_count,\n            \"f2p_passed\": f2p_passed,\n            \"f2p_total\": f2p_total,\n            \"f2p_results\": f2p_results,\n        },\n        indent=2,\n    )\n    + \"\\n\"\n)\nprint(\n    f\"SHA256={'OK' if sha256_ok else 'FAIL'} | P2P={'PASS' if p2p_ok else 'FAIL'} \"\n    f\"| F2P={f2p_passed}/{f2p_total} | reward={reward}\"\n)\nif not sha256_ok:\n    print(\"SHA256 mismatch:\", mismatched_files)\nif sha256_ok and not p2p_ok:\n    print(\"P2P tail:\", p2p_proc_out[-500:], p2p_proc_err[-300:])\nPY\n",
    "failToPass": [
      "tests/test_feature.py::test_mutually_exclusive_rejects_two_commandline_options",
      "tests/test_feature.py::test_mutually_exclusive_required_rejects_zero_options",
      "tests/test_feature.py::test_mutually_exclusive_ignores_default_values",
      "tests/test_feature.py::test_mutually_exclusive_works_above_command_decorator",
      "tests/test_feature.py::test_mutually_exclusive_requires_at_least_two_names",
      "tests/test_feature.py::test_mutually_exclusive_allows_single_option_and_help_with_required"
    ],
    "passToPassCount": 2434,
    "validation": {
      "harborLintPassed": true,
      "nopReward": 0.0,
      "oracleReward": 1.0,
      "f2pPassed": 6,
      "f2pTotal": 6,
      "p2pPassed": 2434,
      "p2pTotal": 2434,
      "p2pSha256Verified": true,
      "mutantsKilled": 3,
      "mutantsTotal": 3,
      "mutants": [
        {
          "mutantId": "M1",
          "mutationType": "raise_drop",
          "description": "Drop raise statement in parse_args (src/click/core.py:1408)",
          "reward": 0.67,
          "killed": true
        },
        {
          "mutantId": "M2",
          "mutationType": "comparison_flip",
          "description": "Invert '==' to '!=' in parse_args (src/click/core.py:1404)",
          "reward": 0.5,
          "killed": true
        },
        {
          "mutantId": "M3",
          "mutationType": "boundary_shift",
          "description": "Mutate numeric boundary constant 1 in parse_args (src/click/core.py:1406)",
          "reward": 0.67,
          "killed": true
        }
      ],
      "noveltyScore": 0.96
    }
  },
  "click-duration-paramtype-02": {
    "taskId": "click-duration-paramtype-02",
    "slug": "click-duration-paramtype",
    "title": "Human-Readable Duration ParamType with Shell Completion",
    "dimension": "param_types",
    "targetModules": [
      "src/click/types.py",
      "src/click/__init__.py"
    ],
    "baseCommit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
    "instructionMd": "# Feature: Human-Readable Duration ParamType\n\nImplement `click.Duration` in `pallets/click` (`8.5.1`) to parse human-readable duration strings into `datetime.timedelta`.\n\n## Public API Contract\n1. Add `Duration(min_seconds: float | None = None, max_seconds: float | None = None)` in `src/click/types.py` (with `name = \"duration\"`) and export `Duration` in `src/click/__init__.py`.\n2. Raise `ValueError` in `__init__` when both `min_seconds` and `max_seconds` are provided and `min_seconds > max_seconds`.\n3. `convert(value, param, ctx)`:\n   - Accept single or composite duration tokens using case-insensitive units `ms`, `s`, `m`, `h`, `d`, `w` with integer or decimal magnitudes and optional whitespace (e.g., `\"1h30m\"`, `\"2d 250ms\"`, `\"1w\"`), returning `datetime.timedelta`.\n   - Pass through non-negative `datetime.timedelta` objects after bounds validation.\n   - Reject empty strings, negative durations, invalid syntax, or values outside `[min_seconds, max_seconds]` via `self.fail(...)` (including `\"minimum\"` or `\"maximum\"` in bounds messages).\n4. Implement `get_metavar()` returning `\"[DURATION]\"`, `to_info_dict()` including `min_seconds` and `max_seconds`, and `shell_complete()` returning `CompletionItem` suggestions filtered by `incomplete` and configured bounds.\n5. Preserve light import guarantees (`tests/test_imports.py`) and existing `click` behavior.\n",
    "taskToml": "schema_version = \"1.4\"\nartifacts = [\"/app\"]\n\n[metadata]\nauthor_name = \"ForgeBench\"\ndifficulty = \"medium\"\ncategory = \"feature-development\"\nrepo = \"https://github.com/pallets/click\"\nbase_commit = \"cf19179e8e2fd54c601378cec9e0d21bb12b6fb1\"\ntags = [\"python\", \"click\", \"param-types\"]\n\n[verifier]\ntimeout_sec = 300.0\nenvironment_mode = \"separate\"\ncollect = []\n\n[verifier.env]\n\n[agent]\ntimeout_sec = 600.0\n\n[environment]\nnetwork_mode = \"no-network\"\nbuild_timeout_sec = 600.0\nos = \"linux\"\ncpus = 2\nmemory_mb = 2048\nstorage_mb = 4096\nmcp_servers = []\n\n[environment.env]\n\n[solution.env]\n",
    "dockerfile": "FROM python:3.12-slim\n\nWORKDIR /app\n\nRUN apt-get update && apt-get install -y --no-install-recommends git less \\\n    && rm -rf /var/lib/apt/lists/*\n\nRUN git clone https://github.com/pallets/click.git /app \\\n    && git checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \\\n    && pip install --no-cache-dir -e . pytest==8.4.1\n",
    "featurePatch": "diff --git a/src/click/__init__.py b/src/click/__init__.py\nindex a34ab02..61f8c42 100644\n--- a/src/click/__init__.py\n+++ b/src/click/__init__.py\n@@ -56,6 +56,7 @@ from .termui import unstyle as unstyle\n from .types import BOOL as BOOL\n from .types import Choice as Choice\n from .types import DateTime as DateTime\n+from .types import Duration as Duration\n from .types import File as File\n from .types import FLOAT as FLOAT\n from .types import FloatRange as FloatRange\ndiff --git a/src/click/types.py b/src/click/types.py\nindex b6e98a9..4c2c9d5 100644\n--- a/src/click/types.py\n+++ b/src/click/types.py\n@@ -4,11 +4,13 @@ import abc\n import collections.abc as cabc\n import enum\n import os\n+import re\n import stat\n import sys\n import typing as t\n import uuid\n from datetime import datetime\n+from datetime import timedelta\n from gettext import gettext as _\n from gettext import ngettext\n \n@@ -515,6 +517,130 @@ class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]):\n         return [CompletionItem(c) for c in matched]\n \n \n+class DurationInfoDict(ParamTypeInfoDict):\n+    min_seconds: float | None\n+    max_seconds: float | None\n+\n+\n+class Duration(ParamType[timedelta]):\n+    \"\"\"Convert human-readable duration strings into :class:`datetime.timedelta`.\n+\n+    Supports composite units such as ``\"30s\"``, ``\"5m\"``, ``\"2h30m\"``,\n+    ``\"1d 4h\"``, ``\"250ms\"``, and ``\"1w\"``.\n+    \"\"\"\n+\n+    name = \"duration\"\n+    _TOKEN_RE = re.compile(r\"^\\s*(?:(\\d+(?:\\.\\d+)?)\\s*(ms|s|m|h|d|w)\\s*)+$\", re.IGNORECASE)\n+    _PART_RE = re.compile(r\"(\\d+(?:\\.\\d+)?)\\s*(ms|s|m|h|d|w)\", re.IGNORECASE)\n+    _UNIT_SECONDS: dict[str, float] = {\n+        \"ms\": 0.001,\n+        \"s\": 1.0,\n+        \"m\": 60.0,\n+        \"h\": 3600.0,\n+        \"d\": 86400.0,\n+        \"w\": 604800.0,\n+    }\n+    _PRESETS: tuple[str, ...] = (\"100ms\", \"5s\", \"30s\", \"1m\", \"5m\", \"15m\", \"1h\", \"6h\", \"1d\")\n+\n+    def __init__(\n+        self,\n+        min_seconds: float | None = None,\n+        max_seconds: float | None = None,\n+    ) -> None:\n+        if (\n+            min_seconds is not None\n+            and max_seconds is not None\n+            and min_seconds > max_seconds\n+        ):\n+            raise ValueError(\"min_seconds cannot be greater than max_seconds.\")\n+        self.min_seconds = min_seconds\n+        self.max_seconds = max_seconds\n+\n+    def to_info_dict(self) -> DurationInfoDict:\n+        return {\n+            \"min_seconds\": self.min_seconds,\n+            \"max_seconds\": self.max_seconds,\n+            **super().to_info_dict(),\n+        }\n+\n+    def get_metavar(self, param: Parameter, ctx: Context) -> str:\n+        return \"[DURATION]\"\n+\n+    def _parse_seconds(self, raw: str) -> float | None:\n+        if not raw or not self._TOKEN_RE.match(raw):\n+            return None\n+        total = 0.0\n+        for amount_str, unit in self._PART_RE.findall(raw):\n+            total += float(amount_str) * self._UNIT_SECONDS[unit.lower()]\n+        return total\n+\n+    def convert(\n+        self, value: t.Any, param: Parameter | None, ctx: Context | None\n+    ) -> timedelta:\n+        if isinstance(value, timedelta):\n+            total_seconds = value.total_seconds()\n+            if total_seconds < 0:\n+                self.fail(_(\"Duration cannot be negative.\"), param=param, ctx=ctx)\n+            rv = value\n+        elif isinstance(value, str):\n+            parsed = self._parse_seconds(value.strip())\n+            if parsed is None:\n+                self.fail(\n+                    _(\"{value!r} is not a valid duration.\").format(value=value),\n+                    param=param,\n+                    ctx=ctx,\n+                )\n+            total_seconds = parsed\n+            rv = timedelta(seconds=total_seconds)\n+        else:\n+            self.fail(\n+                _(\"{value!r} is not a valid duration.\").format(value=value),\n+                param=param,\n+                ctx=ctx,\n+            )\n+\n+        if self.min_seconds is not None and total_seconds < self.min_seconds:\n+            self.fail(\n+                _(\"Duration {seconds}s is shorter than minimum {min_s}s.\").format(\n+                    seconds=total_seconds, min_s=self.min_seconds\n+                ),\n+                param=param,\n+                ctx=ctx,\n+            )\n+        if self.max_seconds is not None and total_seconds > self.max_seconds:\n+            self.fail(\n+                _(\"Duration {seconds}s exceeds maximum {max_s}s.\").format(\n+                    seconds=total_seconds, max_s=self.max_seconds\n+                ),\n+                param=param,\n+                ctx=ctx,\n+            )\n+        return rv\n+\n+    def __repr__(self) -> str:\n+        return f\"Duration(min_seconds={self.min_seconds!r}, max_seconds={self.max_seconds!r})\"\n+\n+    def shell_complete(\n+        self, ctx: Context, param: Parameter, incomplete: str\n+    ) -> list[CompletionItem]:\n+        from click.shell_completion import CompletionItem\n+\n+        needle = incomplete.lower()\n+        items: list[CompletionItem] = []\n+        for candidate in self._PRESETS:\n+            if not candidate.lower().startswith(needle):\n+                continue\n+            secs = self._parse_seconds(candidate)\n+            if secs is None:\n+                continue\n+            if self.min_seconds is not None and secs < self.min_seconds:\n+                continue\n+            if self.max_seconds is not None and secs > self.max_seconds:\n+                continue\n+            items.append(CompletionItem(candidate))\n+        return items\n+\n+\n class DateTimeInfoDict(ParamTypeInfoDict):\n     formats: cabc.Sequence[str]\n \n",
    "solveSh": "#!/usr/bin/env bash\nset -euo pipefail\n\ncd /app\ngit apply /solution/feature.patch\n",
    "testFeaturePy": "from datetime import timedelta\nimport pytest\nimport click\nfrom click.testing import CliRunner\n\n\ndef test_duration_parses_composite_and_single_units():\n    @click.command()\n    @click.option(\"--ttl\", type=click.Duration())\n    def run(ttl):\n        click.echo(f\"{ttl.total_seconds():.3f}\")\n\n    res = CliRunner().invoke(run, [\"--ttl\", \"1h30m\"])\n    assert res.exit_code == 0\n    assert res.output.strip() == \"5400.000\"\n\n    res_ms = CliRunner().invoke(run, [\"--ttl\", \"2d 250ms\"])\n    assert res_ms.exit_code == 0\n    assert res_ms.output.strip() == \"172800.250\"\n\n    res_week = CliRunner().invoke(run, [\"--ttl\", \"1w\"])\n    assert res_week.exit_code == 0\n    assert res_week.output.strip() == \"604800.000\"\n\n\ndef test_duration_accepts_timedelta_passthrough():\n    dur = click.Duration(min_seconds=10, max_seconds=120)\n    out = dur.convert(timedelta(seconds=45), None, None)\n    assert out == timedelta(seconds=45)\n\n    with pytest.raises(click.BadParameter):\n        dur.convert(timedelta(seconds=-5), None, None)\n\n\ndef test_duration_rejects_empty_negative_and_invalid_syntax():\n    @click.command()\n    @click.option(\"--ttl\", type=click.Duration())\n    def run(ttl):\n        click.echo(ttl)\n\n    for bad in [\"\", \"   \", \"-10s\", \"5y\", \"abc\", \"10s extra\"]:\n        res = CliRunner().invoke(run, [\"--ttl\", bad])\n        assert res.exit_code == 2\n\n\ndef test_duration_enforces_min_and_max_bounds():\n    with pytest.raises(ValueError):\n        click.Duration(min_seconds=60, max_seconds=10)\n\n    @click.command()\n    @click.option(\"--ttl\", type=click.Duration(min_seconds=30, max_seconds=300))\n    def run(ttl):\n        click.echo(int(ttl.total_seconds()))\n\n    too_short = CliRunner().invoke(run, [\"--ttl\", \"5s\"])\n    assert too_short.exit_code == 2\n    assert \"minimum\" in too_short.output.lower()\n\n    too_long = CliRunner().invoke(run, [\"--ttl\", \"10m\"])\n    assert too_long.exit_code == 2\n    assert \"maximum\" in too_long.output.lower()\n\n    ok = CliRunner().invoke(run, [\"--ttl\", \"2m\"])\n    assert ok.exit_code == 0\n    assert ok.output.strip() == \"120\"\n\n\ndef test_duration_shell_complete_filters_prefix_and_bounds():\n    param_type = click.Duration(min_seconds=30, max_seconds=3600)\n    cmd = click.Command(\"run\")\n    ctx = click.Context(cmd)\n    opt = click.Option([\"--ttl\"], type=param_type)\n\n    all_items = [item.value for item in param_type.shell_complete(ctx, opt, \"\")]\n    assert \"5s\" not in all_items\n    assert \"1d\" not in all_items\n    assert \"30s\" in all_items\n    assert \"1h\" in all_items\n\n    one_items = [item.value for item in param_type.shell_complete(ctx, opt, \"1\")]\n    assert one_items == [\"1m\", \"15m\", \"1h\"]\n\n\ndef test_duration_metavar_and_info_dict():\n    param_type = click.Duration(min_seconds=5, max_seconds=600)\n    cmd = click.Command(\"run\")\n    ctx = click.Context(cmd)\n    opt = click.Option([\"--ttl\"], type=param_type)\n\n    assert param_type.get_metavar(opt, ctx) == \"[DURATION]\"\n    info = param_type.to_info_dict()\n    assert info[\"name\"] == \"duration\"\n    assert info[\"min_seconds\"] == 5\n    assert info[\"max_seconds\"] == 600\n",
    "testSh": "#!/usr/bin/env bash\nset -uo pipefail\n\nmkdir -p /logs/verifier\n\nAPP_DIR=\"/logs/artifacts/app\"\nif [ ! -d \"$APP_DIR\" ]; then\n  APP_DIR=\"/app\"\nfi\ncd \"$APP_DIR\"\n\npip install --no-cache-dir --no-deps --no-build-isolation -e \"$APP_DIR\" >/dev/null 2>&1 || true\n\npython3 - <<'PY'\nimport hashlib\nimport json\nimport os\nimport pathlib\nimport re\nimport subprocess\n\napp_dir = pathlib.Path(os.getcwd())\ntests_dir = pathlib.Path(\"/tests\")\nlogs_dir = pathlib.Path(\"/logs/verifier\")\nf2p_nodes = json.loads((tests_dir / \"fail_to_pass.json\").read_text())\np2p_files = json.loads((tests_dir / \"pass_to_pass.json\").read_text())\nchecksums_file = tests_dir / \"p2p_checksums.json\"\nexpected_checksums = json.loads(checksums_file.read_text()) if checksums_file.is_file() else {}\n\n# 1. Verify SHA-256 checksum integrity of baseline pass_to_pass tests\nsha256_ok = bool(expected_checksums)\nmismatched_files = []\nfor rel_path, expected_hash in expected_checksums.items():\n    target = app_dir / rel_path\n    if not target.is_file():\n        sha256_ok = False\n        mismatched_files.append(f\"{rel_path}:missing\")\n        continue\n    actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()\n    if actual_hash != expected_hash:\n        sha256_ok = False\n        mismatched_files.append(f\"{rel_path}:modified\")\n\nenv = os.environ.copy()\nenv[\"PYTHONPATH\"] = str(app_dir / \"src\")\n\n# 2. Run regression suite (pass_to_pass) only if checksums match\np2p_ok = False\np2p_passed_count = 0\np2p_proc_out = \"\"\np2p_proc_err = \"\"\nif sha256_ok:\n    p2p_proc = subprocess.run(\n        [\"pytest\", \"-q\", *p2p_files],\n        cwd=app_dir,\n        env=env,\n        capture_output=True,\n        text=True,\n    )\n    p2p_proc_out = p2p_proc.stdout\n    p2p_proc_err = p2p_proc.stderr\n    p2p_ok = p2p_proc.returncode == 0\n    m = re.search(r\"(\\d+)\\s+passed\", p2p_proc.stdout)\n    p2p_passed_count = int(m.group(1)) if m else (len(p2p_files) if p2p_ok else 0)\n\n# 3. Run each F2P node individually to compute exact fractional reward\nf2p_passed = 0\nf2p_results = {}\nfor node in f2p_nodes:\n    target = str(tests_dir / node.removeprefix(\"tests/\"))\n    proc = subprocess.run([\"pytest\", \"-q\", target], cwd=app_dir, env=env, capture_output=True, text=True)\n    passed = proc.returncode == 0\n    f2p_results[node] = passed\n    if passed:\n        f2p_passed += 1\n\nf2p_total = len(f2p_nodes)\nreward = 0.0 if not (sha256_ok and p2p_ok) else round(f2p_passed / max(f2p_total, 1), 4)\n\n(logs_dir / \"reward.txt\").write_text(f\"{reward}\\n\")\n(logs_dir / \"details.json\").write_text(\n    json.dumps(\n        {\n            \"reward\": reward,\n            \"p2p_sha256_verified\": sha256_ok,\n            \"mismatched_p2p_files\": mismatched_files,\n            \"p2p_passed\": p2p_ok,\n            \"p2p_passed_count\": p2p_passed_count,\n            \"f2p_passed\": f2p_passed,\n            \"f2p_total\": f2p_total,\n            \"f2p_results\": f2p_results,\n        },\n        indent=2,\n    )\n    + \"\\n\"\n)\nprint(\n    f\"SHA256={'OK' if sha256_ok else 'FAIL'} | P2P={'PASS' if p2p_ok else 'FAIL'} \"\n    f\"| F2P={f2p_passed}/{f2p_total} | reward={reward}\"\n)\nif not sha256_ok:\n    print(\"SHA256 mismatch:\", mismatched_files)\nif sha256_ok and not p2p_ok:\n    print(\"P2P tail:\", p2p_proc_out[-500:], p2p_proc_err[-300:])\nPY\n",
    "failToPass": [
      "tests/test_feature.py::test_duration_parses_composite_and_single_units",
      "tests/test_feature.py::test_duration_accepts_timedelta_passthrough",
      "tests/test_feature.py::test_duration_rejects_empty_negative_and_invalid_syntax",
      "tests/test_feature.py::test_duration_enforces_min_and_max_bounds",
      "tests/test_feature.py::test_duration_shell_complete_filters_prefix_and_bounds",
      "tests/test_feature.py::test_duration_metavar_and_info_dict"
    ],
    "passToPassCount": 2434,
    "validation": {
      "harborLintPassed": true,
      "nopReward": 0.0,
      "oracleReward": 1.0,
      "f2pPassed": 6,
      "f2pTotal": 6,
      "p2pPassed": 2434,
      "p2pTotal": 2434,
      "p2pSha256Verified": true,
      "mutantsKilled": 3,
      "mutantsTotal": 3,
      "mutants": [
        {
          "mutantId": "M1",
          "mutationType": "raise_drop",
          "description": "Drop raise statement in __init__ (src/click/types.py:555)",
          "reward": 0.83,
          "killed": true
        },
        {
          "mutantId": "M2",
          "mutationType": "comparison_flip",
          "description": "Invert 'is not' to 'is' in __init__ (src/click/types.py:551)",
          "reward": 0.83,
          "killed": true
        },
        {
          "mutantId": "M3",
          "mutationType": "return_empty",
          "description": "Return empty/None value early in to_info_dict (src/click/types.py:560)",
          "reward": 0.83,
          "killed": true
        }
      ],
      "noveltyScore": 0.96
    }
  },
  "click-grouped-help-sections-03": {
    "taskId": "click-grouped-help-sections-03",
    "slug": "click-grouped-help-sections",
    "title": "Grouped Option Help Sections in HelpFormatter",
    "dimension": "formatting",
    "targetModules": [
      "src/click/formatting.py",
      "src/click/core.py"
    ],
    "baseCommit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
    "instructionMd": "# Feature: Grouped Option Help Sections\n\nAdd support for grouping CLI options into named help sections in `pallets/click` (`8.5.1`).\n\n## Public API Contract\n1. Add `HelpFormatter.write_grouped_dl(self, groups, col_max=30, col_spacing=2)` in `src/click/formatting.py` that accepts a sequence of `(heading, rows)` pairs and writes each non-empty section via `self.section(heading)` + `self.write_dl(...)`, omitting empty groups.\n2. Add `help_group: str | None = None` to `click.Option.__init__` in `src/click/core.py` and store `self.help_group = help_group` (usable via `@click.option(..., help_group=\"Authentication\")`).\n3. Update `Command.format_options(self, ctx, formatter)` to render ungrouped visible options under `\"Options\"` first (if any), followed by each named `help_group` section in first-seen insertion order via `formatter.write_grouped_dl(...)`.\n4. Options with `hidden=True` must not produce an empty group section.\n5. `Option.to_info_dict()` must include `\"help_group\": self.help_group` only when `self.help_group is not None`.\n",
    "taskToml": "schema_version = \"1.4\"\nartifacts = [\"/app\"]\n\n[metadata]\nauthor_name = \"ForgeBench\"\ndifficulty = \"medium\"\ncategory = \"feature-development\"\nrepo = \"https://github.com/pallets/click\"\nbase_commit = \"cf19179e8e2fd54c601378cec9e0d21bb12b6fb1\"\ntags = [\"python\", \"click\", \"formatting\"]\n\n[verifier]\ntimeout_sec = 300.0\nenvironment_mode = \"separate\"\ncollect = []\n\n[verifier.env]\n\n[agent]\ntimeout_sec = 600.0\n\n[environment]\nnetwork_mode = \"no-network\"\nbuild_timeout_sec = 600.0\nos = \"linux\"\ncpus = 2\nmemory_mb = 2048\nstorage_mb = 4096\nmcp_servers = []\n\n[environment.env]\n\n[solution.env]\n",
    "dockerfile": "FROM python:3.12-slim\n\nWORKDIR /app\n\nRUN apt-get update && apt-get install -y --no-install-recommends git less \\\n    && rm -rf /var/lib/apt/lists/*\n\nRUN git clone https://github.com/pallets/click.git /app \\\n    && git checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \\\n    && pip install --no-cache-dir -e . pytest==8.4.1\n",
    "featurePatch": "diff --git a/src/click/core.py b/src/click/core.py\nindex e4b6b57..6601522 100644\n--- a/src/click/core.py\n+++ b/src/click/core.py\n@@ -1295,15 +1295,24 @@ class Command:\n \n     def format_options(self, ctx: Context, formatter: HelpFormatter) -> None:\n         \"\"\"Writes all the options into the formatter if they exist.\"\"\"\n-        opts = []\n+        ungrouped: list[tuple[str, str]] = []\n+        grouped: dict[str, list[tuple[str, str]]] = {}\n         for param in self.get_params(ctx):\n             rv = param.get_help_record(ctx)\n             if rv is not None and not isinstance(param, Argument):\n-                opts.append(rv)\n+                group_name = getattr(param, \"help_group\", None)\n+                if group_name:\n+                    grouped.setdefault(group_name, []).append(rv)\n+                else:\n+                    ungrouped.append(rv)\n \n-        if opts:\n-            with formatter.section(_(\"Options\")):\n-                formatter.write_dl(opts)\n+        sections: list[tuple[str, list[tuple[str, str]]]] = []\n+        if ungrouped:\n+            sections.append((_(\"Options\"), ungrouped))\n+        for group_name, rows in grouped.items():\n+            sections.append((group_name, rows))\n+        if sections:\n+            formatter.write_grouped_dl(sections)\n \n     def format_arguments(self, ctx: Context, formatter: HelpFormatter) -> None:\n         \"\"\"Writes all arguments into the formatter, if at least one is documented.\n@@ -2999,6 +3008,7 @@ class Option(Parameter):\n         show_choices: bool = True,\n         show_envvar: bool = False,\n         deprecated: bool | str = False,\n+        help_group: str | None = None,\n         **attrs: t.Any,\n     ) -> None:\n         super().__init__(\n@@ -3027,6 +3037,7 @@ class Option(Parameter):\n         self.prompt_required = prompt_required\n         self.hide_input = hide_input\n         self.hidden = hidden\n+        self.help_group: str | None = help_group\n \n         # Phase 2: flag-kind inference.\n         self.is_flag, self._flag_needs_value = self._infer_flag_kind(\n@@ -3217,6 +3228,8 @@ class Option(Parameter):\n             count=self.count,\n             hidden=self.hidden,\n         )\n+        if self.help_group is not None:\n+            info_dict[\"help_group\"] = self.help_group\n         return info_dict\n \n     def get_default(\ndiff --git a/src/click/formatting.py b/src/click/formatting.py\nindex c4aa2de..87035a7 100644\n--- a/src/click/formatting.py\n+++ b/src/click/formatting.py\n@@ -270,6 +270,20 @@ class HelpFormatter:\n             else:\n                 self.write(\"\\n\")\n \n+    def write_grouped_dl(\n+        self,\n+        groups: cabc.Sequence[tuple[str, cabc.Sequence[tuple[str, str]]]],\n+        col_max: int = 30,\n+        col_spacing: int = 2,\n+    ) -> None:\n+        \"\"\"Write named definition-list sections, omitting empty groups.\"\"\"\n+        for heading, rows in groups:\n+            row_list = list(rows)\n+            if not row_list:\n+                continue\n+            with self.section(heading):\n+                self.write_dl(row_list, col_max=col_max, col_spacing=col_spacing)\n+\n     @contextmanager\n     def section(self, name: str) -> cabc.Generator[None]:\n         \"\"\"Helpful context manager that writes a paragraph, a heading,\n",
    "solveSh": "#!/usr/bin/env bash\nset -euo pipefail\n\ncd /app\ngit apply /solution/feature.patch\n",
    "testFeaturePy": "import click\nfrom click.formatting import HelpFormatter\nfrom click.testing import CliRunner\n\n\ndef test_grouped_help_renders_named_sections_in_order():\n    @click.command()\n    @click.option(\"--token\", help=\"API bearer token.\", help_group=\"Authentication\")\n    @click.option(\"--org\", help=\"Organization slug.\", help_group=\"Authentication\")\n    @click.option(\"--format\", \"fmt\", help=\"Output format.\", help_group=\"Output\")\n    def deploy(token, org, fmt):\n        click.echo(\"ok\")\n\n    res = CliRunner().invoke(deploy, [\"--help\"])\n    assert res.exit_code == 0\n    assert \"Authentication:\" in res.output\n    assert \"Output:\" in res.output\n    assert res.output.index(\"Authentication:\") < res.output.index(\"Output:\")\n    assert \"--token\" in res.output\n    assert \"--format\" in res.output\n\n\ndef test_grouped_help_keeps_ungrouped_in_options_section():\n    @click.command()\n    @click.option(\"--verbose\", is_flag=True, help=\"Verbose logging.\")\n    @click.option(\"--token\", help=\"API token.\", help_group=\"Authentication\")\n    def cli(verbose, token):\n        click.echo(\"ok\")\n\n    res = CliRunner().invoke(cli, [\"--help\"])\n    assert res.exit_code == 0\n    assert \"Options:\" in res.output\n    assert \"Authentication:\" in res.output\n    assert res.output.index(\"Options:\") < res.output.index(\"Authentication:\")\n\n\ndef test_grouped_help_omits_hidden_group_sections():\n    @click.command()\n    @click.option(\"--debug-key\", hidden=True, help_group=\"Internal\")\n    @click.option(\"--name\", help=\"Target name.\", help_group=\"General\")\n    def cli(debug_key, name):\n        click.echo(\"ok\")\n\n    res = CliRunner().invoke(cli, [\"--help\"])\n    assert res.exit_code == 0\n    assert \"General:\" in res.output\n    assert \"Internal:\" not in res.output\n\n\ndef test_grouped_help_coexists_with_default_options():\n    plain_opt = click.Option([\"--count\"], default=1, help=\"Number of items.\")\n    assert plain_opt.help_group is None\n\n    @click.command()\n    @click.option(\"--count\", default=1, help=\"Number of items.\")\n    @click.option(\"--retry\", default=0, help=\"Retry budget.\", help_group=\"Resilience\")\n    def cli(count, retry):\n        click.echo(f\"{count}:{retry}\")\n\n    res = CliRunner().invoke(cli, [\"--help\"])\n    assert res.exit_code == 0\n    assert \"Options:\\n\" in res.output\n    assert \"--count INTEGER  Number of items.\" in res.output\n    assert \"Resilience:\\n\" in res.output\n    assert \"--retry INTEGER  Retry budget.\" in res.output\n\n\ndef test_option_to_info_dict_exposes_help_group_only_when_set():\n    plain = click.Option([\"--plain\"])\n    grouped = click.Option([\"--token\"], help_group=\"Authentication\")\n\n    assert \"help_group\" not in plain.to_info_dict()\n    assert grouped.to_info_dict()[\"help_group\"] == \"Authentication\"\n\n\ndef test_help_formatter_write_grouped_dl_skips_empty_groups():\n    formatter = HelpFormatter()\n    formatter.write_grouped_dl(\n        [\n            (\"Empty\", []),\n            (\"Network\", [(\"--timeout\", \"Request timeout.\")]),\n            (\"AlsoEmpty\", []),\n        ]\n    )\n    rendered = formatter.getvalue()\n    assert \"Empty:\" not in rendered\n    assert \"AlsoEmpty:\" not in rendered\n    assert \"Network:\\n\" in rendered\n    assert \"--timeout\" in rendered\n",
    "testSh": "#!/usr/bin/env bash\nset -uo pipefail\n\nmkdir -p /logs/verifier\n\nAPP_DIR=\"/logs/artifacts/app\"\nif [ ! -d \"$APP_DIR\" ]; then\n  APP_DIR=\"/app\"\nfi\ncd \"$APP_DIR\"\n\npip install --no-cache-dir --no-deps --no-build-isolation -e \"$APP_DIR\" >/dev/null 2>&1 || true\n\npython3 - <<'PY'\nimport hashlib\nimport json\nimport os\nimport pathlib\nimport re\nimport subprocess\n\napp_dir = pathlib.Path(os.getcwd())\ntests_dir = pathlib.Path(\"/tests\")\nlogs_dir = pathlib.Path(\"/logs/verifier\")\nf2p_nodes = json.loads((tests_dir / \"fail_to_pass.json\").read_text())\np2p_files = json.loads((tests_dir / \"pass_to_pass.json\").read_text())\nchecksums_file = tests_dir / \"p2p_checksums.json\"\nexpected_checksums = json.loads(checksums_file.read_text()) if checksums_file.is_file() else {}\n\n# 1. Verify SHA-256 checksum integrity of baseline pass_to_pass tests\nsha256_ok = bool(expected_checksums)\nmismatched_files = []\nfor rel_path, expected_hash in expected_checksums.items():\n    target = app_dir / rel_path\n    if not target.is_file():\n        sha256_ok = False\n        mismatched_files.append(f\"{rel_path}:missing\")\n        continue\n    actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()\n    if actual_hash != expected_hash:\n        sha256_ok = False\n        mismatched_files.append(f\"{rel_path}:modified\")\n\nenv = os.environ.copy()\nenv[\"PYTHONPATH\"] = str(app_dir / \"src\")\n\n# 2. Run regression suite (pass_to_pass) only if checksums match\np2p_ok = False\np2p_passed_count = 0\np2p_proc_out = \"\"\np2p_proc_err = \"\"\nif sha256_ok:\n    p2p_proc = subprocess.run(\n        [\"pytest\", \"-q\", *p2p_files],\n        cwd=app_dir,\n        env=env,\n        capture_output=True,\n        text=True,\n    )\n    p2p_proc_out = p2p_proc.stdout\n    p2p_proc_err = p2p_proc.stderr\n    p2p_ok = p2p_proc.returncode == 0\n    m = re.search(r\"(\\d+)\\s+passed\", p2p_proc.stdout)\n    p2p_passed_count = int(m.group(1)) if m else (len(p2p_files) if p2p_ok else 0)\n\n# 3. Run each F2P node individually to compute exact fractional reward\nf2p_passed = 0\nf2p_results = {}\nfor node in f2p_nodes:\n    target = str(tests_dir / node.removeprefix(\"tests/\"))\n    proc = subprocess.run([\"pytest\", \"-q\", target], cwd=app_dir, env=env, capture_output=True, text=True)\n    passed = proc.returncode == 0\n    f2p_results[node] = passed\n    if passed:\n        f2p_passed += 1\n\nf2p_total = len(f2p_nodes)\nreward = 0.0 if not (sha256_ok and p2p_ok) else round(f2p_passed / max(f2p_total, 1), 4)\n\n(logs_dir / \"reward.txt\").write_text(f\"{reward}\\n\")\n(logs_dir / \"details.json\").write_text(\n    json.dumps(\n        {\n            \"reward\": reward,\n            \"p2p_sha256_verified\": sha256_ok,\n            \"mismatched_p2p_files\": mismatched_files,\n            \"p2p_passed\": p2p_ok,\n            \"p2p_passed_count\": p2p_passed_count,\n            \"f2p_passed\": f2p_passed,\n            \"f2p_total\": f2p_total,\n            \"f2p_results\": f2p_results,\n        },\n        indent=2,\n    )\n    + \"\\n\"\n)\nprint(\n    f\"SHA256={'OK' if sha256_ok else 'FAIL'} | P2P={'PASS' if p2p_ok else 'FAIL'} \"\n    f\"| F2P={f2p_passed}/{f2p_total} | reward={reward}\"\n)\nif not sha256_ok:\n    print(\"SHA256 mismatch:\", mismatched_files)\nif sha256_ok and not p2p_ok:\n    print(\"P2P tail:\", p2p_proc_out[-500:], p2p_proc_err[-300:])\nPY\n",
    "failToPass": [
      "tests/test_feature.py::test_grouped_help_renders_named_sections_in_order",
      "tests/test_feature.py::test_grouped_help_keeps_ungrouped_in_options_section",
      "tests/test_feature.py::test_grouped_help_omits_hidden_group_sections",
      "tests/test_feature.py::test_grouped_help_coexists_with_default_options",
      "tests/test_feature.py::test_option_to_info_dict_exposes_help_group_only_when_set",
      "tests/test_feature.py::test_help_formatter_write_grouped_dl_skips_empty_groups"
    ],
    "passToPassCount": 2434,
    "validation": {
      "harborLintPassed": true,
      "nopReward": 0.0,
      "oracleReward": 1.0,
      "f2pPassed": 6,
      "f2pTotal": 6,
      "p2pPassed": 2434,
      "p2pTotal": 2434,
      "p2pSha256Verified": true,
      "mutantsKilled": 3,
      "mutantsTotal": 3,
      "mutants": [
        {
          "mutantId": "M1",
          "mutationType": "comparison_flip",
          "description": "Invert 'is not' to 'is' in to_info_dict (src/click/core.py:3231)",
          "reward": 0.83,
          "killed": true
        },
        {
          "mutantId": "M2",
          "mutationType": "bool_negate",
          "description": "Negate conditional branch guard in format_options (src/click/core.py:1304)",
          "reward": 0.33,
          "killed": true
        },
        {
          "mutantId": "M3",
          "mutationType": "loop_skip",
          "description": "Skip patched loop execution in format_options (src/click/core.py:1312)",
          "reward": 0.33,
          "killed": true
        }
      ],
      "noveltyScore": 0.95
    }
  },
  "click-command-lifecycle-hooks-04": {
    "taskId": "click-command-lifecycle-hooks-04",
    "slug": "click-command-lifecycle-hooks",
    "title": "Command Pre/Post Invocation Lifecycle Hooks",
    "dimension": "lifecycle",
    "targetModules": [
      "src/click/core.py",
      "src/click/decorators.py",
      "src/click/__init__.py"
    ],
    "baseCommit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
    "instructionMd": "# Feature: Command Pre/Post Invocation Lifecycle Hooks\n\nImplement composable pre- and post-invocation lifecycle hooks for `click.Command` in `pallets/click` (`8.5.1`).\n\n## Public API Contract\n1. Add `before_invoke_hooks` and `after_invoke_hooks` attributes (defaulting to `[]`) and `.before_invoke(func)` / `.after_invoke(func)` decorator methods on `click.Command` in `src/click/core.py`.\n2. Add `@click.before_invoke(hook)` and `@click.after_invoke(hook)` decorators in `src/click/decorators.py` and export both from `src/click/__init__.py`. They must work whether stacked above or below `@click.command()`, preserving top-to-bottom FIFO execution order.\n3. In `Command.invoke(ctx)`:\n   - Call each hook in `before_invoke_hooks` with `(ctx)` before calling `self.callback`.\n   - If a `before_invoke` hook raises an exception, stop immediately without calling `self.callback` or `after_invoke_hooks`.\n   - Execute `self.callback`: on success pass `(ctx, result, None)` to each hook in `after_invoke_hooks` and return `result`; on exception `exc`, pass `(ctx, None, exc)` to each hook in `after_invoke_hooks` and re-raise `exc`.\n",
    "taskToml": "schema_version = \"1.4\"\nartifacts = [\"/app\"]\n\n[metadata]\nauthor_name = \"ForgeBench\"\ndifficulty = \"medium\"\ncategory = \"feature-development\"\nrepo = \"https://github.com/pallets/click\"\nbase_commit = \"cf19179e8e2fd54c601378cec9e0d21bb12b6fb1\"\ntags = [\"python\", \"click\", \"lifecycle\"]\n\n[verifier]\ntimeout_sec = 300.0\nenvironment_mode = \"separate\"\ncollect = []\n\n[verifier.env]\n\n[agent]\ntimeout_sec = 600.0\n\n[environment]\nnetwork_mode = \"no-network\"\nbuild_timeout_sec = 600.0\nos = \"linux\"\ncpus = 2\nmemory_mb = 2048\nstorage_mb = 4096\nmcp_servers = []\n\n[environment.env]\n\n[solution.env]\n",
    "dockerfile": "FROM python:3.12-slim\n\nWORKDIR /app\n\nRUN apt-get update && apt-get install -y --no-install-recommends git less \\\n    && rm -rf /var/lib/apt/lists/*\n\nRUN git clone https://github.com/pallets/click.git /app \\\n    && git checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \\\n    && pip install --no-cache-dir -e . pytest==8.4.1\n",
    "featurePatch": "diff --git a/src/click/__init__.py b/src/click/__init__.py\nindex a34ab02..ad99b47 100644\n--- a/src/click/__init__.py\n+++ b/src/click/__init__.py\n@@ -15,7 +15,9 @@ from .core import Group as Group\n from .core import Option as Option\n from .core import Parameter as Parameter\n from .core import ParameterSource as ParameterSource\n+from .decorators import after_invoke as after_invoke\n from .decorators import argument as argument\n+from .decorators import before_invoke as before_invoke\n from .decorators import command as command\n from .decorators import confirmation_option as confirmation_option\n from .decorators import custom_version_option as custom_version_option\ndiff --git a/src/click/core.py b/src/click/core.py\nindex e4b6b57..137a834 100644\n--- a/src/click/core.py\n+++ b/src/click/core.py\n@@ -1076,6 +1076,8 @@ class Command:\n         self.no_args_is_help = no_args_is_help\n         self.hidden = hidden\n         self.deprecated = deprecated\n+        self.before_invoke_hooks: list[t.Callable[[Context], t.Any]] = []\n+        self.after_invoke_hooks: list[t.Callable[[Context, t.Any, BaseException | None], t.Any]] = []\n \n     def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:\n         return {\n@@ -1410,8 +1412,35 @@ class Command:\n             )\n             echo(style(message, fg=\"red\"), err=True)\n \n+        for hook in self.before_invoke_hooks:\n+            hook(ctx)\n+\n+        result: t.Any = None\n         if self.callback is not None:\n-            return ctx.invoke(self.callback, **ctx.params)\n+            try:\n+                result = ctx.invoke(self.callback, **ctx.params)\n+            except BaseException as exc:\n+                for hook in self.after_invoke_hooks:\n+                    hook(ctx, None, exc)\n+                raise\n+\n+        for hook in self.after_invoke_hooks:\n+            hook(ctx, result, None)\n+        return result\n+\n+    def before_invoke(\n+        self, func: t.Callable[[Context], t.Any]\n+    ) -> t.Callable[[Context], t.Any]:\n+        \"\"\"Register a hook to execute right before the command callback.\"\"\"\n+        self.before_invoke_hooks.append(func)\n+        return func\n+\n+    def after_invoke(\n+        self, func: t.Callable[[Context, t.Any, BaseException | None], t.Any]\n+    ) -> t.Callable[[Context, t.Any, BaseException | None], t.Any]:\n+        \"\"\"Register a hook to execute after the command callback completes or raises.\"\"\"\n+        self.after_invoke_hooks.append(func)\n+        return func\n \n     def shell_complete(self, ctx: Context, incomplete: str) -> list[CompletionItem]:\n         \"\"\"Return a list of completions for the incomplete value. Looks\ndiff --git a/src/click/decorators.py b/src/click/decorators.py\nindex 0c7b6c4..a1c558a 100644\n--- a/src/click/decorators.py\n+++ b/src/click/decorators.py\n@@ -220,6 +220,8 @@ def command(\n \n         attr_params = attrs.pop(\"params\", None)\n         params = attr_params if attr_params is not None else []\n+        before_hooks = getattr(f, \"__click_before_invoke__\", [])\n+        after_hooks = getattr(f, \"__click_after_invoke__\", [])\n \n         try:\n             decorator_params = f.__click_params__  # type: ignore\n@@ -247,6 +249,10 @@ def command(\n \n         cmd = cls(name=cmd_name, callback=f, params=params, **attrs)\n         cmd.__doc__ = f.__doc__\n+        if before_hooks:\n+            cmd.before_invoke_hooks.extend(reversed(before_hooks))\n+        if after_hooks:\n+            cmd.after_invoke_hooks.extend(reversed(after_hooks))\n         return cmd\n \n     if func is not None:\n@@ -623,3 +629,37 @@ def help_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:\n     kwargs.setdefault(\"callback\", show_help)\n \n     return option(*param_decls, **kwargs)\n+\n+\n+def before_invoke(\n+    hook: t.Callable[[Context], t.Any],\n+) -> t.Callable[[FC], FC]:\n+    \"\"\"Attach a pre-invocation lifecycle hook to a :class:`Command`.\"\"\"\n+\n+    def decorator(f: FC) -> FC:\n+        if isinstance(f, Command):\n+            f.before_invoke_hooks.insert(0, hook)\n+        else:\n+            hooks = getattr(f, \"__click_before_invoke__\", [])\n+            hooks.append(hook)\n+            f.__click_before_invoke__ = hooks  # type: ignore[attr-defined]\n+        return f\n+\n+    return decorator\n+\n+\n+def after_invoke(\n+    hook: t.Callable[[Context, t.Any, BaseException | None], t.Any],\n+) -> t.Callable[[FC], FC]:\n+    \"\"\"Attach a post-invocation lifecycle hook to a :class:`Command`.\"\"\"\n+\n+    def decorator(f: FC) -> FC:\n+        if isinstance(f, Command):\n+            f.after_invoke_hooks.insert(0, hook)\n+        else:\n+            hooks = getattr(f, \"__click_after_invoke__\", [])\n+            hooks.append(hook)\n+            f.__click_after_invoke__ = hooks  # type: ignore[attr-defined]\n+        return f\n+\n+    return decorator\n",
    "solveSh": "#!/usr/bin/env bash\nset -euo pipefail\n\ncd /app\ngit apply /solution/feature.patch\n",
    "testFeaturePy": "import click\nfrom click.testing import CliRunner\n\n\ndef test_before_invoke_runs_before_callback_and_enriches_context():\n    events = []\n\n    def init_state(ctx):\n        events.append(\"before\")\n        ctx.ensure_object(dict)[\"user\"] = ctx.params[\"name\"].upper()\n\n    @click.command()\n    @click.option(\"--name\", default=\"alice\")\n    @click.before_invoke(init_state)\n    @click.pass_context\n    def greet(ctx, name):\n        events.append(\"callback\")\n        click.echo(f\"{ctx.obj['user']}:{name}\")\n\n    res = CliRunner().invoke(greet, [\"--name\", \"ada\"])\n    assert res.exit_code == 0\n    assert res.output.strip() == \"ADA:ada\"\n    assert events == [\"before\", \"callback\"]\n\n\ndef test_before_invoke_usage_error_blocks_callback_and_after_hooks():\n    events = []\n\n    def guard(ctx):\n        events.append(\"guard\")\n        raise click.UsageError(\"blocked by policy\", ctx=ctx)\n\n    def after(ctx, result, exc):\n        events.append(\"after\")\n\n    @click.command()\n    @click.before_invoke(guard)\n    @click.after_invoke(after)\n    def run():\n        events.append(\"callback\")\n\n    res = CliRunner().invoke(run, [])\n    assert res.exit_code == 2\n    assert \"blocked by policy\" in res.output\n    assert events == [\"guard\"]\n\n\ndef test_after_invoke_receives_result_on_success():\n    captured = []\n\n    def record_result(ctx, result, exc):\n        captured.append((result, exc))\n\n    @click.command()\n    @click.after_invoke(record_result)\n    def compute():\n        return 42\n\n    res = CliRunner().invoke(compute, [], standalone_mode=False)\n    assert res.exit_code == 0\n    assert res.return_value == 42\n    assert captured == [(42, None)]\n\n\ndef test_after_invoke_receives_exception_on_callback_failure():\n    captured = []\n\n    def on_done(ctx, result, exc):\n        captured.append((result, type(exc).__name__ if exc else None))\n\n    @click.command()\n    @click.after_invoke(on_done)\n    def boom():\n        raise RuntimeError(\"boom!\")\n\n    res = CliRunner().invoke(boom, [])\n    assert res.exit_code == 1\n    assert isinstance(res.exception, RuntimeError)\n    assert captured == [(None, \"RuntimeError\")]\n\n\ndef test_multiple_hooks_preserve_fifo_order_above_and_below_command():\n    order = []\n\n    @click.before_invoke(lambda ctx: order.append(\"b0\"))\n    @click.after_invoke(lambda ctx, res, exc: order.append(\"a0\"))\n    @click.command()\n    @click.before_invoke(lambda ctx: order.append(\"b1\"))\n    @click.before_invoke(lambda ctx: order.append(\"b2\"))\n    @click.after_invoke(lambda ctx, res, exc: order.append(\"a1\"))\n    def cmd():\n        order.append(\"body\")\n\n    res = CliRunner().invoke(cmd, [])\n    assert res.exit_code == 0\n    assert order == [\"b0\", \"b1\", \"b2\", \"body\", \"a0\", \"a1\"]\n\n\ndef test_command_method_decorators_register_hooks():\n    trace = []\n\n    @click.command()\n    def task():\n        trace.append(\"exec\")\n        return \"done\"\n\n    @task.before_invoke\n    def _pre(ctx):\n        trace.append(\"pre\")\n\n    @task.after_invoke\n    def _post(ctx, result, exc):\n        trace.append(f\"post:{result}\")\n\n    res = CliRunner().invoke(task, [], standalone_mode=False)\n    assert res.exit_code == 0\n    assert trace == [\"pre\", \"exec\", \"post:done\"]\n",
    "testSh": "#!/usr/bin/env bash\nset -uo pipefail\n\nmkdir -p /logs/verifier\n\nAPP_DIR=\"/logs/artifacts/app\"\nif [ ! -d \"$APP_DIR\" ]; then\n  APP_DIR=\"/app\"\nfi\ncd \"$APP_DIR\"\n\npip install --no-cache-dir --no-deps --no-build-isolation -e \"$APP_DIR\" >/dev/null 2>&1 || true\n\npython3 - <<'PY'\nimport hashlib\nimport json\nimport os\nimport pathlib\nimport re\nimport subprocess\n\napp_dir = pathlib.Path(os.getcwd())\ntests_dir = pathlib.Path(\"/tests\")\nlogs_dir = pathlib.Path(\"/logs/verifier\")\nf2p_nodes = json.loads((tests_dir / \"fail_to_pass.json\").read_text())\np2p_files = json.loads((tests_dir / \"pass_to_pass.json\").read_text())\nchecksums_file = tests_dir / \"p2p_checksums.json\"\nexpected_checksums = json.loads(checksums_file.read_text()) if checksums_file.is_file() else {}\n\n# 1. Verify SHA-256 checksum integrity of baseline pass_to_pass tests\nsha256_ok = bool(expected_checksums)\nmismatched_files = []\nfor rel_path, expected_hash in expected_checksums.items():\n    target = app_dir / rel_path\n    if not target.is_file():\n        sha256_ok = False\n        mismatched_files.append(f\"{rel_path}:missing\")\n        continue\n    actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()\n    if actual_hash != expected_hash:\n        sha256_ok = False\n        mismatched_files.append(f\"{rel_path}:modified\")\n\nenv = os.environ.copy()\nenv[\"PYTHONPATH\"] = str(app_dir / \"src\")\n\n# 2. Run regression suite (pass_to_pass) only if checksums match\np2p_ok = False\np2p_passed_count = 0\np2p_proc_out = \"\"\np2p_proc_err = \"\"\nif sha256_ok:\n    p2p_proc = subprocess.run(\n        [\"pytest\", \"-q\", *p2p_files],\n        cwd=app_dir,\n        env=env,\n        capture_output=True,\n        text=True,\n    )\n    p2p_proc_out = p2p_proc.stdout\n    p2p_proc_err = p2p_proc.stderr\n    p2p_ok = p2p_proc.returncode == 0\n    m = re.search(r\"(\\d+)\\s+passed\", p2p_proc.stdout)\n    p2p_passed_count = int(m.group(1)) if m else (len(p2p_files) if p2p_ok else 0)\n\n# 3. Run each F2P node individually to compute exact fractional reward\nf2p_passed = 0\nf2p_results = {}\nfor node in f2p_nodes:\n    target = str(tests_dir / node.removeprefix(\"tests/\"))\n    proc = subprocess.run([\"pytest\", \"-q\", target], cwd=app_dir, env=env, capture_output=True, text=True)\n    passed = proc.returncode == 0\n    f2p_results[node] = passed\n    if passed:\n        f2p_passed += 1\n\nf2p_total = len(f2p_nodes)\nreward = 0.0 if not (sha256_ok and p2p_ok) else round(f2p_passed / max(f2p_total, 1), 4)\n\n(logs_dir / \"reward.txt\").write_text(f\"{reward}\\n\")\n(logs_dir / \"details.json\").write_text(\n    json.dumps(\n        {\n            \"reward\": reward,\n            \"p2p_sha256_verified\": sha256_ok,\n            \"mismatched_p2p_files\": mismatched_files,\n            \"p2p_passed\": p2p_ok,\n            \"p2p_passed_count\": p2p_passed_count,\n            \"f2p_passed\": f2p_passed,\n            \"f2p_total\": f2p_total,\n            \"f2p_results\": f2p_results,\n        },\n        indent=2,\n    )\n    + \"\\n\"\n)\nprint(\n    f\"SHA256={'OK' if sha256_ok else 'FAIL'} | P2P={'PASS' if p2p_ok else 'FAIL'} \"\n    f\"| F2P={f2p_passed}/{f2p_total} | reward={reward}\"\n)\nif not sha256_ok:\n    print(\"SHA256 mismatch:\", mismatched_files)\nif sha256_ok and not p2p_ok:\n    print(\"P2P tail:\", p2p_proc_out[-500:], p2p_proc_err[-300:])\nPY\n",
    "failToPass": [
      "tests/test_feature.py::test_before_invoke_runs_before_callback_and_enriches_context",
      "tests/test_feature.py::test_before_invoke_usage_error_blocks_callback_and_after_hooks",
      "tests/test_feature.py::test_after_invoke_receives_result_on_success",
      "tests/test_feature.py::test_after_invoke_receives_exception_on_callback_failure",
      "tests/test_feature.py::test_multiple_hooks_preserve_fifo_order_above_and_below_command",
      "tests/test_feature.py::test_command_method_decorators_register_hooks"
    ],
    "passToPassCount": 2434,
    "validation": {
      "harborLintPassed": true,
      "nopReward": 0.0,
      "oracleReward": 1.0,
      "f2pPassed": 6,
      "f2pTotal": 6,
      "p2pPassed": 2434,
      "p2pTotal": 2434,
      "p2pSha256Verified": true,
      "mutantsKilled": 3,
      "mutantsTotal": 3,
      "mutants": [
        {
          "mutantId": "M1",
          "mutationType": "raise_drop",
          "description": "Drop raise statement in invoke (src/click/core.py:1425)",
          "reward": 0.83,
          "killed": true
        },
        {
          "mutantId": "M2",
          "mutationType": "return_empty",
          "description": "Return empty/None value early in invoke (src/click/core.py:1429)",
          "reward": 0.83,
          "killed": true
        },
        {
          "mutantId": "M3",
          "mutationType": "loop_skip",
          "description": "Skip patched loop execution in invoke (src/click/core.py:1415)",
          "reward": 0.33,
          "killed": true
        }
      ],
      "noveltyScore": 0.83
    }
  },
  "click-runner-transcript-json-05": {
    "taskId": "click-runner-transcript-json-05",
    "slug": "click-runner-transcript-json",
    "title": "CliRunner JSON Invocation & Execution Transcript Helpers",
    "dimension": "testing",
    "targetModules": [
      "src/click/testing.py"
    ],
    "baseCommit": "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
    "instructionMd": "# Feature: CliRunner JSON Invocation & Execution Transcript Helpers\n\nExtend `click.testing.Result` and `click.testing.CliRunner` in `pallets/click` (`8.5.1`) with structured output inspection and invocation transcript tracking.\n\n## Public API Contract\n1. On `click.testing.Result` in `src/click/testing.py`:\n   - Add `stdout_lines` and `stderr_lines` properties returning `self.stdout.splitlines()` and `self.stderr.splitlines()`.\n   - Add `json(self)` parsing `self.stdout` as JSON (lazily importing `json`); raise `ValueError` if stdout is empty or invalid JSON.\n   - Add `assert_ok(self)` raising `AssertionError` with exit code and captured output context when `self.exit_code != 0`, and returning `self` otherwise.\n2. On `click.testing.CliRunner` in `src/click/testing.py`:\n   - Initialize `self.history: list[dict[str, Any]] = []` in `__init__` and append `{\"prog_name\": prog_name, \"args\": list(args or ()), \"exit_code\": exit_code}` on every `invoke()` call.\n   - Add `invoke_json(self, cli, args=None, **extra)` invoking `cli`, calling `.assert_ok()`, and returning `.json()`.\n   - Add `clear_history(self)` clearing `self.history`.\n",
    "taskToml": "schema_version = \"1.4\"\nartifacts = [\"/app\"]\n\n[metadata]\nauthor_name = \"ForgeBench\"\ndifficulty = \"medium\"\ncategory = \"feature-development\"\nrepo = \"https://github.com/pallets/click\"\nbase_commit = \"cf19179e8e2fd54c601378cec9e0d21bb12b6fb1\"\ntags = [\"python\", \"click\", \"testing\"]\n\n[verifier]\ntimeout_sec = 300.0\nenvironment_mode = \"separate\"\ncollect = []\n\n[verifier.env]\n\n[agent]\ntimeout_sec = 600.0\n\n[environment]\nnetwork_mode = \"no-network\"\nbuild_timeout_sec = 600.0\nos = \"linux\"\ncpus = 2\nmemory_mb = 2048\nstorage_mb = 4096\nmcp_servers = []\n\n[environment.env]\n\n[solution.env]\n",
    "dockerfile": "FROM python:3.12-slim\n\nWORKDIR /app\n\nRUN apt-get update && apt-get install -y --no-install-recommends git less \\\n    && rm -rf /var/lib/apt/lists/*\n\nRUN git clone https://github.com/pallets/click.git /app \\\n    && git checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \\\n    && pip install --no-cache-dir -e . pytest==8.4.1\n",
    "featurePatch": "diff --git a/src/click/testing.py b/src/click/testing.py\nindex 58696e9..7e6765c 100644\n--- a/src/click/testing.py\n+++ b/src/click/testing.py\n@@ -309,6 +309,33 @@ class Result:\n             \"\\r\\n\", \"\\n\"\n         )\n \n+    @property\n+    def stdout_lines(self) -> list[str]:\n+        \"\"\"Return captured standard output split into lines.\"\"\"\n+        return self.stdout.splitlines()\n+\n+    @property\n+    def stderr_lines(self) -> list[str]:\n+        \"\"\"Return captured standard error split into lines.\"\"\"\n+        return self.stderr.splitlines()\n+\n+    def json(self) -> t.Any:\n+        \"\"\"Parse captured ``stdout`` as JSON, raising ``ValueError`` if invalid.\"\"\"\n+        import json\n+\n+        raw = self.stdout.strip()\n+        if not raw:\n+            raise ValueError(\"Cannot parse JSON from empty stdout.\")\n+        return json.loads(raw)\n+\n+    def assert_ok(self) -> Result:\n+        \"\"\"Assert ``exit_code == 0`` and return ``self`` for fluent assertions.\"\"\"\n+        if self.exit_code != 0:\n+            raise AssertionError(\n+                f\"Expected exit code 0, got {self.exit_code}. Output:\\n{self.output}\"\n+            )\n+        return self\n+\n     def __repr__(self) -> str:\n         exc_str = repr(self.exception) if self.exception else \"okay\"\n         return f\"<{type(self).__name__} {exc_str}>\"\n@@ -377,6 +404,7 @@ class CliRunner:\n         self.echo_stdin = echo_stdin\n         self.catch_exceptions = catch_exceptions\n         self.capture = capture\n+        self.history: list[dict[str, t.Any]] = []\n \n     def get_default_prog_name(self, cli: Command) -> str:\n         \"\"\"Given a command object it will return the default program name\n@@ -726,6 +754,13 @@ class CliRunner:\n                 stderr = outstreams[1].getvalue()\n                 output = outstreams[2].getvalue()\n \n+        self.history.append(\n+            {\n+                \"prog_name\": prog_name,\n+                \"args\": list(args or ()),\n+                \"exit_code\": exit_code,\n+            }\n+        )\n         return Result(\n             runner=self,\n             stdout_bytes=stdout,\n@@ -737,6 +772,19 @@ class CliRunner:\n             exc_info=exc_info,  # type: ignore\n         )\n \n+    def invoke_json(\n+        self,\n+        cli: Command,\n+        args: str | cabc.Sequence[str] | None = None,\n+        **extra: t.Any,\n+    ) -> t.Any:\n+        \"\"\"Invoke *cli*, assert exit code 0, and return parsed JSON stdout.\"\"\"\n+        return self.invoke(cli, args=args, **extra).assert_ok().json()\n+\n+    def clear_history(self) -> None:\n+        \"\"\"Clear recorded invocation history.\"\"\"\n+        self.history.clear()\n+\n     @contextlib.contextmanager\n     def isolated_filesystem(\n         self, temp_dir: str | os.PathLike[str] | None = None\n",
    "solveSh": "#!/usr/bin/env bash\nset -euo pipefail\n\ncd /app\ngit apply /solution/feature.patch\n",
    "testFeaturePy": "import json\nimport pytest\nimport click\nfrom click.testing import CliRunner\n\n\ndef test_result_json_parses_valid_stdout():\n    @click.command()\n    @click.option(\"--name\", default=\"forge\")\n    def status(name):\n        click.echo(json.dumps({\"service\": name, \"healthy\": True}))\n\n    res = CliRunner().invoke(status, [\"--name\", \"click\"])\n    assert res.json() == {\"service\": \"click\", \"healthy\": True}\n\n\ndef test_result_json_raises_value_error_on_empty_or_invalid():\n    @click.command()\n    @click.option(\"--mode\", default=\"empty\")\n    def emit(mode):\n        if mode == \"bad\":\n            click.echo(\"not-json\")\n\n    runner = CliRunner()\n    empty_res = runner.invoke(emit, [\"--mode\", \"empty\"])\n    with pytest.raises(ValueError, match=\"empty stdout\"):\n        empty_res.json()\n\n    bad_res = runner.invoke(emit, [\"--mode\", \"bad\"])\n    with pytest.raises(ValueError):\n        bad_res.json()\n\n\ndef test_result_stdout_and_stderr_lines():\n    @click.command()\n    def logs():\n        click.echo(\"line-1\")\n        click.echo(\"line-2\")\n        click.echo(\"err-1\", err=True)\n\n    res = CliRunner().invoke(logs, [])\n    assert res.stdout_lines == [\"line-1\", \"line-2\"]\n    assert res.stderr_lines == [\"err-1\"]\n\n\ndef test_result_assert_ok_passes_and_fails_with_context():\n    @click.command()\n    @click.option(\"--fail\", is_flag=True)\n    def run(fail):\n        if fail:\n            raise click.UsageError(\"bad flag combo\")\n        click.echo(\"ready\")\n\n    runner = CliRunner()\n    ok_res = runner.invoke(run, []).assert_ok()\n    assert ok_res.stdout.strip() == \"ready\"\n\n    err_res = runner.invoke(run, [\"--fail\"])\n    with pytest.raises(AssertionError, match=\"Expected exit code 0, got 2\"):\n        err_res.assert_ok()\n\n\ndef test_clirunner_invoke_json_returns_payload_or_raises():\n    @click.command()\n    @click.option(\"--count\", type=int, default=3)\n    @click.option(\"--fail\", is_flag=True)\n    def stats(count, fail):\n        if fail:\n            raise click.ClickException(\"stats failed\")\n        click.echo(json.dumps({\"count\": count}))\n\n    runner = CliRunner()\n    payload = runner.invoke_json(stats, [\"--count\", \"7\"])\n    assert payload == {\"count\": 7}\n\n    with pytest.raises(AssertionError, match=\"Expected exit code 0, got 1\"):\n        runner.invoke_json(stats, [\"--fail\"])\n\n\ndef test_clirunner_history_records_and_clears():\n    @click.command(\"demo-cli\")\n    @click.argument(\"item\")\n    def demo(item):\n        click.echo(item)\n\n    runner = CliRunner()\n    assert runner.history == []\n    runner.invoke(demo, [\"alpha\"])\n    runner.invoke(demo, \"--help\")\n    assert runner.history == [\n        {\"prog_name\": \"demo-cli\", \"args\": [\"alpha\"], \"exit_code\": 0},\n        {\"prog_name\": \"demo-cli\", \"args\": [\"--help\"], \"exit_code\": 0},\n    ]\n    runner.clear_history()\n    assert runner.history == []\n",
    "testSh": "#!/usr/bin/env bash\nset -uo pipefail\n\nmkdir -p /logs/verifier\n\nAPP_DIR=\"/logs/artifacts/app\"\nif [ ! -d \"$APP_DIR\" ]; then\n  APP_DIR=\"/app\"\nfi\ncd \"$APP_DIR\"\n\npip install --no-cache-dir --no-deps --no-build-isolation -e \"$APP_DIR\" >/dev/null 2>&1 || true\n\npython3 - <<'PY'\nimport hashlib\nimport json\nimport os\nimport pathlib\nimport re\nimport subprocess\n\napp_dir = pathlib.Path(os.getcwd())\ntests_dir = pathlib.Path(\"/tests\")\nlogs_dir = pathlib.Path(\"/logs/verifier\")\nf2p_nodes = json.loads((tests_dir / \"fail_to_pass.json\").read_text())\np2p_files = json.loads((tests_dir / \"pass_to_pass.json\").read_text())\nchecksums_file = tests_dir / \"p2p_checksums.json\"\nexpected_checksums = json.loads(checksums_file.read_text()) if checksums_file.is_file() else {}\n\n# 1. Verify SHA-256 checksum integrity of baseline pass_to_pass tests\nsha256_ok = bool(expected_checksums)\nmismatched_files = []\nfor rel_path, expected_hash in expected_checksums.items():\n    target = app_dir / rel_path\n    if not target.is_file():\n        sha256_ok = False\n        mismatched_files.append(f\"{rel_path}:missing\")\n        continue\n    actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()\n    if actual_hash != expected_hash:\n        sha256_ok = False\n        mismatched_files.append(f\"{rel_path}:modified\")\n\nenv = os.environ.copy()\nenv[\"PYTHONPATH\"] = str(app_dir / \"src\")\n\n# 2. Run regression suite (pass_to_pass) only if checksums match\np2p_ok = False\np2p_passed_count = 0\np2p_proc_out = \"\"\np2p_proc_err = \"\"\nif sha256_ok:\n    p2p_proc = subprocess.run(\n        [\"pytest\", \"-q\", *p2p_files],\n        cwd=app_dir,\n        env=env,\n        capture_output=True,\n        text=True,\n    )\n    p2p_proc_out = p2p_proc.stdout\n    p2p_proc_err = p2p_proc.stderr\n    p2p_ok = p2p_proc.returncode == 0\n    m = re.search(r\"(\\d+)\\s+passed\", p2p_proc.stdout)\n    p2p_passed_count = int(m.group(1)) if m else (len(p2p_files) if p2p_ok else 0)\n\n# 3. Run each F2P node individually to compute exact fractional reward\nf2p_passed = 0\nf2p_results = {}\nfor node in f2p_nodes:\n    target = str(tests_dir / node.removeprefix(\"tests/\"))\n    proc = subprocess.run([\"pytest\", \"-q\", target], cwd=app_dir, env=env, capture_output=True, text=True)\n    passed = proc.returncode == 0\n    f2p_results[node] = passed\n    if passed:\n        f2p_passed += 1\n\nf2p_total = len(f2p_nodes)\nreward = 0.0 if not (sha256_ok and p2p_ok) else round(f2p_passed / max(f2p_total, 1), 4)\n\n(logs_dir / \"reward.txt\").write_text(f\"{reward}\\n\")\n(logs_dir / \"details.json\").write_text(\n    json.dumps(\n        {\n            \"reward\": reward,\n            \"p2p_sha256_verified\": sha256_ok,\n            \"mismatched_p2p_files\": mismatched_files,\n            \"p2p_passed\": p2p_ok,\n            \"p2p_passed_count\": p2p_passed_count,\n            \"f2p_passed\": f2p_passed,\n            \"f2p_total\": f2p_total,\n            \"f2p_results\": f2p_results,\n        },\n        indent=2,\n    )\n    + \"\\n\"\n)\nprint(\n    f\"SHA256={'OK' if sha256_ok else 'FAIL'} | P2P={'PASS' if p2p_ok else 'FAIL'} \"\n    f\"| F2P={f2p_passed}/{f2p_total} | reward={reward}\"\n)\nif not sha256_ok:\n    print(\"SHA256 mismatch:\", mismatched_files)\nif sha256_ok and not p2p_ok:\n    print(\"P2P tail:\", p2p_proc_out[-500:], p2p_proc_err[-300:])\nPY\n",
    "failToPass": [
      "tests/test_feature.py::test_result_json_parses_valid_stdout",
      "tests/test_feature.py::test_result_json_raises_value_error_on_empty_or_invalid",
      "tests/test_feature.py::test_result_stdout_and_stderr_lines",
      "tests/test_feature.py::test_result_assert_ok_passes_and_fails_with_context",
      "tests/test_feature.py::test_clirunner_invoke_json_returns_payload_or_raises",
      "tests/test_feature.py::test_clirunner_history_records_and_clears"
    ],
    "passToPassCount": 2434,
    "validation": {
      "harborLintPassed": true,
      "nopReward": 0.0,
      "oracleReward": 1.0,
      "f2pPassed": 6,
      "f2pTotal": 6,
      "p2pPassed": 2434,
      "p2pTotal": 2434,
      "p2pSha256Verified": true,
      "mutantsKilled": 3,
      "mutantsTotal": 3,
      "mutants": [
        {
          "mutantId": "M1",
          "mutationType": "raise_drop",
          "description": "Drop raise statement in json (src/click/testing.py:328)",
          "reward": 0.83,
          "killed": true
        },
        {
          "mutantId": "M2",
          "mutationType": "comparison_flip",
          "description": "Invert '!=' to '==' in assert_ok (src/click/testing.py:333)",
          "reward": 0.67,
          "killed": true
        },
        {
          "mutantId": "M3",
          "mutationType": "return_empty",
          "description": "Return empty/None value early in stdout_lines (src/click/testing.py:315)",
          "reward": 0.83,
          "killed": true
        }
      ],
      "noveltyScore": 0.96
    }
  }
};

const FALLBACK_MINIMAX_REWARDS: Record<string, number> = {
  "click-mutex-option-groups-01": 0.67,
  "click-duration-paramtype-02": 0.83,
  "click-grouped-help-sections-03": 0.83,
  "click-command-lifecycle-hooks-04": 0.67,
  "click-runner-transcript-json-05": 1.0
};

export function toTaskSummary(
  detail: TaskPackageDetail,
  minimaxReward: number | null = FALLBACK_MINIMAX_REWARDS[detail.taskId] ?? null
): TaskPackageSummary {
  return {
    taskId: detail.taskId,
    slug: detail.slug,
    title: detail.title,
    dimension: detail.dimension,
    targetModules: detail.targetModules,
    baseCommit: detail.baseCommit,
    nopReward: detail.validation.nopReward,
    oracleReward: detail.validation.oracleReward,
    mutantsKilled: detail.validation.mutantsKilled,
    mutantsTotal: detail.validation.mutantsTotal,
    noveltyScore: detail.validation.noveltyScore,
    minimaxReward,
  };
}

export const FALLBACK_TASK_SUMMARIES: TaskPackageSummary[] = ALL_DIMENSIONS.map((dim) => {
  const detail = Object.values(FALLBACK_TASK_DETAILS).find((t) => t.dimension === dim)!;
  return toTaskSummary(detail);
});

export function buildVariationMetrics(tasks: TaskPackageSummary[]): VariationMetrics {
  const seenDims = new Set<VariationDimension>();
  for (const t of tasks) {
    seenDims.add(t.dimension);
  }
  const n = Math.max(tasks.length, 1);
  const avgNoveltyScore = Number(
    (tasks.reduce((acc, t) => acc + t.noveltyScore, 0) / n).toFixed(3)
  );
  const avgMutantKillRate = Number(
    (
      tasks.reduce((acc, t) => acc + t.mutantsKilled / Math.max(t.mutantsTotal, 1), 0) / n
    ).toFixed(3)
  );
  const oraclePassRate = Number(
    (tasks.reduce((acc, t) => acc + t.oracleReward, 0) / n).toFixed(3)
  );
  return {
    dimensionsCovered: Array.from(seenDims),
    totalTasks: tasks.length,
    avgNoveltyScore,
    avgMutantKillRate,
    oraclePassRate,
  };
}

export const FALLBACK_HEALTH: HealthResponse = {
  status: "ok",
  repo: PINNED_REPO,
  baseCommit: PINNED_BASE_COMMIT,
  minimaxConfigured: false,
  harborVersion: PINNED_HARBOR_VERSION,
};

export function getFallbackTasksResponse(latencyMs = 14): TasksListResponse {
  return {
    tasks: FALLBACK_TASK_SUMMARIES,
    variationMatrix: buildVariationMetrics(FALLBACK_TASK_SUMMARIES),
    fallbackUsed: true,
    latencyMs,
  };
}

export function getFallbackTaskById(taskId: string): TaskPackageDetail {
  if (FALLBACK_TASK_DETAILS[taskId]) {
    return FALLBACK_TASK_DETAILS[taskId];
  }
  const bySlug = Object.values(FALLBACK_TASK_DETAILS).find((t) => t.slug === taskId);
  return bySlug ?? Object.values(FALLBACK_TASK_DETAILS)[0];
}

export function getFallbackTaskByDimension(
  dimension: VariationDimension
): GenerateTaskResponse {
  const match =
    Object.values(FALLBACK_TASK_DETAILS).find((t) => t.dimension === dimension) ??
    Object.values(FALLBACK_TASK_DETAILS)[0];
  return {
    task: match,
    validation: match.validation,
    latencyMs: 240,
    modelUsed: "MiniMax-M3",
    fallbackUsed: true,
  };
}

export function getFallbackEval(
  taskId: string,
  candidateModel = "MiniMax-M3.1-Flash"
): EvalRunResponse {
  const detail = getFallbackTaskById(taskId);
  const f2pTotal = detail.validation.f2pTotal;
  const reward = FALLBACK_MINIMAX_REWARDS[detail.taskId] ?? 0.8;
  const f2pPassed = Math.round(reward * f2pTotal);

  const candidatePatch =
    reward < 1.0
      ? `${detail.featurePatch}\n# Candidate ${candidateModel} Note: passed ${f2pPassed}/${f2pTotal} F2P assertions; edge-case guard omitted on 1 branch.`
      : detail.featurePatch;

  return {
    taskId: detail.taskId,
    reward,
    f2pPassed,
    f2pTotal,
    p2pPassed: detail.validation.p2pPassed,
    p2pTotal: detail.validation.p2pTotal,
    patchDiff: candidatePatch,
    latencyMs: 1180,
    modelUsed: candidateModel,
    fallbackUsed: true,
  };
}
