#!/usr/bin/env python3
"""Shared deterministic 0-token PreToolUse guard for Claude Code and Google Antigravity."""
import json
import os
import pathlib
import re
import sys

ALLOWED_ENV_TEMPLATES = {".env.example", ".env.sample", ".env.template"}
ENV_READ_CMDS = {
    "cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg",
    "awk", "sed", "strings", "base64", "xxd", "od", "hexdump", "source", ".",
}


def is_protected_env_path(path_str: str) -> bool:
    if not path_str:
        return False
    cleaned = path_str.strip().strip("\"'`")
    base = os.path.basename(cleaned)
    if base in ALLOWED_ENV_TEMPLATES:
        return False
    return base == ".env" or base.startswith(".env.")


def iter_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from iter_strings(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from iter_strings(item)


def check_command(cmd: str):
    if not cmd:
        return None

    # 1. Force push / hard reset to remote
    if re.search(
        r"\bgit\s+(push\s+.*--force|push(\s+[^\s\"']+)*\s+(-f|\+[A-Za-z0-9_./-]+)(\s|\"|'|;|&|\||$)|reset\s+--hard\s+origin\b)",
        cmd,
        re.IGNORECASE,
    ):
        return "BLOCKED: Destructive git command disabled during hackathon sprints. Commit or stash safely instead."

    # 2. Recursive delete of / or home
    if re.search(
        r"\brm\s+(-[A-Za-z]*[rR][A-Za-z]*\s+|--recursive\s+)+(/|/\*|~|~/|\$HOME/?|\$\{HOME\}/?)(\s|\"|'|;|&|\||$)",
        cmd,
    ):
        return "BLOCKED: Recursive delete of / or home directory."

    # 3. Git hook bypass (--no-verify, commit -n, or repointing core.hooksPath away from .githooks)
    cmd_unquoted = re.sub(r'"(?:\\.|[^"\\])*"|\'[^\']*\'', '""', cmd)
    if re.search(
        r"\bgit\s+commit\b[^;&|]*(\s--no-verify\b|\s-[A-Za-z]*n[A-Za-z]*(\s|\"|'|;|&|\||$))",
        cmd_unquoted,
    ) or re.search(
        r"\bgit\s+(-c\s+core\.hooksPath=|config\s+(--local\s+|--global\s+)?core\.hooksPath\s+(?!\.githooks(\s|\"|'|;|&|\||$)))",
        cmd_unquoted,
    ):
        return "BLOCKED: Bypassing .githooks/pre-commit (--no-verify / core.hooksPath) is disabled. Fix the gate failure or log out-of-lock issues in docs/HANDOFF.md."

    # 4. Reading .env secrets via shell utilities or input redirection
    for seg in re.split(r"[;&|]+|\$\(|\n", cmd):
        tokens = re.findall(r"""[^\s"'`<>]+|"[^"]*"|'[^']*'""", seg.strip())
        if not tokens:
            continue
        # Strip leading env assignments or sudo/env wrappers
        idx = 0
        while idx < len(tokens) and (
            "=" in tokens[idx] or tokens[idx] in {"env", "command", "builtin"}
        ):
            idx += 1
        if idx < len(tokens):
            prog = os.path.basename(tokens[idx].strip("\"'"))
            if prog in ENV_READ_CMDS:
                for tok in tokens[idx + 1 :]:
                    if is_protected_env_path(tok):
                        return "BLOCKED: Reading .env secrets via shell commands is disabled. Check .env.example for variable names."
        # Also catch `< .env` redirection
        for m in re.finditer(r"<\s*([^\s;&|\"']+|\"[^\"]+\"|'[^']+')", seg):
            if is_protected_env_path(m.group(1)):
                return "BLOCKED: Redirecting .env files into shell commands is disabled."

    return None


def emit(mode: str, decision: str, reason: str = ""):
    if mode == "agy":
        out = {"decision": decision}
        if reason:
            out["reason"] = reason
        sys.stdout.write(json.dumps(out) + "\n")
        sys.exit(0)
    else:
        if decision == "deny":
            sys.stderr.write(reason + "\n")
            sys.exit(2)
        sys.exit(0)


def main():
    mode = "claude"
    if len(sys.argv) >= 3 and sys.argv[1] == "--mode":
        mode = sys.argv[2]

    root = pathlib.Path(os.environ.get("PROJECT_ROOT") or pathlib.Path(__file__).resolve().parent.parent)
    patterns_file = root / "scripts" / "secret-patterns.txt"
    raw = sys.stdin.read()

    if not patterns_file.is_file():
        emit(
            mode,
            "deny",
            f"BLOCKED: {patterns_file} is missing, so the secret guard cannot run. Restore it from the kit.",
        )

    patterns = [
        re.compile(line.strip().replace("[:space:]", r" \t\r\n"), re.MULTILINE)
        for line in patterns_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    try:
        data = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        data = {}

    # 1. Secret check across raw payload and decoded JSON strings
    haystacks = [raw] + list(iter_strings(data))
    for pat in patterns:
        if any(pat.search(h) for h in haystacks):
            emit(
                mode,
                "deny",
                "BLOCKED: Potential hardcoded API key or secret detected. Use .env and reference environment variables.",
            )

    # 2. Extract tool metadata for Claude vs Antigravity
    cmd = ""
    target_path = ""
    bypass_sandbox = False

    if isinstance(data, dict):
        # Claude Code payload
        tool_input = data.get("tool_input")
        if isinstance(tool_input, dict):
            cmd = tool_input.get("command", "") or ""
            target_path = tool_input.get("file_path", "") or tool_input.get("path", "") or ""

        # Antigravity payload
        tool_call = data.get("toolCall")
        if isinstance(tool_call, dict):
            args = tool_call.get("args")
            if isinstance(args, dict):
                cmd = cmd or args.get("CommandLine", "") or ""
                target_path = target_path or args.get("Path", "") or ""
                bypass_sandbox = bool(args.get("BypassSandbox", False))

    if is_protected_env_path(target_path):
        emit(
            mode,
            "deny",
            "BLOCKED: Direct agent access to .env files is disabled. Reference variable names from .env.example.",
        )

    cmd_err = check_command(cmd)
    if cmd_err:
        emit(mode, "deny", cmd_err)

    if mode == "agy" and bypass_sandbox:
        emit(mode, "ask", "Command requests unsandboxed execution.")

    emit(mode, "allow")


if __name__ == "__main__":
    main()
