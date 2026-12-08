"""Chronological current-season model tuning and backtesting."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import csv
import math
from pathlib import Path
from typing import Sequence

import pandas as pd

from .data import COMPETITIONS, FootballData, current_season_code, parse_match_dates
from .model import (
    DEFAULT_PARAMETERS,
    _MatchHistory,
    MatchPrediction,
    ModelParameters,
)


MINIMUM_TUNING_MATCHES = 20
LOG_LOSS_FLOOR = 1e-6


def parameter_candidates() -> tuple[ModelParameters, ...]:
    """Return a compact grid around the existing model's settings."""
    candidates = {
        ModelParameters(
            lookback_matches=lookback,
            recency_half_life=half_life,
            prior_strength=prior_strength,
            home_edge=home_edge,
        )
        for lookback in (4, 6, 10)
        for half_life in (None, 4.0, 8.0)
        for prior_strength in (0.0, 4.0)
        for home_edge in (0.95, 1.0, 1.05)
    }
    candidates.add(DEFAULT_PARAMETERS)
    return tuple(
        sorted(
            candidates,
            key=lambda item: (
                item.lookback_matches or math.inf,
                item.recency_half_life or 0,
                item.prior_strength,
                item.home_edge,
            ),
        )
    )


@dataclass(frozen=True)
class MatchBacktestResult:
    """A pre-match prediction paired with that match's actual result."""

    week_start: str
    match_date: str
    home_team: str
    away_team: str
    predicted_home_goals: float
    predicted_away_goals: float
    home_win_probability: float
    draw_probability: float
    away_win_probability: float
    actual_home_goals: int
    actual_away_goals: int
    actual_outcome: str
    log_loss: float
    goal_mae: float
    correct_outcome: bool
    parameters: ModelParameters
    tuning_matches: int
    value_bet_outcome: str | None = None
    value_bet_odds: float | None = None
    expected_value: float | None = None
    profit_units: float | None = None


@dataclass(frozen=True)
class WeeklyBacktestSummary:
    """Aggregate performance and selected settings for a match week."""

    week_start: str
    matches: int
    log_loss: float
    accuracy: float
    goal_mae: float
    parameters: ModelParameters
    tuning_matches: int
    bets: int = 0
    profit_units: float | None = None
    roi: float | None = None


@dataclass(frozen=True)
class BacktestReport:
    """Walk-forward predictions, weekly metrics, and current tuned settings."""

    matches: tuple[MatchBacktestResult, ...]
    weeks: tuple[WeeklyBacktestSummary, ...]
    final_parameters: ModelParameters
    tuning_matches: int
    season: str


def _actual_outcome(home_goals: int, away_goals: int) -> str:
    if home_goals > away_goals:
        return "H"
    if home_goals == away_goals:
        return "D"
    return "A"


def _log_loss(prediction: MatchPrediction, actual: str) -> float:
    probability = {
        "H": prediction.home_win_probability,
        "D": prediction.draw_probability,
        "A": prediction.away_win_probability,
    }[actual] / 100
    return -math.log(max(probability, LOG_LOSS_FLOOR))


def _week_history(frame: pd.DataFrame, week_start: pd.Timestamp) -> FootballData:
    history = frame.loc[frame["_week_start"] < week_start].drop(
        columns=["_date", "_home_goals", "_away_goals", "_week_start"]
    )
    return FootballData(history)


def _evaluate_candidates(
    frame: pd.DataFrame,
    weeks: list[pd.Timestamp],
    candidates: tuple[ModelParameters, ...],
) -> dict[ModelParameters, dict[pd.Timestamp, list[tuple[pd.Series, MatchPrediction]]]]:
    predictions: dict[
        ModelParameters,
        dict[pd.Timestamp, list[tuple[pd.Series, MatchPrediction]]],
    ] = {parameters: {} for parameters in candidates}

    for week_index, week_start in enumerate(weeks):
        if week_index == 0:
            continue
        training_source = _week_history(frame, week_start)
        history = _MatchHistory(training_source)
        week_matches = frame.loc[frame["_week_start"] == week_start]
        for parameters in candidates:
            evaluated = []
            for _, row in week_matches.iterrows():
                home_team = str(row["HomeTeam"])
                away_team = str(row["AwayTeam"])
                try:
                    prediction = history.predict_match(
                        home_team,
                        away_team,
                        parameters,
                        allow_unobserved_teams=True,
                    )
                except ValueError:
                    continue
                evaluated.append((row, prediction))
            predictions[parameters][week_start] = evaluated

    return predictions


def _select_parameters(
    predictions: dict[
        ModelParameters,
        dict[pd.Timestamp, list[tuple[pd.Series, MatchPrediction]]],
    ],
    prior_weeks: Sequence[pd.Timestamp],
    minimum_tuning_matches: int,
) -> tuple[ModelParameters, int]:
    candidate_losses: dict[ModelParameters, list[float]] = {}
    for parameters, predictions_by_week in predictions.items():
        losses = []
        for week_start in prior_weeks:
            for row, prediction in predictions_by_week.get(week_start, []):
                actual = _actual_outcome(
                    int(row["_home_goals"]),
                    int(row["_away_goals"]),
                )
                losses.append(_log_loss(prediction, actual))
        candidate_losses[parameters] = losses

    tuning_matches = max(
        (len(losses) for losses in candidate_losses.values()),
        default=0,
    )
    if tuning_matches < minimum_tuning_matches:
        return DEFAULT_PARAMETERS, tuning_matches

    selected = min(
        candidate_losses,
        key=lambda parameters: (
            sum(candidate_losses[parameters])
            / max(len(candidate_losses[parameters]), 1),
            parameters != DEFAULT_PARAMETERS,
        ),
    )
    return selected, tuning_matches


def _build_result(
    week_start: pd.Timestamp,
    row: pd.Series,
    prediction: MatchPrediction,
    parameters: ModelParameters,
    tuning_matches: int,
) -> MatchBacktestResult:
    actual_home_goals = int(row["_home_goals"])
    actual_away_goals = int(row["_away_goals"])
    actual = _actual_outcome(actual_home_goals, actual_away_goals)
    date = row["_date"]
    probabilities = {
        "H": prediction.home_win_probability / 100,
        "D": prediction.draw_probability / 100,
        "A": prediction.away_win_probability / 100,
    }
    bookmaker_odds = {}
    for outcome, column in (("H", "AvgH"), ("D", "AvgD"), ("A", "AvgA")):
        try:
            price = float(str(row.get(column, "")))
        except (TypeError, ValueError):
            continue
        if math.isfinite(price) and price > 1:
            bookmaker_odds[outcome] = price

    value_bet_outcome = None
    value_bet_odds = None
    expected_value = None
    profit_units = None
    if bookmaker_odds:
        candidates = [
            (outcome, probabilities[outcome] * price - 1, price)
            for outcome, price in bookmaker_odds.items()
        ]
        best_outcome, best_expected_value, best_price = max(
            candidates,
            key=lambda item: item[1],
        )
        if best_expected_value > 0:
            value_bet_outcome = best_outcome
            value_bet_odds = best_price
            expected_value = best_expected_value
            profit_units = best_price - 1 if actual == best_outcome else -1.0

    return MatchBacktestResult(
        week_start=week_start.strftime("%Y-%m-%d"),
        match_date=date.strftime("%Y-%m-%d"),
        home_team=str(row["HomeTeam"]),
        away_team=str(row["AwayTeam"]),
        predicted_home_goals=prediction.home_goals,
        predicted_away_goals=prediction.away_goals,
        home_win_probability=prediction.home_win_probability,
        draw_probability=prediction.draw_probability,
        away_win_probability=prediction.away_win_probability,
        actual_home_goals=actual_home_goals,
        actual_away_goals=actual_away_goals,
        actual_outcome=actual,
        log_loss=_log_loss(prediction, actual),
        goal_mae=(
            abs(prediction.home_goals - actual_home_goals)
            + abs(prediction.away_goals - actual_away_goals)
        )
        / 2,
        correct_outcome=max(
            (
                (prediction.home_win_probability, "H"),
                (prediction.draw_probability, "D"),
                (prediction.away_win_probability, "A"),
            ),
            key=lambda item: item[0],
        )[1] == actual,
        parameters=parameters,
        tuning_matches=tuning_matches,
        value_bet_outcome=value_bet_outcome,
        value_bet_odds=value_bet_odds,
        expected_value=expected_value,
        profit_units=profit_units,
    )


def walk_forward_backtest(
    source: FootballData,
    *,
    candidates: Sequence[ModelParameters] | None = None,
    minimum_tuning_matches: int = MINIMUM_TUNING_MATCHES,
) -> BacktestReport:
    """Tune on earlier match weeks, then score each later week without leakage."""
    if minimum_tuning_matches < 0:
        raise ValueError("minimum_tuning_matches cannot be negative.")

    frame = source.data.copy()
    frame["_date"] = parse_match_dates(frame["Date"])
    frame["_home_goals"] = pd.to_numeric(frame["FTHG"], errors="coerce")
    frame["_away_goals"] = pd.to_numeric(frame["FTAG"], errors="coerce")
    frame = frame.loc[
        frame["_date"].notna()
        & frame["_home_goals"].notna()
        & frame["_away_goals"].notna()
        & frame["HomeTeam"].notna()
        & frame["AwayTeam"].notna()
    ].copy()
    if frame.empty:
        return BacktestReport((), (), DEFAULT_PARAMETERS, 0, current_season_code())

    frame["_week_start"] = frame["_date"].dt.normalize() - pd.to_timedelta(
        frame["_date"].dt.weekday,
        unit="D",
    )
    frame = frame.sort_values(["_date", "HomeTeam", "AwayTeam"], kind="stable")
    weeks = [pd.Timestamp(week) for week in sorted(frame["_week_start"].unique())]
    candidate_set = set(candidates or parameter_candidates())
    candidate_set.add(DEFAULT_PARAMETERS)
    ordered_candidates = tuple(
        sorted(
            candidate_set,
            key=lambda item: (
                item.lookback_matches or math.inf,
                item.recency_half_life or 0,
                item.prior_strength,
                item.home_edge,
            ),
        )
    )
    predictions = _evaluate_candidates(
        frame,
        weeks,
        ordered_candidates,
    )

    results: list[MatchBacktestResult] = []
    weekly_summaries: list[WeeklyBacktestSummary] = []
    for week_index, week_start in enumerate(weeks):
        selected, tuning_matches = _select_parameters(
            predictions,
            weeks[:week_index],
            minimum_tuning_matches,
        )
        selected_predictions = predictions.get(selected, {}).get(week_start, [])
        week_results = [
            _build_result(
                week_start,
                row,
                prediction,
                selected,
                tuning_matches,
            )
            for row, prediction in selected_predictions
        ]
        if not week_results:
            continue

        results.extend(week_results)
        match_count = len(week_results)
        weekly_summaries.append(
            WeeklyBacktestSummary(
                week_start=week_start.strftime("%Y-%m-%d"),
                matches=match_count,
                log_loss=sum(item.log_loss for item in week_results) / match_count,
                accuracy=sum(item.correct_outcome for item in week_results) / match_count,
                goal_mae=sum(item.goal_mae for item in week_results) / match_count,
                parameters=selected,
                tuning_matches=tuning_matches,
                bets=sum(item.profit_units is not None for item in week_results),
                profit_units=(
                    sum(item.profit_units for item in week_results if item.profit_units is not None)
                    if any(item.profit_units is not None for item in week_results)
                    else None
                ),
                roi=(
                    100
                    * sum(item.profit_units for item in week_results if item.profit_units is not None)
                    / sum(item.profit_units is not None for item in week_results)
                    if any(item.profit_units is not None for item in week_results)
                    else None
                ),
            )
        )

    final_parameters, tuning_matches = _select_parameters(
        predictions,
        weeks,
        minimum_tuning_matches,
    )
    return BacktestReport(
        matches=tuple(results),
        weeks=tuple(weekly_summaries),
        final_parameters=final_parameters,
        tuning_matches=tuning_matches,
        season=current_season_code(),
    )


def select_model_parameters(source: FootballData) -> ModelParameters:
    """Select settings from the current season's chronological validation results."""
    return walk_forward_backtest(source).final_parameters


def format_parameters(parameters: ModelParameters) -> str:
    lookback = (
        "all" if parameters.lookback_matches is None else str(parameters.lookback_matches)
    )
    half_life = (
        "uniform"
        if parameters.recency_half_life is None
        else f"{parameters.recency_half_life:g}"
    )
    return (
        f"lookback={lookback}, half-life={half_life}, "
        f"prior={parameters.prior_strength:g}, home-edge={parameters.home_edge:.2f}"
    )


def _print_report(report: BacktestReport, competition: str) -> None:
    print(
        f"Current-season walk-forward backtest | {competition} | "
        f"{report.season[:2]}/{report.season[2:]}"
    )
    print("Tuning objective: outcome probability log loss")
    if not report.matches:
        print("No matches could be backtested; at least two completed weeks are required.")
        return

    print()
    print("Weekly results (each week tuned only on earlier weeks):")
    print(
        "Week start  Matches  Log loss  Accuracy  Goal MAE  Tuning matches  "
        "Selected parameters"
    )
    for week in report.weeks:
        print(
            f"{week.week_start}  {week.matches:>7}  {week.log_loss:>8.3f}  "
            f"{week.accuracy:>7.1%}  {week.goal_mae:>8.2f}  "
            f"{week.tuning_matches:>14}  {format_parameters(week.parameters)}"
        )

    log_loss = sum(item.log_loss for item in report.matches) / len(report.matches)
    accuracy = sum(item.correct_outcome for item in report.matches) / len(report.matches)
    goal_mae = sum(item.goal_mae for item in report.matches) / len(report.matches)
    bet_profits: list[float] = []
    for item in report.matches:
        if item.profit_units is not None:
            bet_profits.append(item.profit_units)
    roi = (
        sum(bet_profits) / len(bet_profits) * 100
        if bet_profits
        else None
    )
    print(
        f"\nOverall: {len(report.matches)} predictions, log loss {log_loss:.3f}, "
        f"accuracy {accuracy:.1%}, mean goal MAE {goal_mae:.2f}"
    )
    print(
        "Value-bet profitability: "
        + (
            f"{roi:.1f}% ROI on {len(bet_profits)} one-unit bets "
            f"({sum(bet_profits):+.2f} units)"
            if roi is not None
            else "unavailable (historical bookmaker odds not present)"
        )
    )
    print(f"Parameters for upcoming matches: {format_parameters(report.final_parameters)}")
    print("\nMatch-by-match outcomes:")
    print(
        "Date        Fixture                         Predicted score  "
        "H/D/A probabilities       Actual  Log loss"
    )
    for item in report.matches:
        fixture = f"{item.home_team} vs {item.away_team}"
        print(
            f"{item.match_date}  {fixture:<31.31}  "
            f"{item.predicted_home_goals:.2f}-{item.predicted_away_goals:.2f}           "
            f"{item.home_win_probability:5.1f}/{item.draw_probability:5.1f}/"
            f"{item.away_win_probability:5.1f}%  "
            f"{item.actual_home_goals}-{item.actual_away_goals}  {item.log_loss:.3f}"
        )


def _write_csv(report: BacktestReport, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "week_start",
        "match_date",
        "home_team",
        "away_team",
        "predicted_home_goals",
        "predicted_away_goals",
        "home_win_probability",
        "draw_probability",
        "away_win_probability",
        "actual_home_goals",
        "actual_away_goals",
        "actual_outcome",
        "log_loss",
        "goal_mae",
        "correct_outcome",
        "value_bet_outcome",
        "value_bet_odds",
        "expected_value",
        "profit_units",
        "lookback_matches",
        "recency_half_life",
        "prior_strength",
        "home_edge",
        "tuning_matches",
    ]
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        for result in report.matches:
            row = asdict(result)
            parameters = row.pop("parameters")
            writer.writerow({**row, **parameters})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Backtest and tune the current-season match prediction model."
    )
    parser.add_argument(
        "--competition",
        choices=sorted(COMPETITIONS),
        default="E0",
        help="League code (default: E0, Premier League)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional CSV path for match-by-match predictions and actual results",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        source = FootballData.from_url(args.competition)
        report = walk_forward_backtest(source)
        _print_report(report, args.competition)
        if args.output:
            _write_csv(report, args.output)
            print(f"\nCSV report written to {args.output}")
        return 0
    except (RuntimeError, ValueError) as exc:
        print(f"Error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
