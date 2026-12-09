"""End-to-end tests: a real MCP client talks to the server in memory, no network and no model."""

import json
from datetime import date
from pathlib import Path

import pytest
from mcp import Client

from ai_news_mcp.archive import keywords, load_archive, week_bounds
from ai_news_mcp.server import DEFAULT_ARCHIVE, create_server

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def write(folder: Path, day: str, record: dict) -> None:
    (folder / f"{day}.json").write_text(json.dumps(record), encoding="utf-8")


@pytest.fixture
def archive_dir(tmp_path: Path) -> Path:
    # An old-style brief (headlines only) and two new-style briefs (links, outlets, coverage).
    write(tmp_path, "2026-11-02", {
        "sujets": ["Nvidia unveils new AI chips for data centers", "EU regulators open probe into OpenAI"],
        "secteurs": {"puces": 100.0, "regulation": 40.0}, "part_ia": 0.30,
    })
    write(tmp_path, "2026-11-04", {
        "sujets": [], "secteurs": {"puces": 80.0, "regulation": 60.0}, "part_ia": 0.40,
        "articles_lus": 2500, "sources": 141,
        "details": [{"titre": "Anthropic launches Claude agents for enterprises", "lien": "https://example.org/a",
                     "media": "Reuters", "couverture": 12, "secteurs": ["agents"]}],
    })
    write(tmp_path, "2026-11-10", {
        "sujets": ["Anthropic and Nvidia sign a chip deal"], "secteurs": {"puces": 60.0, "regulation": 90.0},
        "part_ia": 0.20,
    })
    (tmp_path / "notes.json").write_text("{}", encoding="utf-8")  # not a brief: must be ignored
    return tmp_path


@pytest.fixture
def server(archive_dir: Path):
    return create_server(load_archive(archive_dir))


async def call(server, tool: str, **args):
    async with Client(server, raise_exceptions=True) as client:
        return await client.call_tool(tool, args)


def data(result) -> dict:
    assert not result.is_error, result.content
    return result.structured_content


# ---------------------------------------------------------------------- discovery

async def test_lists_four_read_only_tools(server):
    async with Client(server, raise_exceptions=True) as client:
        tools = (await client.list_tools()).tools
    assert sorted(t.name for t in tools) == ["get_brief", "search_stories", "sector_trends", "week_summary"]
    assert all(t.annotations.read_only_hint and not t.annotations.destructive_hint for t in tools)
    assert all(t.output_schema for t in tools)


# ---------------------------------------------------------------------- get_brief

async def test_get_brief_without_date_returns_latest(server):
    out = data(await call(server, "get_brief"))
    assert out["date"] == "2026-11-10"
    assert out["top_sectors"][0] == {"sector": "regulation", "articles_per_day": 90.0}
    assert out["ai_share_percent"] == 20.0


async def test_get_brief_keeps_links_and_translates_sectors(server):
    out = data(await call(server, "get_brief", date="2026-11-04"))
    assert out["stories"][0]["url"] == "https://example.org/a"
    assert out["stories"][0]["coverage"] == 12
    assert {s["sector"] for s in out["top_sectors"]} == {"chips", "regulation"}
    assert out["cite_as"] == "AI news brief of 2026-11-04"


async def test_get_brief_on_missing_day_suggests_closest(server):
    result = await call(server, "get_brief", date="2026-11-03")
    assert result.is_error
    assert "2026-11-02" in result.content[0].text and "2026-11-04" in result.content[0].text


async def test_bad_date_is_refused_with_a_clear_message(server):
    result = await call(server, "get_brief", date="last tuesday")
    assert result.is_error and "YYYY-MM-DD" in result.content[0].text


# ---------------------------------------------------------------------- search_stories

async def test_search_ranks_full_matches_first(server):
    out = data(await call(server, "search_stories", query="Anthropic Nvidia"))
    assert out["hits"][0]["title"] == "Anthropic and Nvidia sign a chip deal"
    assert out["hits"][0]["match"] == 1.0
    assert len(out["hits"]) == 3


async def test_search_matches_word_prefixes_and_respects_period(server):
    out = data(await call(server, "search_stories", query="chip", since="2026-11-01", until="2026-11-05"))
    assert [h["date"] for h in out["hits"]] == ["2026-11-02"]


async def test_search_refuses_reversed_period_and_empty_query(server):
    assert (await call(server, "search_stories", query="ai", since="2026-11-10", until="2026-11-01")).is_error
    assert (await call(server, "search_stories", query="   ")).is_error


async def test_search_limit_is_capped(server):
    out = data(await call(server, "search_stories", query="Anthropic", limit=1))
    assert len(out["hits"]) == 1


# ---------------------------------------------------------------------- sector_trends

async def test_sector_trends_ranks_and_measures_change(server):
    out = data(await call(server, "sector_trends"))
    assert out["briefs"] == 3
    chips = next(r for r in out["ranking"] if r["sector"] == "chips")
    assert chips["first_half_average"] == 100.0 and chips["second_half_average"] == 70.0
    assert chips["change_percent"] == -30.0
    assert out["series"] == []


async def test_sector_trends_for_one_sector_accepts_french_name(server):
    out = data(await call(server, "sector_trends", sector="puces"))
    assert [r["sector"] for r in out["ranking"]] == ["chips"]
    assert [p["articles_per_day"] for p in out["series"]] == [100.0, 80.0, 60.0]


async def test_sector_trends_rejects_unknown_sector(server):
    result = await call(server, "sector_trends", sector="biotech")
    assert result.is_error and "robotics" in result.content[0].text


# ---------------------------------------------------------------------- week_summary

async def test_week_summary_groups_monday_to_sunday(server):
    out = data(await call(server, "week_summary", date="2026-11-05"))
    assert (out["week_from"], out["week_to"]) == ("2026-11-02", "2026-11-08")
    assert out["brief_dates"] == ["2026-11-02", "2026-11-04"]
    assert len(out["stories"]) == 3
    assert out["ai_share_average_percent"] == 35.0


async def test_week_summary_on_empty_week_explains_range(server):
    result = await call(server, "week_summary", date="2026-12-20")
    assert result.is_error and "2026-11-02" in result.content[0].text


# ---------------------------------------------------------------------- resource and prompt

async def test_brief_resource_and_weekly_prompt(server):
    async with Client(server, raise_exceptions=True) as client:
        resource = await client.read_resource("brief://2026-11-04")
        prompt = await client.get_prompt("weekly_report", {"week_of": "2026-11-04"})
    assert "Anthropic launches Claude agents" in resource.contents[0].text
    assert "Reuters" in resource.contents[0].text
    assert "2026-11-04" in prompt.messages[0].content.text


# ---------------------------------------------------------------------- helpers and real data

def test_keywords_strip_accents_and_stopwords():
    assert keywords("La Régulation of the AI") == ["la", "regulation", "ai"]


def test_week_bounds():
    assert week_bounds(date(2026, 12, 9)) == (date(2026, 12, 7), date(2026, 12, 13))


def test_most_mentioned_counts_names_in_two_headlines(archive_dir):
    archive = load_archive(archive_dir)
    names = dict(archive.most_mentioned(archive.briefs))
    assert names == {"Nvidia": 2, "Anthropic": 2}  # "EU", "OpenAI", "Claude" appear only once


def test_bundled_archive_loads():
    archive = load_archive(DEFAULT_ARCHIVE)
    assert len(archive.briefs) >= 30
    assert archive.first_day == date(2026, 10, 20)
    assert all(b.stories for b in archive.briefs)


def test_empty_folder_fails_loudly(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_archive(tmp_path)
