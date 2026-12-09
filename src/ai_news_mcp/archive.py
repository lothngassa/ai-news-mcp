"""Read-only access to the daily AI news archive.

Each file in the archive folder is one daily brief, named after the day it was sent (YYYY-MM-DD.json).
The files come from the news-watch pipeline and use French keys; this module turns them into clean,
English, typed objects. It never writes anything.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

# The pipeline stores sector names in French. Clients and models see the English names.
SECTORS = {
    "agents": "agents",
    "cyber": "cybersecurity",
    "devtools": "dev-tools",
    "espace": "space",
    "financement": "funding",
    "fintech": "fintech",
    "mobile": "mobile",
    "modeles": "models",
    "opensource": "open-source",
    "puces": "chips",
    "quantique": "quantum",
    "regulation": "regulation",
    "robotique": "robotics",
}

# Small words that would match almost every headline and make search noisy.
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have", "in", "into", "is", "it", "its",
    "new", "of", "on", "or", "over", "says", "that", "the", "their", "this", "to", "was", "what", "with", "after",
    "about", "news", "story", "stories", "any",
}


@dataclass(frozen=True)
class Story:
    title: str
    url: str | None = None          # only in briefs archived after 2026-12-09
    outlet: str | None = None
    coverage: int | None = None     # number of distinct outlets that covered the story
    sectors: tuple[str, ...] = ()


@dataclass(frozen=True)
class Brief:
    day: date                       # the day the brief was sent
    stories: tuple[Story, ...]
    sectors: dict[str, float]       # weighted number of articles per day, by sector
    ai_share: float | None          # share of all articles that were about AI (0 to 1)
    articles_read: int | None = None
    sources: int | None = None


@dataclass
class Archive:
    briefs: list[Brief] = field(default_factory=list)  # sorted from oldest to newest

    # ------------------------------------------------------------------ lookups

    @property
    def first_day(self) -> date:
        return self.briefs[0].day

    @property
    def last_day(self) -> date:
        return self.briefs[-1].day

    def get(self, day: date) -> Brief | None:
        return next((b for b in self.briefs if b.day == day), None)

    def nearest_days(self, day: date, count: int = 3) -> list[date]:
        """The archived days closest to `day`, to help a caller who asked for a day without a brief."""
        return sorted(sorted((b.day for b in self.briefs), key=lambda d: abs((d - day).days))[:count])

    def between(self, since: date | None, until: date | None) -> list[Brief]:
        return [b for b in self.briefs if (since is None or b.day >= since) and (until is None or b.day <= until)]

    # ------------------------------------------------------------------ search

    def search(self, query: str, since: date | None = None, until: date | None = None,
               limit: int = 10) -> list[tuple[Brief, Story, float]]:
        """Keyword search over headlines. Best matches first, then the most recent.

        The score is the share of query words found in the headline. A query word also matches a longer
        headline word that starts with it ("chip" finds "chips", "regulat" finds "regulators").
        """
        terms = keywords(query)
        if not terms:
            return []
        hits = []
        for brief in self.between(since, until):
            for story in brief.stories:
                words = keywords(story.title)
                found = sum(1 for t in terms if any(w == t or (len(t) >= 4 and w.startswith(t)) for w in words))
                if found:
                    hits.append((brief, story, found / len(terms)))
        hits.sort(key=lambda h: (h[2], h[0].day), reverse=True)
        return hits[:limit]

    # ------------------------------------------------------------------ names

    def most_mentioned(self, briefs: list[Brief], count: int = 8) -> list[tuple[str, int]]:
        """Names that come back most often in the headlines of `briefs` (OpenAI, Nvidia, Anthropic...).

        A name is a capitalised word that is never written in lowercase anywhere in the archive: "Anthropic" is
        a name, "Judge" is not, because "judge" appears in other headlines. A name must appear in two headlines.
        """
        lowercase = {w for b in self.briefs for s in b.stories for w in words_of(s.title) if w[0].islower()}
        counter: Counter[str] = Counter()
        for brief in briefs:
            for story in brief.stories:
                counter.update({w for w in words_of(story.title)
                                if w[0].isupper() and len(w) > 2 and w.lower() not in lowercase})
        return [(name, n) for name, n in counter.most_common() if n >= 2][:count]

    # ------------------------------------------------------------------ trends

    def sector_series(self, sector: str, since: date | None, until: date | None) -> list[tuple[date, float]]:
        return [(b.day, b.sectors[sector]) for b in self.between(since, until) if sector in b.sectors]


# ---------------------------------------------------------------------- helpers

def keywords(text: str) -> list[str]:
    """Lowercase words without accents or stopwords: 'Régulation de l'IA' -> ['regulation', 'l', 'ia']."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return [w for w in re.findall(r"[a-z0-9]+", plain) if w not in STOPWORDS]


def words_of(text: str) -> list[str]:
    return re.findall(r"[A-Za-z][\w\-]*", text)


def week_bounds(day: date) -> tuple[date, date]:
    """Monday and Sunday of the ISO week that contains `day`."""
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6)


# ---------------------------------------------------------------------- loading

def load_archive(folder: Path) -> Archive:
    """Load every YYYY-MM-DD.json file of `folder`. Files with another name are ignored."""
    briefs = []
    for path in sorted(folder.glob("*.json")):
        try:
            day = date.fromisoformat(path.stem)
        except ValueError:
            continue
        briefs.append(parse_brief(day, json.loads(path.read_text(encoding="utf-8"))))
    if not briefs:
        raise FileNotFoundError(f"No daily brief found in {folder}")
    return Archive(briefs)


def parse_brief(day: date, raw: dict) -> Brief:
    details = raw.get("details")
    if details:  # newer briefs: one record per story, with link and outlets
        stories = tuple(
            Story(title=d["titre"], url=d.get("lien"), outlet=d.get("media"), coverage=d.get("couverture"),
                  sectors=tuple(SECTORS.get(s, s) for s in d.get("secteurs", [])))
            for d in details
        )
    else:  # older briefs: headlines only
        stories = tuple(Story(title=t) for t in raw.get("sujets", []))
    return Brief(
        day=day,
        stories=stories,
        sectors={SECTORS.get(k, k): float(v) for k, v in raw.get("secteurs", {}).items()},
        ai_share=raw.get("part_ia"),
        articles_read=raw.get("articles_lus"),
        sources=raw.get("sources"),
    )
