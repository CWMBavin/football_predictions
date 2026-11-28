"""Web interface for football match predictions."""

from __future__ import annotations

from functools import lru_cache

import pandas as pd
from flask import Flask, jsonify, render_template, request

from football_predictions.data import COMPETITIONS, FootballData, current_season_code
from football_predictions.model import predict_match


app = Flask(__name__)


@lru_cache(maxsize=4)
def load_competition(competition: str) -> FootballData:
    return FootballData.from_url(competition)


@app.get("/")
def index():
    return render_template(
        "index.html",
        competitions=COMPETITIONS,
        default_competition="E0",
        current_season=current_season_code(),
    )


@app.get("/api/teams")
def teams():
    competition = request.args.get("competition", "E0").upper()
    if competition not in COMPETITIONS:
        return jsonify(error="Unknown competition."), 400

    try:
        source = load_competition(competition)
        return jsonify(teams=source.team_names(), season=current_season_code())
    except (RuntimeError, ValueError) as exc:
        return jsonify(error=str(exc)), 502


@app.post("/api/predict")
def predict():
    payload = request.get_json(silent=True) or {}
    competition = str(payload.get("competition", "E0")).upper()
    home_team = str(payload.get("home_team", "")).strip()
    away_team = str(payload.get("away_team", "")).strip()

    if competition not in COMPETITIONS:
        return jsonify(error="Unknown competition."), 400

    try:
        source = load_competition(competition)
        return jsonify(predict_match(source, home_team, away_team).to_dict())
    except (RuntimeError, ValueError) as exc:
        status = 400 if isinstance(exc, ValueError) else 502
        return jsonify(error=str(exc)), status


@app.get("/api/team/<path:team>")
def team_visualisation(team: str):
    competition = request.args.get("competition", "E0").upper()
    if competition not in COMPETITIONS:
        return jsonify(error="Unknown competition."), 400

    try:
        source = load_competition(competition)
        frame = source.data
        team = team.strip()
        if team not in source.team_names():
            return jsonify(error="Unknown team."), 404

        matches = []
        wins = draws = losses = 0

        for _, row in frame.iterrows():
            is_home = row["HomeTeam"] == team
            is_away = row["AwayTeam"] == team
            if not is_home and not is_away:
                continue

            if is_home:
                goals = int(row["FTHG"])
                conceded = int(row["FTAG"])
                shots = int(row["HS"])
                shots_conceded = int(row["AS"])
                shots_on_target = int(row["HST"])
                shots_on_target_conceded = int(row["AST"])
                corners = int(row["HC"])
                corners_conceded = int(row["AC"])
                yellow_cards = int(row["HY"])
                red_cards = int(row["HR"])
                opponent = row["AwayTeam"]
                venue = "Home"
            else:
                goals = int(row["FTAG"])
                conceded = int(row["FTHG"])
                shots = int(row["AS"])
                shots_conceded = int(row["HS"])
                shots_on_target = int(row["AST"])
                shots_on_target_conceded = int(row["HST"])
                corners = int(row["AC"])
                corners_conceded = int(row["HC"])
                yellow_cards = int(row["AY"])
                red_cards = int(row["AR"])
                opponent = row["HomeTeam"]
                venue = "Away"

            if goals > conceded:
                result_name = "win"
                wins += 1
            elif goals == conceded:
                result_name = "draw"
                draws += 1
            else:
                result_name = "loss"
                losses += 1

            raw_date = str(row.get("Date", "")).strip()
            try:
                date = pd.to_datetime(raw_date, dayfirst=True).strftime("%d %b")
            except (ValueError, TypeError):
                date = raw_date

            matches.append(
                {
                    "date": date,
                    "opponent": opponent,
                    "venue": venue,
                    "result": result_name,
                    "goals": goals,
                    "conceded": conceded,
                    "shots": shots,
                    "shots_conceded": shots_conceded,
                    "shots_on_target": shots_on_target,
                    "shots_on_target_conceded": shots_on_target_conceded,
                    "corners": corners,
                    "corners_conceded": corners_conceded,
                    "yellow_cards": yellow_cards,
                    "red_cards": red_cards,
                }
            )

        if not matches:
            return jsonify(error="No matches are available for this team."), 404

        def totals(field: str) -> int:
            return sum(match[field] for match in matches)

        def average(field: str) -> float:
            return round(totals(field) / len(matches), 2)

        return jsonify(
            team=team,
            matches=matches,
            summary={
                "matches": len(matches),
                "wins": wins,
                "draws": draws,
                "losses": losses,
                "goals": totals("goals"),
                "conceded": totals("conceded"),
                "shots": totals("shots"),
                "shots_on_target": totals("shots_on_target"),
                "corners": totals("corners"),
                "yellow_cards": totals("yellow_cards"),
                "red_cards": totals("red_cards"),
                "goals_average": average("goals"),
                "conceded_average": average("conceded"),
                "shots_average": average("shots"),
                "shots_on_target_average": average("shots_on_target"),
                "corners_average": average("corners"),
                "yellow_cards_average": average("yellow_cards"),
                "red_cards_average": average("red_cards"),
            },
        )
    except (RuntimeError, ValueError) as exc:
        status = 404 if isinstance(exc, ValueError) else 502
        return jsonify(error=str(exc)), status


if __name__ == "__main__":
    app.run(debug=True)
