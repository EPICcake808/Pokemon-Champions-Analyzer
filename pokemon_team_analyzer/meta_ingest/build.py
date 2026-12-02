"""Orchestrate ingestion into a validated meta-snapshot feed + reconciliation report."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..analyzer import COMMON_META_POKEMON_CONTEXT, _render_series, _render_species_token
from . import DEFAULT_FORMAT_CODE, DEFAULT_REGULATION_ID
from .discover import DiscoveryResult, discover_shells
from .reconcile import ReconcileReport, reconcile
from .schema import validate_feed
from .sources import SourceUsage
from .sources import limitless, limitlessvgc, pikalytics, pokemon_zone
from .usage import UsageReport, compute_usage

MAX_COMMON_META_POKEMON = 10
_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT_PATH = _REPO_ROOT / "build" / "meta-snapshots.json"
PUBLISH_OUT_PATH = _REPO_ROOT / "web" / "public" / "meta-snapshots.json"


class NoTournamentData(RuntimeError):
    """No teams were available for the requested format and window."""


@dataclass
class IngestResult:
    feed: dict[str, object]
    usage: UsageReport
    discovery: DiscoveryResult
    reconcile_report: ReconcileReport
    warnings: list[str]


def _iso_now() -> str:
    # Zod's z.string().datetime() requires a trailing "Z" (UTC) and rejects
    # numeric offsets, so emit the same form the rest of the app uses.
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _build_common_meta_pokemon(
    usage: UsageReport, snapshots: list[dict[str, object]], format_code: str = DEFAULT_FORMAT_CODE
) -> list[dict[str, object]]:
    featured_by_token: dict[str, list[str]] = {}
    for snapshot in snapshots:
        label = str(snapshot["label"])
        for token in snapshot["key_pokemon"]:  # type: ignore[union-attr]
            featured_by_token.setdefault(str(token), [])
            if label not in featured_by_token[str(token)]:
                featured_by_token[str(token)].append(label)

    common: list[dict[str, object]] = []
    for entry in usage.top(MAX_COMMON_META_POKEMON):
        species = _render_species_token(entry.token)
        context = COMMON_META_POKEMON_CONTEXT.get(entry.token)
        featured = featured_by_token.get(entry.token, [])[:3]
        if context is None:
            featured_text = _render_series(featured[:2]) if featured else ""
            if featured_text:
                why_used = (
                    f"{species} runs on {entry.raw_usage_pct:.1f}% of sampled Regulation {format_code} teams, "
                    f"turning up in shells like {featured_text}. That much usage across different "
                    f"team styles is what lands it on the meta board."
                )
            else:
                why_used = (
                    f"{species} runs on {entry.raw_usage_pct:.1f}% of sampled Regulation {format_code} teams, "
                    f"spread across a range of team styles rather than tied to one shell — enough usage "
                    f"to land it on the meta board."
                )
            what_it_does = (
                "Its spot here comes from broad usage across the sampled teams rather than one "
                "signature role; teams reach for it in both offensive and supportive builds."
            )
        else:
            why_used = context["why_used"]
            what_it_does = context["what_it_does"]

        common.append(
            {
                "species": species,
                # Headline ranking metric: weighted by tournament prestige + top-cut runs.
                "metaShare": entry.weighted_usage_pct,
                "whyUsed": why_used[:400],
                "whatItDoes": what_it_does[:400],
                "featuredTeams": featured,
                "weightedUsagePercent": entry.weighted_usage_pct,
                "usagePercent": entry.raw_usage_pct,
                "teamCount": entry.team_count,
                "sampleSize": usage.sample_size,
            }
        )
    return common


def build_feed(
    *,
    since_days: int = 30,
    officials_since_days: int = 60,
    format_code: str = DEFAULT_FORMAT_CODE,
    min_players: int = 8,
    max_tournaments: int = 60,
    max_teams_analyzed: int = 150,
    regulation_id: str = DEFAULT_REGULATION_ID,
    include_secondary: bool = True,
    include_officials: bool = True,
    on_progress=None,
) -> IngestResult:
    # Grassroots platform rosters: full decklists -> used for BOTH usage and shell discovery.
    platform_rosters, tournaments, warnings = limitless.collect_rosters(
        since_days=since_days,
        format_code=format_code,
        min_players=min_players,
        max_tournaments=max_tournaments,
        on_progress=on_progress,
    )
    # Official standings contribute to usage even when full team details are unavailable.
    official_rosters: list = []
    official_tournaments: list = []
    if include_officials:
        official_rosters, official_tournaments, official_warnings = limitlessvgc.collect_official_rosters(
            since_days=officials_since_days, format_code=format_code
        )
        warnings.extend(official_warnings)

    all_rosters = platform_rosters + official_rosters
    if not all_rosters:
        if warnings:
            raise RuntimeError("Tournament collection failed: " + "; ".join(warnings[:3]))
        raise NoTournamentData(f"No Regulation {format_code} rosters in the requested window.")
    usage = compute_usage(
        all_rosters,
        tournament_count=len(tournaments) + len(official_tournaments),
        since_days=since_days,
    )
    # Discovery needs move data: grassroots rosters (all have decklists) plus the official
    # top-cut teams enriched with full decklists. The weighting inside discovery makes those
    # official deep runs dominate the teams list.
    discovery_rosters = platform_rosters + [r for r in official_rosters if r.decklist]
    discovery = discover_shells(discovery_rosters, regulation_id=regulation_id, max_teams_analyzed=max_teams_analyzed)
    warnings.extend(discovery.warnings)
    if not discovery.snapshots:
        raise RuntimeError("Discovery produced no team shells; cannot build a valid board.")

    secondary_sources: list[SourceUsage] = []
    if include_secondary:
        secondary_sources = [pikalytics.fetch_usage(format_code=format_code)]
        if format_code.upper() == DEFAULT_FORMAT_CODE:
            secondary_sources.append(pokemon_zone.fetch_usage())
    reconcile_report = reconcile(usage, secondary_sources)

    generated_at = _iso_now()
    common_meta = _build_common_meta_pokemon(usage, discovery.snapshots, format_code)

    official_summary = (
        ", ".join(f"{t.name} ({t.tier.replace('_', ' ')}, {t.players})" for t in official_tournaments[:4])
        or "none in window"
    )
    notes = [
        f"Automated multi-source ingest: {usage.sample_size} teams across {usage.tournament_count} "
        f"tournaments (grassroots last {since_days}d + officials last {officials_since_days}d).",
        "The meta list is ranked by USAGE WEIGHTED toward the biggest, most official events "
        "(Regionals/Internationals/Special Events/Worlds) and the deepest top-cut runs; raw share-of-teams "
        "is retained for transparency.",
        f"Official events weighted in: {official_summary}.",
        f"Discovered {len(discovery.snapshots)} representative shells from {discovery.teams_analyzed} "
        f"analyzed tournament rosters ({discovery.clusters_formed} clusters).",
        *reconcile_report.to_notes(),
    ]

    # Limitless publishes an event date separately from the time of this refresh.
    event_dates = [limitless._parse_iso(t.date) for t in (*tournaments, *official_tournaments)]
    latest_event = max((date for date in event_dates if date is not None), default=None)
    document = {
        "regulationId": regulation_id,
        "updatedAt": generated_at,
        "sourceLabel": f"Pokemon Champions Analyzer automated Regulation {format_code} meta board",
        "notes": [note[:400] for note in notes][:20],
        "commonMetaPokemon": common_meta,
        "tournamentTeamSnapshots": discovery.snapshots,
        "provenance": {
            "generatedAt": generated_at,
            "latestTournamentDate": latest_event.date().isoformat() if latest_event else None,
            "windowDays": since_days,
            "officialsWindowDays": officials_since_days,
            "sampleSize": usage.sample_size,
            "tournamentCount": usage.tournament_count,
            "officialEventCount": usage.official_count,
            "tierBreakdown": usage.tier_breakdown,
            "officialEvents": [
                {"name": t.name, "date": t.date, "tier": t.tier, "players": t.players, "url": t.url}
                for t in official_tournaments
            ],
            "sources": reconcile_report.sources,
            "authoritativeSource": {
                "name": "Limitless VGC (official results)" if official_rosters else "Limitless tournament platform",
                "url": "https://limitlessvgc.com/tournaments" if official_rosters else "https://play.limitlesstcg.com/tournaments/completed?game=VGC",
            },
        },
    }

    feed = {
        "version": 1,
        "generatedAt": generated_at,
        "regulations": [document],
    }
    validate_feed(feed)

    return IngestResult(
        feed=feed,
        usage=usage,
        discovery=discovery,
        reconcile_report=reconcile_report,
        warnings=warnings,
    )


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m pokemon_team_analyzer.meta_ingest",
        description="Build a Champions regulation meta-snapshot feed from real tournament data.",
    )
    parser.add_argument("--since", type=int, default=30, help="Grassroots lookback window in days (default 30).")
    parser.add_argument(
        "--officials-since", type=int, default=60,
        help="Official-event (limitlessvgc) lookback window in days (default 60; officials are sparser).",
    )
    parser.add_argument(
        "--format-code", default=DEFAULT_FORMAT_CODE, help="Limitless format code to match (default 'M-A')."
    )
    parser.add_argument(
        "--regulation",
        default=DEFAULT_REGULATION_ID,
        help=(
            "Regulation id the board is built and tagged for, used to validate and discover "
            f"team shells (default '{DEFAULT_REGULATION_ID}'). Decoupled from --format-code so a "
            "newer regulation can be seeded from an older format's tournament data -- e.g. "
            "'--format-code M-A --regulation champions_regulation_m_b' builds an M-B board from "
            "the latest M-A results under M-B's expanded legality."
        ),
    )
    parser.add_argument("--min-players", type=int, default=8, help="Skip grassroots tournaments below this size.")
    parser.add_argument("--max-tournaments", type=int, default=60, help="Cap on grassroots tournaments sampled.")
    parser.add_argument("--max-teams", type=int, default=150, help="Cap on unique teams analyzed for discovery.")
    parser.add_argument("--no-officials", action="store_true", help="Skip the limitlessvgc official-events source.")
    parser.add_argument("--no-secondary", action="store_true", help="Skip Pikalytics/Pokémon Zone cross-checks.")
    parser.add_argument("--out", type=Path, default=None, help="Output path (default build/meta-snapshots.json).")
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write to web/public/meta-snapshots.json (the served artifact) instead of the scratch path.",
    )
    parser.add_argument(
        "--publish-url",
        default=os.getenv("META_SNAPSHOT_PUBLISH_URL", "").strip() or None,
        help="POST the validated feed to this /api/meta-snapshot/publish URL "
        "(auth via META_SNAPSHOT_REFRESH_SECRET or CRON_SECRET). "
        "Defaults to the META_SNAPSHOT_PUBLISH_URL env var.",
    )
    parser.add_argument("--report", action="store_true", help="Print the full reconciliation report.")
    parser.add_argument(
        "--skip-if-empty",
        action="store_true",
        help="Exit 0 without writing/publishing when no tournament data is available for the "
        "format yet (so a newer regulation's daily build is a clean no-op until results appear).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)

    def progress(index: int, total: int, tournament, roster_count: int) -> None:
        print(f"  [{index}/{total}] {tournament.name[:48]:48s} -> {roster_count} teams", file=sys.stderr)

    print(
        f"Collecting Limitless Reg {args.format_code} tournaments (last {args.since}d, "
        f"min {args.min_players} players, up to {args.max_tournaments}); "
        f"building board for regulation '{args.regulation}'...",
        file=sys.stderr,
    )
    try:
        result = build_feed(
            since_days=args.since,
            officials_since_days=args.officials_since,
            format_code=args.format_code,
            regulation_id=args.regulation,
            min_players=args.min_players,
            max_tournaments=args.max_tournaments,
            max_teams_analyzed=args.max_teams,
            include_secondary=not args.no_secondary,
            include_officials=not args.no_officials,
            on_progress=progress,
        )
    except NoTournamentData as error:
        if args.skip_if_empty:
            print(
                f"No board built for regulation '{args.regulation}' (no data yet); skipping: {error}",
                file=sys.stderr,
            )
            return 0
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001 - CLI boundary: report and exit nonzero
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    usage = result.usage
    print(
        f"\nSampled {usage.sample_size} teams across {usage.tournament_count} tournaments "
        f"({usage.official_count} official); tiers: {usage.tier_breakdown}.",
        file=sys.stderr,
    )
    print("Top meta (weighted by tournament prestige + top-cut runs | raw share):", file=sys.stderr)
    for entry in usage.top(10):
        print(
            f"  {_render_species_token(entry.token):24s} {entry.weighted_usage_pct:5.1f}%  "
            f"(raw {entry.raw_usage_pct:4.1f}%, {entry.team_count} teams)",
            file=sys.stderr,
        )
    print(f"\nDiscovered {len(result.discovery.snapshots)} shells.", file=sys.stderr)
    for snapshot in result.discovery.snapshots[:8]:
        print(f"  {str(snapshot['label'])[:46]:46s} fr={snapshot['field_relevance']}", file=sys.stderr)

    if args.report:
        print("\n" + result.reconcile_report.render_text(), file=sys.stderr)
    if result.warnings:
        print(f"\n{len(result.warnings)} warning(s); first few:", file=sys.stderr)
        for warning in result.warnings[:5]:
            print(f"  - {warning}", file=sys.stderr)

    out_path = args.out or (PUBLISH_OUT_PATH if args.write else DEFAULT_OUT_PATH)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    output_feed = result.feed
    if args.write and out_path.exists():
        previous = json.loads(out_path.read_text(encoding="utf-8"))
        validate_feed(previous)
        boards = {board["regulationId"]: board for board in previous["regulations"]}
        boards.update({board["regulationId"]: board for board in result.feed["regulations"]})
        output_feed = {**result.feed, "regulations": list(boards.values())}
        validate_feed(output_feed)
    with NamedTemporaryFile(mode="w", dir=out_path.parent, encoding="utf-8", delete=False) as output:
        json.dump(output_feed, output, indent=2, ensure_ascii=False)
        output.write("\n")
    # The served artifact must be readable by the web process.
    os.chmod(output.name, 0o644)
    os.replace(output.name, out_path)
    print(f"\nWrote validated feed -> {out_path}", file=sys.stderr)

    # Publish to the DB-backed route (the file is already written, so a publish failure
    # never costs the repo-commit half of the pipeline).
    if args.publish_url:
        from .publish import publish_feed

        try:
            response = publish_feed(result.feed, args.publish_url)
            print(f"Published to {args.publish_url} -> {json.dumps(response)[:200]}", file=sys.stderr)
        except Exception as error:  # noqa: BLE001 - CLI boundary: report and exit nonzero
            print(f"ERROR publishing to {args.publish_url}: {error}", file=sys.stderr)
            return 1

    return 0
