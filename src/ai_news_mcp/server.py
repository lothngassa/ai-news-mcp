"""MCP server: gives Claude (or any MCP client) read-only access to the daily AI news archive.

Four tools, one resource template and one prompt. Every tool only reads the archive: no tool can write,
delete or reach the network, and every argument is validated before use.
"""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from .archive import SECTORS, Archive, Brief, Story, load_archive, week_bounds

DEFAULT_ARCHIVE = Path(__file__).resolve().parents[2] / "data" / "archive"
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True,
                            open_world_hint=False)
MAX_RESULTS = 50


# ---------------------------------------------------------------------- what the tools return

class StoryOut(BaseModel):
    title: str
    url: str | None = Field(None, description="Link to the lead article (briefs archived after 2026-12-09).")
    outlet: str | None = None
    coverage: int | None = Field(None, description="Number of distinct outlets that covered the story.")


class SectorScore(BaseModel):
    sector: str
    articles_per_day: float = Field(description="Weighted number of articles about this sector that day.")


class BriefOut(BaseModel):
    date: str
    stories: list[StoryOut]
    top_sectors: list[SectorScore]
    ai_share_percent: float | None = Field(None, description="Share of all articles that were about AI.")
    articles_read: int | None = None
    sources: int | None = None
    cite_as: str


class SearchHit(BaseModel):
    date: str
    title: str
    url: str | None = None
    outlet: str | None = None
    match: float = Field(description="Share of the query words found in the headline, from 0 to 1.")


class SearchOut(BaseModel):
    query: str
    searched_from: str
    searched_to: str
    hits: list[SearchHit]


class SectorTrend(BaseModel):
    sector: str
    average: float
    first_half_average: float
    second_half_average: float
    change_percent: float | None = Field(description="Second half of the period compared with the first half.")


class Point(BaseModel):
    date: str
    articles_per_day: float


class TrendsOut(BaseModel):
    period_from: str
    period_to: str
    briefs: int
    ranking: list[SectorTrend] = Field(description="Sectors, most active first.")
    series: list[Point] = Field(description="Day-by-day values, only when one sector was asked for.")
    ai_share_average_percent: float | None


class Mention(BaseModel):
    name: str
    headlines: int


class WeekOut(BaseModel):
    week_from: str
    week_to: str
    brief_dates: list[str]
    stories: list[SearchHit]
    top_sectors: list[SectorScore]
    most_mentioned: list[Mention]
    ai_share_average_percent: float | None


# ---------------------------------------------------------------------- argument checks

def parse_day(value: str | None, name: str) -> date | None:
    if value is None or value == "":
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise ToolError(f"`{name}` must be a date written YYYY-MM-DD, got {value!r}.") from None


def parse_period(since: str | None, until: str | None) -> tuple[date | None, date | None]:
    start, end = parse_day(since, "since"), parse_day(until, "until")
    if start and end and start > end:
        raise ToolError(f"`since` ({start}) is after `until` ({end}).")
    return start, end


def parse_sector(value: str) -> str:
    wanted = value.strip().lower()
    for french, english in SECTORS.items():
        if wanted in (english, french, english.replace("-", " "), english.replace("-", "")):
            return english
    raise ToolError(f"Unknown sector {value!r}. Valid sectors: {', '.join(sorted(SECTORS.values()))}.")


# ---------------------------------------------------------------------- shaping

def story_out(story: Story) -> StoryOut:
    return StoryOut(title=story.title, url=story.url, outlet=story.outlet, coverage=story.coverage)


def hit(brief: Brief, story: Story, match: float = 1.0) -> SearchHit:
    return SearchHit(date=brief.day.isoformat(), title=story.title, url=story.url, outlet=story.outlet,
                     match=round(match, 2))


def averages(briefs: list[Brief]) -> dict[str, float]:
    totals: dict[str, list[float]] = {}
    for brief in briefs:
        for sector, value in brief.sectors.items():
            totals.setdefault(sector, []).append(value)
    return {sector: round(sum(v) / len(v), 1) for sector, v in totals.items()}


def top_sectors(scores: dict[str, float], count: int = 5) -> list[SectorScore]:
    best = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:count]
    return [SectorScore(sector=s, articles_per_day=v) for s, v in best]


def ai_share_average(briefs: list[Brief]) -> float | None:
    shares = [b.ai_share for b in briefs if b.ai_share is not None]
    return round(100 * sum(shares) / len(shares), 1) if shares else None


def brief_markdown(brief: Brief) -> str:
    lines = [f"# AI news brief, {brief.day.isoformat()}", ""]
    for i, story in enumerate(brief.stories, 1):
        source = f" ({story.outlet}, {story.url})" if story.url else ""
        lines.append(f"{i}. {story.title}{source}")
    lines += ["", "Most active sectors: " + ", ".join(f"{s.sector} {s.articles_per_day}"
                                                       for s in top_sectors(brief.sectors))]
    return "\n".join(lines)


# ---------------------------------------------------------------------- the server

def create_server(archive: Archive) -> MCPServer:
    instructions = (
        f"Archive of daily AI and tech news briefs, from {archive.first_day} to {archive.last_day} "
        f"({len(archive.briefs)} briefs; some days have none). Each brief holds the 5 to 10 stories that mattered "
        "that day, the activity of 13 sectors and the share of AI news. Use get_brief for one day, search_stories "
        "for a company, product or topic, sector_trends for how sectors evolve over a period, and week_summary for "
        "a whole week. Dates are YYYY-MM-DD. Always cite the brief date, and the link when there is one."
    )
    mcp = MCPServer(name="ai-news", instructions=instructions)

    @mcp.tool(annotations=READ_ONLY)
    def get_brief(date: str | None = None) -> BriefOut:
        """Get the daily brief sent on a given day: its stories, most active sectors and share of AI news.

        Args:
            date: Day of the brief, YYYY-MM-DD. Leave empty for the most recent brief.
        """
        day = parse_day(date, "date") or archive.last_day
        brief = archive.get(day)
        if brief is None:
            near = ", ".join(d.isoformat() for d in archive.nearest_days(day))
            raise ToolError(f"No brief on {day}. Closest briefs: {near}.")
        return BriefOut(
            date=brief.day.isoformat(),
            stories=[story_out(s) for s in brief.stories],
            top_sectors=top_sectors(brief.sectors),
            ai_share_percent=round(100 * brief.ai_share, 1) if brief.ai_share is not None else None,
            articles_read=brief.articles_read,
            sources=brief.sources,
            cite_as=f"AI news brief of {brief.day.isoformat()}",
        )

    @mcp.tool(annotations=READ_ONLY)
    def search_stories(query: str, since: str | None = None, until: str | None = None,
                       limit: int = 10) -> SearchOut:
        """Search every archived brief for stories about a company, product, person or topic.

        Args:
            query: A few keywords, for example "Nvidia chips" or "EU AI Act".
            since: First day to search, YYYY-MM-DD (optional).
            until: Last day to search, YYYY-MM-DD (optional).
            limit: Maximum number of stories to return, 1 to 50.
        """
        if not query.strip() or len(query) > 200:
            raise ToolError("`query` must be between 1 and 200 characters.")
        start, end = parse_period(since, until)
        hits = archive.search(query, start, end, max(1, min(limit, MAX_RESULTS)))
        return SearchOut(
            query=query,
            searched_from=(start or archive.first_day).isoformat(),
            searched_to=(end or archive.last_day).isoformat(),
            hits=[hit(b, s, m) for b, s, m in hits],
        )

    @mcp.tool(annotations=READ_ONLY)
    def sector_trends(since: str | None = None, until: str | None = None, sector: str | None = None) -> TrendsOut:
        """Compare how much news each sector got over a period, and whether it grew or shrank.

        Also returns the average share of AI news over the period.

        Sectors: agents, chips, cybersecurity, dev-tools, fintech, funding, mobile, models, open-source,
        quantum, regulation, robotics, space.

        Args:
            since: First day of the period, YYYY-MM-DD (optional, default: start of the archive).
            until: Last day of the period, YYYY-MM-DD (optional, default: latest brief).
            sector: One sector to get its day-by-day values (optional).
        """
        start, end = parse_period(since, until)
        wanted = parse_sector(sector) if sector else None
        briefs = archive.between(start, end)
        if not briefs:
            raise ToolError(f"No brief between {start or archive.first_day} and {end or archive.last_day}.")
        half = max(1, len(briefs) // 2)
        first, second, overall = averages(briefs[:half]), averages(briefs[half:] or briefs), averages(briefs)
        ranking = [
            SectorTrend(
                sector=s, average=overall[s], first_half_average=first.get(s, 0.0),
                second_half_average=second.get(s, 0.0),
                change_percent=round(100 * (second.get(s, 0.0) - first[s]) / first[s], 1) if first.get(s) else None,
            )
            for s in sorted(overall, key=overall.get, reverse=True)
            if wanted is None or s == wanted
        ]
        series = [Point(date=d.isoformat(), articles_per_day=v) for d, v in archive.sector_series(wanted, start, end)] \
            if wanted else []
        return TrendsOut(period_from=briefs[0].day.isoformat(), period_to=briefs[-1].day.isoformat(),
                         briefs=len(briefs), ranking=ranking, series=series,
                         ai_share_average_percent=ai_share_average(briefs))

    @mcp.tool(annotations=READ_ONLY)
    def week_summary(date: str | None = None) -> WeekOut:
        """Summarise one week (Monday to Sunday): every story, the most active sectors and the names that came back.

        Args:
            date: Any day of the week, YYYY-MM-DD. Leave empty for the week of the most recent brief.
        """
        monday, sunday = week_bounds(parse_day(date, "date") or archive.last_day)
        briefs = archive.between(monday, sunday)
        if not briefs:
            raise ToolError(f"No brief in the week of {monday} to {sunday}. "
                            f"The archive runs from {archive.first_day} to {archive.last_day}.")
        return WeekOut(
            week_from=monday.isoformat(), week_to=sunday.isoformat(),
            brief_dates=[b.day.isoformat() for b in briefs],
            stories=[hit(b, s) for b in briefs for s in b.stories],
            top_sectors=top_sectors(averages(briefs)),
            most_mentioned=[Mention(name=n, headlines=c) for n, c in archive.most_mentioned(briefs)],
            ai_share_average_percent=ai_share_average(briefs),
        )

    @mcp.resource("brief://{day}", mime_type="text/markdown")
    def brief_resource(day: str) -> str:
        """One daily brief as Markdown, for clients that attach resources to the conversation."""
        brief = archive.get(parse_day(day, "day") or archive.last_day)
        if brief is None:
            raise ValueError(f"No brief on {day}.")
        return brief_markdown(brief)

    @mcp.prompt()
    def weekly_report(week_of: str) -> str:
        """Write a short weekly AI news report for a busy executive."""
        return (f"Use the ai-news tools to write a weekly AI news report for the week that contains {week_of}. "
                "Start with the 3 stories that matter most and why, then the sectors that grew or shrank, "
                "then one thing to watch next week. Cite the brief date for every claim. 250 words maximum.")

    return mcp


def main() -> None:
    folder = Path(os.environ.get("AI_NEWS_ARCHIVE_DIR", DEFAULT_ARCHIVE))
    server = create_server(load_archive(folder))
    if "--http" in sys.argv:
        server.run(transport="streamable-http")
    else:
        server.run()


if __name__ == "__main__":
    main()
