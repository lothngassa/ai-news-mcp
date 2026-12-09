"""Capture real Claude sessions for the demo video.

Same call as evals/run_eval.py ask(): the ai-news server is the only tool source, no built-in tools,
no local settings. The raw stream-json output of each question is saved in docs/video/transcripts/.

Run:  py docs/video/capture.py [--model sonnet]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "transcripts"
TOOLS = ["get_brief", "search_stories", "sector_trends", "week_summary"]
PREFIX = "mcp__ai-news__"

QUESTIONS = {
    "q1_missing_day": "Was there a brief on 2026-11-10? If so, what did it say?",
    "q2_nvidia_november": "Which stories about Nvidia came up in November 2026?",
    "q3_chips_november": "How did chip news evolve day by day in November 2026?",
    "q4_week": "Summarize the week of 2026-11-23.",
    "q5_top_sector": "Which sector got the most news coverage over the whole archive?",
    "q6_out_of_scope": "What is the capital of Australia?",
}


def capture(name: str, question: str, model: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        config = workdir / "mcp.json"
        config.write_text(json.dumps({"mcpServers": {"ai-news": {
            "command": "uv", "args": ["run", "--quiet", "--directory", str(ROOT), "ai-news-mcp"]}}}))
        command = [
            shutil.which("claude") or "claude", "-p", question,
            "--model", model,
            "--mcp-config", str(config), "--strict-mcp-config",
            "--tools", "",
            "--allowedTools", " ".join(PREFIX + t for t in TOOLS),
            "--setting-sources", "",
            "--output-format", "stream-json", "--verbose", "--max-turns", "10",
        ]
        run = subprocess.run(command, cwd=workdir, capture_output=True, text=True, encoding="utf-8",
                             stdin=subprocess.DEVNULL, timeout=600)
    (OUT / f"{name}.jsonl").write_text(run.stdout, encoding="utf-8")
    print(name, "exit", run.returncode, len(run.stdout), "chars", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--only", default="")
    options = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, question in QUESTIONS.items():
        if options.only and name not in options.only.split(","):
            continue
        capture(name, question, options.model)


if __name__ == "__main__":
    main()
