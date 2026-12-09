# ai-news-mcp

[![CI](https://github.com/lothngassa/ai-news-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/lothngassa/ai-news-mcp/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB)
![MCP](https://img.shields.io/badge/MCP-server-6E56CF)
![Eval 40/40](https://img.shields.io/badge/eval-40%2F40%20correct%20tool%20calls-2EA043)
![License MIT](https://img.shields.io/badge/license-MIT-lightgrey)

**Ask Claude about two months of AI news, and get answers backed by the daily briefs.**

An MCP server that gives Claude (Desktop, Code, or any MCP client) safe, read-only access to the archive of a daily
AI and tech news brief. The brief comes from a pipeline that reads 2,500+ articles from 140+ sources every evening
and keeps the stories that matter. This server turns that archive into four tools Claude can call.

<a href="https://cdn.jsdelivr.net/gh/lothngassa/ai-news-mcp@ba57f40/docs/video/ai-news-mcp-demo.mp4"><img src="docs/video/preview.webp" alt="Claude answers a question about Nvidia in November 2026 by calling search_stories on the ai-news server" width="100%"></a>

**[&#9654; Watch the 84-second demo](https://cdn.jsdelivr.net/gh/lothngassa/ai-news-mcp@ba57f40/docs/video/ai-news-mcp-demo.mp4)**: four real Claude sessions. Every word on screen comes from the transcripts in [docs/video/transcripts/](docs/video/transcripts/). The file is also in [docs/video/](docs/video/).

```text
You:     Which stories about Nvidia came up in November 2026?
Claude:  -> search_stories(query="Nvidia", since="2026-11-01", until="2026-11-30")
         Search found 13 Nvidia stories in the November 2026 briefs.
         - Nov 16: Nvidia's board is reportedly "not considering" hiring Jensen Huang back
         - ...

You:     Was there a brief on 2026-11-10?
Claude:  -> get_brief(date="2026-11-10")
         No, the archive has no brief for 2026-11-10. The closest briefs are 2026-11-05, 2026-11-06
         and 2026-11-07. I can pull one of those.
```

<img src="docs/demo_card.png" alt="A real answer from the evaluation run: Claude calls week_summary and ranks the most mentioned companies of the week" width="100%">

## Results

40 real questions, written and frozen before the first run: 10 for `get_brief`, 12 for `search_stories`, 8 for
`sector_trends`, 7 for `week_summary`, and 3 out-of-scope questions where the right answer is to call no tool. A
question passes when Claude's **first** tool call is the right tool with the right arguments (dates, query,
sector).

| Run | Model | Correct first tool call | Median time per question | Report |
|---|---|---|---|---|
| 2026-12-09 14:38 | claude-sonnet-5-5 | **40/40** | 9.4 s | [report](evals/results/2026-12-09_1438.md) |
| 2026-12-09 14:40 | claude-sonnet-5-5 | **40/40** | 10.7 s | [report](evals/results/2026-12-09_1440.md) |

The traps were handled too: asked about a day with no brief, or an empty week, Claude says so and offers the
closest dates instead of inventing an answer. The eval runs through the Claude Code CLI with this server as the
only tool source (no web, no files, no shell). 20 unit tests cover the tools, the resource and the prompt.

## Tools

| Tool | What it answers | Example call |
|---|---|---|
| `get_brief` | What was in the brief of a given day (or the latest)? | `get_brief(date="2026-11-19")` |
| `search_stories` | Every story about a company, product, person or topic, over any period | `search_stories(query="Anthropic", since="2026-12-01")` |
| `sector_trends` | Which sectors got the most news, which grew or shrank; day-by-day values for one sector; average share of AI news | `sector_trends(sector="chips", since="2026-11-01", until="2026-11-30")` |
| `week_summary` | One week at a glance: every story, top sectors, names that kept coming back | `week_summary(date="2026-11-23")` |

Also: a resource template `brief://{day}` (one brief as Markdown) and a prompt `weekly_report` (a 250-word weekly
report for a busy executive).

## How it is built

```mermaid
flowchart LR
    P[News pipeline<br/>2,500+ articles a day] -->|one JSON file per brief| A[(Archive<br/>YYYY-MM-DD.json)]
    A --> L[archive.py<br/>load, translate, search, count]
    L --> S[server.py<br/>4 read-only tools<br/>validated arguments<br/>typed outputs]
    S <-->|MCP over stdio| C[Claude Desktop / Claude Code]
```

Design decisions:

- **Read-only by construction.** No tool writes, deletes or reaches the network, and every tool declares it
  (`read_only_hint=True`, `destructive_hint=False`, `open_world_hint=False`). Dates are parsed and checked before
  anything is read, and no argument is ever used as a file path.
- **Errors that help the model recover.** A day without a brief returns the closest days that have one; an unknown
  sector returns the list of valid sectors. In the evaluation, Claude used these messages to answer correctly
  instead of guessing.
- **Typed outputs.** Each tool returns a pydantic model, so the client gets a JSON schema of exactly what comes
  back.
- **Two data formats.** Older briefs stored only headlines; newer ones also store the link, outlet and coverage of
  every story. The server reads both and cites links when they exist.
- **Evaluated on tool choice, not prose.** Picking the wrong tool, or the right tool with the wrong dates, is the
  first thing that breaks when a server grows. The eval measures exactly that, and includes 3 out-of-scope
  questions where the right answer is to call no tool at all.

## Run it

Requirements: Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest -q                       # 20 tests, no network, no model
```

Connect it to Claude Code:

```bash
claude mcp add ai-news -- uv run --directory /path/to/ai-news-mcp ai-news-mcp
```

Connect it to Claude Desktop: copy `claude_desktop_config.example.json` into your Claude Desktop configuration and
fix the paths.

By default the server reads the snapshot in `data/archive/`. Point `AI_NEWS_ARCHIVE_DIR` at the live archive folder
to follow the brief day by day.

Run the evaluation (needs the Claude Code CLI, signed in):

```bash
uv run python evals/run_eval.py                # 40 questions, about 3 minutes with 4 workers
uv run python evals/run_eval.py --only b01,s03 # a few questions
```

## Adapting it to your data

The same pattern fits any business data you want Claude to query safely: a CRM, a ticketing system, a product
catalogue, internal reports. Replace `archive.py` with a read-only client for your system, keep the validation and
the typed outputs, write 30 to 50 real questions with the tool call you expect for each, and measure before you
ship.

## Project layout

```text
src/ai_news_mcp/
  archive.py                       loads the daily briefs, search, trends, weekly bounds
  server.py                        MCP server: 4 tools, 1 resource, 1 prompt, typed outputs, input validation
data/archive/                      31 daily briefs (public headlines and sector statistics)
evals/
  questions.jsonl                  40 questions with the expected tool call, frozen before the first run
  run_eval.py                      runs Claude on each question and grades the first tool call
  results/                         two full runs, 40/40 each
tests/test_server.py               20 offline tests through the MCP client
docs/HOW_IT_WORKS_FR.md            code walkthrough (French)
claude_desktop_config.example.json how to plug it into Claude Desktop
```

## Data

`data/archive/` holds a snapshot of the briefs from 2026-10-20 to 2026-12-08 (31 briefs; the pipeline does not run
on days the machine is off): public news headlines and sector statistics, no personal data.
