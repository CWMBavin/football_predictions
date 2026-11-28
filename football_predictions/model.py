"""Statistical calculations for football match predictions."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Iterable

import pandas as pd

from .data import FootballData, parse_match_dates


@dataclass(frozen=True)
class ModelParameters:
    """Tunable settings for the rolling goal model."""

    lookback_matches: int | None = 6
    recency_half_life: float | None = None
    prior_strength: float = 0.0
    home_edge: float = 1.0

    def __post_init__(self) -> None:
        if self.lookback_matches is not None and self.lookback_matches < 1:
            raise ValueError("lookback_matches must be positive or None.")
        if self.recency_half_life is not None and self.recency_half_life <= 0:
            raise ValueError("recency_half_life must be positive or None.")
        if self.prior_strength < 0:
            raise ValueError("prior_strength cannot be negative.")
        if self.home_edge <= 0:
            raise ValueError("home_edge must be positive.")


DEFAULT_PARAMETERS = ModelParameters()


@dataclass(frozen=True)
class MatchPrediction:
    """Predicted match score, outcome probabilities, and match statistics."""

    home_team: str
    away_team: str
    home_goals: float
    away_goals: float
    home_win_probability: float
    draw_probability: float
    away_win_probability: float
    home_win_odds: float
    draw_odds: float
    away_win_odds: float
    home_shots: float
    away_shots: float
    home_shots_on_target: float
    away_shots_on_target: float
    home_corners: float
    away_corners: float

    def to_dict(self) -> dict[str, str | float]:
        """Return prediction values in a JSON-friendly mapping."""
        return asdict(self)


def mean(values: Iterable[float]) -> float:
    """Return the arithmetic mean, or zero when no observations are available."""
    items = list(values)
    return sum(items) / len(items) if items else 0.0


def _decimal_odds(probability: float) -> float:
    return round(100 / probability - 1, 2) if probability > 0 else 0.0


def _completed_matches(source: FootballData) -> pd.DataFrame:
    frame = source.data.copy()
    frame["_date"] = parse_match_dates(frame["Date"])
    frame["_home_goals"] = pd.to_numeric(frame["FTHG"], errors="coerce")
    frame["_away_goals"] = pd.to_numeric(frame["FTAG"], errors="coerce")
    complete = frame.loc[
        frame["_date"].notna()
        & frame["_home_goals"].notna()
        & frame["_away_goals"].notna()
        & frame["HomeTeam"].notna()
        & frame["AwayTeam"].notna()
    ]
    return complete.sort_values("_date", kind="stable").copy()


def _poisson_distribution(expected_goals: float) -> list[float]:
    probabilities = [math.exp(-expected_goals)]
    for goals in range(1, 10):
        probabilities.append(probabilities[-1] * expected_goals / goals)
    return probabilities


def _outcome_probabilities(home_goals: float, away_goals: float) -> tuple[float, ...]:
    home_distribution = _poisson_distribution(home_goals)
    away_distribution = _poisson_distribution(away_goals)
    home_win = draw = away_win = 0.0

    for home_score, home_mass in enumerate(home_distribution):
        for away_score, away_mass in enumerate(away_distribution):
            probability = home_mass * away_mass
            if home_score > away_score:
                home_win += probability
            elif home_score == away_score:
                draw += probability
            else:
                away_win += probability

    total = home_win + draw + away_win
    if total <= 0:
        raise ValueError("Unable to calculate match outcome probabilities.")
    return home_win / total, draw / total, away_win / total


def _weighted_record_average(
    rows: list[_MatchRecord],
    column: str,
    half_life: float | None,
) -> float:
    weighted_total = weight_total = 0.0
    for index, row in enumerate(rows):
        value = row.stats.get(column)
        if value is None:
            continue
        age = len(rows) - index - 1
        weight = 1.0 if half_life is None else 0.5 ** (age / half_life)
        weighted_total += value * weight
        weight_total += weight
    return weighted_total / weight_total if weight_total else 0.0


@dataclass(frozen=True)
class _MatchRecord:
    home_team: str
    away_team: str
    stats: dict[str, float | None]


class _MatchHistory:
    """Prepared match records reused across predictions for the same cutoff."""

    def __init__(self, source: FootballData) -> None:
        frame = _completed_matches(source)
        numeric_columns = (
            "_home_goals",
            "_away_goals",
            "HS",
            "AS",
            "HST",
            "AST",
            "HC",
            "AC",
        )
        self.records: list[_MatchRecord] = []
        self.home_matches: dict[str, list[_MatchRecord]] = {}
        self.away_matches: dict[str, list[_MatchRecord]] = {}
        self.team_matches: dict[str, list[_MatchRecord]] = {}

        for raw_row in frame.to_dict("records"):
            stats: dict[str, float | None] = {}
            for column in numeric_columns:
                try:
                    value = float(raw_row[column])
                except (KeyError, TypeError, ValueError):
                    stats[column] = None
                else:
                    stats[column] = value if math.isfinite(value) else None
            home_team = str(raw_row["HomeTeam"])
            away_team = str(raw_row["AwayTeam"])
            row = _MatchRecord(home_team, away_team, stats)
            self.records.append(row)
            self.home_matches.setdefault(home_team, []).append(row)
            self.away_matches.setdefault(away_team, []).append(row)
            self.team_matches.setdefault(home_team, []).append(row)
            self.team_matches.setdefault(away_team, []).append(row)

    def _sample(
        self,
        team: str,
        venue: str,
        parameters: ModelParameters,
    ) -> list[_MatchRecord]:
        venue_matches = (
            self.home_matches if venue == "home" else self.away_matches
        )
        rows = venue_matches.get(team) or self.team_matches.get(team, [])
        if parameters.lookback_matches is not None:
            rows = rows[-parameters.lookback_matches :]
        return rows

    @staticmethod
    def _smoothed_average(
        rows: list[_MatchRecord],
        column: str,
        baseline: float,
        parameters: ModelParameters,
    ) -> float:
        weighted_total = weight_total = 0.0
        for index, row in enumerate(rows):
            value = row.stats.get(column)
            if value is None:
                continue
            age = len(rows) - index - 1
            weight = (
                1.0
                if parameters.recency_half_life is None
                else 0.5 ** (age / parameters.recency_half_life)
            )
            weighted_total += value * weight
            weight_total += weight

        total_weight = weight_total + parameters.prior_strength
        if total_weight <= 0:
            return baseline
        return (
            weighted_total + parameters.prior_strength * baseline
        ) / total_weight

    def predict_match(
        self,
        home_team: str,
        away_team: str,
        parameters: ModelParameters = DEFAULT_PARAMETERS,
        *,
        allow_unobserved_teams: bool = False,
    ) -> MatchPrediction:
        if home_team == away_team:
            raise ValueError("Home and away teams must be different.")
        if not self.records:
            raise ValueError("The loaded data does not contain completed matches.")

        teams = set(self.home_matches) | set(self.away_matches)
        if not allow_unobserved_teams and (
            home_team not in teams or away_team not in teams
        ):
            raise ValueError(
                "Home and away teams must both exist in the loaded match data."
            )

        league_history = self.records[-120:]
        league_home_goals = _weighted_record_average(
            league_history,
            "_home_goals",
            parameters.recency_half_life,
        )
        league_away_goals = _weighted_record_average(
            league_history,
            "_away_goals",
            parameters.recency_half_life,
        )
        if league_home_goals <= 0 or league_away_goals <= 0:
            raise ValueError("The loaded data does not contain enough goal information.")

        home_rows = self._sample(home_team, "home", parameters)
        away_rows = self._sample(away_team, "away", parameters)
        home_attack = (
            self._smoothed_average(
                home_rows,
                "_home_goals",
                league_home_goals,
                parameters,
            )
            / league_home_goals
        )
        home_defence = (
            self._smoothed_average(
                home_rows,
                "_away_goals",
                league_away_goals,
                parameters,
            )
            / league_away_goals
        )
        away_attack = (
            self._smoothed_average(
                away_rows,
                "_away_goals",
                league_away_goals,
                parameters,
            )
            / league_away_goals
        )
        away_defence = (
            self._smoothed_average(
                away_rows,
                "_home_goals",
                league_home_goals,
                parameters,
            )
            / league_home_goals
        )

        expected_home_goals = max(
            0.01,
            league_home_goals * home_attack * away_defence * parameters.home_edge,
        )
        expected_away_goals = max(
            0.01,
            league_away_goals * away_attack * home_defence / parameters.home_edge,
        )
        expected_home_goals = round(expected_home_goals, 2)
        expected_away_goals = round(expected_away_goals, 2)
        home_win, draw, _ = _outcome_probabilities(
            expected_home_goals,
            expected_away_goals,
        )
        home_probability = round(home_win * 100, 2)
        draw_percentage = round(draw * 100, 2)
        away_probability = round(100 - home_probability - draw_percentage, 2)

        return MatchPrediction(
            home_team=home_team,
            away_team=away_team,
            home_goals=round(expected_home_goals, 2),
            away_goals=round(expected_away_goals, 2),
            home_win_probability=home_probability,
            draw_probability=draw_percentage,
            away_win_probability=away_probability,
            home_win_odds=_decimal_odds(home_probability),
            draw_odds=_decimal_odds(draw_percentage),
            away_win_odds=_decimal_odds(away_probability),
            home_shots=round(
                _weighted_record_average(
                    home_rows,
                    "HS",
                    parameters.recency_half_life,
                ),
                2,
            ),
            away_shots=round(
                _weighted_record_average(
                    away_rows,
                    "AS",
                    parameters.recency_half_life,
                ),
                2,
            ),
            home_shots_on_target=round(
                _weighted_record_average(
                    home_rows,
                    "HST",
                    parameters.recency_half_life,
                ),
                2,
            ),
            away_shots_on_target=round(
                _weighted_record_average(
                    away_rows,
                    "AST",
                    parameters.recency_half_life,
                ),
                2,
            ),
            home_corners=round(
                _weighted_record_average(
                    home_rows,
                    "HC",
                    parameters.recency_half_life,
                ),
                2,
            ),
            away_corners=round(
                _weighted_record_average(
                    away_rows,
                    "AC",
                    parameters.recency_half_life,
                ),
                2,
            ),
        )


def predict_match(
    source: FootballData,
    home_team: str,
    away_team: str,
    parameters: ModelParameters = DEFAULT_PARAMETERS,
) -> MatchPrediction:
    """Estimate a match from completed, chronological results and model parameters."""
    return _MatchHistory(source).predict_match(home_team, away_team, parameters)
