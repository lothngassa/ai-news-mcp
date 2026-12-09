"""Tool-call evaluation: does Claude pick the right tool, with the right arguments, for 40 real questions?

Each question is sent to Claude through the Claude Code CLI, with this MCP server as its ONLY tool source
(no web, no files, no shell). We record every tool call. A question passes when the FIRST tool call matches
one of the expected calls; for out-of-scope questions it passes when Claude calls no tool at all.

Run:  uv run python evals/run_eval.py [--model sonnet] [--workers 4] [--only b01,s03]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "evals" / "questions.jsonl"
RESULTS = ROOT / "evals" / "results"
TOOLS = ["get_brief", "search_stories", "sector_trends", "week_summary"]
PREFIX = "mcp__ai-news__"


# ---------------------------------------------------------------------- one question

def ask(question: str, model: str, workdir: Path) -> dict:
    """Send one question to Claude with only the ai-news server available, and collect what it did."""
    config = workdir / "mcp.json"
    config.write_text(json.dumps({"mcpServers": {"ai-news": {
        "command": "uv", "args": ["run", "--quiet", "--directory", str(ROOT), "ai-news-mcp"]}}}))
    command = [
        shutil.which("claude") or "claude", "-p", question,
        "--model", model,
        "--mcp-config", str(config), "--strict-mcp-config",   # this server and nothing else
        "--tools", "",                                        # no built-in tools: no web, files or shell
        "--allowedTools", " ".join(PREFIX + t for t in TOOLS),
        "--setting-sources", "",                              # ignore local settings, hooks and CLAUDE.md
        "--output-format", "stream-json", "--verbose", "--max-turns", "6",
    ]
    started = time.monotonic()
    run = subprocess.run(command, cwd=workdir, capture_output=True, text=True, encoding="utf-8",
                         stdin=subprocess.DEVNULL, timeout=300)
    calls, answer, model_used, cost = [], "", None, None
    for line in run.stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            model_used = event.get("model")
        elif event.get("type") == "assistant":
            for block in event["message"]["content"]:
                if block["type"] == "tool_use":
                    calls.append({"tool": block["name"].removeprefix(PREFIX), "args": block["input"]})
                elif block["type"] == "text":
                    answer = block["text"]
        elif event.get("type") == "result":
            cost = event.get("total_cost_usd")
    return {"calls": calls, "answer": answer, "model": model_used, "seconds": round(time.monotonic() - started, 1),
            "cost_usd": cost, "exit_code": run.returncode, "stderr": run.stderr[-500:] if run.returncode else ""}


# ---------------------------------------------------------------------- grading

def check(rule: dict, value) -> bool:
    """One argument rule. Missing or empty values count as absent."""
    absent = value is None or (isinstance(value, str) and not value.strip())
    text = "" if absent else str(value).strip().lower()
    for kind, expected in rule.items():
        if kind == "absent":
            return absent
        if kind.startswith("absent_or_"):
            if absent:
                return True
            kind = kind.removeprefix("absent_or_")
        if absent:
            return False
        if kind == "eq":
            return text == str(expected).lower()
        if kind == "any":
            return any(word in text for word in expected)
        if kind == "between":
            return expected[0] <= text <= expected[1]
    raise ValueError(f"Unknown rule {rule}")


def grade(expect: list[dict], calls: list[dict]) -> tuple[bool, str]:
    if expect[0]["tool"] is None:
        return (not calls, "no tool call, as expected" if not calls else f"called {calls[0]['tool']} needlessly")
    if not calls:
        return False, "no tool call"
    first = calls[0]
    for option in expect:
        if first["tool"] == option["tool"] and all(check(r, first["args"].get(k)) for k, r in option["args"].items()):
            return True, "ok"
    return False, f"first call {first['tool']}({json.dumps(first['args'])}) does not match"


# ---------------------------------------------------------------------- run

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--only", default="", help="comma-separated question ids")
    options = parser.parse_args()

    questions = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]
    if options.only:
        questions = [q for q in questions if q["id"] in options.only.split(",")]

    def run_one(q: dict) -> dict:
        with tempfile.TemporaryDirectory() as tmp:  # neutral folder: no project file leaks into the context
            out = ask(q["question"], options.model, Path(tmp))
        passed, reason = grade(q["expect"], out["calls"])
        print(f"{'PASS' if passed else 'FAIL'}  {q['id']}  {reason}", flush=True)
        return {**q, **out, "passed": passed, "reason": reason}

    with ThreadPoolExecutor(options.workers) as pool:
        rows = list(pool.map(run_one, questions))

    passed = sum(r["passed"] for r in rows)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{stamp}.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    write_report(rows, RESULTS / f"{stamp}.md", options.model)
    print(f"\n{passed}/{len(rows)} correct first tool calls ({100 * passed / len(rows):.1f}%)")


def write_report(rows: list[dict], path: Path, model: str) -> None:
    passed = sum(r["passed"] for r in rows)
    models = sorted({r["model"] for r in rows if r["model"]})
    by_tool: dict[str, list[bool]] = {}
    for r in rows:
        by_tool.setdefault(r["expect"][0]["tool"] or "(no tool)", []).append(r["passed"])
    lines = [
        "# Tool-call evaluation", "",
        f"- Date: {datetime.now():%Y-%m-%d %H:%M}",
        f"- Model: {', '.join(models) or model} (through the Claude Code CLI, this MCP server as the only tool source)",
        f"- **Correct first tool call: {passed}/{len(rows)} ({100 * passed / len(rows):.1f}%)**",
        f"- Median time per question: {sorted(r['seconds'] for r in rows)[len(rows) // 2]} s", "",
        "| Expected tool | Correct |", "|---|---|",
        *[f"| {tool} | {sum(v)}/{len(v)} |" for tool, v in by_tool.items()], "",
        "| Id | Question | First call | Result |", "|---|---|---|---|",
    ]
    for r in rows:
        first = r["calls"][0] if r["calls"] else None
        call = f"`{first['tool']}({json.dumps(first['args'])})`" if first else "none"
        lines.append(f"| {r['id']} | {r['question']} | {call} | {'PASS' if r['passed'] else 'FAIL: ' + r['reason']} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
