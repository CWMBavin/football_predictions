"""Download and prepare football match data."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests


COMPETITIONS = {
    "E0": "Premier League",
    "E1": "Championship",
    "E2": "League One",
    "E3": "League Two",
}


def current_season_code() -> str:
    """Return the football-data season code for the current August-July season."""
    today = datetime.now()
    start_year = today.year if today.month >= 8 else today.year - 1
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"


REQUIRED_COLUMNS = {
    "Date",
    "HomeTeam",
    "AwayTeam",
    "FTHG",
    "FTAG",
    "HY",
    "AY",
    "HR",
    "AR",
    "HS",
    "AS",
    "HST",
    "AST",
    "HC",
    "AC",
}


def parse_match_dates(values: pd.Series) -> pd.Series:
    """Parse ISO dates and football-data day-first dates without ambiguity."""
    normalized = values.astype("string").str.strip()
    iso_dates = normalized.str.match(r"^\d{4}-\d{2}-\d{2}", na=False)
    parsed = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    parsed.loc[iso_dates] = pd.to_datetime(
        normalized.loc[iso_dates],
        errors="coerce",
        dayfirst=False,
    )
    parsed.loc[~iso_dates] = pd.to_datetime(
        normalized.loc[~iso_dates],
        errors="coerce",
        dayfirst=True,
    )
    return parsed


class FootballData:
    """Loads match data from football-data.co.uk and exposes useful views."""

    def __init__(self, data: pd.DataFrame) -> None:
        missing = REQUIRED_COLUMNS.difference(data.columns)
        if missing:
            raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
        self.data = data.copy()

    @classmethod
    def from_csv(cls, path: str | Path) -> "FootballData":
        frame = pd.read_csv(path)
        return cls(frame)

    @classmethod
    def from_url(
        cls,
        competition: str = "E0",
        timeout: float = 30.0,
    ) -> "FootballData":
        competition = competition.upper()
        if competition not in COMPETITIONS:
            raise ValueError(
                f"Unknown competition {competition}. Choose from: "
                + ", ".join(COMPETITIONS)
            )

        url = urljoin(
            "https://www.football-data.co.uk/",
            f"mmz4281/{current_season_code()}/{competition}.csv",
        )
        try:
            response = requests.get(url, timeout=timeout)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise RuntimeError(f"Could not download match data from {url}") from exc

        from io import BytesIO

        frame = pd.read_csv(BytesIO(response.content))
        return cls(frame)

    def team_names(self) -> list[str]:
        teams = set(self.data["HomeTeam"].dropna())
        teams.update(self.data["AwayTeam"].dropna())
        return sorted(teams)

    def referee_names(self) -> list[str]:
        referees = set(self.data["Referee"].dropna()) if "Referee" in self.data else set()
        return ["N/A", *sorted(referees)]

