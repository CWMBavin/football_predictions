"""Command-line interface for match predictions."""

from __future__ import annotations

import argparse
from pathlib import Path

from .data import COMPETITIONS, FootballData, current_season_code
from .model import MatchPrediction, predict_match


def format_prediction(prediction: MatchPrediction) -> str:
    season = current_season_code()
    return (
        f"Season: {season[:2]}/{season[2:]}\n"
        f"{prediction.home_team} {prediction.home_goals:.2f} - "
        f"{prediction.away_goals:.2f} {prediction.away_team}\n"
        f"Win: {prediction.home_win_probability:.2f}% "
        f"(odds {prediction.home_win_odds:.2f}/1)\n"
        f"Draw: {prediction.draw_probability:.2f}% "
        f"(odds {prediction.draw_odds:.2f}/1)\n"
        f"{prediction.away_team} win: {prediction.away_win_probability:.2f}% "
        f"(odds {prediction.away_win_odds:.2f}/1)\n"
        f"Shots: {prediction.home_shots:.2f} - {prediction.away_shots:.2f}\n"
        f"Shots on target: {prediction.home_shots_on_target:.2f} - "
        f"{prediction.away_shots_on_target:.2f}\n"
        f"Corners: {prediction.home_corners:.2f} - {prediction.away_corners:.2f}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Predict English football match statistics."
    )
    parser.add_argument(
        "--competition",
        choices=sorted(COMPETITIONS),
        default="E0",
        help="League code (default: E0, Premier League)",
    )
    parser.add_argument("--home", help="Home team name")
    parser.add_argument("--away", help="Away team name")
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional file to write the prediction",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        source = FootballData.from_url(args.competition)

        teams = source.team_names()
        home_team = args.home
        away_team = args.away
        if not home_team:
            home_team = input(f"Home team {teams}: ").strip()
        if not away_team:
            away_team = input(f"Away team {teams}: ").strip()

        prediction = predict_match(source, home_team, away_team)
        text = format_prediction(prediction)
        print(text)

        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text + "\n", encoding="utf-8")
        return 0
    except (RuntimeError, ValueError) as exc:
        print(f"Error: {exc}")
        return 2
