"""Web interface for football match predictions."""

from __future__ import annotations

from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache

import pandas as pd
import requests
from flask import Flask, jsonify, render_template, request

from football_predictions.data import COMPETITIONS, FootballData, current_season_code
from football_predictions.backtest import (
    MINIMUM_TUNING_MATCHES,
    BacktestReport,
    walk_forward_backtest,
)
from football_predictions.model import ModelParameters, predict_match
from football_predictions.odds import (
    best_match_odds,
    competition_odds,
    is_configured,
    value_bets,
)


app = Flask(__name__)

ESPN_LEAGUES = {
    "E0": "eng.1",
    "E1": "eng.2",
    "E2": "eng.3",
    "E3": "eng.4",
}

TEAM_NAME_ALIASES = {
    "manchester united": "Man United",
    "nottingham forest": "Nott'm Forest",
    "tottenham hotspur": "Tottenham",
    "lincoln city": "Lincoln",
    "norwich city": "Norwich",
    "burton albion": "Burton",
    "oxford united": "Oxford",
    "peterborough united": "Peterboro",
    "sheffield wednesday": "Sheffield Weds",
    "bristol rovers": "Bristol Rvs",
    "salford city": "Salford",
    "york city": "York",
}

@lru_cache(maxsize=4)
def load_competition(competition: str) -> FootballData:
    return FootballData.from_url(competition)


@lru_cache(maxsize=4)
def load_model_backtest(competition: str, season: str) -> BacktestReport:
    """Cache the current-season walk-forward evaluation for a competition."""
    if season != current_season_code():
        raise ValueError("Only current-season model performance is available.")
    return walk_forward_backtest(load_competition(competition))


@lru_cache(maxsize=4)
def load_model_parameters(competition: str, season: str) -> ModelParameters:
    return load_model_backtest(competition, season).final_parameters


@lru_cache(maxsize=4)
def load_fixtures(competition: str, season: str) -> tuple[dict, ...]:
    """Fetch upcoming fixtures month-by-month from ESPN for the current season."""
    if competition not in ESPN_LEAGUES:
        raise ValueError(f"Unknown competition: {competition}")
    if season != current_season_code():
        raise ValueError("Only current-season fixtures are available.")

    start_year = 2000 + int(season[:2])
    now = datetime.now(timezone.utc)
    year, month = now.year, now.month
    end_year = start_year + 1
    fixtures = []

    while (year, month) <= (end_year, 6):
        url = (
            "https://site.api.espn.com/apis/site/v2/sports/soccer/"
            f"{ESPN_LEAGUES[competition]}/scoreboard"
        )
        try:
            response = requests.get(
                url,
                params={"dates": f"{year}{month:02d}", "limit": 200},
                timeout=20,
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise RuntimeError("Could not retrieve the current fixture schedule.") from exc

        for event in payload.get("events", []):
            kickoff_text = event.get("date")
            if not kickoff_text:
                continue
            try:
                kickoff = datetime.fromisoformat(kickoff_text.replace("Z", "+00:00"))
            except ValueError:
                continue

            status_type = event.get("status", {}).get("type", {})
            if kickoff < now or status_type.get("completed", False):
                continue

            competition_data = next(
                (
                    item
                    for item in event.get("competitions", [])
                    if item.get("competitors")
                ),
                None,
            )
            if competition_data is None:
                continue

            competitors = {
                item.get("homeAway"): item.get("team", {})
                for item in competition_data["competitors"]
            }
            home = competitors.get("home")
            away = competitors.get("away")
            if not home or not away:
                continue

            fixtures.append(
                {
                    "id": str(event.get("id", "")),
                    "kickoff": kickoff.isoformat(),
                    "home_name": home.get("displayName", ""),
                    "home_short_name": home.get("shortDisplayName", ""),
                    "home_logo": _espn_logo(home.get("logo")),
                    "away_name": away.get("displayName", ""),
                    "away_short_name": away.get("shortDisplayName", ""),
                    "away_logo": _espn_logo(away.get("logo")),
                }
            )

        if month == 12:
            year += 1
            month = 1
        else:
            month += 1

    return tuple(sorted(fixtures, key=lambda fixture: fixture["kickoff"]))


def _espn_logo(url: str | None) -> str:
    if url and url.startswith("https://a.espncdn.com/"):
        return url
    return ""


def _normalize_team_name(name: str) -> str:
    return "".join(character.lower() for character in name if character.isalnum())


def _resolve_data_team(
    provider_name: str,
    short_name: str,
    teams: set[str],
) -> str | None:
    for candidate in (provider_name, short_name):
        if candidate in teams:
            return candidate

    alias = TEAM_NAME_ALIASES.get(provider_name.casefold())
    if alias in teams:
        return alias

    normalized_names = {_normalize_team_name(team): team for team in teams}
    for candidate in (provider_name, short_name):
        if _normalize_team_name(candidate) in normalized_names:
            return normalized_names[_normalize_team_name(candidate)]
    return None


def _match_odds_payload(
    competition: str,
    home_team: str,
    away_team: str,
    probabilities: dict[str, float],
) -> tuple[dict | None, list[dict], str]:
    if not is_configured():
        return None, [], "Live odds unavailable: set the ODDS_API_KEY environment variable."
    try:
        odds = best_match_odds(
            competition_odds(competition),
            home_team,
            away_team,
        )
    except RuntimeError as exc:
        return None, [], str(exc)
    if odds is None:
        return None, [], "No live bookmaker odds are currently available for this fixture."
    return odds, value_bets(odds, probabilities), "Live odds available"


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


@app.get("/api/fixtures")
def fixtures():
    competition = request.args.get("competition", "E0").upper()
    if competition not in COMPETITIONS:
        return jsonify(error="Unknown competition."), 400

    try:
        source = load_competition(competition)
        teams = set(source.team_names())
        schedule = load_fixtures(competition, current_season_code())
        match_options = []
        for fixture in schedule:
            home_team = _resolve_data_team(
                fixture["home_name"],
                fixture["home_short_name"],
                teams,
            )
            away_team = _resolve_data_team(
                fixture["away_name"],
                fixture["away_short_name"],
                teams,
            )
            match_options.append(
                {
                    "id": fixture["id"],
                    "kickoff": fixture["kickoff"],
                    "home_team": home_team or fixture["home_name"],
                    "away_team": away_team or fixture["away_name"],
                    "home_logo": fixture["home_logo"],
                    "away_logo": fixture["away_logo"],
                    "prediction_available": bool(home_team and away_team),
                }
            )

        return jsonify(
            fixtures=match_options,
            season=current_season_code(),
            source="ESPN",
        )
    except (RuntimeError, ValueError) as exc:
        return jsonify(error=str(exc)), 502


@app.get("/api/quick-view")
def quick_view():
    today_text = request.args.get("today")
    offset_text = request.args.get("utc_offset_minutes", "0")
    try:
        today = (
            date.fromisoformat(today_text)
            if today_text
            else datetime.now().astimezone().date()
        )
        utc_offset_minutes = int(offset_text)
    except ValueError:
        return jsonify(error="Invalid local date or timezone offset."), 400

    if not -840 <= utc_offset_minutes <= 840:
        return jsonify(error="Timezone offset is outside the valid range."), 400

    try:
        local_timezone = timezone(timedelta(minutes=-utc_offset_minutes))
        window_start = datetime.combine(
            today,
            datetime.min.time(),
            tzinfo=local_timezone,
        )
        window_end = datetime.combine(
            today + timedelta(days=2),
            datetime.min.time(),
            tzinfo=local_timezone,
        )
    except OverflowError:
        return jsonify(error="The requested date is outside the supported range."), 400

    season = current_season_code()
    matches = []
    daily_value_bets = []
    odds_messages = set()

    try:
        now = datetime.now(timezone.utc)
        for competition_code, competition_name in COMPETITIONS.items():
            schedule = load_fixtures(competition_code, season)
            daily_fixtures = []
            for fixture in schedule:
                kickoff = datetime.fromisoformat(
                    fixture["kickoff"].replace("Z", "+00:00")
                )
                if now <= kickoff and window_start <= kickoff < window_end:
                    daily_fixtures.append((fixture, kickoff))

            if not daily_fixtures:
                continue

            source = load_competition(competition_code)
            teams = set(source.team_names())
            parameters = load_model_parameters(competition_code, season)
            try:
                odds_events = competition_odds(competition_code) if is_configured() else ()
                if not is_configured():
                    competition_odds_message = (
                        "Live odds unavailable: set the ODDS_API_KEY environment variable."
                    )
                else:
                    competition_odds_message = (
                        "Live odds available"
                        if odds_events
                        else "No live bookmaker odds are currently available."
                    )
            except RuntimeError as exc:
                odds_events = ()
                competition_odds_message = str(exc)
            odds_messages.add(competition_odds_message)
            for fixture, kickoff in daily_fixtures:
                home_team = _resolve_data_team(
                    fixture["home_name"],
                    fixture["home_short_name"],
                    teams,
                )
                away_team = _resolve_data_team(
                    fixture["away_name"],
                    fixture["away_short_name"],
                    teams,
                )
                match = {
                    "competition": competition_name,
                    "competition_code": competition_code,
                    "kickoff": kickoff.isoformat(),
                    "home_team": home_team or fixture["home_name"],
                    "away_team": away_team or fixture["away_name"],
                    "home_logo": fixture["home_logo"],
                    "away_logo": fixture["away_logo"],
                    "prediction_available": bool(
                        home_team and away_team and home_team != away_team
                    ),
                }
                if home_team is not None and away_team is not None and home_team != away_team:
                    prediction = predict_match(
                        source,
                        home_team,
                        away_team,
                        parameters,
                    )
                    match.update(
                        home_win_probability=prediction.home_win_probability,
                        draw_probability=prediction.draw_probability,
                        away_win_probability=prediction.away_win_probability,
                    )
                    match_odds = best_match_odds(
                        odds_events,
                        match["home_team"],
                        match["away_team"],
                    )
                    match["live_odds"] = match_odds
                    match["value_bets"] = value_bets(
                        match_odds,
                        {
                            "home": prediction.home_win_probability,
                            "draw": prediction.draw_probability,
                            "away": prediction.away_win_probability,
                        },
                    )
                    if kickoff.astimezone(local_timezone).date() == today:
                        daily_value_bets.extend(
                            {
                                **bet,
                                "competition": competition_name,
                                "home_team": match["home_team"],
                                "away_team": match["away_team"],
                                "kickoff": kickoff.isoformat(),
                            }
                            for bet in match["value_bets"]
                        )
                else:
                    match["live_odds"] = None
                    match["value_bets"] = []
                matches.append(match)

        matches.sort(key=lambda match: match["kickoff"])
        daily_value_bets.sort(
            key=lambda bet: float(bet["expected_value"]),
            reverse=True,
        )
        return jsonify(
            today=today.isoformat(),
            tomorrow=(today + timedelta(days=1)).isoformat(),
            season=season,
            matches=matches,
            value_bets=daily_value_bets,
            odds_status=(
                "; ".join(sorted(odds_messages))
                if odds_messages
                else (
                    "Live odds unavailable: set the ODDS_API_KEY environment variable."
                    if not is_configured()
                    else "No upcoming matches today or tomorrow."
                )
            ),
        )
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
        parameters = load_model_parameters(competition, current_season_code())
        prediction = predict_match(source, home_team, away_team, parameters)
        odds, bets, odds_status = _match_odds_payload(
            competition,
            home_team,
            away_team,
            {
                "home": prediction.home_win_probability,
                "draw": prediction.draw_probability,
                "away": prediction.away_win_probability,
            },
        )
        return jsonify(
            **prediction.to_dict(),
            model_parameters=asdict(parameters),
            tuning_objective="outcome_log_loss",
            live_odds=odds,
            value_bets=bets,
            odds_status=odds_status,
        )
    except (RuntimeError, ValueError) as exc:
        status = 400 if isinstance(exc, ValueError) else 502
        return jsonify(error=str(exc)), status


@app.get("/api/model-performance")
def model_performance():
    competition = request.args.get("competition", "E0").upper()
    if competition not in COMPETITIONS:
        return jsonify(error="Unknown competition."), 400

    try:
        report = load_model_backtest(competition, current_season_code())
        match_count = len(report.matches)
        bet_profits = [
            match.profit_units
            for match in report.matches
            if match.profit_units is not None
        ]
        metrics = {
            "matches": match_count,
            "accuracy": (
                sum(match.correct_outcome for match in report.matches) / match_count
                if match_count
                else None
            ),
            "log_loss": (
                sum(match.log_loss for match in report.matches) / match_count
                if match_count
                else None
            ),
            "goal_mae": (
                sum(match.goal_mae for match in report.matches) / match_count
                if match_count
                else None
            ),
            "value_bets": len(bet_profits),
            "profit_units": sum(bet_profits) if bet_profits else None,
            "roi": (
                sum(bet_profits) / len(bet_profits) * 100
                if bet_profits
                else None
            ),
        }
        weeks = []
        for week in report.weeks:
            week_profits = [
                match.profit_units
                for match in report.matches
                if match.week_start == week.week_start
                and match.profit_units is not None
            ]
            matches = [
                asdict(match)
                for match in report.matches
                if match.week_start == week.week_start
            ]
            weeks.append(
                {
                    "week_start": week.week_start,
                    "matches": week.matches,
                    "accuracy": week.accuracy,
                    "log_loss": week.log_loss,
                    "goal_mae": week.goal_mae,
                    "value_bets": len(week_profits),
                    "profit_units": sum(week_profits) if week_profits else None,
                    "roi": (
                        sum(week_profits) / len(week_profits) * 100
                        if week_profits
                        else None
                    ),
                    "parameters": asdict(week.parameters),
                    "tuning_matches": week.tuning_matches,
                    "match_details": matches,
                }
            )

        return jsonify(
            competition=competition,
            season=report.season,
            metrics=metrics,
            weeks=weeks,
            final_parameters=asdict(report.final_parameters),
            tuning_matches=report.tuning_matches,
            minimum_tuning_matches=MINIMUM_TUNING_MATCHES,
        )
    except (RuntimeError, ValueError) as exc:
        return jsonify(error=str(exc)), 502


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
