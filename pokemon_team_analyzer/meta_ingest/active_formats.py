"""Print the Champions format codes with tournament activity in the past week."""

import argparse

from .sources import limitless, limitlessvgc


def active_formats(min_players: int) -> list[str]:
    grassroots = limitless.list_tournaments(
        since_days=7, format_code=None, min_players=min_players, max_tournaments=1000,
    )
    officials = limitlessvgc.list_official_tournaments(since_days=7, format_code=None)
    return sorted({event.format.upper() for event in [*grassroots, *officials]}, reverse=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-players", type=int, default=16)
    print(" ".join(active_formats(parser.parse_args().min_players)))
