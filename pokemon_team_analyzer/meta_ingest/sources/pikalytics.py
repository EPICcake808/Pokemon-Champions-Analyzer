"""Pikalytics usage cross-check (secondary source).

Pikalytics has no public JSON API, but its "Most Used" leaderboard for the
Champions Reg M-A pokedex is server-rendered. Each row is an
``a.tournament-top20-card`` whose final href path segment is already a
catalog-aligned token (e.g. ``.../Charizard-Mega-Y``) and whose
``span.tournament-top20-usage`` holds the percentage. We parse that with
BeautifulSoup (already a project dependency) and degrade gracefully — any failure
returns ``available=False`` so reconciliation simply flags Pikalytics as missing.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .. import DEFAULT_FORMAT_CODE
from ..http import HttpError, get_text
from . import SourceUsage

_PERCENT_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*%")


def parse_usage_html(html: str) -> dict[str, float]:
    """Parse the server-rendered leaderboard into ``{token: percent}``."""

    soup = BeautifulSoup(html, "html.parser")
    token_pct: dict[str, float] = {}

    for card in soup.select("a.tournament-top20-card"):
        href = card.get("href") or ""
        slug = href.rstrip("/").rsplit("/", 1)[-1] if href else ""
        token = slug.strip().lower()
        if not token:
            data_name = card.get("data-name") or ""
            token = data_name.strip().lower().replace(" ", "-")
        if not token:
            continue

        usage_node = card.select_one(".tournament-top20-usage")
        usage_text = usage_node.get_text(strip=True) if usage_node else ""
        if not usage_text:
            # Fall back to the aria-label ("... 51.50 percent usage").
            usage_text = str(card.get("aria-label") or "")
        match = _PERCENT_PATTERN.search(usage_text)
        if not match:
            continue
        token_pct[token] = round(float(match.group(1)), 2)

    return token_pct


def fetch_usage(*, format_code: str = DEFAULT_FORMAT_CODE, sleep=None) -> SourceUsage:
    format_slug = "gen9championsvgc2026reg" + format_code.lower().replace("-", "")
    url = f"https://www.pikalytics.com/pokedex/{format_slug}"
    kwargs = {} if sleep is None else {"sleep": sleep}
    try:
        html = get_text(url, **kwargs)
    except HttpError as error:
        return SourceUsage(
            name="Pikalytics",
            provenance_url=url,
            available=False,
            note=f"fetch failed: {error.reason}",
        )

    token_pct = parse_usage_html(html)
    if not token_pct:
        return SourceUsage(
            name="Pikalytics",
            provenance_url=url,
            available=False,
            note="no usage rows found in page markup",
        )

    return SourceUsage(
        name="Pikalytics",
        provenance_url=url,
        available=True,
        token_pct=token_pct,
        note=f"parsed {len(token_pct)} leaderboard rows",
    )
