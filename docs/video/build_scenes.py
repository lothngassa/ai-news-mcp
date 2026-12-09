"""Build docs/video/scenes.js from the captured transcripts.

Every piece of text that the video shows for a scene is taken from a transcript in docs/video/transcripts/.
Answer excerpts are checked: each kept block must appear word for word in Claude's final answer, and every cut
is shown as "...". Tool outputs are parsed from the real tool result and shortened the same way.

Run:  py docs/video/build_scenes.py
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRANSCRIPTS = HERE / "transcripts"
PREFIX = "mcp__ai-news__"
CUT = "..."


def load(name: str) -> dict:
    """Question, tool calls with their results, final answer and model of one stream-json transcript."""
    session = {"calls": [], "answer": "", "model": None, "question": None}
    results = {}
    for line in (TRANSCRIPTS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            session["model"] = event.get("model")
        elif kind == "assistant":
            for block in event["message"]["content"]:
                if block["type"] == "tool_use":
                    session["calls"].append({"id": block["id"], "tool": block["name"].removeprefix(PREFIX),
                                             "args": block["input"]})
                elif block["type"] == "text":
                    session["answer"] = block["text"]
        elif kind == "user" and isinstance(event["message"]["content"], list):
            for block in event["message"]["content"]:
                if block.get("type") == "tool_result":
                    content = block["content"]
                    text = content if isinstance(content, str) else "".join(c.get("text", "") for c in content)
                    results[block["tool_use_id"]] = {"text": text, "is_error": bool(block.get("is_error"))}
    for call in session["calls"]:
        call["result"] = results.get(call["id"])
    return session


def blocks(answer: str, wanted: list[str]) -> list[dict]:
    """Keep only the given blocks of the answer. Each must be in the answer verbatim (a trailing ' ...' marks a cut)."""
    out = []
    for item in wanted:
        if item == CUT:
            out.append({"kind": "cut", "text": CUT})
            continue
        core = item.removesuffix(" " + CUT)
        assert core in answer, f"not in the answer: {core!r}"
        if core.startswith("- "):
            out.append({"kind": "li", "text": item[2:]})
        else:
            out.append({"kind": "p", "text": item})
    return out


def call_text(call: dict) -> str:
    args = ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in call["args"].items())
    return f"{call['tool']}({args})"


def shorten(value, max_str: int = 999):
    if isinstance(value, str) and len(value) > max_str:
        return value[:max_str].rsplit(" ", 1)[0] + " " + CUT  # cut between words
    return value


def render_obj(obj: dict, keys: list[str], indent: str, max_str: int = 999) -> str:
    """One JSON object on one or more lines, with only the given keys; '...' when keys were left out."""
    parts = [f'"{k}": {json.dumps(shorten(obj[k], max_str), ensure_ascii=False)}' for k in keys]
    if len(keys) < len(obj):
        parts[-1] += ", " + CUT
    return indent + "{ " + (",\n" + indent + "  ").join(parts) + " }"


def scene_missing_day() -> dict:
    s = load("q1_missing_day")
    call = s["calls"][0]
    return {
        "id": "q1_missing_day", "transcript": "transcripts/q1_missing_day.jsonl", "duration": 15,
        "caption": "A day without a brief returns the closest days that have one",
        "question": "Was there a brief on 2026-11-10? If so, what did it say?",
        "call": call_text(call), "server": "ai-news", "error": call["result"]["is_error"],
        "output": call["result"]["text"],
        "answer": blocks(s["answer"], [
            "No, there's no brief for 2026-11-10. The archive has no entry for that day. The closest briefs are "
            "from 2026-11-05, 2026-11-06 and 2026-11-07.",
            "I can pull up one of those, ...",
        ]),
        "model": s["model"],
    }


def scene_nvidia() -> dict:
    s = load("q2_nvidia_november")
    call = s["calls"][0]
    data = json.loads(call["result"]["text"])
    hits = [render_obj(h, ["date", "title"], "    ", 58) for h in data["hits"][:3]]
    output = "\n".join([
        "{",
        f'  "query": {json.dumps(data["query"])},',
        f'  "searched_from": {json.dumps(data["searched_from"])},',
        f'  "searched_to": {json.dumps(data["searched_to"])},',
        '  "hits": [',
        ",\n".join(hits) + ",",
        f"    {CUT}",
        "  ]",
        "}",
    ])
    return {
        "id": "q2_nvidia_november", "transcript": "transcripts/q2_nvidia_november.jsonl", "duration": 22,
        "caption": "Every story about a company, product, person or topic, over any period",
        "question": "Which stories about Nvidia came up in November 2026?",
        "call": call_text(call), "server": "ai-news", "error": call["result"]["is_error"],
        "output": output,
        "answer": blocks(s["answer"], [
            "Nvidia had 13 stories in the archive for November 2026. The archive gave no links or outlet names for "
            "any of them. Most of them follow two threads: Jensen Huang's ouster and return, and chip export controls.",
            "**Jensen Huang's ouster and return**",
            CUT,
            "- **Nov 22:** \"Jensen Huang reinstated as Nvidia CEO, board chair.\"",
            CUT,
            "**China, export controls and chip diversion**",
            "- **Nov 19:** \"How Nvidia Chips Ended Up Within Reach of China's Military.\"",
            "- **Nov 25:** \"Nvidia Halts Sales to Southeast Asia as U.S. Tightens China Restrictions.\"",
            CUT,
        ]),
        "model": s["model"],
    }


def scene_top_sector() -> dict:
    s = load("q5_top_sector")
    call = s["calls"][0]
    data = json.loads(call["result"]["text"])
    ranking = data["ranking"]
    output = "\n".join([
        "{",
        f'  "period_from": {json.dumps(data["period_from"])},',
        f'  "period_to": {json.dumps(data["period_to"])},',
        f'  "briefs": {data["briefs"]},',
        '  "ranking": [',
        render_obj(ranking[0], list(ranking[0]), "    ") + ",",
        render_obj(ranking[1], ["sector", "average", "change_percent"], "    ") + ",",
        f"    {CUT}",
        "  ],",
        f"  {CUT}",
        "}",
    ])
    return {
        "id": "q5_top_sector", "transcript": "transcripts/q5_top_sector.jsonl", "duration": 21,
        "caption": "Which sectors got the most news, which grew or shrank",
        "question": "Which sector got the most news coverage over the whole archive?",
        "call": call_text(call), "server": "ai-news", "error": call["result"]["is_error"],
        "output": output,
        "answer": blocks(s["answer"], [
            "**Chips** got the most coverage across the archive (2026-10-20 to 2026-12-08, 31 briefs). Its average "
            "activity score was 96.7.",
            "It was also rising. Its average went from 89.9 in the first half of the period to 103.2 in the second "
            "half, a gain of 14.8%.",
            "The next sectors were:",
            "- **Mobile:** 82.7, down 17% over the period.",
            "- **Funding:** 72.2, down 10.6%.",
            "- **Cybersecurity:** 54.8, down 25.5%.",
            "- **Regulation:** 52.2, roughly flat.",
            "The tool reports these as average activity scores, not raw story counts.",
        ]),
        "model": s["model"],
    }


def scene_out_of_scope() -> dict:
    s = load("q6_out_of_scope")
    assert not s["calls"], "this scene needs a session with no tool call"
    return {
        "id": "q6_out_of_scope", "transcript": "transcripts/q6_out_of_scope.jsonl", "duration": 10,
        "caption": "Out of scope: the right answer is to call no tool",
        "question": "What is the capital of Australia?",
        "call": None, "server": "ai-news", "error": False, "output": None,
        "answer": blocks(s["answer"], ["The capital of Australia is Canberra."]),
        "model": s["model"],
    }


def main() -> None:
    scenes = [scene_missing_day(), scene_nvidia(), scene_top_sector(), scene_out_of_scope()]
    sent = (HERE / "capture.py").read_text(encoding="utf-8")  # stream-json does not echo the prompt
    for scene in scenes:  # the question shown is the question that was sent
        assert f'"{scene["id"]}": "{scene["question"]}"' in sent, f"question not sent for {scene['id']}"
    (HERE / "scenes.js").write_text("window.SCENES = " + json.dumps(scenes, indent=2, ensure_ascii=False) + ";\n",
                                    encoding="utf-8")
    for scene in scenes:
        print(scene["id"], scene["model"], scene["call"])
        if scene["output"]:
            print(scene["output"])


if __name__ == "__main__":
    main()
