"""Pull Statcast pitch data, one season per CSV.

    python etl/fetch.py                  # all seasons in config.SEASONS
    python etl/fetch.py 2025             # just one season
    python etl/fetch.py --summary        # report on CSVs already pulled

Each month is saved to data/raw/parts/ as soon as it arrives, so an interrupted
run resumes at the month it stopped on. The season CSV keeps every game type
(spring training, regular season, postseason); the load step filters to the
regular season.
"""
import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pybaseball

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

PARTS_DIR = config.RAW_DIR / "parts"


def month_ranges(season):
    """(start, end) date strings for March through November."""
    for month in range(3, 12):
        start = date(season, month, 1)
        end = date(season, month + 1, 1) - timedelta(days=1)
        yield month, start.isoformat(), end.isoformat()


def fetch_season(season, force=False):
    out = config.RAW_DIR / f"statcast_{season}.csv"
    if out.exists() and not force:
        print(f"{season}: {out.name} already exists, skipping (--force to re-pull)")
        return out

    PARTS_DIR.mkdir(parents=True, exist_ok=True)
    parts = []
    for month, start, end in month_ranges(season):
        part = PARTS_DIR / f"{season}-{month:02d}.csv"
        if not part.exists() or force:
            print(f"{season}-{month:02d}: pulling {start} .. {end}")
            df = pybaseball.statcast(start_dt=start, end_dt=end)
            if df is None or df.empty:
                df = pd.DataFrame()
            df.to_csv(part, index=False)
        try:
            parts.append(pd.read_csv(part, low_memory=False))
        except pd.errors.EmptyDataError:  # month with no games (e.g. November)
            pass

    season_df = pd.concat(parts, ignore_index=True)
    season_df = season_df.drop_duplicates(["game_pk", "at_bat_number", "pitch_number"])
    season_df.to_csv(out, index=False)
    print(f"{season}: wrote {len(season_df):,} rows to {out}")
    return out


def summarize(season):
    path = config.RAW_DIR / f"statcast_{season}.csv"
    if not path.exists():
        print(f"{season}: not pulled yet")
        return
    df = pd.read_csv(path, usecols=["game_pk", "game_type", "at_bat_number",
                                    "game_date", "pitch_type"], low_memory=False)
    reg = df[df.game_type == "R"]
    print(f"{season}: {len(df):,} rows total; by game_type {df.game_type.value_counts().to_dict()}")
    print(f"        regular season: {len(reg):,} pitches, "
          f"{reg.game_pk.nunique():,} games, "
          f"{reg[['game_pk', 'at_bat_number']].drop_duplicates().shape[0]:,} at-bats, "
          f"{reg.game_date.min()} .. {reg.game_date.max()}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seasons", nargs="*", type=int, default=config.SEASONS)
    ap.add_argument("--force", action="store_true", help="re-pull even if files exist")
    ap.add_argument("--summary", action="store_true", help="only report on existing CSVs")
    args = ap.parse_args()

    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    pybaseball.cache.enable()
    for season in args.seasons:
        if not args.summary:
            fetch_season(season, args.force)
        summarize(season)


if __name__ == "__main__":
    main()
